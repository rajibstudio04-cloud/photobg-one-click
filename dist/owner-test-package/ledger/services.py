"""Service Rate Master CRUD (F02)."""

from __future__ import annotations

import uuid
from typing import Any

from .db import LedgerDB, now_iso

MAX_RATE_PAISE = 10_000_000  # Rs 1,00,000 per unit upper bound


class ServiceRateMaster:
    """Manage default and custom shop service rates in integer paise."""

    def __init__(self, db: LedgerDB) -> None:
        self.db = db

    def list_services(self, include_inactive: bool = False) -> list[dict[str, Any]]:
        conn = self.db.connect()
        try:
            where = "" if include_inactive else "WHERE active = 1"
            rows = conn.execute(
                f"""
                SELECT id, label, rate_paise, active, is_default, sort_order, created_at, updated_at
                FROM services
                {where}
                ORDER BY sort_order ASC, label COLLATE NOCASE ASC
                """
            ).fetchall()
            return [self._serialize(dict(r)) for r in rows]
        finally:
            conn.close()

    def get_service(self, service_id: str) -> dict[str, Any] | None:
        conn = self.db.connect()
        try:
            row = conn.execute("SELECT * FROM services WHERE id = ?", (service_id,)).fetchone()
            return self._serialize(dict(row)) if row else None
        finally:
            conn.close()

    def create_service(self, label: str, rate_paise: int, actor: str = "owner") -> dict[str, Any]:
        clean_label = " ".join((label or "").split())
        if len(clean_label) < 2 or len(clean_label) > 60:
            raise ValueError("Service name must be 2 to 60 characters.")
        self._validate_rate(rate_paise)

        svc_id = f"svc_{uuid.uuid4().hex[:12]}"
        ts = now_iso()
        with self.db.transaction() as conn:
            dup = conn.execute("SELECT id FROM services WHERE label = ? COLLATE NOCASE", (clean_label,)).fetchone()
            if dup:
                raise ValueError(f"Service '{clean_label}' already exists.")
            conn.execute(
                """
                INSERT INTO services (id, label, rate_paise, active, is_default, sort_order, created_at, updated_at)
                VALUES (?, ?, ?, 1, 0, 200, ?, ?)
                """,
                (svc_id, clean_label, rate_paise, ts, ts),
            )
            self.db.write_audit(conn, actor, "service_create", "services", svc_id, {"label": clean_label, "rate_paise": rate_paise})
        return self.get_service(svc_id)  # type: ignore[return-value]

    def update_service(
        self,
        service_id: str,
        label: str | None = None,
        rate_paise: int | None = None,
        active: bool | None = None,
        actor: str = "owner",
    ) -> dict[str, Any]:
        existing = self.get_service(service_id)
        if not existing:
            raise KeyError("Service not found.")

        new_label = existing["label"]
        if label is not None:
            new_label = " ".join(label.split())
            if len(new_label) < 2 or len(new_label) > 60:
                raise ValueError("Service name must be 2 to 60 characters.")

        new_rate = existing["rate_paise"]
        if rate_paise is not None:
            self._validate_rate(rate_paise)
            new_rate = rate_paise

        new_active = existing["active"] if active is None else bool(active)

        with self.db.transaction() as conn:
            if new_label.lower() != existing["label"].lower():
                dup = conn.execute(
                    "SELECT id FROM services WHERE label = ? COLLATE NOCASE AND id != ?",
                    (new_label, service_id),
                ).fetchone()
                if dup:
                    raise ValueError(f"Service '{new_label}' already exists.")
            conn.execute(
                """
                UPDATE services
                SET label = ?, rate_paise = ?, active = ?, updated_at = ?
                WHERE id = ?
                """,
                (new_label, new_rate, 1 if new_active else 0, now_iso(), service_id),
            )
            self.db.write_audit(
                conn,
                actor,
                "service_update",
                "services",
                service_id,
                {"label": new_label, "rate_paise": new_rate, "active": new_active},
            )
        return self.get_service(service_id)  # type: ignore[return-value]

    @staticmethod
    def _validate_rate(rate_paise: int) -> None:
        if not isinstance(rate_paise, int) or isinstance(rate_paise, bool):
            raise ValueError("Rate must be integer paise.")
        if rate_paise < 0 or rate_paise > MAX_RATE_PAISE:
            raise ValueError("Rate must be between 0 and 10,000,000 paise.")

    @staticmethod
    def _serialize(row: dict[str, Any]) -> dict[str, Any]:
        row["rate_paise"] = int(row["rate_paise"])
        row["active"] = bool(row["active"])
        row["is_default"] = bool(row["is_default"])
        row["sort_order"] = int(row["sort_order"])
        return row
