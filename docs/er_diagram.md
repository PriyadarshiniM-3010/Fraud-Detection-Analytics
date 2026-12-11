# Entity-Relationship (ER) Diagram

The database follows a normalized **3NF (Third Normal Form)** design centered around `transactions` and `fraud_alerts`.

```mermaid
erDiagram
    CUSTOMERS ||--o{ PAYMENT_METHODS : "owns"
    CUSTOMERS ||--o{ TRANSACTIONS : "places"
    CUSTOMERS ||--o{ FRAUD_ALERTS : "receives"
    MERCHANTS ||--o{ TRANSACTIONS : "processes"
    PAYMENT_METHODS ||--o{ TRANSACTIONS : "funds"
    TRANSACTIONS ||--o| FRAUD_ALERTS : "triggers"

    CUSTOMERS {
        serial customer_id PK
        varchar full_name
        varchar email UK
        char home_country
        varchar home_city
        timestamp account_created_at
        varchar risk_tier
    }

    MERCHANTS {
        serial merchant_id PK
        varchar merchant_name
        varchar category
        char country
        boolean is_high_risk_category
    }

    PAYMENT_METHODS {
        serial payment_method_id PK
        int customer_id FK
        varchar method_type
        char card_last4
        boolean is_verified
        timestamp created_at
    }

    TRANSACTIONS {
        bigserial transaction_id PK
        int customer_id FK
        int merchant_id FK
        int payment_method_id FK
        numeric amount
        char currency
        char tx_country
        varchar tx_city
        inet ip_address
        varchar device_id
        varchar status
        timestamp created_at
    }

    FRAUD_ALERTS {
        bigserial alert_id PK
        bigint transaction_id FK
        int customer_id FK
        int risk_score
        varchar risk_level
        text_array triggered_rules
        varchar alert_status
        varchar reviewed_by
        text resolution_notes
        timestamp created_at
        timestamp updated_at
    }

    RISK_AUDIT_LOG {
        bigserial audit_id PK
        varchar run_type
        int transactions_scanned
        int alerts_created
        varchar executed_by
        text details
        timestamp executed_at
    }
```

## Table Relationships Summary

| Relationship | Cardinality | Purpose |
| :--- | :--- | :--- |
| `customers` -> `payment_methods` | 1 : N | A customer can register multiple cards or digital wallets. |
| `customers` -> `transactions` | 1 : N | A customer places many e-commerce orders over time. |
| `merchants` -> `transactions` | 1 : N | A merchant processes transactions from many customers. |
| `payment_methods` -> `transactions` | 1 : N | Each transaction is funded by one payment method. |
| `transactions` -> `fraud_alerts` | 1 : 0..1 | A transaction triggers at most one fraud alert if its risk score meets the threshold. |
| `risk_audit_log` | Standalone | Records every batch scan, single-transaction evaluation, and analyst resolution for compliance. |
