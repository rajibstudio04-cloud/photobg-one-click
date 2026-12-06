"""S03 tests: WhatsApp Desktop preview/launch/fallback and Evening Reminder."""

from __future__ import annotations

import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from ledger.accounting import AccountingService
from ledger.customers import CustomerService
from ledger.db import LedgerDB
from ledger.reminders import EveningReminderService
from ledger.whatsapp import WhatsAppHandoffService


class TestS03WhatsAppReminders(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test_s03.db"
        self.db = LedgerDB(self.db_path)
        self.customers = CustomerService(self.db)
        self.acct = AccountingService(self.db)
        self.db.set_setting("shop_name", "Synthetic Test Shop")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_whatsapp_preview_encoding_and_desktop_installed(self) -> None:
        c = self.customers.create_customer("Asha Devi", "9876543210", opening_balance_paise=10000)
        self.acct.record_work(c["id"], [{"service_snapshot": "Xerox", "quantity": 10, "rate_paise": 200}])

        launched_uris: list[str] = []
        wa = WhatsAppHandoffService(
            self.db,
            desktop_detector=lambda: True,
            uri_launcher=lambda u: launched_uris.append(u),
        )
        preview = wa.build_preview(c["id"])
        self.assertEqual(preview["phone_digits"], "919876543210")
        self.assertFalse(preview["auto_send"])
        self.assertIn("Synthetic Test Shop", preview["message"])
        self.assertIn("\u20b9120.00", preview["message"])
        self.assertTrue(preview["desktop_uri"].startswith("whatsapp://send?phone=919876543210&text="))

        res = wa.launch_handoff(c["id"])
        self.assertTrue(res["launched"])
        self.assertEqual(res["channel"], "desktop")
        self.assertEqual(res["delivery_status"], "chat_opened_pending_user_send")
        self.assertEqual(len(launched_uris), 1)

    def test_whatsapp_missing_app_and_fallbacks(self) -> None:
        c = self.customers.create_customer("Mohan Lal", "9876543211", opening_balance_paise=5000)
        launched_uris: list[str] = []
        wa = WhatsAppHandoffService(
            self.db,
            desktop_detector=lambda: False,
            uri_launcher=lambda u: launched_uris.append(u),
        )
        res = wa.launch_handoff(c["id"])
        self.assertFalse(res["launched"])
        self.assertTrue(res["copy_fallback_recommended"])
        self.assertEqual(res["delivery_status"], "not_sent_desktop_missing")
        self.assertEqual(len(launched_uris), 0)

        # Explicit browser fallback
        fb = wa.launch_handoff(c["id"], use_browser_fallback=True)
        self.assertTrue(fb["launched"])
        self.assertEqual(fb["channel"], "browser")
        self.assertTrue(launched_uris[0].startswith("https://wa.me/919876543211?text="))

        # Copy fallback
        cp = wa.record_copy_fallback(c["id"])
        self.assertTrue(cp["copied"])
        self.assertEqual(cp["delivery_status"], "copied_to_clipboard_not_sent")

    def test_evening_reminder_snooze_dismiss_and_restart(self) -> None:
        c = self.customers.create_customer("Overdue Customer", "9876543212", opening_balance_paise=0)
        self.acct.record_work(
            c["id"],
            [{"service_snapshot": "Photo Print", "quantity": 2, "rate_paise": 3000}],
            business_date="2026-12-01",
        )
        rem = EveningReminderService(self.db)
        rem.configure("20:30", enabled=True)

        before = datetime(2026, 12, 5, 19, 0)
        self.assertFalse(rem.get_status(before)["due_now"])

        after = datetime(2026, 12, 5, 20, 45)
        st = rem.get_status(after)
        self.assertTrue(st["due_now"])
        self.assertEqual(st["outstanding_count"], 1)
        self.assertEqual(st["outstanding"][0]["overdue_days"], 4)

        # Snooze 30 minutes persists across restart
        rem.snooze(30, now=after)
        rem2 = EveningReminderService(LedgerDB(self.db_path))
        self.assertFalse(rem2.get_status(datetime(2026, 12, 5, 21, 0))["due_now"])
        self.assertTrue(rem2.get_status(datetime(2026, 12, 5, 21, 20))["due_now"])

        # Dismiss for today
        rem2.dismiss_today(now=datetime(2026, 12, 5, 21, 20))
        self.assertFalse(rem2.get_status(datetime(2026, 12, 5, 22, 0))["due_now"])


if __name__ == "__main__":
    unittest.main()
