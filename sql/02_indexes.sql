-- =============================================================================
-- 02_indexes.sql
-- Performance Indexes for Fraud Detection Queries & Window Functions
-- =============================================================================

-- 1. Accelerates customer-partitioned window functions ordered by time
--    (e.g., LAG(created_at), 5-minute RANGE velocity window)
CREATE INDEX IF NOT EXISTS idx_tx_customer_created_at
    ON transactions (customer_id, created_at);

-- 2. Accelerates duplicate payment detection
--    (same customer + merchant + amount within a short time window)
CREATE INDEX IF NOT EXISTS idx_tx_duplicate_lookup
    ON transactions (customer_id, merchant_id, amount, created_at);

-- 3. Accelerates location anomaly & country-level filtering
CREATE INDEX IF NOT EXISTS idx_tx_country_created_at
    ON transactions (tx_country, created_at);

-- 4. Accelerates time-series & recent transaction scans
CREATE INDEX IF NOT EXISTS idx_tx_created_at
    ON transactions (created_at DESC);

-- 5. Partial index for open/active fraud alerts (keeps analyst queue fast)
CREATE INDEX IF NOT EXISTS idx_alerts_open_risk
    ON fraud_alerts (risk_score DESC, created_at DESC)
    WHERE alert_status IN ('OPEN', 'UNDER_REVIEW');

-- 6. Foreign key lookup indexes
CREATE INDEX IF NOT EXISTS idx_pm_customer_id
    ON payment_methods (customer_id);

CREATE INDEX IF NOT EXISTS idx_alerts_customer_id
    ON fraud_alerts (customer_id);
