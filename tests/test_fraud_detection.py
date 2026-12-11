"""
test_fraud_detection.py
End-to-end integration tests for the PostgreSQL E-Commerce Fraud Detection System.
Compatible with both `python -m unittest` and `pytest`.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from setup_db import get_connection


class TestFraudDetectionSystem(unittest.TestCase):
    def test_row_counts(self):
        conn = get_connection()
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM customers;")
                self.assertEqual(cur.fetchone()[0], 300)
                cur.execute("SELECT COUNT(*) FROM merchants;")
                self.assertEqual(cur.fetchone()[0], 40)
                cur.execute("SELECT COUNT(*) FROM transactions;")
                self.assertEqual(cur.fetchone()[0], 5000)
        finally:
            conn.close()

    def test_all_four_fraud_patterns_detected(self):
        conn = get_connection()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        COUNT(*) FILTER (WHERE flag_unusual_spending) AS unusual_cnt,
                        COUNT(*) FILTER (WHERE flag_duplicate_payment) AS dup_cnt,
                        COUNT(*) FILTER (WHERE flag_rapid_transactions) AS rapid_cnt,
                        COUNT(*) FILTER (WHERE flag_location_anomaly) AS loc_cnt,
                        COUNT(*) FILTER (WHERE risk_score >= 50) AS high_risk_cnt
                    FROM v_fraud_risk_scores;
                    """
                )
                unusual, dup, rapid, loc, high_risk = cur.fetchone()
                self.assertGreater(unusual, 0, "Expected unusual spending detections")
                self.assertGreater(dup, 0, "Expected duplicate payment detections")
                self.assertGreater(rapid, 0, "Expected rapid transaction detections")
                self.assertGreater(loc, 0, "Expected location anomaly detections")
                self.assertGreater(high_risk, 0, "Expected high-risk transactions (>= 50)")
        finally:
            conn.close()

    def test_views_and_indexes_exist(self):
        conn = get_connection()
        try:
            with conn.cursor() as cur:
                for view_name in [
                    "v_transaction_features",
                    "v_fraud_risk_scores",
                    "v_high_risk_alerts",
                    "v_customer_risk_summary",
                ]:
                    cur.execute(f"SELECT 1 FROM {view_name} LIMIT 1;")
                    self.assertIsNotNone(cur.fetchone())

                cur.execute(
                    """
                    SELECT indexname
                    FROM pg_indexes
                    WHERE tablename IN ('transactions', 'fraud_alerts', 'payment_methods');
                    """
                )
                indexes = {row[0] for row in cur.fetchall()}
                self.assertIn("idx_tx_customer_created_at", indexes)
                self.assertIn("idx_tx_duplicate_lookup", indexes)
                self.assertIn("idx_alerts_open_risk", indexes)
        finally:
            conn.close()

    def test_stored_procedures(self):
        conn = get_connection()
        conn.autocommit = True
        try:
            with conn.cursor() as cur:
                cur.execute("CALL sp_flag_batch_fraud(50);")
                cur.execute("SELECT alert_id, transaction_id FROM fraud_alerts LIMIT 1;")
                alert_id, tx_id = cur.fetchone()

                cur.execute("CALL sp_evaluate_transaction_risk(%s, 50);", (tx_id,))
                cur.execute(
                    "CALL sp_resolve_alert(%s, 'UNDER_REVIEW', 'test_analyst', 'Verified in test');",
                    (alert_id,),
                )
                cur.execute(
                    "SELECT alert_status, reviewed_by FROM fraud_alerts WHERE alert_id = %s;",
                    (alert_id,),
                )
                status, reviewer = cur.fetchone()
                self.assertEqual(status, "UNDER_REVIEW")
                self.assertEqual(reviewer, "test_analyst")

                cur.execute(
                    "SELECT COUNT(*) FROM risk_audit_log WHERE run_type = 'ALERT_RESOLUTION';"
                )
                self.assertGreaterEqual(cur.fetchone()[0], 1)
        finally:
            conn.close()


if __name__ == "__main__":
    unittest.main()
