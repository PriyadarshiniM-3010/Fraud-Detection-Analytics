# E-Commerce Fraud Detection System (PostgreSQL)

A GitHub-ready, **SQL-first** E-Commerce Fraud Detection System built with **PostgreSQL**, featuring 5,000 synthetic transactions, behavioral feature engineering using **CTEs, JOINs, and Window Functions**, rule-based **0–100 risk scoring**, **Views**, **B-tree & Partial Indexes**, **Stored Procedures**, and a simple **Streamlit** dashboard.

---

## Key Features
- **4 Fraud Detection Patterns:**
  1. **Unusual Spending:** Detects statistical spend spikes per customer using `AVG()`, `STDDEV_POP()`, and Z-scores.
  2. **Duplicate Payments:** Detects identical `(customer, merchant, amount)` charges within 10 minutes using `LAG()`.
  3. **Rapid Transactions (Velocity):** Detects 3+ transactions within a rolling 5-minute window using `RANGE BETWEEN INTERVAL '5 minutes' PRECEDING AND CURRENT ROW`.
  4. **Location Anomalies:** Detects foreign-country transactions and impossible travel (< 120 minutes between different countries).
- **SQL-First Architecture:** All feature engineering, scoring, and alert generation happen inside PostgreSQL.
- **Auditability:** Stored procedures (`sp_flag_batch_fraud`, `sp_evaluate_transaction_risk`, `sp_resolve_alert`) persist alerts and log every scan in `risk_audit_log`.
- **Interactive Dashboard:** Lightweight Streamlit + Plotly UI to inspect KPIs, rule hits, and alerts.

---

## Project Structure

```text
sql_project/
├── sql/
│   ├── 01_schema.sql          # 3NF tables: customers, merchants, payment_methods, transactions, fraud_alerts, risk_audit_log
│   ├── 02_indexes.sql         # Composite & partial indexes for window functions and alert queues
│   ├── 03_views.sql           # v_transaction_features, v_fraud_risk_scores, v_high_risk_alerts, v_customer_risk_summary
│   ├── 04_procedures.sql      # sp_flag_batch_fraud, sp_evaluate_transaction_risk, sp_resolve_alert
│   └── 05_fraud_queries.sql   # Standalone analytical SQL queries for each fraud type
├── scripts/
│   ├── generate_data.py       # Deterministic generator for 5,000 synthetic transactions
│   ├── setup_db.py            # Creates schema, loads CSVs via COPY, runs sp_flag_batch_fraud
│   └── export_sample_outputs.py # Exports query results to sample_outputs/
├── dashboard/
│   └── app.py                 # Streamlit fraud monitoring dashboard
├── docs/
│   └── er_diagram.md          # Mermaid ER diagram & table relationships
├── sample_outputs/            # Real CSV outputs from PostgreSQL
├── tests/
│   └── test_fraud_detection.py # Automated integration tests
├── docker-compose.yml         # Optional 1-command PostgreSQL setup
├── INTERVIEW_GUIDE.md         # Simple-terms explanation for interviews
└── requirements.txt
```

---

## Database Schema (ER Diagram)

See [docs/er_diagram.md](docs/er_diagram.md) for the full Mermaid ER diagram and relationship table.

---

## Setup Instructions (100% Free Tools)

### 1. Clone & Install Python Dependencies
```bash
pip install -r requirements.txt
cp .env.example .env
```

### 2. Start PostgreSQL (Choose One Option)
**Option A: Docker (Recommended)**
```bash
docker compose up -d
```

**Option B: Local PostgreSQL**
Create a database named `fraud_detection` in `psql` or pgAdmin:
```sql
CREATE DATABASE fraud_detection;
```
Update `.env` if your local `DB_USER` or `DB_PASSWORD` differs from `postgres`.

### 3. Initialize Schema, Load 5,000 Transactions & Run Fraud Scan
```bash
python scripts/setup_db.py
```

### 4. Export Sample Outputs & Run Tests
```bash
python scripts/export_sample_outputs.py
pytest -v
```

### 5. Launch the Streamlit Dashboard
```bash
streamlit run dashboard/app.py
```

---

## Interview Preparation
Read [INTERVIEW_GUIDE.md](INTERVIEW_GUIDE.md) for a clear, jargon-free walkthrough of how CTEs, Window Functions, Indexes, Views, and Stored Procedures work together in this project.
