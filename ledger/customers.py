"""Customer Master CRUD, phone normalization, duplicate detection, and search (F01)."""

from __future__ import annotations

import re
import uuid
from typing import Any

from .db import LedgerDB, now_iso
from .security import mask_phone

MAX_BALANCE_PAISE = 100_000_000  # Rs 10,00,000 upper sanity bound per entry


def normalize_phone(raw_phone: str, default_country_code: str = "91") -> str:
    """Normalize phone to digits with country code (e.g. 919876543210).

    Accepts 10-digit Indian mobile numbers (prepends 91), leading 0 + 10 digits,
    or 11-15 digit international numbers with country code.
    """
    digits = re.sub(r"\D", "", raw_phone or "")
    if len(digits) == 10 and digits[0] in "6789":
        return f"{default_country_code}{digits}"
    if len(digits) == 11 and digits.startswith("0") and digits[1] in "6789":
        return f"{default_country_code}{digits[1:]}"
    if 10 <= len(digits) <= 15:
        if len(digits) == 10:
            return f"{default_country_code}{digits}"
        return digits
    raise ValueError("Phone number must contain 10 to 15 digits.")


def format_phone_display(phone_normalized: str) -> str:
    """Format normalized phone for UI display."""
    if len(phone_normalized) == 12 and phone_normalized.startswith("91"):
        return f"+91 {phone_normalized[2:7]} {phone_normalized[7:]}"
    return f"+{phone_normalized}"


