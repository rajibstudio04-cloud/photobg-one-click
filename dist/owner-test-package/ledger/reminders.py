"""Evening reminder service: configurable local time, outstanding list, dismiss/snooze, overdue age (F07)."""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any

from .accounting import AccountingService
from .customers import CustomerService
from .db import LedgerDB, today_local


def validate_reminder_time(hh_mm: str) -> str:
    clean = (hh_mm or "").strip()
    if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", clean):
        raise ValueError("Reminder time must be 24-hour HH:MM (e.g. 20:30).")
    return clean


class EveningReminderService:
    """Manage local evening reminder schedule, snooze/dismiss persistence, and outstanding dues."""

    def __init__(self, db: LedgerDB) -> None:
        self.db = db
        self.customers = CustomerService(db)
        self.acct = AccountingService(db)

    def get_outstanding_list(self, business_date: str | None = None) -> list[dict[str, Any]]:
        b_date = business_date or today_local()
        candidates = self.customers.search_customers(only_outstanding=True, limit=10000)
        results = []
        for c in candidates:
            if c["balance_paise"] > 0:
                summary = self.acct.get_customer_summary(c["id"], b_date)
                due = max(c["balance_paise"], summary["due_paise"])
                if due > 0:
                    results.append(
                        {
                            "customer_id": c["id"],
                            "name": c["name"],
                            "phone_display": c["phone_display"],
                            "phone_masked": c["phone_masked"],
                            "due_paise": due,
                            "overdue_days": summary["overdue_days"],
                            "last_activity_date": c["last_activity_date"] or str(c["created_at"])[:10],
                        }
                    )
        results.sort(key=lambda x: (-x["overdue_days"], -x["due_paise"], x["name"].lower()))
        return results

    def get_status(self, now: datetime | None = None) -> dict[str, Any]:
        current = now or datetime.now()
        settings = self.db.get_all_settings()
        enabled = settings.get("reminder_enabled", "true").lower() == "true"
        reminder_time = settings.get("reminder_time", "20:30")
        dismissed_date = settings.get("reminder_dismissed_date", "")
        snoozed_until_raw = settings.get("reminder_snoozed_until", "")

        today_str = current.strftime("%Y-%m-%d")
        hour, minute = [int(x) for x in reminder_time.split(":")]
        scheduled_dt = current.replace(hour=hour, minute=minute, second=0, microsecond=0)

        snoozed = False
        if snoozed_until_raw:
            try:
                snoozed_dt = datetime.fromisoformat(snoozed_until_raw)
                if current < snoozed_dt:
                    snoozed = True
            except ValueError:
                pass

        dismissed_today = dismissed_date == today_str
        outstanding = self.get_outstanding_list(today_str)
        due_now = bool(
            enabled
            and not dismissed_today
            and not snoozed
            and current >= scheduled_dt
            and len(outstanding) > 0
        )

        return {
            "enabled": enabled,
            "reminder_time": reminder_time,
            "due_now": due_now,
            "dismissed_today": dismissed_today,
            "snoozed": snoozed,
            "snoozed_until": snoozed_until_raw,
            "outstanding_count": len(outstanding),
            "total_outstanding_paise": sum(item["due_paise"] for item in outstanding),
            "outstanding": outstanding,
        }

    def configure(self, reminder_time: str, enabled: bool = True, actor: str = "owner") -> dict[str, Any]:
        valid_time = validate_reminder_time(reminder_time)
        self.db.set_setting("reminder_time", valid_time, actor=actor)
        self.db.set_setting("reminder_enabled", "true" if enabled else "false", actor=actor)
        return self.get_status()

    def dismiss_today(self, now: datetime | None = None, actor: str = "owner") -> dict[str, Any]:
        current = now or datetime.now()
        self.db.set_setting("reminder_dismissed_date", current.strftime("%Y-%m-%d"), actor=actor)
        self.db.set_setting("reminder_snoozed_until", "", actor=actor)
        return self.get_status(current)

    def snooze(self, minutes: int = 30, now: datetime | None = None, actor: str = "owner") -> dict[str, Any]:
        if minutes < 5 or minutes > 240:
            raise ValueError("Snooze duration must be 5 to 240 minutes.")
        current = now or datetime.now()
        until = (current + timedelta(minutes=minutes)).replace(microsecond=0).isoformat()
        self.db.set_setting("reminder_snoozed_until", until, actor=actor)
        return self.get_status(current)
