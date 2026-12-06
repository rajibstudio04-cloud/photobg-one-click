"""S01 tests: Schema, migrations, Customer Master, Service Rate Master, and Access Control."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from ledger.customers import CustomerService, DuplicateCustomerError, format_phone_display, normalize_phone
from ledger.db import LedgerDB
from ledger.security import AccessController, AuthorizationError, mask_phone
from ledger.services import ServiceRateMaster


class TestS01SchemaCustomersServices(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test_s01.db"
        self.db = LedgerDB(self.db_path)
        self.customers = CustomerService(self.db)
        self.services = ServiceRateMaster(self.db)
        self.access = AccessController(self.db)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_schema_migration_and_defaults(self) -> None:
        self.assertEqual(self.db.get_schema_version(), 1)
        svcs = self.services.list_services()
        labels = [s["label"] for s in svcs]
        for expected in ["Xerox", "B&W Print", "Colour Print", "Photo Print", "Lamination", "Online Form", "Other"]:
            self.assertIn(expected, labels)

    def test_phone_normalization_and_masking(self) -> None:
        self.assertEqual(normalize_phone("9876543210"), "919876543210")
        self.assertEqual(normalize_phone("098765 43210"), "919876543210")
        self.assertEqual(normalize_phone("+91 98765-43210"), "919876543210")
        self.assertEqual(format_phone_display("919876543210"), "+91 98765 43210")
        self.assertEqual(mask_phone("919876543210"), "+91 ******3210")
        with self.assertRaises(ValueError):
            normalize_phone("12345")

    def test_customer_crud_duplicate_and_archive(self) -> None:
        c1 = self.customers.create_customer("Ramesh Kumar", "9876543210", opening_balance_paise=10000)
        self.assertEqual(c1["balance_paise"], 10000)
        self.assertEqual(c1["phone_normalized"], "919876543210")

        with self.assertRaises(DuplicateCustomerError) as ctx:
            self.customers.create_customer("Ramesh Duplicate", "+91 98765 43210")
        self.assertEqual(len(ctx.exception.duplicates), 1)

        # Explicit allow_duplicate override works
        c2 = self.customers.create_customer("Ramesh Brother", "9876543210", allow_duplicate=True)
        self.assertNotEqual(c1["id"], c2["id"])

        # Search by name or phone
        found = self.customers.search_customers("9876543210")
        self.assertEqual(len(found), 2)
        found_name = self.customers.search_customers("Brother")
        self.assertEqual(len(found_name), 1)

        # Archive hides from default search, keeps in include_archived
        self.customers.set_archived(c2["id"], True)
        self.assertEqual(len(self.customers.search_customers("Brother")), 0)
        self.assertEqual(len(self.customers.search_customers("Brother", include_archived=True)), 1)

    def test_service_rate_master_crud(self) -> None:
        custom = self.services.create_service("Spiral Binding", 4500)
        self.assertEqual(custom["rate_paise"], 4500)
        updated = self.services.update_service(custom["id"], rate_paise=5000, active=False)
        self.assertEqual(updated["rate_paise"], 5000)
        self.assertFalse(updated["active"])
        active_ids = [s["id"] for s in self.services.list_services(include_inactive=False)]
        self.assertNotIn(custom["id"], active_ids)

    def test_access_control_pin(self) -> None:
        self.assertFalse(self.access.is_pin_configured())
        self.access.set_pin("2580")
        self.assertTrue(self.access.is_pin_configured())
        self.assertTrue(self.access.verify("2580"))
        self.assertFalse(self.access.verify("0000"))
        with self.assertRaises(AuthorizationError):
            self.access.require_authorized("0000", action="restore")
        self.access.clear_pin("2580")
        self.assertFalse(self.access.is_pin_configured())


if __name__ == "__main__":
    unittest.main()
