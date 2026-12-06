"""Local SQLite repository, schema migrations, and connection management."""

from __future__ import annotations

import os
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator

SCHEMA_VERSION = 1

DEFAULT_SERVICES = [
    ("svc_xerox", "Xerox", 200, 1, 10),
    ("svc_bw_print", "B&W Print", 500, 1, 20),
    ("svc_colour_print", "Colour Print", 1000, 1, 30),
    ("svc_photo_print", "Photo Print", 3000, 1, 40),
    ("svc_lamination", "Lamination", 3000, 1, 50),
    ("svc_online_form", "Online Form", 5000, 1, 60),
    ("svc_other", "Other", 1000, 1, 70),
]

DEFAULT_SETTINGS = {
    "shop_name": "",  # Business Profile name: set by owner or PhotoBG, never hardcoded
    "shop_phone": "",
    "reminder_time": "20:30",
    "reminder_enabled": "true",
    "reminder_snoozed_until": "",
    "reminder_dismissed_date": "",
    "backup_dir": "",
    "backup_retention": "10",
    "operator_pin_hash": "",
    "last_autosave_at": "",
}


def now_iso() -> str:
    """Return local ISO-8601 timestamp without microseconds."""
    return datetime.now().replace(microsecond=0).isoformat()


def today_local() -> str:
    """Return local business date YYYY-MM-DD."""
    return datetime.now().strftime("%Y-%m-%d")


def default_data_dir() -> Path:
    """Return OS-appropriate local data directory for Smart Customer Ledger."""
    env_dir = os.environ.get("SMART_LEDGER_DATA_DIR")
    if env_dir:
        return Path(env_dir)
    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        return base / "PhotoBG" / "SmartCustomerLedger"
    return Path.home() / ".local" / "share" / "photobg-smart-ledger"


