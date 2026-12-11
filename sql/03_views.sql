-- =============================================================================
-- 03_views.sql
-- Feature Engineering & Risk Scoring Views (CTEs, JOINs, Window Functions)
-- =============================================================================

-- 1. v_transaction_features
--    Computes behavioral, velocity, duplicate, and geolocation features per transaction
--    using PostgreSQL window functions and multi-table JOINs.
CREATE OR REPLACE VIEW v_transaction_features AS
WITH enriched_tx AS (
    SELECT
        t.transaction_id,
        t.customer_id,
        c.full_name,
        c.email,
        c.home_country,
        c.home_city,
        c.risk_tier AS customer_risk_tier,
        t.merchant_id,
        m.merchant_name,
        m.category AS merchant_category,
        m.is_high_risk_category,
        t.payment_method_id,
        pm.method_type,
        pm.is_verified AS payment_verified,
        t.amount,
        t.currency,
        t.tx_country,
        t.tx_city,
        t.ip_address,
        t.device_id,
        t.status,
        t.created_at,
        -- Customer spending baseline (excluding current row? Full customer baseline is standard for batch)
        AVG(t.amount) OVER (PARTITION BY t.customer_id) AS customer_avg_amount,
        STDDEV_POP(t.amount) OVER (PARTITION BY t.customer_id) AS customer_stddev_amount,
        COUNT(*) OVER (PARTITION BY t.customer_id) AS customer_total_tx,
        -- Previous transaction timestamp & country for velocity / impossible travel
        LAG(t.created_at) OVER (
            PARTITION BY t.customer_id
            ORDER BY t.created_at, t.transaction_id
        ) AS prev_tx_time,
        LAG(t.tx_country) OVER (
            PARTITION BY t.customer_id
            ORDER BY t.created_at, t.transaction_id
        ) AS prev_tx_country,
        -- Rolling 5-minute transaction count per customer (velocity)
        COUNT(*) OVER (
            PARTITION BY t.customer_id
            ORDER BY t.created_at
            RANGE BETWEEN INTERVAL '5 minutes' PRECEDING AND CURRENT ROW
        ) AS tx_count_5min,
        -- Previous transaction with exact same customer + merchant + amount (duplicate payment)
        LAG(t.created_at) OVER (
            PARTITION BY t.customer_id, t.merchant_id, t.amount
            ORDER BY t.created_at, t.transaction_id
        ) AS prev_dup_time
    FROM transactions t
    JOIN customers c ON t.customer_id = c.customer_id
    JOIN merchants m ON t.merchant_id = m.merchant_id
    JOIN payment_methods pm ON t.payment_method_id = pm.payment_method_id
)
SELECT
    transaction_id,
    customer_id,
    full_name,
    email,
    home_country,
    home_city,
    customer_risk_tier,
    merchant_id,
    merchant_name,
    merchant_category,
    is_high_risk_category,
    payment_method_id,
    method_type,
    payment_verified,
    amount,
    currency,
    tx_country,
    tx_city,
    ip_address,
    device_id,
    status,
    created_at,
    ROUND(customer_avg_amount, 2) AS customer_avg_amount,
    ROUND(COALESCE(customer_stddev_amount, 0), 2) AS customer_stddev_amount,
    customer_total_tx,
    CASE
        WHEN COALESCE(customer_stddev_amount, 0) > 0
            THEN ROUND((amount - customer_avg_amount) / customer_stddev_amount, 2)
        ELSE 0
    END AS amount_zscore,
    ROUND(EXTRACT(EPOCH FROM (created_at - prev_tx_time)) / 60.0, 2) AS minutes_since_prev_tx,
    tx_count_5min,
    ROUND(EXTRACT(EPOCH FROM (created_at - prev_dup_time)) / 60.0, 2) AS minutes_since_same_merchant_amount,
    prev_tx_country,
    (tx_country <> home_country) AS is_foreign_tx,
    (
        prev_tx_country IS NOT NULL
        AND tx_country <> prev_tx_country
        AND EXTRACT(EPOCH FROM (created_at - prev_tx_time)) / 60.0 <= 120.0
    ) AS is_impossible_travel
FROM enriched_tx;


