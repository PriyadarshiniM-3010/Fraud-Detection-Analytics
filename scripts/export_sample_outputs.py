"""
export_sample_outputs.py
Executes the core fraud detection SQL queries against PostgreSQL and saves
sample CSV outputs to sample_outputs/ for GitHub documentation.
"""

from pathlib import Path
import pandas as pd

from setup_db import get_connection

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = PROJECT_ROOT / "sample_outputs"

QUERIES = {
    "01_fraud_summary.csv": """
        SELECT
            risk_level,
            COUNT(*) AS transaction_count,
            ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS pct_of_total,
            ROUND(SUM(amount), 2) AS total_amount_usd,
            ROUND(AVG(risk_score), 2) AS avg_risk_score
        FROM v_fraud_risk_scores
        GROUP BY risk_level
        ORDER BY avg_risk_score DESC;
    """,
    "02_unusual_spending.csv": """
        SELECT
            transaction_id,
            customer_id,
            full_name,
            merchant_name,
            amount,
            customer_avg_amount,
            customer_stddev_amount,
            amount_zscore,
            risk_score,
            created_at
        FROM v_fraud_risk_scores
        WHERE flag_unusual_spending = TRUE
        ORDER BY amount_zscore DESC, amount DESC
        LIMIT 15;
    """,
    "03_duplicate_payments.csv": """
        SELECT
            transaction_id,
            customer_id,
            full_name,
            merchant_name,
            amount,
            minutes_since_same_merchant_amount,
            risk_score,
            created_at
        FROM v_fraud_risk_scores
        WHERE flag_duplicate_payment = TRUE
        ORDER BY minutes_since_same_merchant_amount ASC, amount DESC
        LIMIT 15;
    """,
    "04_rapid_transactions.csv": """
        SELECT
            transaction_id,
            customer_id,
            full_name,
            amount,
            tx_count_5min,
            minutes_since_prev_tx,
            risk_score,
            created_at
        FROM v_fraud_risk_scores
        WHERE flag_rapid_transactions = TRUE
        ORDER BY tx_count_5min DESC, minutes_since_prev_tx ASC
        LIMIT 15;
    """,
    "05_location_anomalies.csv": """
        SELECT
            transaction_id,
            customer_id,
            full_name,
            home_country,
            prev_tx_country,
            tx_country,
            tx_city,
            amount,
            minutes_since_prev_tx,
            is_impossible_travel,
            risk_score,
            created_at
        FROM v_fraud_risk_scores
        WHERE flag_location_anomaly = TRUE
        ORDER BY is_impossible_travel DESC, minutes_since_prev_tx ASC NULLS LAST
        LIMIT 15;
    """,
    "06_top_risk_transactions.csv": """
        SELECT
            transaction_id,
            customer_id,
            full_name,
            merchant_name,
            amount,
            tx_country,
            risk_score,
            risk_level,
            triggered_rules,
            created_at
        FROM v_fraud_risk_scores
        ORDER BY risk_score DESC, amount DESC
        LIMIT 20;
    """,
}


def query_to_df(conn, sql: str) -> pd.DataFrame:
    with conn.cursor() as cur:
        cur.execute(sql)
        cols = [desc[0] for desc in cur.description]
        return pd.DataFrame(cur.fetchall(), columns=cols)


def export_all() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    conn = get_connection()
    try:
        for filename, sql in QUERIES.items():
            df = query_to_df(conn, sql)
            df.to_csv(OUT_DIR / filename, index=False)
            print(f"Exported {filename} ({len(df)} rows)")
    finally:
        conn.close()


if __name__ == "__main__":
    export_all()
