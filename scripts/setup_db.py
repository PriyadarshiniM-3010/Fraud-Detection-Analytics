"""
setup_db.py
Initializes the PostgreSQL database schema, indexes, views, and stored procedures,
bulk-loads the 5,000 synthetic transactions, and runs the initial batch fraud scan.
"""

import os
from pathlib import Path
import psycopg2
from dotenv import load_dotenv

from generate_data import generate_all

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SQL_DIR = PROJECT_ROOT / "sql"
DATA_DIR = PROJECT_ROOT / "data"


def get_connection():
    load_dotenv(PROJECT_ROOT / ".env")
    return psycopg2.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "5432")),
        dbname=os.getenv("DB_NAME", "fraud_detection"),
        user=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASSWORD", "postgres"),
    )


def run_sql_file(cur, filepath: Path) -> None:
    sql_text = filepath.read_text(encoding="utf-8")
    cur.execute(sql_text)


def copy_csv(cur, table_name: str, csv_path: Path, columns: list[str]) -> None:
    cols = ", ".join(columns)
    with csv_path.open("r", encoding="utf-8") as f:
        cur.copy_expert(
            f"COPY {table_name} ({cols}) FROM STDIN WITH (FORMAT CSV, HEADER TRUE)",
            f,
        )


def main() -> None:
    if not (DATA_DIR / "transactions.csv").exists():
        print("Generating synthetic dataset...")
        counts = generate_all(DATA_DIR)
        print("Generated:", counts)

    conn = get_connection()
    conn.autocommit = False

    try:
        with conn.cursor() as cur:
            print("1/4 Creating schema...")
            run_sql_file(cur, SQL_DIR / "01_schema.sql")

            print("2/4 Bulk-loading CSV data into PostgreSQL...")
            copy_csv(
                cur,
                "customers",
                DATA_DIR / "customers.csv",
                ["customer_id", "full_name", "email", "home_country", "home_city", "account_created_at", "risk_tier"],
            )
            copy_csv(
                cur,
                "merchants",
                DATA_DIR / "merchants.csv",
                ["merchant_id", "merchant_name", "category", "country", "is_high_risk_category"],
            )
            copy_csv(
                cur,
                "payment_methods",
                DATA_DIR / "payment_methods.csv",
                ["payment_method_id", "customer_id", "method_type", "card_last4", "is_verified", "created_at"],
            )
            copy_csv(
                cur,
                "transactions",
                DATA_DIR / "transactions.csv",
                [
                    "customer_id", "merchant_id", "payment_method_id", "amount",
                    "currency", "tx_country", "tx_city", "ip_address",
                    "device_id", "status", "created_at",
                ],
            )

            # Sync SERIAL/BIGSERIAL sequences after explicit ID loads
            cur.execute("SELECT setval(pg_get_serial_sequence('customers', 'customer_id'), COALESCE(MAX(customer_id), 1)) FROM customers;")
            cur.execute("SELECT setval(pg_get_serial_sequence('merchants', 'merchant_id'), COALESCE(MAX(merchant_id), 1)) FROM merchants;")
            cur.execute("SELECT setval(pg_get_serial_sequence('payment_methods', 'payment_method_id'), COALESCE(MAX(payment_method_id), 1)) FROM payment_methods;")

            print("3/4 Creating indexes, views, and stored procedures...")
            run_sql_file(cur, SQL_DIR / "02_indexes.sql")
            run_sql_file(cur, SQL_DIR / "03_views.sql")
            run_sql_file(cur, SQL_DIR / "04_procedures.sql")

            print("4/4 Running initial batch fraud scan (sp_flag_batch_fraud)...")
            cur.execute("CALL sp_flag_batch_fraud(50);")

            cur.execute("SELECT COUNT(*) FROM transactions;")
            tx_count = cur.fetchone()[0]
            cur.execute("SELECT COUNT(*) FROM fraud_alerts;")
            alert_count = cur.fetchone()[0]

        conn.commit()
        print(f"Setup complete! Loaded {tx_count} transactions and generated {alert_count} fraud alerts.")
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
