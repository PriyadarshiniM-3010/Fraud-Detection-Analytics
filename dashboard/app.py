"""
app.py
Simple Streamlit dashboard for the PostgreSQL E-Commerce Fraud Detection System.
SQL views and stored procedures do all analytical heavy lifting; this UI
visualizes KPIs, risk distributions, triggered rules, and fraud alerts.
"""

import os
from pathlib import Path
import pandas as pd
import plotly.express as px
import psycopg2
import streamlit as st
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

st.set_page_config(
    page_title="E-Commerce Fraud Detection (PostgreSQL)",
    page_icon="🛡️",
    layout="wide",
)


def get_conn():
    return psycopg2.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "5432")),
        dbname=os.getenv("DB_NAME", "fraud_detection"),
        user=os.getenv("DB_USER", "postgres"),
        password=os.getenv("DB_PASSWORD", "postgres"),
    )


def query_to_df(conn, sql: str) -> pd.DataFrame:
    with conn.cursor() as cur:
        cur.execute(sql)
        cols = [desc[0] for desc in cur.description]
        return pd.DataFrame(cur.fetchall(), columns=cols)


@st.cache_data(ttl=30)
def load_dashboard_data():
    conn = get_conn()
    try:
        kpis = query_to_df(
            conn,
            """
            SELECT
                COUNT(*) AS total_tx,
                COUNT(*) FILTER (WHERE risk_score >= 50) AS high_risk_tx,
                COUNT(*) FILTER (WHERE risk_level = 'CRITICAL') AS critical_tx,
                ROUND(COALESCE(SUM(amount) FILTER (WHERE risk_score >= 50), 0), 2) AS flagged_volume
            FROM v_fraud_risk_scores;
            """,
        )
        risk_dist = query_to_df(
            conn,
            """
            SELECT risk_level, COUNT(*) AS tx_count, ROUND(SUM(amount), 2) AS total_amount
            FROM v_fraud_risk_scores
            GROUP BY risk_level;
            """,
        )
        rules_breakdown = query_to_df(
            conn,
            """
            SELECT rule_name, COUNT(*) AS hit_count
            FROM v_fraud_risk_scores,
                 UNNEST(triggered_rules) AS rule_name
            GROUP BY rule_name
            ORDER BY hit_count DESC;
            """,
        )
        alerts = query_to_df(conn, "SELECT * FROM v_high_risk_alerts LIMIT 200;")
        customers = query_to_df(conn, "SELECT * FROM v_customer_risk_summary LIMIT 25;")
        audit_log = query_to_df(
            conn, "SELECT * FROM risk_audit_log ORDER BY executed_at DESC LIMIT 20;"
        )
        return kpis, risk_dist, rules_breakdown, alerts, customers, audit_log
    finally:
        conn.close()


def run_batch_scan(threshold: int):
    conn = get_conn()
    conn.autocommit = True
    try:
        with conn.cursor() as cur:
            cur.execute("CALL sp_flag_batch_fraud(%s);", (threshold,))
    finally:
        conn.close()
    st.cache_data.clear()


st.title("E-Commerce Fraud Detection System")
st.caption("Powered by PostgreSQL (CTEs, Window Functions, Views, Indexes & Stored Procedures)")

with st.sidebar:
    st.header("Controls")
    threshold = st.slider("Alert Risk Threshold", min_value=25, max_value=90, value=50, step=5)
    if st.button("Run Batch Fraud Scan", use_container_width=True):
        try:
            run_batch_scan(threshold)
            st.success(f"Stored procedure sp_flag_batch_fraud({threshold}) completed.")
        except Exception as exc:
            st.error(f"Scan failed: {exc}")

try:
    kpis, risk_dist, rules_breakdown, alerts, customers, audit_log = load_dashboard_data()
except Exception as exc:
    st.error(f"Could not connect to PostgreSQL: {exc}")
    st.info("Ensure PostgreSQL is running and run `python scripts/setup_db.py` first.")
    st.stop()

# KPI Row
row = kpis.iloc[0]
c1, c2, c3, c4 = st.columns(4)
c1.metric("Total Transactions", f"{int(row['total_tx']):,}")
c2.metric("High-Risk Transactions (>=50)", f"{int(row['high_risk_tx']):,}")
c3.metric("Critical Risk Transactions", f"{int(row['critical_tx']):,}")
c4.metric("Flagged Volume (USD)", f"${float(row['flagged_volume']):,.2f}")

# Charts
col_left, col_right = st.columns(2)
with col_left:
    st.subheader("Risk Level Distribution")
    fig_risk = px.bar(
        risk_dist,
        x="risk_level",
        y="tx_count",
        color="risk_level",
        text_auto=True,
        color_discrete_map={
            "CRITICAL": "#d62728",
            "HIGH": "#ff7f0e",
            "MEDIUM": "#ffbb78",
            "LOW": "#2ca02c",
        },
    )
    st.plotly_chart(fig_risk, use_container_width=True)

with col_right:
    st.subheader("Triggered Fraud Rules")
    fig_rules = px.bar(
        rules_breakdown,
        x="hit_count",
        y="rule_name",
        orientation="h",
        text_auto=True,
    )
    fig_rules.update_layout(yaxis={"categoryorder": "total ascending"})
    st.plotly_chart(fig_rules, use_container_width=True)

# Alerts Table
st.subheader("High-Risk Fraud Alerts")
filter_col1, filter_col2 = st.columns(2)
with filter_col1:
    selected_levels = st.multiselect(
        "Filter by Risk Level",
        options=["CRITICAL", "HIGH", "MEDIUM", "LOW"],
        default=["CRITICAL", "HIGH"],
    )
with filter_col2:
    search_name = st.text_input("Search Customer Name", "")

filtered_alerts = alerts.copy()
if selected_levels:
    filtered_alerts = filtered_alerts[filtered_alerts["risk_level"].isin(selected_levels)]
if search_name.strip():
    filtered_alerts = filtered_alerts[
        filtered_alerts["customer_name"].str.contains(search_name.strip(), case=False, na=False)
    ]

st.dataframe(filtered_alerts, use_container_width=True, hide_index=True)

# Customer Risk & Audit Log
tab1, tab2 = st.tabs(["Top Risky Customers", "Stored Procedure Audit Log"])
with tab1:
    st.dataframe(customers, use_container_width=True, hide_index=True)
with tab2:
    st.dataframe(audit_log, use_container_width=True, hide_index=True)