-- 2. v_fraud_risk_scores
--    Applies transparent, rule-based SQL risk scoring (0-100) on top of v_transaction_features.
CREATE OR REPLACE VIEW v_fraud_risk_scores AS
WITH rule_flags AS (
    SELECT
        f.*,
        -- Rule 1: Unusual Spending (Z-score >= 2.8 OR >= 4x customer average and >= $300)
        (
            f.amount_zscore >= 2.8
            OR (f.customer_avg_amount > 0 AND f.amount >= f.customer_avg_amount * 4.0 AND f.amount >= 300)
        ) AS flag_unusual_spending,
        -- Rule 2: Duplicate Payment (same customer, merchant, amount within 10 minutes)
        (
            f.minutes_since_same_merchant_amount IS NOT NULL
            AND f.minutes_since_same_merchant_amount <= 10.0
        ) AS flag_duplicate_payment,
        -- Rule 3: Rapid Transactions / Velocity (3+ tx in 5 mins OR <= 1.5 mins since last tx)
        (
            f.tx_count_5min >= 3
            OR (f.minutes_since_prev_tx IS NOT NULL AND f.minutes_since_prev_tx <= 1.5)
        ) AS flag_rapid_transactions,
        -- Rule 4: Location Anomaly (foreign country OR impossible travel <= 120 mins)
        (
            f.is_foreign_tx
            OR f.is_impossible_travel
        ) AS flag_location_anomaly
    FROM v_transaction_features f
),
scored AS (
    SELECT
        rf.*,
        LEAST(
            100,
            (CASE WHEN rf.flag_unusual_spending THEN 35 ELSE 0 END)
            + (CASE WHEN rf.flag_duplicate_payment THEN 35 ELSE 0 END)
            + (CASE WHEN rf.flag_rapid_transactions THEN 30 ELSE 0 END)
            + (CASE WHEN rf.flag_location_anomaly THEN 30 ELSE 0 END)
            + (CASE WHEN rf.is_high_risk_category THEN 10 ELSE 0 END)
            + (CASE WHEN NOT rf.payment_verified THEN 10 ELSE 0 END)
        ) AS risk_score,
        ARRAY_REMOVE(
            ARRAY[
                CASE WHEN rf.flag_unusual_spending THEN 'UNUSUAL_SPENDING' END,
                CASE WHEN rf.flag_duplicate_payment THEN 'DUPLICATE_PAYMENT' END,
                CASE WHEN rf.flag_rapid_transactions THEN 'RAPID_TRANSACTIONS' END,
                CASE WHEN rf.flag_location_anomaly THEN 'LOCATION_ANOMALY' END,
                CASE WHEN rf.is_high_risk_category THEN 'HIGH_RISK_MERCHANT' END,
                CASE WHEN NOT rf.payment_verified THEN 'UNVERIFIED_PAYMENT' END
            ],
            NULL
        ) AS triggered_rules
    FROM rule_flags rf
)
SELECT
    s.*,
    CASE
        WHEN s.risk_score >= 75 THEN 'CRITICAL'
        WHEN s.risk_score >= 50 THEN 'HIGH'
        WHEN s.risk_score >= 25 THEN 'MEDIUM'
        ELSE 'LOW'
    END AS risk_level
FROM scored s;


-- 3. v_high_risk_alerts
--    Analyst-ready view joining persisted fraud_alerts with transaction & customer details.
CREATE OR REPLACE VIEW v_high_risk_alerts AS
SELECT
    fa.alert_id,
    fa.transaction_id,
    fa.customer_id,
    c.full_name AS customer_name,
    c.email AS customer_email,
    c.home_country,
    t.tx_country,
    t.tx_city,
    m.merchant_name,
    m.category AS merchant_category,
    pm.method_type,
    t.amount,
    t.currency,
    fa.risk_score,
    fa.risk_level,
    fa.triggered_rules,
    fa.alert_status,
    fa.reviewed_by,
    fa.resolution_notes,
    t.created_at AS transaction_time,
    fa.created_at AS alert_created_at
FROM fraud_alerts fa
JOIN transactions t ON fa.transaction_id = t.transaction_id
JOIN customers c ON fa.customer_id = c.customer_id
JOIN merchants m ON t.merchant_id = m.merchant_id
JOIN payment_methods pm ON t.payment_method_id = pm.payment_method_id
ORDER BY fa.risk_score DESC, t.created_at DESC;


-- 4. v_customer_risk_summary
--    Customer-level risk profile for leaderboard and account monitoring.
CREATE OR REPLACE VIEW v_customer_risk_summary AS
SELECT
    c.customer_id,
    c.full_name,
    c.home_country,
    c.risk_tier,
    COUNT(v.transaction_id) AS total_transactions,
    ROUND(COALESCE(SUM(v.amount), 0), 2) AS total_spend,
    ROUND(COALESCE(AVG(v.risk_score), 0), 2) AS avg_risk_score,
    MAX(v.risk_score) AS max_risk_score,
    COUNT(*) FILTER (WHERE v.risk_score >= 50) AS high_risk_tx_count,
    DENSE_RANK() OVER (ORDER BY MAX(v.risk_score) DESC, COUNT(*) FILTER (WHERE v.risk_score >= 50) DESC) AS risk_rank
FROM customers c
LEFT JOIN v_fraud_risk_scores v ON c.customer_id = v.customer_id
GROUP BY c.customer_id, c.full_name, c.home_country, c.risk_tier;
