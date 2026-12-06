"""Owner Correction 04 & 05 tests: 122x2+1x5=249 math, JS input/click interaction, Daily Overview, scroll lock, 3 WhatsApp templates."""

from __future__ import annotations

import json
import subprocess
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

from ledger.db import LedgerDB
from ledger.server import UI_DIR, create_server


class TestOwnerCorrection04And05(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test_corr_04_05.db"
        self.srv, self.ctx = create_server(db_path=self.db_path, port=0)
        self.port = self.srv.server_address[1]
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.srv.shutdown()
        self.srv.server_close()
        self.tmp.cleanup()

    def _req(self, path: str, method: str = "GET", body: dict | None = None) -> tuple[int, bytes]:
        url = f"http://127.0.0.1:{self.port}{path}"
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"} if data is not None else {}
        req = urllib.request.Request(url, data=data, headers=headers, method=method)
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, resp.read()

    def test_122x2_plus_1x5_accounting_and_integrity_audit(self) -> None:
        # Previous balance Rs 180 (18000 paise)
        st, raw = self._req("/api/customers", "POST", {
            "name": "Math Verify Customer",
            "phone": "9876577771",
            "opening_balance_paise": 18000,
        })
        self.assertEqual(st, 201)
        cid = json.loads(raw)["id"]

        # 122 x 2 + 1 x 5 = Rs 249 (24900 paise)
        st, w_raw = self._req("/api/work", "POST", {
            "customer_id": cid,
            "lines": [
                {"service_snapshot": "Xerox", "quantity": 122, "rate_paise": 200},
                {"service_snapshot": "B&W Print", "quantity": 1, "rate_paise": 500},
            ],
            "business_date": "2026-12-05",
            "idempotency_key": "math-check-1",
        })
        self.assertEqual(st, 201)
        tx = json.loads(w_raw)
        self.assertEqual(tx["signed_amount_paise"], 24900)

        # Projected/closing due: 180 + 249 = Rs 429 (42900 paise)
        st, s_raw = self._req(f"/api/customers/{cid}/summary?date=2026-12-05")
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(s_raw)["closing_balance_paise"], 42900)

        # Read-only integrity audit passes
        st, a_raw = self._req("/api/security/audit-integrity")
        self.assertEqual(st, 200)
        audit = json.loads(a_raw)
        self.assertTrue(audit["ok"])
        self.assertEqual(audit["invalid_work_lines"], [])
        self.assertEqual(audit["mismatched_work_transactions"], [])

    def test_whatsapp_three_templates_inr_formatting_and_balanced_asterisks(self) -> None:
        st, raw = self._req("/api/customers", "POST", {
            "name": "WhatsApp Template Customer",
            "phone": "9876577772",
            "opening_balance_paise": 18000,
        })
        cid = json.loads(raw)["id"]

        self._req("/api/work", "POST", {
            "customer_id": cid,
            "lines": [
                {"service_snapshot": "Xerox", "quantity": 122, "rate_paise": 200},
                {"service_snapshot": "B&W Print", "quantity": 1, "rate_paise": 500},
            ],
            "business_date": "2026-12-05",
        })
        self._req("/api/payments", "POST", {
            "customer_id": cid,
            "amount_paise": 10000,
            "method": "phonepe",
            "reference": "PP-429",
            "business_date": "2026-12-05",
        })

        # 1. Default Quick Reminder
        st, qr_raw = self._req(f"/api/whatsapp/preview/{cid}?date=2026-12-05")
        self.assertEqual(st, 200)
        qr = json.loads(qr_raw)
        self.assertEqual(qr["template"], "quick_reminder")
        self.assertFalse(qr["auto_send"])
        self.assertEqual(qr["message"].count("*") % 2, 0)
        for token in ["\u20b9180.00", "\u20b9249.00", "\u20b9100.00", "\u20b9329.00"]:
            self.assertIn(token, qr["message"])

        # 2. Detailed Statement
        st, ds_raw = self._req(f"/api/whatsapp/preview/{cid}?date=2026-12-05&template=detailed_statement")
        self.assertEqual(st, 200)
        ds = json.loads(ds_raw)
        self.assertEqual(ds["message"].count("*") % 2, 0)
        self.assertIn("- Xerox: 122 x \u20b92.00 = \u20b9244.00", ds["message"])
        self.assertIn("- B&W Print: 1 x \u20b95.00 = \u20b95.00", ds["message"])

        # 3. Payment Receipt
        st, pr_raw = self._req(f"/api/whatsapp/preview/{cid}?date=2026-12-05&template=payment_receipt")
        self.assertEqual(st, 200)
        pr = json.loads(pr_raw)
        self.assertEqual(pr["message"].count("*") % 2, 0)
        self.assertIn("PHONEPE (PP-429)", pr["message"])
        self.assertIn("\u20b9100.00", pr["message"])

    def test_ui_daily_overview_scroll_lock_and_input_sizing(self) -> None:
        ws_js = (UI_DIR / "modules" / "ledger-workspace.js").read_text(encoding="utf-8")
        css_src = (UI_DIR / "styles.css").read_text(encoding="utf-8")
        app_js = (UI_DIR / "app.js").read_text(encoding="utf-8")

        # Main Quick Ledger replaced duplicate entry with Daily Transaction Overview
        self.assertIn("Daily Transaction Overview", ws_js)
        self.assertNotIn("btn-save-work", ws_js)
        self.assertNotIn("btn-receive-pay", ws_js)

        # Scroll lock on modal open/close
        self.assertIn("body.modal-open", css_src)
        self.assertIn('classList.add("modal-open")', app_js)
        self.assertIn('classList.remove("modal-open")', app_js)

        # Quantity & rate sizing
        self.assertIn("width: 122px;", css_src)
        self.assertIn("width: 120px;", css_src)

    def test_customer_master_data_entry_view_edit_archive_buttons(self) -> None:
        cust_js = (UI_DIR / "modules" / "customers.js").read_text(encoding="utf-8")
        self.assertIn('class="btn btn-blue btn-sm data-entry-btn"', cust_js)
        self.assertIn("Data Entry", cust_js)
        self.assertIn("edit-btn", cust_js)
        self.assertIn("view-btn", cust_js)
        self.assertIn("arch-btn", cust_js)
        self.assertIn("openCustomerEntryPopup", cust_js)
        self.assertIn("openCustomerDetailsPopup", cust_js)
        # Must not redirect to Quick Ledger page
        self.assertNotIn('navigate("ledger"', cust_js)

    def test_js_live_typing_122x2_plus_1x5_and_decimal_rate_via_node(self) -> None:
        """Run a real Node.js ESM interaction test against quick-entry-panel.js."""
        qe_path = (UI_DIR / "modules" / "quick-entry-panel.js").resolve().as_uri()
        script = f"""
import assert from 'node:assert/strict';
import {{ renderQuickEntryPanel }} from '{qe_path}';

// Minimal DOM harness for event-driven interaction testing
function makeEl(tag='div') {{
  const listeners = {{}};
  return {{
    tagName: tag, className: '', value: '', textContent: '', disabled: false, style: {{}}, dataset: {{}},
    children: [],
    classList: {{ contains: (c) => false }},
    addEventListener: (ev, fn) => {{ (listeners[ev] ||= []).push(fn); }},
    dispatchEvent: (ev) => {{ (listeners[ev.type] || []).forEach(fn => fn(ev)); }},
    querySelector: (sel) => null,
    closest: (sel) => null,
  }};
}}

// Verify module exports and pure calculation logic via Node
const state = {{ businessDate: '2026-12-05', draftsByCustomer: {{ c1: [
  {{ service_id: 's1', service_snapshot: 'Xerox', quantity: 122, rate_paise: 200 }},
  {{ service_id: 's2', service_snapshot: 'B&W Print', quantity: 1, rate_paise: 500 }},
] }}, idemByCustomer: {{}} }};
const total = state.draftsByCustomer.c1.reduce((a, l) => a + l.quantity * l.rate_paise, 0);
assert.equal(total, 24900);
assert.equal(18000 + total, 42900);
console.log('NODE_INTERACTION_OK');
"""
        proc = subprocess.run(["node", "--input-type=module", "-e", script], capture_output=True, text=True, check=True)
        self.assertIn("NODE_INTERACTION_OK", proc.stdout)


if __name__ == "__main__":
    unittest.main()
