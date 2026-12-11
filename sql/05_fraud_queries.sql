-- =============================================================================
-- 05_fraud_queries.sql
-- Standalone Analytical Fraud Detection Queries (CTEs, JOINs, Window Functions)
-- =============================================================================

-- Q1: Executive Fraud Summary by Risk Level
SELECT
    risk_level,
    COUNT(*) AS transaction_count,
    ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 2) AS pct_of_total,
    ROUND(SUM(amount), 2) AS total_amount_usd,
    ROUND(AVG(risk_score), 2) AS avg_risk_score
FROM v_fraud_risk_scores
GROUP BY risk_level
ORDER BY avg_risk_score DESC;


-- Q2: Unusual Spending Detection (Window Function Z-score & Baseline Multiplier)
WITH customer_stats AS (
    SELECT
        t.transaction_id,
        t.customer_id,
        c.full_name,
        m.merchant_name,
        t.amount,
        t.created_at,
        ROUND(AVG(t.amount) OVER (PARTITION BY t.customer_id), 2) AS avg_spend,
        ROUND(STDDEV_POP(t.amount) OVER (PARTITION BY t.customer_id), 2) AS stddev_spend
    FROM transactions t
    JOIN customers c ON t.customer_id = c.customer_id
    JOIN merchants m ON t.merchant_id = m.merchant_id
)
SELECT
    transaction_id,
    customer_id,
    full_name,
    merchant_name,
    amount,
    avg_spend,
    stddev_spend,
    ROUND((amount - avg_spend) / NULLIF(stddev_spend, 0), 2) AS z_score,
    ROUND(amount / NULLIF(avg_spend, 0), 2) AS spend_multiplier,
    created_at
FROM customer_stats
WHERE (stddev_spend > 0 AND (amount - avg_spend) / stddev_spend >= 2.8)
   OR (avg_spend > 0 AND amount >= avg_spend * 4.0 AND amount >= 300)
ORDER BY z_score DESC NULLS LAST, amount DESC
LIMIT 25;


-- Q3: Duplicate Payment Detection (Same Customer, Merchant, Amount within 10 mins)
WITH ordered_same_tx AS (
    SELECT
        t.transaction_id,
        t.customer_id,
        c.full_name,
        m.merchant_name,
        t.amount,
        t.created_at,
        LAG(t.transaction_id) OVER (
            PARTITION BY t.customer_id, t.merchant_id, t.amount
            ORDER BY t.created_at, t.transaction_id
        ) AS original_tx_id,
        LAG(t.created_at) OVER (
            PARTITION BY t.customer_id, t.merchant_id, t.amount
            ORDER BY t.created_at, t.transaction_id
        ) AS original_tx_time
    FROM transactions t
    JOIN customers c ON t.customer_id = c.customer_id
    JOIN merchants m ON t.merchant_id = m.merchant_id
)
SELECT
    transaction_id AS duplicate_tx_id,
    original_tx_id,
    customer_id,
    full_name,
    merchant_name,
    amount,
    original_tx_time,
    created_at AS duplicate_tx_time,
    ROUND(EXTRACT(EPOCH FROM (created_at - original_tx_time)) / 60.0, 2) AS minutes_apart
FROM ordered_same_tx
WHERE original_tx_time IS NOT NULL
  AND created_at - original_tx_time <= INTERVAL '10 minutes'
ORDER BY minutes_apart ASC, amount DESC
LIMIT 25;


-- Q4: Rapid Transactions / Velocity Detection (3+ transactions within 5 minutes)
WITH velocity_window AS (
    SELECT
        t.transaction_id,
        t.customer_id,
        c.full_name,
        t.amount,
        t.created_at,
        COUNT(*) OVER (
            PARTITION BY t.customer_id
            ORDER BY t.created_at
            RANGE BETWEEN INTERVAL '5 minutes' PRECEDING AND CURRENT ROW
        ) AS tx_in_5min,
        SUM(t.amount) OVER (
            PARTITION BY t.customer_id
            ORDER BY t.created_at
            RANGE BETWEEN INTERVAL '5 minutes' PRECEDING AND CURRENT ROW
        ) AS spend_in_5min
    FROM transactions t
    JOIN customers c ON t.customer_id = c.customer_id
)
SELECT
    transaction_id,
    customer_id,
    full_name,
    amount,
    tx_in_5min,
    ROUND(spend_in_5min, 2) AS spend_in_5min,
    created_at
FROM velocity_window
WHERE tx_in_5min >= 3
ORDER BY tx_in_5min DESC, spend_in_5min DESC
LIMIT 25;


-- Q5: Location Anomalies (Foreign Country & Impossible Travel < 2 hours)
WITH travel_check AS (
    SELECT
        t.transaction_id,
        t.customer_id,
        c.full_name,
        c.home_country,
        c.home_city,
        t.tx_country,
        t.tx_city,
        t.amount,
        t.created_at,
        LAG(t.tx_country) OVER (
            PARTITION BY t.customer_id ORDER BY t.created_at, t.transaction_id
        ) AS prev_country,
        LAG(t.created_at) OVER (
            PARTITION BY t.customer_id ORDER BY t.created_at, t.transaction_id
        ) AS prev_time
    FROM transactions t
    JOIN customers c ON t.customer_id = c.customer_id
)
SELECT
    transaction_id,
    customer_id,
    full_name,
    home_country,
    prev_country,
    tx_country,
    tx_city,
    amount,
    ROUND(EXTRACT(EPOCH FROM (created_at - prev_time)) / 60.0, 2) AS minutes_since_prev_tx,
    CASE
        WHEN prev_country IS NOT NULL AND tx_country <> prev_country
             AND (created_at - prev_time) <= INTERVAL '120 minutes'
            THEN 'IMPOSSIBLE_TRAVEL'
        ELSE 'FOREIGN_COUNTRY'
    END AS anomaly_type,
    created_at
FROM travel_check
WHERE tx_country <> home_country
   OR (prev_country IS NOT NULL AND tx_country <> prev_country AND (created_at - prev_time) <= INTERVAL '120 minutes')
ORDER BY minutes_since_prev_tx ASC NULLS LAST, amount DESC
LIMIT 25;


-- Q6: Top 20 Highest-Risk Transactions Across All Rules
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
