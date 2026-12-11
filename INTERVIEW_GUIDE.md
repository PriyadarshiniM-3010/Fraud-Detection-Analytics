# Interview Guide: E-Commerce Fraud Detection System (Simple Terms)

Use this guide to explain the project clearly in data engineering, data analyst, or backend SQL interviews.

---

## 1. Elevator Pitch (30 Seconds)
> "I built an E-Commerce Fraud Detection System in **PostgreSQL** with 5,000 synthetic transactions. Instead of pulling all data into Python first, the database itself engineers behavioral features using **CTEs and window functions**, scores every transaction from 0 to 100 in **SQL views**, indexes high-cardinality lookup paths, and flags suspicious orders using **stored procedures** with an audit trail. A lightweight **Streamlit** dashboard visualizes the alerts."

---

## 2. How Each Fraud Pattern Works (In Simple Terms)

| Fraud Type | Real-World Meaning | How SQL Detects It |
| :--- | :--- | :--- |
| **Unusual Spending** | A customer who usually spends \$50 suddenly spends \$2,000. | Window functions `AVG(amount) OVER (PARTITION BY customer_id)` and `STDDEV_POP(...)` compute each customer's personal baseline and Z-score. |
| **Duplicate Payments** | Accidental double-click or replay attack charging the same card twice. | `LAG(created_at) OVER (PARTITION BY customer_id, merchant_id, amount ORDER BY created_at)` checks if the exact same amount at the same merchant happened within 10 minutes. |
| **Rapid Transactions** | Bot or stolen card testing multiple small purchases in seconds. | `COUNT(*) OVER (PARTITION BY customer_id ORDER BY created_at RANGE BETWEEN INTERVAL '5 minutes' PRECEDING AND CURRENT ROW)` counts transactions in a rolling 5-minute window. |
| **Location Anomalies** | Card used in New York and 45 minutes later in London ("impossible travel"). | `LAG(tx_country) OVER (PARTITION BY customer_id ORDER BY created_at)` compares the current country to the previous transaction's country and checks the time gap, plus `tx_country <> home_country`. |

---

## 3. Core PostgreSQL Concepts Used (Interview Talking Points)

### A. CTEs (`WITH ...`)
- **What it is:** Temporary named result sets inside a single query.
- **Why we used it:** Breaks complex fraud logic into readable stages:
  1. `enriched_tx` (joins tables + computes window features)
  2. `rule_flags` (evaluates boolean fraud rules)
  3. `scored` (sums rule weights into a 0–100 score)

### B. Window Functions (`OVER (...)`)
- **Why not `GROUP BY`?** `GROUP BY` collapses rows into one summary row per customer. Fraud detection needs **both** the individual transaction details **and** the customer's historical average/previous transaction on the same row. Window functions keep every transaction row intact.
- **Key functions used:** `AVG() OVER`, `STDDEV_POP() OVER`, `LAG() OVER`, `COUNT(*) OVER (... RANGE BETWEEN ...)`, `DENSE_RANK() OVER`.

### C. Views (`CREATE VIEW`)
- `v_transaction_features` and `v_fraud_risk_scores` act as reusable virtual tables. Both analysts and the Streamlit app query the exact same single source of truth without duplicating scoring logic.

### D. Indexes (`CREATE INDEX`)
- `idx_tx_customer_created_at (customer_id, created_at)` directly supports `PARTITION BY customer_id ORDER BY created_at` in window functions.
- `idx_tx_duplicate_lookup (customer_id, merchant_id, amount, created_at)` speeds up duplicate payment lookups.
- **Partial index** `idx_alerts_open_risk ... WHERE alert_status IN ('OPEN', 'UNDER_REVIEW')` keeps the active analyst queue tiny and fast even as historical alerts grow.

### E. Stored Procedures (`CREATE PROCEDURE`)
- `sp_flag_batch_fraud(threshold)` scans `v_fraud_risk_scores`, upserts into `fraud_alerts` (`ON CONFLICT DO UPDATE`), marks transactions as `FLAGGED`, and logs the run in `risk_audit_log`.
- `sp_resolve_alert(...)` lets an analyst mark an alert as `CONFIRMED_FRAUD` or `FALSE_POSITIVE` while maintaining a compliance audit trail.
