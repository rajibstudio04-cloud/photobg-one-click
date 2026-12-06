"""Integer-paise accounting service, atomic saves, idempotency, and immutable reversals (F03, F04, F05)."""

from __future__ import annotations

import re
import uuid
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any

from .db import LedgerDB, now_iso, today_local

PAYMENT_METHODS = ("cash", "phonepe", "upi")
MAX_TX_AMOUNT_PAISE = 100_000_000  # Rs 10,00,000
MAX_QTY = 100_000


def rupees_to_paise(value: str | int | float | Decimal) -> int:
    """Convert rupee amount to exact integer paise using Decimal ROUND_HALF_UP."""
    try:
        dec = Decimal(str(value).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("Invalid rupee amount.") from exc
    if not dec.is_finite():
        raise ValueError("Amount must be finite.")
    paise = int((dec * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    return paise


def format_paise(paise: int) -> str:
    """Format integer paise as Rs string (e.g. Rs 190 or Rs 190.50)."""
    sign = "-" if paise < 0 else ""
    abs_p = abs(int(paise))
    rupees, rem = divmod(abs_p, 100)
    if rem == 0:
        return f"{sign}Rs {rupees}"
    return f"{sign}Rs {rupees}.{rem:02d}"


def validate_business_date(business_date: str | None) -> str:
    """Validate YYYY-MM-DD local business date, defaulting to today."""
    if not business_date:
        return today_local()
    clean = business_date.strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", clean):
        raise ValueError("Business date must be YYYY-MM-DD.")
    datetime.strptime(clean, "%Y-%m-%d")
    return clean


class AccountingService:
    """Core ledger domain service with atomic transactions and immutable history."""

    def __init__(self, db: LedgerDB) -> None:
        self.db = db

    def _next_receipt_id(self, conn: Any, business_date: str) -> str:
        compact = business_date.replace("-", "")
        prefix = f"RCP-{compact}-"
        row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM transactions WHERE receipt_id LIKE ?",
            (f"{prefix}%",),
        ).fetchone()
        seq = int(row["cnt"]) + 1 if row else 1
        while True:
            candidate = f"{prefix}{seq:04d}"
            exists = conn.execute(
                "SELECT 1 FROM transactions WHERE receipt_id = ?",
                (candidate,),
            ).fetchone()
            if not exists:
                return candidate
            seq += 1

    def _find_by_idempotency(self, conn: Any, idempotency_key: str | None) -> dict[str, Any] | None:
        if not idempotency_key:
            return None
        row = conn.execute(
            "SELECT * FROM transactions WHERE idempotency_key = ?",
            (idempotency_key,),
        ).fetchone()
        if not row:
            return None
        tx = dict(row)
        tx["duplicate_prevented"] = True
        tx["lines"] = self._get_work_lines(conn, tx["id"])
        return tx

    @staticmethod
    def _get_work_lines(conn: Any, transaction_id: str) -> list[dict[str, Any]]:
        rows = conn.execute(
            "SELECT * FROM work_lines WHERE transaction_id = ? ORDER BY rowid ASC",
            (transaction_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    @staticmethod
    def _ensure_customer_exists(conn: Any, customer_id: str) -> dict[str, Any]:
        row = conn.execute("SELECT * FROM customers WHERE id = ?", (customer_id,)).fetchone()
        if not row:
            raise KeyError("Customer not found.")
        return dict(row)

    @staticmethod
    def _touch_autosave(conn: Any, ts: str) -> None:
        conn.execute(
            """
            INSERT INTO settings (key, value, updated_at) VALUES ('last_autosave_at', ?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value, updated_at = excluded.updated_at
            """,
            (ts, ts),
        )

    def record_work(
        self,
        customer_id: str,
        lines: list[dict[str, Any]],
        business_date: str | None = None,
        idempotency_key: str | None = None,
        note: str | None = None,
        actor: str = "owner",
    ) -> dict[str, Any]:
        if not lines:
            raise ValueError("At least one work line is required.")
        b_date = validate_business_date(business_date)

        parsed_lines: list[tuple[str | None, str, int, int, int]] = []
        total_paise = 0
        for item in lines:
            qty = item.get("quantity")
            rate_paise = item.get("rate_paise")
            service_id = item.get("service_id") or None
            service_snapshot = " ".join(str(item.get("service_snapshot") or item.get("label") or "").split())
            if not service_snapshot:
                raise ValueError("Service name is required on each work line.")
            if not isinstance(qty, int) or isinstance(qty, bool) or qty <= 0 or qty > MAX_QTY:
                raise ValueError("Quantity must be an integer between 1 and 100,000.")
            if not isinstance(rate_paise, int) or isinstance(rate_paise, bool) or rate_paise < 0 or rate_paise > MAX_TX_AMOUNT_PAISE:
                raise ValueError("Rate must be non-negative integer paise.")
            line_total = qty * rate_paise
            total_paise += line_total
            parsed_lines.append((service_id, service_snapshot, qty, rate_paise, line_total))

        if total_paise <= 0 or total_paise > MAX_TX_AMOUNT_PAISE:
            raise ValueError("Total work amount must be between 1 paise and 100,000,000 paise.")

        clean_note = " ".join((note or "").split()) or None

        with self.db.transaction() as conn:
            existing = self._find_by_idempotency(conn, idempotency_key)
            if existing:
                return existing
            self._ensure_customer_exists(conn, customer_id)

            tx_id = str(uuid.uuid4())
            receipt_id = self._next_receipt_id(conn, b_date)
            ts = now_iso()

            conn.execute(
                """
                INSERT INTO transactions
                (id, receipt_id, customer_id, tx_type, signed_amount_paise, business_date, created_at, reason, method, reference, reversal_of_id, idempotency_key, operator_id)
                VALUES (?, ?, ?, 'work', ?, ?, ?, ?, NULL, NULL, NULL, ?, ?)
                """,
                (tx_id, receipt_id, customer_id, total_paise, b_date, ts, clean_note, idempotency_key, actor),
            )

            for service_id, snapshot, qty, rate_paise, line_total in parsed_lines:
                conn.execute(
                    """
                    INSERT INTO work_lines (id, transaction_id, service_id, service_snapshot, quantity, rate_paise, line_total_paise)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (str(uuid.uuid4()), tx_id, service_id, snapshot, qty, rate_paise, line_total),
                )

            self.db.write_audit(
                conn,
                actor,
                "work_save",
                "transactions",
                tx_id,
                {
                    "customer_id": customer_id,
                    "amount_paise": total_paise,
                    "lines": len(parsed_lines),
                    "business_date": b_date,
                    "backdated": b_date != today_local(),
                },
            )
            self._touch_autosave(conn, ts)

        return self.get_transaction(tx_id)  # type: ignore[return-value]

    def record_payment(
        self,
        customer_id: str,
        amount_paise: int,
        method: str,
        business_date: str | None = None,
        reference: str | None = None,
        idempotency_key: str | None = None,
        actor: str = "owner",
    ) -> dict[str, Any]:
        if not isinstance(amount_paise, int) or isinstance(amount_paise, bool) or amount_paise <= 0:
            raise ValueError("Payment amount must be positive integer paise.")
        if amount_paise > MAX_TX_AMOUNT_PAISE:
            raise ValueError("Payment amount exceeds maximum bound.")
        method_clean = (method or "").strip().lower()
        if method_clean not in PAYMENT_METHODS:
            raise ValueError(f"Payment method must be one of {', '.join(PAYMENT_METHODS)}.")
        b_date = validate_business_date(business_date)
        ref_clean = " ".join((reference or "").split())[:80] or None

        with self.db.transaction() as conn:
            existing = self._find_by_idempotency(conn, idempotency_key)
            if existing:
                return existing
            self._ensure_customer_exists(conn, customer_id)

            tx_id = str(uuid.uuid4())
            receipt_id = self._next_receipt_id(conn, b_date)
            ts = now_iso()

            conn.execute(
                """
                INSERT INTO transactions
                (id, receipt_id, customer_id, tx_type, signed_amount_paise, business_date, created_at, reason, method, reference, reversal_of_id, idempotency_key, operator_id)
                VALUES (?, ?, ?, 'payment', ?, ?, ?, NULL, ?, ?, NULL, ?, ?)
                """,
                (tx_id, receipt_id, customer_id, -amount_paise, b_date, ts, method_clean, ref_clean, idempotency_key, actor),
            )
            self.db.write_audit(
                conn,
                actor,
                "payment_save",
                "transactions",
                tx_id,
                {
                    "customer_id": customer_id,
                    "amount_paise": amount_paise,
                    "method": method_clean,
                    "business_date": b_date,
                    "backdated": b_date != today_local(),
                },
            )
            self._touch_autosave(conn, ts)

        return self.get_transaction(tx_id)  # type: ignore[return-value]

    def record_adjustment(
        self,
        customer_id: str,
        signed_amount_paise: int,
        reason: str,
        business_date: str | None = None,
        idempotency_key: str | None = None,
        actor: str = "owner",
    ) -> dict[str, Any]:
        if not isinstance(signed_amount_paise, int) or isinstance(signed_amount_paise, bool) or signed_amount_paise == 0:
            raise ValueError("Adjustment amount must be non-zero integer paise.")
        if abs(signed_amount_paise) > MAX_TX_AMOUNT_PAISE:
            raise ValueError("Adjustment amount exceeds maximum bound.")
        clean_reason = " ".join((reason or "").split())
        if len(clean_reason) < 3:
            raise ValueError("A clear reason (at least 3 characters) is required for corrections.")
        b_date = validate_business_date(business_date)

        with self.db.transaction() as conn:
            existing = self._find_by_idempotency(conn, idempotency_key)
            if existing:
                return existing
            self._ensure_customer_exists(conn, customer_id)

            tx_id = str(uuid.uuid4())
            receipt_id = self._next_receipt_id(conn, b_date)
            ts = now_iso()

            conn.execute(
                """
                INSERT INTO transactions
                (id, receipt_id, customer_id, tx_type, signed_amount_paise, business_date, created_at, reason, method, reference, reversal_of_id, idempotency_key, operator_id)
                VALUES (?, ?, ?, 'adjustment', ?, ?, ?, ?, NULL, NULL, NULL, ?, ?)
                """,
                (tx_id, receipt_id, customer_id, signed_amount_paise, b_date, ts, clean_reason, idempotency_key, actor),
            )
            self.db.write_audit(
                conn,
                actor,
                "adjustment_save",
                "transactions",
                tx_id,
                {"customer_id": customer_id, "signed_amount_paise": signed_amount_paise, "reason": clean_reason},
            )
            self._touch_autosave(conn, ts)

        return self.get_transaction(tx_id)  # type: ignore[return-value]

    def reverse_transaction(
        self,
        transaction_id: str,
        reason: str,
        business_date: str | None = None,
        idempotency_key: str | None = None,
        actor: str = "owner",
    ) -> dict[str, Any]:
        clean_reason = " ".join((reason or "").split())
        if len(clean_reason) < 3:
            raise ValueError("A clear reason (at least 3 characters) is required to reverse an entry.")
        b_date = validate_business_date(business_date)

        with self.db.transaction() as conn:
            existing = self._find_by_idempotency(conn, idempotency_key)
            if existing:
                return existing

            orig_row = conn.execute("SELECT * FROM transactions WHERE id = ?", (transaction_id,)).fetchone()
            if not orig_row:
                raise KeyError("Original transaction not found.")
            orig = dict(orig_row)
            if orig["tx_type"] == "reversal":
                raise ValueError("Cannot reverse a reversal entry.")

            already = conn.execute(
                "SELECT id FROM transactions WHERE reversal_of_id = ?",
                (transaction_id,),
            ).fetchone()
            if already:
                raise ValueError("This transaction has already been reversed.")

            rev_id = str(uuid.uuid4())
            receipt_id = self._next_receipt_id(conn, b_date)
            ts = now_iso()
            rev_amount = -int(orig["signed_amount_paise"])

            conn.execute(
                """
                INSERT INTO transactions
                (id, receipt_id, customer_id, tx_type, signed_amount_paise, business_date, created_at, reason, method, reference, reversal_of_id, idempotency_key, operator_id)
                VALUES (?, ?, ?, 'reversal', ?, ?, ?, ?, NULL, NULL, ?, ?, ?)
                """,
                (rev_id, receipt_id, orig["customer_id"], rev_amount, b_date, ts, clean_reason, transaction_id, idempotency_key, actor),
            )
            self.db.write_audit(
                conn,
                actor,
                "transaction_reverse",
                "transactions",
                rev_id,
                {"reversal_of_id": transaction_id, "signed_amount_paise": rev_amount, "reason": clean_reason},
            )
            self._touch_autosave(conn, ts)

        return self.get_transaction(rev_id)  # type: ignore[return-value]

    def get_transaction(self, transaction_id: str) -> dict[str, Any] | None:
        conn = self.db.connect()
        try:
            row = conn.execute("SELECT * FROM transactions WHERE id = ?", (transaction_id,)).fetchone()
            if not row:
                return None
            tx = dict(row)
            tx["lines"] = self._get_work_lines(conn, transaction_id)
            rev = conn.execute(
                "SELECT id, receipt_id FROM transactions WHERE reversal_of_id = ?",
                (transaction_id,),
            ).fetchone()
            tx["reversed_by"] = dict(rev) if rev else None
            tx["duplicate_prevented"] = False
            return tx
        finally:
            conn.close()

    def get_customer_summary(self, customer_id: str, business_date: str | None = None) -> dict[str, Any]:
        b_date = validate_business_date(business_date)
        conn = self.db.connect()
        try:
            cust = self._ensure_customer_exists(conn, customer_id)
            opening = int(cust["opening_balance_paise"])

            prev_row = conn.execute(
                """
                SELECT COALESCE(SUM(signed_amount_paise), 0) AS prev_delta
                FROM transactions
                WHERE customer_id = ? AND business_date < ?
                """,
                (customer_id, b_date),
            ).fetchone()
            previous_due_paise = opening + int(prev_row["prev_delta"])

            today_row = conn.execute(
                """
                SELECT
                    COALESCE(SUM(CASE WHEN tx_type = 'work' THEN signed_amount_paise ELSE 0 END), 0) AS today_work,
                    COALESCE(SUM(CASE WHEN tx_type = 'payment' THEN -signed_amount_paise ELSE 0 END), 0) AS today_payments,
                    COALESCE(SUM(CASE WHEN tx_type IN ('adjustment', 'reversal') THEN signed_amount_paise ELSE 0 END), 0) AS today_adjustments,
                    COALESCE(SUM(signed_amount_paise), 0) AS today_net
                FROM transactions
                WHERE customer_id = ? AND business_date = ?
                """,
                (customer_id, b_date),
            ).fetchone()

            today_work = int(today_row["today_work"])
            today_payments = int(today_row["today_payments"])
            today_adjustments = int(today_row["today_adjustments"])
            closing = previous_due_paise + int(today_row["today_net"])

            oldest_due_row = conn.execute(
                """
                SELECT MIN(business_date) AS oldest_date
                FROM transactions
                WHERE customer_id = ? AND signed_amount_paise > 0
                """,
                (customer_id,),
            ).fetchone()
            oldest_date = oldest_due_row["oldest_date"] if oldest_due_row else None
            if not oldest_date and opening > 0:
                oldest_date = str(cust["created_at"])[:10]

            overdue_days = 0
            if closing > 0 and oldest_date:
                d1 = datetime.strptime(oldest_date, "%Y-%m-%d").date()
                d2 = datetime.strptime(b_date, "%Y-%m-%d").date()
                overdue_days = max(0, (d2 - d1).days)

            return {
                "customer_id": customer_id,
                "business_date": b_date,
                "opening_balance_paise": opening,
                "previous_due_paise": previous_due_paise,
                "today_work_paise": today_work,
                "today_payments_paise": today_payments,
                "today_adjustments_paise": today_adjustments,
                "closing_balance_paise": closing,
                "due_paise": max(0, closing),
                "advance_paise": max(0, -closing),
                "overdue_days": overdue_days,
            }
        finally:
            conn.close()

    def audit_ledger_integrity(self) -> dict[str, Any]:
        """Read-only audit of all posted work_lines and transactions (never mutates records)."""
        conn = self.db.connect()
        try:
            bad_lines = conn.execute(
                """
                SELECT id, transaction_id, service_snapshot, quantity, rate_paise, line_total_paise
                FROM work_lines
                WHERE line_total_paise != quantity * rate_paise OR quantity <= 0 OR rate_paise < 0
                """
            ).fetchall()
            bad_work_tx = conn.execute(
                """
                SELECT t.id, t.receipt_id, t.signed_amount_paise,
                       COALESCE(SUM(wl.line_total_paise), 0) AS lines_sum
                FROM transactions t
                LEFT JOIN work_lines wl ON wl.transaction_id = t.id
                WHERE t.tx_type = 'work'
                GROUP BY t.id
                HAVING t.signed_amount_paise != lines_sum OR t.signed_amount_paise <= 0
                """
            ).fetchall()
            return {
                "ok": len(bad_lines) == 0 and len(bad_work_tx) == 0,
                "invalid_work_lines": [dict(r) for r in bad_lines],
                "mismatched_work_transactions": [dict(r) for r in bad_work_tx],
            }
        finally:
            conn.close()
