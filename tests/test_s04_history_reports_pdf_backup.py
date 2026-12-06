"""S04 tests: History filters, daily reports, PDF/HTML statements, backup & restore recovery."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ledger.accounting import AccountingService
from ledger.backup import BackupService
from ledger.customers import CustomerService
from ledger.db import LedgerDB
from ledger.pdf_statement import generate_statement_html, generate_statement_pdf
from ledger.reports import ReportService


class TestS04HistoryReportsPdfBackup(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test_s04.db"
        self.db = LedgerDB(self.db_path)
        self.customers = CustomerService(self.db)
        self.acct = AccountingService(self.db)
        self.reports = ReportService(self.db)
        self.backup = BackupService(self.db)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_history_daily_report_and_separate_due_advance(self) -> None:
        c1 = self.customers.create_customer("Due Customer", "9876540001")
        c2 = self.customers.create_customer("Advance Customer", "9876540002")

        self.acct.record_work(c1["id"], [{"service_snapshot": "Xerox", "quantity": 10, "rate_paise": 200}], business_date="2026-12-05")
        self.acct.record_payment(c1["id"], 500, "cash", business_date="2026-12-05")
        self.acct.record_payment(c2["id"], 3000, "phonepe", business_date="2026-12-05", reference="PP999")

        rep = self.reports.get_daily_report("2026-12-05", "2026-12-05")
        self.assertEqual(rep["work_paise"], 2000)
        self.assertEqual(rep["cash_paise"], 500)
        self.assertEqual(rep["phonepe_paise"], 3000)
        self.assertEqual(rep["total_receipts_paise"], 3500)
        self.assertEqual(rep["total_due_paise"], 1500)
        self.assertEqual(rep["total_advance_paise"], 3000)

        hist = self.reports.get_history(customer_id=c1["id"], start_date="2026-12-05", end_date="2026-12-05")
        self.assertEqual(hist["total_count"], 2)

    def test_pdf_and_html_statement_generation(self) -> None:
        c = self.customers.create_customer("PDF Customer", "9876540003", opening_balance_paise=5000)
        self.acct.record_work(c["id"], [{"service_snapshot": "Lamination", "quantity": 2, "rate_paise": 3000}], business_date="2026-12-05")
        stmt = self.reports.get_customer_statement_data(c["id"], "2026-12-01", "2026-12-05")
        pdf_bytes = generate_statement_pdf(stmt)
        self.assertTrue(pdf_bytes.startswith(b"%PDF-1.4"))
        self.assertIn(b"%%EOF", pdf_bytes)
        html_doc = generate_statement_html(stmt)
        self.assertIn("Account Statement (Not a Tax Invoice)", html_doc)
        self.assertIn("PDF Customer", html_doc)

    def test_backup_corrupted_rejected_and_restore_roundtrip(self) -> None:
        c = self.customers.create_customer("Backup Customer", "9876540004", opening_balance_paise=10000)
        b_dir = Path(self.tmp.name) / "chosen_drive_backups"
        b1 = self.backup.create_backup(backup_dir=b_dir)
        self.assertTrue(Path(b1["path"]).exists())

        # Modify live DB after backup
        self.acct.record_work(c["id"], [{"service_snapshot": "Xerox", "quantity": 5, "rate_paise": 200}])
        self.assertEqual(self.acct.get_customer_summary(c["id"])["closing_balance_paise"], 11000)

        # Corrupted backup must be rejected without touching live DB
        corrupt = b_dir / "corrupt.db"
        corrupt.write_bytes(b"NOT A SQLITE FILE")
        with self.assertRaises(ValueError):
            self.backup.restore_backup(corrupt, confirm=True)
        self.assertEqual(self.acct.get_customer_summary(c["id"])["closing_balance_paise"], 11000)

        # Unconfirmed restore must fail
        with self.assertRaises(ValueError):
            self.backup.restore_backup(b1["path"], confirm=False)

        # Confirmed restore reverts to backup state and creates safety copy
        res = self.backup.restore_backup(b1["path"], confirm=True)
        self.assertTrue(res["restored"])
        self.assertTrue(Path(res["safety_copy"]).exists())
        self.assertEqual(self.acct.get_customer_summary(c["id"])["closing_balance_paise"], 10000)


if __name__ == "__main__":
    unittest.main()
