"""S05 tests: Full HTTP API acceptance, 10k-tx performance benchmark, security, and PhotoBG adapter."""

from __future__ import annotations

import json
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from integration.photobg_adapter import import_photobg_customers
from ledger.customers import CustomerService
from ledger.db import LedgerDB, now_iso
from ledger.server import UI_DIR, create_server


class TestS05AcceptancePerfSecurity(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test_s05.db"
        self.srv, self.ctx = create_server(db_path=self.db_path, port=0)
        self.port = self.srv.server_address[1]
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.srv.shutdown()
        self.srv.server_close()
        self.tmp.cleanup()

    def _req(self, path: str, method: str = "GET", body: dict | None = None) -> tuple[int, bytes, str]:
        url = f"http://127.0.0.1:{self.port}{path}"
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"} if data is not None else {}
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, resp.read(), resp.headers.get("Content-Type", "")
        except urllib.error.HTTPError as err:
            return err.code, err.read(), err.headers.get("Content-Type", "")

    def test_http_end_to_end_and_static_ui_modules(self) -> None:
        # Localhost binding check
        self.assertEqual(self.srv.server_address[0], "127.0.0.1")

        # Health & static UI assets (including lazy-loaded modules)
        st, raw, _ = self._req("/api/health")
        self.assertEqual(st, 200)
        self.assertTrue(json.loads(raw)["ok"])

        for asset in [
            "/",
            "/styles.css",
            "/app.js",
            "/modules/ledger-workspace.js",
            "/modules/home.js",
            "/modules/customers.js",
            "/modules/services.js",
            "/modules/history.js",
            "/modules/reports.js",
            "/modules/backup.js",
            "/modules/settings.js",
        ]:
            st, body, _ = self._req(asset)
            self.assertEqual(st, 200, f"Failed to load UI asset {asset}")
            self.assertGreater(len(body), 50)

        # Create customer + duplicate conflict
        st, raw, _ = self._req("/api/customers", "POST", {"name": "HTTP Test", "phone": "9876511111", "opening_balance_paise": 5000})
        self.assertEqual(st, 201)
        cid = json.loads(raw)["id"]

        st_dup, _, _ = self._req("/api/customers", "POST", {"name": "Dup", "phone": "9876511111"})
        self.assertEqual(st_dup, 409)

        # Record work + payment + PDF statement
        st, _, _ = self._req("/api/work", "POST", {
            "customer_id": cid,
            "lines": [{"service_snapshot": "Xerox", "quantity": 5, "rate_paise": 200}],
            "idempotency_key": "http-w-1",
        })
        self.assertEqual(st, 201)
        st, _, _ = self._req("/api/payments", "POST", {
            "customer_id": cid,
            "amount_paise": 2000,
            "method": "upi",
            "idempotency_key": "http-p-1",
        })
        self.assertEqual(st, 201)

        st, pdf_bytes, ctype = self._req(f"/api/statements/{cid}/pdf")
        self.assertEqual(st, 200)
        self.assertIn("application/pdf", ctype)
        self.assertTrue(pdf_bytes.startswith(b"%PDF-1.4"))

        # Set PIN & verify adjustment requires PIN
        st, _, _ = self._req("/api/security/pin", "POST", {"new_pin": "4321"})
        self.assertEqual(st, 200)
        st_forbidden, _, _ = self._req("/api/adjustments", "POST", {
            "customer_id": cid, "signed_amount_paise": 500, "reason": "No PIN test", "pin": "0000"
        })
        self.assertEqual(st_forbidden, 403)
        st_ok, _, _ = self._req("/api/adjustments", "POST", {
            "customer_id": cid, "signed_amount_paise": 500, "reason": "With PIN test", "pin": "4321"
        })
        self.assertEqual(st_ok, 201)

    def test_sql_injection_safety_and_photobg_adapter(self) -> None:
        res = import_photobg_customers(
            self.ctx.db,
            [
                {"id": "pbg-1", "name": "PhotoBG Shared", "phone": "9876522222"},
                {"id": "pbg-2", "name": "PhotoBG Dup", "phone": "9876522222"},
                {"id": "pbg-3", "name": "Bad Phone", "phone": "123"},
            ],
        )
        self.assertEqual(res["imported"], 1)
        self.assertEqual(res["skipped_duplicate"], 1)
        self.assertEqual(res["skipped_invalid"], 1)

        # SQL injection attempt in search must safely return empty without error
        found = self.ctx.customers.search_customers("'; DROP TABLE customers; --")
        self.assertEqual(found, [])
        self.assertEqual(len(self.ctx.customers.search_customers("PhotoBG")), 1)

    def test_performance_10000_transactions_under_500ms(self) -> None:
        # Seed 10,000 transactions directly in SQLite for benchmark
        c = self.ctx.customers.create_customer("Perf Target Customer", "9876533333")
        ts = now_iso()
        with self.ctx.db.transaction() as conn:
            rows = [
                (
                    str(uuid.uuid4()),
                    f"RCP-PERF-{i:05d}",
                    c["id"],
                    "work",
                    200,
                    "2026-12-05",
                    ts,
                    None,
                    None,
                    None,
                    None,
                    f"perf-{i}",
                    "owner",
                )
                for i in range(10_000)
            ]
            conn.executemany(
                """
                INSERT INTO transactions
                (id, receipt_id, customer_id, tx_type, signed_amount_paise, business_date, created_at, reason, method, reference, reversal_of_id, idempotency_key, operator_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )

        t0 = time.perf_counter()
        search_res = self.ctx.customers.search_customers("Perf Target")
        search_ms = (time.perf_counter() - t0) * 1000.0

        t1 = time.perf_counter()
        self.ctx.acct.record_work(
            c["id"],
            [{"service_snapshot": "Xerox", "quantity": 1, "rate_paise": 200}],
            idempotency_key="perf-live-save",
        )
        save_ms = (time.perf_counter() - t1) * 1000.0

        self.assertEqual(len(search_res), 1)
        self.assertLess(search_ms, 500.0, f"Search took {search_ms:.1f} ms (> 500 ms)")
        self.assertLess(save_ms, 500.0, f"Save took {save_ms:.1f} ms (> 500 ms)")
        print(f"\n[PERF 10,000 tx] search={search_ms:.2f} ms, save={save_ms:.2f} ms")


if __name__ == "__main__":
    unittest.main()
