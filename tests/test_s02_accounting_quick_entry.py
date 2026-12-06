"""S02 tests: Integer-paise accounting, Quick Work Entry, payments, advances, idempotency, reversals."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ledger.accounting import AccountingService, rupees_to_paise
from ledger.customers import CustomerService
from ledger.db import LedgerDB


class TestS02AccountingQuickEntry(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test_s02.db"
        self.db = LedgerDB(self.db_path)
        self.customers = CustomerService(self.db)
        self.acct = AccountingService(self.db)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_required_master_plan_accounting_sequence(self) -> None:
        """Exact sequence from PLAN-RZ-PBG-LEDGER-001 page 5:
        Opening Rs 100 + work Rs 140 - payment Rs 50 = Rs 190.
        Next-day work Rs 20 -> Rs 210.
        Payment Rs 210 -> zero.
        Payment Rs 30 -> Rs 30 advance.
        New work Rs 50 -> Rs 20 due.
        Reverse a mistaken Rs 10 charge exactly once -> Rs 10 due.
        Verify all balances after restart (re-opening DB).
        """
        c = self.customers.create_customer("Owner Test Customer", "9876500001", opening_balance_paise=10000)

        # Day 1 work Rs 140 (Xerox 20x2=40, Print 10x5=50, Colour 2x10=20, Lamination 1x30=30)
        self.acct.record_work(
            c["id"],
            [
                {"service_snapshot": "Xerox", "quantity": 20, "rate_paise": 200},
                {"service_snapshot": "B&W Print", "quantity": 10, "rate_paise": 500},
                {"service_snapshot": "Colour Print", "quantity": 2, "rate_paise": 1000},
                {"service_snapshot": "Lamination", "quantity": 1, "rate_paise": 3000},
            ],
            business_date="2026-12-01",
        )
        # Day 1 payment Rs 50
        self.acct.record_payment(c["id"], 5000, "cash", business_date="2026-12-01")
        s1 = self.acct.get_customer_summary(c["id"], business_date="2026-12-01")
        self.assertEqual(s1["closing_balance_paise"], 19000)

        # Next-day work Rs 20 -> Rs 210
        self.acct.record_work(
            c["id"],
            [{"service_snapshot": "Xerox", "quantity": 10, "rate_paise": 200}],
            business_date="2026-12-02",
        )
        self.assertEqual(self.acct.get_customer_summary(c["id"], "2026-12-02")["closing_balance_paise"], 21000)

        # Payment Rs 210 -> zero
        self.acct.record_payment(c["id"], 21000, "phonepe", business_date="2026-12-02", reference="PP-123")
        self.assertEqual(self.acct.get_customer_summary(c["id"], "2026-12-02")["closing_balance_paise"], 0)

        # Payment Rs 30 -> Rs 30 advance (-3000 paise)
        self.acct.record_payment(c["id"], 3000, "upi", business_date="2026-12-02")
        s_adv = self.acct.get_customer_summary(c["id"], "2026-12-02")
        self.assertEqual(s_adv["closing_balance_paise"], -3000)
        self.assertEqual(s_adv["advance_paise"], 3000)
        self.assertEqual(s_adv["due_paise"], 0)

        # New work Rs 50 (Rs 40 + mistaken Rs 10) -> Rs 20 due
        self.acct.record_work(
            c["id"],
            [{"service_snapshot": "Photo Print", "quantity": 1, "rate_paise": 4000}],
            business_date="2026-12-02",
        )
        mistaken_tx = self.acct.record_work(
            c["id"],
            [{"service_snapshot": "Other", "quantity": 1, "rate_paise": 1000}],
            business_date="2026-12-02",
        )
        self.assertEqual(self.acct.get_customer_summary(c["id"], "2026-12-02")["closing_balance_paise"], 2000)

        # Reverse mistaken Rs 10 charge exactly once -> Rs 10 due
        self.acct.reverse_transaction(mistaken_tx["id"], reason="Mistaken duplicate entry")
        self.assertEqual(self.acct.get_customer_summary(c["id"])["closing_balance_paise"], 1000)

        # Second reversal must fail
        with self.assertRaises(ValueError):
            self.acct.reverse_transaction(mistaken_tx["id"], reason="Double reverse attempt")

        # Restart persistence check (new LedgerDB instance)
        db2 = LedgerDB(self.db_path)
        acct2 = AccountingService(db2)
        self.assertEqual(acct2.get_customer_summary(c["id"])["closing_balance_paise"], 1000)

    def test_idempotency_prevents_double_click_duplicate(self) -> None:
        c = self.customers.create_customer("Double Click Test", "9876500002")
        tx1 = self.acct.record_work(
            c["id"],
            [{"service_snapshot": "Xerox", "quantity": 5, "rate_paise": 200}],
            idempotency_key="idem-work-1",
        )
        tx2 = self.acct.record_work(
            c["id"],
            [{"service_snapshot": "Xerox", "quantity": 5, "rate_paise": 200}],
            idempotency_key="idem-work-1",
        )
        self.assertEqual(tx1["id"], tx2["id"])
        self.assertTrue(tx2["duplicate_prevented"])
        self.assertEqual(self.acct.get_customer_summary(c["id"])["closing_balance_paise"], 1000)

    def test_rounding_and_signed_adjustment(self) -> None:
        self.assertEqual(rupees_to_paise("19.995"), 2000)
        self.assertEqual(rupees_to_paise("10.5"), 1050)
        c = self.customers.create_customer("Adjustment Test", "9876500003")
        self.acct.record_adjustment(c["id"], 2500, reason="Add pending old bill")
        self.acct.record_adjustment(c["id"], -500, reason="Discount on bulk print")
        self.assertEqual(self.acct.get_customer_summary(c["id"])["closing_balance_paise"], 2000)


if __name__ == "__main__":
    unittest.main()