class CustomerService:
    """Customer Master operations backed by local SQLite."""

    def __init__(self, db: LedgerDB) -> None:
        self.db = db

    def find_duplicates(self, phone_normalized: str, exclude_id: str | None = None) -> list[dict[str, Any]]:
        conn = self.db.connect()
        try:
            if exclude_id:
                rows = conn.execute(
                    """
                    SELECT id, name, phone_normalized, archived
                    FROM customers
                    WHERE phone_normalized = ? AND id != ?
                    """,
                    (phone_normalized, exclude_id),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT id, name, phone_normalized, archived
                    FROM customers
                    WHERE phone_normalized = ?
                    """,
                    (phone_normalized,),
                ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()

    def create_customer(
        self,
        name: str,
        phone: str,
        opening_balance_paise: int = 0,
        shared_customer_id: str | None = None,
        allow_duplicate: bool = False,
        actor: str = "owner",
    ) -> dict[str, Any]:
        clean_name = " ".join((name or "").split())
        if len(clean_name) < 2 or len(clean_name) > 100:
            raise ValueError("Customer name must be 2 to 100 characters.")
        if not isinstance(opening_balance_paise, int) or isinstance(opening_balance_paise, bool):
            raise ValueError("Opening balance must be integer paise.")
        if abs(opening_balance_paise) > MAX_BALANCE_PAISE:
            raise ValueError("Opening balance exceeds maximum allowed bound.")

        phone_norm = normalize_phone(phone)
        duplicates = self.find_duplicates(phone_norm)
        if duplicates and not allow_duplicate:
            raise DuplicateCustomerError(
                f"Customer already exists with phone {format_phone_display(phone_norm)}: {duplicates[0]['name']}",
                duplicates=duplicates,
            )

        cust_id = str(uuid.uuid4())
        ts = now_iso()
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO customers
                (id, name, phone_normalized, shared_customer_id, opening_balance_paise, archived, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, 0, ?, ?)
                """,
                (cust_id, clean_name, phone_norm, shared_customer_id, opening_balance_paise, ts, ts),
            )
            self.db.write_audit(
                conn,
                actor,
                "customer_create",
                "customers",
                cust_id,
                {"name": clean_name, "opening_balance_paise": opening_balance_paise},
            )
        return self.get_customer(cust_id)  # type: ignore[return-value]

    def update_customer(
        self,
        customer_id: str,
        name: str | None = None,
        phone: str | None = None,
        allow_duplicate: bool = False,
        actor: str = "owner",
    ) -> dict[str, Any]:
        existing = self.get_customer(customer_id)
        if not existing:
            raise KeyError("Customer not found.")

        new_name = existing["name"]
        if name is not None:
            new_name = " ".join(name.split())
            if len(new_name) < 2 or len(new_name) > 100:
                raise ValueError("Customer name must be 2 to 100 characters.")

        new_phone = existing["phone_normalized"]
        if phone is not None:
            new_phone = normalize_phone(phone)
            dups = self.find_duplicates(new_phone, exclude_id=customer_id)
            if dups and not allow_duplicate:
                raise DuplicateCustomerError(
                    f"Another customer already uses {format_phone_display(new_phone)}: {dups[0]['name']}",
                    duplicates=dups,
                )

        ts = now_iso()
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE customers SET name = ?, phone_normalized = ?, updated_at = ? WHERE id = ?",
                (new_name, new_phone, ts, customer_id),
            )
            self.db.write_audit(conn, actor, "customer_update", "customers", customer_id, {"name": new_name})
        return self.get_customer(customer_id)  # type: ignore[return-value]

    def set_archived(self, customer_id: str, archived: bool, actor: str = "owner") -> dict[str, Any]:
        existing = self.get_customer(customer_id)
        if not existing:
            raise KeyError("Customer not found.")
        val = 1 if archived else 0
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE customers SET archived = ?, updated_at = ? WHERE id = ?",
                (val, now_iso(), customer_id),
            )
            self.db.write_audit(
                conn,
                actor,
                "customer_archive" if archived else "customer_unarchive",
                "customers",
                customer_id,
            )
        return self.get_customer(customer_id)  # type: ignore[return-value]

    def get_customer(self, customer_id: str) -> dict[str, Any] | None:
        conn = self.db.connect()
        try:
            row = conn.execute(
                """
                SELECT
                    c.*,
                    c.opening_balance_paise + COALESCE(SUM(t.signed_amount_paise), 0) AS balance_paise,
                    MAX(t.business_date) AS last_activity_date
                FROM customers c
                LEFT JOIN transactions t ON t.customer_id = c.id
                WHERE c.id = ?
                GROUP BY c.id
                """,
                (customer_id,),
            ).fetchone()
            if not row:
                return None
            return self._serialize_customer(dict(row))
        finally:
            conn.close()

    def search_customers(
        self,
        query: str = "",
        include_archived: bool = False,
        only_outstanding: bool = False,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        conn = self.db.connect()
        try:
            q = (query or "").strip()
            digits = re.sub(r"\D", "", q)
            where_clauses = []
            params: list[Any] = []
            if not include_archived:
                where_clauses.append("c.archived = 0")
            if q:
                if digits and len(digits) >= 3:
                    where_clauses.append("(c.name LIKE ? OR c.phone_normalized LIKE ?)")
                    params.extend([f"%{q}%", f"%{digits}%"])
                else:
                    where_clauses.append("(c.name LIKE ? OR c.phone_normalized LIKE ?)")
                    params.extend([f"%{q}%", f"%{q}%"])

            where_sql = ("WHERE " + " AND ".join(where_clauses)) if where_clauses else ""
            having_sql = "HAVING balance_paise > 0" if only_outstanding else ""
            sql = f"""
                SELECT
                    c.*,
                    c.opening_balance_paise + COALESCE(SUM(t.signed_amount_paise), 0) AS balance_paise,
                    MAX(t.business_date) AS last_activity_date
                FROM customers c
                LEFT JOIN transactions t ON t.customer_id = c.id
                {where_sql}
                GROUP BY c.id
                {having_sql}
                ORDER BY
                    CASE WHEN (c.opening_balance_paise + COALESCE(SUM(t.signed_amount_paise), 0)) > 0 THEN 0 ELSE 1 END,
                    balance_paise DESC,
                    c.name COLLATE NOCASE ASC
                LIMIT ? OFFSET ?
            """
            params.extend([max(1, min(int(limit), 50000)), max(0, int(offset))])
            rows = conn.execute(sql, params).fetchall()
            return [self._serialize_customer(dict(r)) for r in rows]
        finally:
            conn.close()

    @staticmethod
    def _serialize_customer(row: dict[str, Any]) -> dict[str, Any]:
        row["archived"] = bool(row["archived"])
        row["balance_paise"] = int(row.get("balance_paise") or 0)
        row["opening_balance_paise"] = int(row.get("opening_balance_paise") or 0)
        row["phone_display"] = format_phone_display(row["phone_normalized"])
        row["phone_masked"] = mask_phone(row["phone_normalized"])
        return row


class DuplicateCustomerError(ValueError):
    """Raised when creating/updating a customer with an existing normalized phone."""

    def __init__(self, message: str, duplicates: list[dict[str, Any]]) -> None:
        super().__init__(message)
        self.duplicates = duplicates
