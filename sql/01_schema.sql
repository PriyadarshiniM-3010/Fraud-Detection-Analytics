-- =============================================================================
-- 01_schema.sql
-- E-Commerce Fraud Detection System - Normalized PostgreSQL Schema (3NF)
-- =============================================================================

-- Clean up existing objects in dependency order for idempotent setup
DROP TABLE IF EXISTS risk_audit_log CASCADE;
DROP TABLE IF EXISTS fraud_alerts CASCADE;
DROP TABLE IF EXISTS transactions CASCADE;
DROP TABLE IF EXISTS payment_methods CASCADE;
DROP TABLE IF EXISTS merchants CASCADE;
DROP TABLE IF EXISTS customers CASCADE;

-- 1. Customers: stores customer profile and home location baseline
CREATE TABLE customers (
    customer_id        SERIAL PRIMARY KEY,
    full_name          VARCHAR(120) NOT NULL,
    email              VARCHAR(150) NOT NULL UNIQUE,
    home_country       CHAR(2) NOT NULL,
    home_city          VARCHAR(80) NOT NULL,
    account_created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    risk_tier          VARCHAR(20) NOT NULL DEFAULT 'LOW'
                           CHECK (risk_tier IN ('LOW', 'MEDIUM', 'HIGH'))
);

-- 2. Merchants: stores merchant metadata and category risk flag
CREATE TABLE merchants (
    merchant_id          SERIAL PRIMARY KEY,
    merchant_name        VARCHAR(120) NOT NULL,
    category             VARCHAR(60) NOT NULL,
    country              CHAR(2) NOT NULL,
    is_high_risk_category BOOLEAN NOT NULL DEFAULT FALSE
);

-- 3. Payment Methods: cards/wallets linked to each customer
CREATE TABLE payment_methods (
    payment_method_id SERIAL PRIMARY KEY,
    customer_id       INT NOT NULL REFERENCES customers(customer_id) ON DELETE CASCADE,
    method_type       VARCHAR(30) NOT NULL
                          CHECK (method_type IN ('CREDIT_CARD', 'DEBIT_CARD', 'DIGITAL_WALLET', 'BANK_TRANSFER')),
    card_last4        CHAR(4),
    is_verified       BOOLEAN NOT NULL DEFAULT TRUE,
    created_at        TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 4. Transactions: core event table (5,000+ e-commerce transactions)
CREATE TABLE transactions (
    transaction_id    BIGSERIAL PRIMARY KEY,
    customer_id       INT NOT NULL REFERENCES customers(customer_id) ON DELETE CASCADE,
    merchant_id       INT NOT NULL REFERENCES merchants(merchant_id) ON DELETE RESTRICT,
    payment_method_id INT NOT NULL REFERENCES payment_methods(payment_method_id) ON DELETE RESTRICT,
    amount            NUMERIC(12, 2) NOT NULL CHECK (amount > 0),
    currency          CHAR(3) NOT NULL DEFAULT 'USD',
    tx_country        CHAR(2) NOT NULL,
    tx_city           VARCHAR(80) NOT NULL,
    ip_address        INET NOT NULL,
    device_id         VARCHAR(64) NOT NULL,
    status            VARCHAR(20) NOT NULL DEFAULT 'COMPLETED'
                          CHECK (status IN ('COMPLETED', 'DECLINED', 'FLAGGED', 'PENDING')),
    created_at        TIMESTAMP NOT NULL
);

-- 5. Fraud Alerts: stores flagged transactions, scores, and analyst resolution
CREATE TABLE fraud_alerts (
    alert_id         BIGSERIAL PRIMARY KEY,
    transaction_id   BIGINT NOT NULL UNIQUE REFERENCES transactions(transaction_id) ON DELETE CASCADE,
    customer_id      INT NOT NULL REFERENCES customers(customer_id) ON DELETE CASCADE,
    risk_score       INT NOT NULL CHECK (risk_score BETWEEN 0 AND 100),
    risk_level       VARCHAR(20) NOT NULL
                         CHECK (risk_level IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')),
    triggered_rules  TEXT[] NOT NULL,
    alert_status     VARCHAR(20) NOT NULL DEFAULT 'OPEN'
                         CHECK (alert_status IN ('OPEN', 'UNDER_REVIEW', 'CONFIRMED_FRAUD', 'FALSE_POSITIVE')),
    reviewed_by      VARCHAR(80),
    resolution_notes TEXT,
    created_at       TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at       TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- 6. Risk Audit Log: tracks batch scans, single evaluations, and alert reviews
CREATE TABLE risk_audit_log (
    audit_id             BIGSERIAL PRIMARY KEY,
    run_type             VARCHAR(30) NOT NULL
                             CHECK (run_type IN ('BATCH_SCAN', 'SINGLE_EVAL', 'ALERT_RESOLUTION')),
    transactions_scanned INT NOT NULL DEFAULT 0,
    alerts_created       INT NOT NULL DEFAULT 0,
    executed_by          VARCHAR(80) NOT NULL DEFAULT CURRENT_USER,
    details              TEXT,
    executed_at          TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);