class LedgerDB:
    """SQLite repository with WAL mode, foreign keys, and schema migrations."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        if db_path is None:
            data_dir = default_data_dir()
            data_dir.mkdir(parents=True, exist_ok=True)
            self.db_path = data_dir / "smart_customer_ledger.db"
        else:
            self.db_path = Path(db_path)
            if str(self.db_path) != ":memory:":
                self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def connect(self) -> sqlite3.Connection:
        """Open a configured SQLite connection."""
        conn = sqlite3.connect(str(self.db_path), timeout=15.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        if str(self.db_path) != ":memory:":
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("PRAGMA synchronous = NORMAL")
        return conn

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Execute statements in an atomic IMMEDIATE SQLite transaction."""
        conn = self.connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            if conn.in_transaction:
                conn.execute("COMMIT")
        except Exception:
            try:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self.transaction() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version INTEGER PRIMARY KEY,
                    applied_at TEXT NOT NULL
                )
                """
            )
            row = conn.execute(
                "SELECT COALESCE(MAX(version), 0) AS ver FROM schema_migrations"
            ).fetchone()
            current_ver = int(row["ver"]) if row else 0
            if current_ver < 1:
                self._apply_v1(conn)
                conn.execute(
                    "INSERT INTO schema_migrations (version, applied_at) VALUES (?, ?)",
                    (1, now_iso()),
                )

    def _apply_v1(self, conn: sqlite3.Connection) -> None:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS customers (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                phone_normalized TEXT NOT NULL,
                shared_customer_id TEXT,
                opening_balance_paise INTEGER NOT NULL DEFAULT 0,
                archived INTEGER NOT NULL DEFAULT 0 CHECK (archived IN (0, 1)),
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_customers_phone ON customers(phone_normalized);
            CREATE INDEX IF NOT EXISTS idx_customers_name ON customers(name);
            CREATE INDEX IF NOT EXISTS idx_customers_archived ON customers(archived);

            CREATE TABLE IF NOT EXISTS services (
                id TEXT PRIMARY KEY,
                label TEXT NOT NULL UNIQUE COLLATE NOCASE,
                rate_paise INTEGER NOT NULL CHECK (rate_paise >= 0),
                active INTEGER NOT NULL DEFAULT 1 CHECK (active IN (0, 1)),
                is_default INTEGER NOT NULL DEFAULT 0 CHECK (is_default IN (0, 1)),
                sort_order INTEGER NOT NULL DEFAULT 100,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS transactions (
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
            CREATE INDEX IF NOT EXISTS idx_tx_customer_date ON transactions(customer_id, business_date, created_at);
            CREATE INDEX IF NOT EXISTS idx_tx_date_type ON transactions(business_date, tx_type);
            CREATE INDEX IF NOT EXISTS idx_tx_receipt ON transactions(receipt_id);
            CREATE UNIQUE INDEX IF NOT EXISTS idx_tx_unique_reversal
                ON transactions(reversal_of_id) WHERE reversal_of_id IS NOT NULL;

            CREATE TABLE IF NOT EXISTS work_lines (
                id TEXT PRIMARY KEY,
                transaction_id TEXT NOT NULL REFERENCES transactions(id) ON DELETE CASCADE,
                service_id TEXT REFERENCES services(id),
                service_snapshot TEXT NOT NULL,
                quantity INTEGER NOT NULL CHECK (quantity > 0),
                rate_paise INTEGER NOT NULL CHECK (rate_paise >= 0),
                line_total_paise INTEGER NOT NULL CHECK (line_total_paise = quantity * rate_paise)
            );
            CREATE INDEX IF NOT EXISTS idx_work_lines_tx ON work_lines(transaction_id);

            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS audit_log (
                id TEXT PRIMARY KEY,
                actor TEXT NOT NULL,
                action TEXT NOT NULL,
                entity_type TEXT NOT NULL,
                entity_id TEXT,
                details_json TEXT,
                created_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_audit_created ON audit_log(created_at DESC);
            """
        )

        ts = now_iso()
        for svc_id, label, rate_paise, is_default, sort_order in DEFAULT_SERVICES:
            conn.execute(
                """
                INSERT OR IGNORE INTO services
                (id, label, rate_paise, active, is_default, sort_order, created_at, updated_at)
                VALUES (?, ?, ?, 1, ?, ?, ?, ?)
                """,
                (svc_id, label, rate_paise, is_default, sort_order, ts, ts),
            )

        for key, value in DEFAULT_SETTINGS.items():
            conn.execute(
                "INSERT OR IGNORE INTO settings (key, value, updated_at) VALUES (?, ?, ?)",
                (key, value, ts),
            )

    def get_schema_version(self) -> int:
        conn = self.connect()
        try:
            row = conn.execute("SELECT COALESCE(MAX(version), 0) AS ver FROM schema_migrations").fetchone()
            return int(row["ver"]) if row else 0
        finally:
            conn.close()

    def get_setting(self, key: str, default: str = "") -> str:
        conn = self.connect()
        try:
            row = conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
            return str(row["value"]) if row else default
        finally:
            conn.close()

    def get_all_settings(self) -> dict[str, str]:
        conn = self.connect()
        try:
            rows = conn.execute("SELECT key, value FROM settings").fetchall()
            return {str(r["key"]): str(r["value"]) for r in rows}
        finally:
            conn.close()

    def set_setting(self, key: str, value: str, actor: str = "owner") -> None:
        with self.transaction() as conn:
            conn.execute(
                """
                INSERT INTO settings (key, value, updated_at) VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
                """,
                (key, str(value), now_iso()),
            )
            self.write_audit(conn, actor, "setting_update", "settings", key, {"value_len": len(str(value))})

    @staticmethod
    def write_audit(
        conn: sqlite3.Connection,
        actor: str,
        action: str,
        entity_type: str,
        entity_id: str | None = None,
        details: dict | None = None,
    ) -> None:
        import json
        import uuid

        conn.execute(
            """
            INSERT INTO audit_log (id, actor, action, entity_type, entity_id, details_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(uuid.uuid4()),
                actor or "owner",
                action,
                entity_type,
                entity_id,
                json.dumps(details or {}, ensure_ascii=True),
                now_iso(),
            ),
        )
