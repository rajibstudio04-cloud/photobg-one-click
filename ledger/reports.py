"""Transaction history, daily reports, and account statement data (F08, F09)."""

from __future__ import annotations

from typing import Any

from .accounting import validate_business_date
from .customers import CustomerService
from .db import LedgerDB, today_local


class ReportService:
    """Paginated transaction history, daily reports, and statement reconciliation."""

    def _profile(self) -> dict:
        from .business_profile import BusinessProfileService

        return BusinessProfileService(self.db).get_profile()

    def __init__(self, db: LedgerDB) -> None:
        self.db = db
        self.customers = CustomerService(db)

    def get_history(
        self,
        customer_id: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
        tx_type: str | None = None,
        query: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> dict[str, Any]:
        where: list[str] = []
        params: list[Any] = []

        if customer_id:
            where.append("t.customer_id = ?")
            params.append(customer_id)
        if start_date:
            where.append("t.business_date >= ?")
            params.append(validate_business_date(start_date))
        if end_date:
            where.append("t.business_date <= ?")
            params.append(validate_business_date(end_date))
        if tx_type and tx_type in ("work", "payment", "adjustment", "reversal"):
            where.append("t.tx_type = ?")
            params.append(tx_type)
        if query and query.strip():
            q = f"%{query.strip()}%"
            where.append("(c.name LIKE ? OR t.receipt_id LIKE ? OR COALESCE(t.reason, '') LIKE ? OR COALESCE(t.reference, '') LIKE ?)")
            params.extend([q, q, q, q])

        where_sql = ("WHERE " + " AND ".join(where)) if where else ""
        lim = max(1, min(int(limit), 200))
        off = max(0, int(offset))

        conn = self.db.connect()
        try:
            count_row = conn.execute(
                f"""
                SELECT
                    COUNT(*) AS cnt,
                    COALESCE(SUM(CASE WHEN t.tx_type = 'work' THEN t.signed_amount_paise ELSE 0 END), 0) AS work_paise,
                    COALESCE(SUM(CASE WHEN t.tx_type = 'payment' THEN -t.signed_amount_paise ELSE 0 END), 0) AS payments_paise,
                    COALESCE(SUM(CASE WHEN t.tx_type IN ('adjustment', 'reversal') THEN t.signed_amount_paise ELSE 0 END), 0) AS adjustments_paise,
                    COALESCE(SUM(t.signed_amount_paise), 0) AS net_paise
                FROM transactions t
                JOIN customers c ON c.id = t.customer_id
                {where_sql}
                """,
                params,
            ).fetchone()
            total_count = int(count_row["cnt"]) if count_row else 0
            summary = {
                "work_paise": int(count_row["work_paise"]) if count_row else 0,
                "payments_paise": int(count_row["payments_paise"]) if count_row else 0,
                "adjustments_paise": int(count_row["adjustments_paise"]) if count_row else 0,
                "net_paise": int(count_row["net_paise"]) if count_row else 0,
            }

            rows = conn.execute(
                f"""
                SELECT
                    t.*,
                    c.name AS customer_name,
                    c.phone_normalized AS customer_phone,
                    rev.id AS reversed_by_id,
                    rev.receipt_id AS reversed_by_receipt_id,
                    orig.receipt_id AS reversal_of_receipt_id
                FROM transactions t
                JOIN customers c ON c.id = t.customer_id
                LEFT JOIN transactions rev ON rev.reversal_of_id = t.id
                LEFT JOIN transactions orig ON orig.id = t.reversal_of_id
                {where_sql}
                ORDER BY t.business_date DESC, t.created_at DESC, t.rowid DESC
                LIMIT ? OFFSET ?
                """,
                [*params, lim, off],
            ).fetchall()

            items = []
            tx_ids = [str(r["id"]) for r in rows]
            lines_by_tx: dict[str, list[dict[str, Any]]] = {}
            if tx_ids:
                placeholders = ",".join("?" for _ in tx_ids)
                line_rows = conn.execute(
                    f"SELECT * FROM work_lines WHERE transaction_id IN ({placeholders}) ORDER BY rowid ASC",
                    tx_ids,
                ).fetchall()
                for lr in line_rows:
                    d = dict(lr)
                    lines_by_tx.setdefault(d["transaction_id"], []).append(d)

            for r in rows:
                d = dict(r)
                d["lines"] = lines_by_tx.get(d["id"], [])
                items.append(d)

            return {
                "items": items,
                "total_count": total_count,
                "summary": summary,
                "limit": lim,
                "offset": off,
            }
        finally:
            conn.close()

    def get_daily_report(
        self,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> dict[str, Any]:
        s_date = validate_business_date(start_date or today_local())
        e_date = validate_business_date(end_date or s_date)
        if e_date < s_date:
            raise ValueError("End date cannot be earlier than start date.")

        conn = self.db.connect()
        try:
            agg = conn.execute(
                """
                SELECT
                    COALESCE(SUM(CASE WHEN tx_type = 'work' THEN signed_amount_paise ELSE 0 END), 0) AS work_paise,
                    COALESCE(SUM(CASE WHEN tx_type = 'payment' THEN -signed_amount_paise ELSE 0 END), 0) AS total_receipts_paise,
                    COALESCE(SUM(CASE WHEN tx_type = 'payment' AND method = 'cash' THEN -signed_amount_paise ELSE 0 END), 0) AS cash_paise,
                    COALESCE(SUM(CASE WHEN tx_type = 'payment' AND method = 'phonepe' THEN -signed_amount_paise ELSE 0 END), 0) AS phonepe_paise,
                    COALESCE(SUM(CASE WHEN tx_type = 'payment' AND method = 'upi' THEN -signed_amount_paise ELSE 0 END), 0) AS upi_paise,
                    COALESCE(SUM(CASE WHEN tx_type IN ('adjustment', 'reversal') THEN signed_amount_paise ELSE 0 END), 0) AS adjustments_paise,
                    COUNT(*) AS transaction_count
                FROM transactions
                WHERE business_date >= ? AND business_date <= ?
                """,
                (s_date, e_date),
            ).fetchone()

            bal_rows = conn.execute(
                """
                SELECT
                    c.id,
                    c.archived,
                    c.opening_balance_paise + COALESCE(SUM(t.signed_amount_paise), 0) AS balance_paise
                FROM customers c
                LEFT JOIN transactions t ON t.customer_id = c.id
                GROUP BY c.id
                """
            ).fetchall()

            total_due_paise = 0
            total_advance_paise = 0
            outstanding_customers = 0
            advance_customers = 0
            active_customers = 0

            for br in bal_rows:
                bal = int(br["balance_paise"] or 0)
                if not br["archived"]:
                    active_customers += 1
                if bal > 0:
                    total_due_paise += bal
                    outstanding_customers += 1
                elif bal < 0:
                    total_advance_paise += abs(bal)
                    advance_customers += 1

            return {
                "start_date": s_date,
                "end_date": e_date,
                "work_paise": int(agg["work_paise"]),
                "total_receipts_paise": int(agg["total_receipts_paise"]),
                "cash_paise": int(agg["cash_paise"]),
                "phonepe_paise": int(agg["phonepe_paise"]),
                "upi_paise": int(agg["upi_paise"]),
                "adjustments_paise": int(agg["adjustments_paise"]),
                "transaction_count": int(agg["transaction_count"]),
                "total_due_paise": total_due_paise,
                "total_advance_paise": total_advance_paise,
                "outstanding_customers": outstanding_customers,
                "advance_customers": advance_customers,
                "active_customers": active_customers,
            }
        finally:
            conn.close()

    def get_customer_statement_data(
        self,
        customer_id: str,
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> dict[str, Any]:
        cust = self.customers.get_customer(customer_id)
        if not cust:
            raise KeyError("Customer not found.")

        e_date = validate_business_date(end_date or today_local())
        s_date = validate_business_date(start_date) if start_date else None
        if s_date and e_date < s_date:
            raise ValueError("End date cannot be earlier than start date.")

        conn = self.db.connect()
        try:
            opening = int(cust["opening_balance_paise"])
            if s_date:
                prev_row = conn.execute(
                    "SELECT COALESCE(SUM(signed_amount_paise), 0) AS prev FROM transactions WHERE customer_id = ? AND business_date < ?",
                    (customer_id, s_date),
                ).fetchone()
                period_opening = opening + int(prev_row["prev"])
                tx_rows = conn.execute(
                    """
                    SELECT * FROM transactions
                    WHERE customer_id = ? AND business_date >= ? AND business_date <= ?
                    ORDER BY business_date ASC, created_at ASC, rowid ASC
                    """,
                    (customer_id, s_date, e_date),
                ).fetchall()
            else:
                period_opening = opening
                tx_rows = conn.execute(
                    """
                    SELECT * FROM transactions
                    WHERE customer_id = ? AND business_date <= ?
                    ORDER BY business_date ASC, created_at ASC, rowid ASC
                    """,
                    (customer_id, e_date),
                ).fetchall()

            running = period_opening
            entries = []
            total_work_paise = 0
            total_received_paise = 0
            for r in tx_rows:
                d = dict(r)
                lines = conn.execute(
                    "SELECT * FROM work_lines WHERE transaction_id = ? ORDER BY rowid ASC",
                    (d["id"],),
                ).fetchall()
                d["lines"] = [dict(lr) for lr in lines]
                amt = int(d["signed_amount_paise"])
                if d["tx_type"] == "work":
                    total_work_paise += amt
                elif d["tx_type"] == "payment":
                    total_received_paise += -amt
                running += amt
                d["running_balance_paise"] = running
                entries.append(d)

            return {
                "shop_name": self._profile()["business_name"],
                "shop_phone": self._profile()["business_phone"],
                "customer": cust,
                "start_date": s_date or str(cust["created_at"])[:10],
                "end_date": e_date,
                "period_opening_paise": period_opening,
                "total_work_paise": total_work_paise,
                "total_received_paise": total_received_paise,
                "closing_balance_paise": running,
                "due_paise": max(0, running),
                "advance_paise": max(0, -running),
                "entries": entries,
            }
        finally:
            conn.close()
