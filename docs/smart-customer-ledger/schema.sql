-- Smart Customer Ledger SQLite schema (schema_migrations version 1)
-- Generated from ledger/db.py on an empty synthetic database. Source of truth: ledger/db.py (_init_schema/_apply_v1).

CREATE TABLE audit_log (
                id TEXT PRIMARY KEY,
                actor TEXT NOT NULL,
                action TEXT NOT NULL,
                entity_type TEXT NOT NULL,
                entity_id TEXT,
                details_json TEXT,
                created_at TEXT NOT NULL
            );

CREATE TABLE customers (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                phone_normalized TEXT NOT NULL,
                shared_customer_id TEXT,
                opening_balance_paise INTEGER NOT NULL DEFAULT 0,
                archived INTEGER NOT NULL DEFAULT 0 CHECK (archived IN (0, 1)),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

CREATE TABLE schema_migrations (
                    version INTEGER PRIMARY KEY,
                    applied_at TEXT NOT NULL
                );

CREATE TABLE services (
                id TEXT PRIMARY KEY,
                label TEXT NOT NULL UNIQUE COLLATE NOCASE,
                rate_paise INTEGER NOT NULL CHECK (rate_paise >= 0),
                active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
                is_default INTEGER NOT NULL DEFAULT 0 CHECK (is_default IN (0, 1)),
                sort_order INTEGER NOT NULL DEFAULT 100,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

CREATE TABLE settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

CREATE TABLE transactions (
                id TEXT PRIMARY KEY,
                receipt_id TEXT NOT NULL UNIQUE,
                customer_id TEXT NOT NULL REFERENCES customers(id),
                tx_type TEXT NOT NULL CHECK (tx_type IN ('work', 'payment', 'adjustment', 'reversal')),
                signed_amount_paise INTEGER NOT NULL,
                business_date TEXT NOT NULL,
                created_at TEXT NOT NULL,
                reason TEXT,
                method TEXT CHECK (method IS NULL OR method IN ('cash', 'phonepe', 'upi')),
                reference TEXT,
                reversal_of_id TEXT REFERENCES transactions(id),
                idempotency_key TEXT UNIQUE,
                operator_id TEXT NOT NULL DEFAULT 'owner'
            );

CREATE TABLE work_lines (
                id TEXT PRIMARY KEY,
                transaction_id TEXT NOT NULL REFERENCES transactions(id) ON DELETE CASCADE,
                service_id TEXT REFERENCES services(id),
                service_snapshot TEXT NOT NULL,
                quantity INTEGER NOT NULL CHECK (quantity > 0),
                rate_paise INTEGER NOT NULL CHECK (rate_paise >= 0),
                line_total_paise INTEGER NOT NULL CHECK (line_total_paise = quantity * rate_paise)
            );

CREATE INDEX idx_audit_created ON audit_log(created_at DESC);

CREATE INDEX idx_customers_archived ON customers(archived);

CREATE INDEX idx_customers_name ON customers(name);

CREATE INDEX idx_customers_phone ON customers(phone_normalized);

CREATE INDEX idx_tx_customer_date ON transactions(customer_id, business_date, created_at);

CREATE INDEX idx_tx_date_type ON transactions(business_date, tx_type);

CREATE INDEX idx_tx_receipt ON transactions(receipt_id);

CREATE UNIQUE INDEX idx_tx_unique_reversal
                ON transactions(reversal_of_id) WHERE reversal_of_id IS NOT NULL;

CREATE INDEX idx_work_lines_tx ON work_lines(transaction_id);
