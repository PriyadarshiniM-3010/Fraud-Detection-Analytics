-- =============================================================================
-- 04_procedures.sql
-- Stored Procedures for Automated Fraud Scanning & Alert Resolution
-- =============================================================================

-- 1. sp_flag_batch_fraud
--    Scans all transactions using v_fraud_risk_scores, inserts/updates fraud_alerts
--    for transactions meeting the risk threshold, marks transactions as FLAGGED,
--    and records the execution in risk_audit_log.
CREATE OR REPLACE PROCEDURE sp_flag_batch_fraud(
    p_risk_threshold INT DEFAULT 50
)
LANGUAGE plpgsql
AS $$
DECLARE
    v_scanned_count INT := 0;
    v_alerts_upserted INT := 0;
BEGIN
    SELECT COUNT(*) INTO v_scanned_count FROM transactions;

    WITH candidates AS (
        SELECT
            transaction_id,
            customer_id,
            risk_score,
            risk_level,
            triggered_rules
        FROM v_fraud_risk_scores
        WHERE risk_score >= p_risk_threshold
    ),
    upserted AS (
        INSERT INTO fraud_alerts (
            transaction_id,
            customer_id,
            risk_score,
            risk_level,
            triggered_rules
        )
        SELECT
            transaction_id,
            customer_id,
            risk_score,
            risk_level,
            triggered_rules
        FROM candidates
        ON CONFLICT (transaction_id) DO UPDATE
        SET
            risk_score      = EXCLUDED.risk_score,
            risk_level      = EXCLUDED.risk_level,
            triggered_rules = EXCLUDED.triggered_rules,
            updated_at      = CURRENT_TIMESTAMP
        RETURNING transaction_id
    )
    SELECT COUNT(*) INTO v_alerts_upserted FROM upserted;

    -- Mark flagged transactions in the transactions table
    UPDATE transactions t
    SET status = 'FLAGGED'
    FROM fraud_alerts fa
    WHERE t.transaction_id = fa.transaction_id
      AND fa.risk_score >= p_risk_threshold
      AND t.status <> 'FLAGGED';

    -- Write audit log
    INSERT INTO risk_audit_log (
        run_type,
        transactions_scanned,
        alerts_created,
        details
    )
    VALUES (
        'BATCH_SCAN',
        v_scanned_count,
        v_alerts_upserted,
        FORMAT('Batch scan completed with risk threshold >= %s', p_risk_threshold)
    );
END;
$$;


-- 2. sp_evaluate_transaction_risk
--    Evaluates a single transaction by ID and creates/updates an alert if >= threshold.
CREATE OR REPLACE PROCEDURE sp_evaluate_transaction_risk(
    p_transaction_id BIGINT,
    p_risk_threshold INT DEFAULT 50
)
LANGUAGE plpgsql
AS $$
DECLARE
    v_row RECORD;
    v_alert_written INT := 0;
BEGIN
    SELECT
        transaction_id,
        customer_id,
        risk_score,
        risk_level,
        triggered_rules
    INTO v_row
    FROM v_fraud_risk_scores
    WHERE transaction_id = p_transaction_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Transaction ID % not found', p_transaction_id;
    END IF;

    IF v_row.risk_score >= p_risk_threshold THEN
        INSERT INTO fraud_alerts (
            transaction_id,
            customer_id,
            risk_score,
            risk_level,
            triggered_rules
        )
        VALUES (
            v_row.transaction_id,
            v_row.customer_id,
            v_row.risk_score,
            v_row.risk_level,
            v_row.triggered_rules
        )
        ON CONFLICT (transaction_id) DO UPDATE
        SET
            risk_score      = EXCLUDED.risk_score,
            risk_level      = EXCLUDED.risk_level,
            triggered_rules = EXCLUDED.triggered_rules,
            updated_at      = CURRENT_TIMESTAMP;

        UPDATE transactions
        SET status = 'FLAGGED'
        WHERE transaction_id = p_transaction_id;

        v_alert_written := 1;
    END IF;

    INSERT INTO risk_audit_log (
        run_type,
        transactions_scanned,
        alerts_created,
        details
    )
    VALUES (
        'SINGLE_EVAL',
        1,
        v_alert_written,
        FORMAT('Evaluated tx %s -> score=%s (%s)', p_transaction_id, v_row.risk_score, v_row.risk_level)
    );
END;
$$;


-- 3. sp_resolve_alert
--    Allows a fraud analyst to resolve or update an alert's status with audit trail.
CREATE OR REPLACE PROCEDURE sp_resolve_alert(
    p_alert_id BIGINT,
    p_new_status VARCHAR,
    p_reviewer VARCHAR,
    p_notes TEXT DEFAULT NULL
)
LANGUAGE plpgsql
AS $$
BEGIN
    IF p_new_status NOT IN ('OPEN', 'UNDER_REVIEW', 'CONFIRMED_FRAUD', 'FALSE_POSITIVE') THEN
        RAISE EXCEPTION 'Invalid alert_status: %', p_new_status;
    END IF;

    UPDATE fraud_alerts
    SET
        alert_status     = p_new_status,
        reviewed_by      = p_reviewer,
        resolution_notes = p_notes,
        updated_at       = CURRENT_TIMESTAMP
    WHERE alert_id = p_alert_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Alert ID % not found', p_alert_id;
    END IF;

    INSERT INTO risk_audit_log (
        run_type,
        transactions_scanned,
        alerts_created,
        executed_by,
        details
    )
    VALUES (
        'ALERT_RESOLUTION',
        0,
        0,
        p_reviewer,
        FORMAT('Alert %s updated to %s. Notes: %s', p_alert_id, p_new_status, COALESCE(p_notes, 'N/A'))
    );
END;
$$;
