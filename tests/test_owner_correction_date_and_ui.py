"""Owner Correction regression tests: business date selector, backdated auth/audit, daily totals, Due List count, date/time in PDF."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from ledger.db import LedgerDB
from ledger.pdf_statement import generate_statement_html, generate_statement_pdf
from ledger.server import UI_DIR, create_server


class TestOwnerCorrectionDateAndUi(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test_owner_corr.db"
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
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, resp.read()
        except urllib.error.HTTPError as err:
            return err.code, err.read()

    def test_date_rollover_backdated_auth_daily_totals_and_due_list(self) -> None:
        # Configure PIN to verify backdated authorization
        st, _ = self._req("/api/security/pin", "POST", {"new_pin": "1357"})
        self.assertEqual(st, 200)

        # Create customer with opening Rs 50 due
        st, raw = self._req("/api/customers", "POST", {
            "name": "Rollover Customer",
            "phone": "9876599991",
            "opening_balance_paise": 5000,
        })
        self.assertEqual(st, 201)
        cid = json.loads(raw)["id"]

        # Due List counter must immediately reflect 1 outstanding customer (never 0)
        st, home_raw = self._req("/api/home")
        self.assertEqual(st, 200)
        home = json.loads(home_raw)
        self.assertEqual(home["reminder"]["outstanding_count"], 1)
        self.assertEqual(home["reminder"]["total_outstanding_paise"], 5000)

        # Backdated work without PIN must be rejected (403)
        st, _ = self._req("/api/work", "POST", {
            "customer_id": cid,
            "lines": [{"service_snapshot": "Xerox", "quantity": 10, "rate_paise": 200}],
            "business_date": "2026-12-03",
        })
        self.assertEqual(st, 403)

        # Backdated work WITH valid PIN succeeds (201)
        st, _ = self._req("/api/work", "POST", {
            "customer_id": cid,
            "lines": [{"service_snapshot": "Xerox", "quantity": 10, "rate_paise": 200}],
            "business_date": "2026-12-03",
            "pin": "1357",
        })
        self.assertEqual(st, 201)

        # Backdated payment WITH valid PIN on 2026-12-04
        st, _ = self._req("/api/payments", "POST", {
            "customer_id": cid,
            "amount_paise": 1500,
            "method": "cash",
            "business_date": "2026-12-04",
            "pin": "1357",
        })
        self.assertEqual(st, 201)

        # Verify date rollover on 2026-12-04: previous_due = 5000 + 2000 = 7000, today_payments = 1500, closing = 5500
        st, s_raw = self._req(f"/api/customers/{cid}/summary?date=2026-12-04")
        self.assertEqual(st, 200)
        s04 = json.loads(s_raw)
        self.assertEqual(s04["previous_due_paise"], 7000)
        self.assertEqual(s04["today_payments_paise"], 1500)
        self.assertEqual(s04["closing_balance_paise"], 5500)

        # Verify /api/home?date=2026-12-03 daily totals
        st, h03_raw = self._req("/api/home?date=2026-12-03")
        self.assertEqual(st, 200)
        h03 = json.loads(h03_raw)
        self.assertEqual(h03["daily"]["work_paise"], 2000)
        self.assertEqual(h03["reminder"]["outstanding_count"], 1)

        # Verify /api/history date-wise filtering & summary totals
        st, hist_raw = self._req("/api/history?start_date=2026-12-03&end_date=2026-12-04")
        self.assertEqual(st, 200)
        hist = json.loads(hist_raw)
        self.assertEqual(hist["total_count"], 2)
        self.assertEqual(hist["summary"]["work_paise"], 2000)
        self.assertEqual(hist["summary"]["payments_paise"], 1500)
        self.assertEqual(hist["summary"]["net_paise"], 500)

        # Verify audit trail recorded backdated=True
        audit = self.ctx.access.list_audit_log(limit=10)
        backdated_events = [a for a in audit if '"backdated": true' in (a.get("details_json") or "")]
        self.assertGreaterEqual(len(backdated_events), 2)

        # Verify HTML & PDF statements include both date and time
        stmt_data = self.ctx.reports.get_customer_statement_data(cid, "2026-12-01", "2026-12-05")
        html_doc = generate_statement_html(stmt_data)
        self.assertIn("Date &amp; Time", html_doc)
        self.assertIn("2026-12-03", html_doc)
        pdf_bytes = generate_statement_pdf(stmt_data)
        self.assertTrue(pdf_bytes.startswith(b"%PDF-1.4"))
        self.assertIn(b"Date & Time", pdf_bytes)

        # Verify restart persistence with fresh LedgerDB instance
        db2 = LedgerDB(self.db_path)
        from ledger.accounting import AccountingService
        acct2 = AccountingService(db2)
        self.assertEqual(acct2.get_customer_summary(cid, "2026-12-05")["closing_balance_paise"], 5500)

    def test_ui_date_controls_and_button_colors(self) -> None:
        ws_js = (UI_DIR / "modules" / "ledger-workspace.js").read_text(encoding="utf-8")
        qe_js = (UI_DIR / "modules" / "quick-entry-panel.js").read_text(encoding="utf-8")
        for marker in ["ql-prev-day", "ql-next-day", "ql-today", "ql-date"]:
            self.assertIn(marker, ws_js)
        self.assertIn('class="btn btn-blue btn-sm" id="qe-add-amt"', qe_js)
        self.assertIn('class="btn btn-red btn-sm" id="qe-minus-amt"', qe_js)

    def test_ui_no_sidebar_horizontal_top_nav(self) -> None:
        html_src = (UI_DIR / "index.html").read_text(encoding="utf-8")
        css_src = (UI_DIR / "styles.css").read_text(encoding="utf-8")
        app_js = (UI_DIR / "app.js").read_text(encoding="utf-8")

        # No independent left sidebar or hamburger menu
        self.assertNotIn("<aside", html_src)
        self.assertNotIn("nav-toggle-open", html_src)
        self.assertNotIn("nav-toggle-close", html_src)
        self.assertNotIn(".sidebar", css_src)
        self.assertNotIn("nav-toggle", app_js)

        # Horizontal top nav retains all 8 menus with Quick Ledger active by default
        self.assertIn('class="top-nav"', html_src)
        self.assertIn('class="nav-item active" data-route="ledger">Quick Ledger</button>', html_src)
        for label in [
            "Quick Ledger",
            "Home Overview",
            "Customers",
            "Service Rates",
            "History",
            "Reports &amp; PDF",
            "Backup &amp; Restore",
            "Settings",
        ]:
            self.assertIn(label, html_src)

        # Full-width 3-column workspace uses recovered space
        self.assertIn("grid-template-columns: 310px 1fr 330px;", css_src)

    def test_customer_details_popup_endpoint_filters_edit_payment_and_ui(self) -> None:
        # Create customer with opening Rs 100 due
        st, raw = self._req("/api/customers", "POST", {
            "name": "Popup Customer",
            "phone": "9876588881",
            "opening_balance_paise": 10000,
        })
        self.assertEqual(st, 201)
        cid = json.loads(raw)["id"]

        # Work on 2026-12-04 (Rs 40) and Payment on 2026-12-05 (Rs 50)
        self._req("/api/work", "POST", {
            "customer_id": cid,
            "lines": [{"service_snapshot": "Xerox", "quantity": 20, "rate_paise": 200}],
            "business_date": "2026-12-04",
        })
        self._req("/api/payments", "POST", {
            "customer_id": cid,
            "amount_paise": 5000,
            "method": "phonepe",
            "business_date": "2026-12-05",
        })

        # Custom range 2026-12-04 to 2026-12-05
        st, j_raw = self._req(f"/api/statements/{cid}/json?start_date=2026-12-04&end_date=2026-12-05")
        self.assertEqual(st, 200)
        stmt = json.loads(j_raw)
        self.assertEqual(stmt["period_opening_paise"], 10000)
        self.assertEqual(stmt["total_work_paise"], 4000)
        self.assertEqual(stmt["total_received_paise"], 5000)
        self.assertEqual(stmt["due_paise"], 9000)
        self.assertEqual(stmt["advance_paise"], 0)
        self.assertEqual(len(stmt["entries"]), 2)
        self.assertEqual(stmt["entries"][0]["lines"][0]["service_snapshot"], "Xerox")
        self.assertEqual(stmt["entries"][0]["running_balance_paise"], 14000)
        self.assertEqual(stmt["entries"][1]["running_balance_paise"], 9000)

        # Edit Customer via PUT
        st, ed_raw = self._req(f"/api/customers/{cid}", "PUT", {"name": "Popup Customer Edited", "phone": "9876588882"})
        self.assertEqual(st, 200)
        self.assertEqual(json.loads(ed_raw)["name"], "Popup Customer Edited")

        # Serve popup module over HTTP
        st, mod_bytes = self._req("/modules/customer-details-popup.js")
        self.assertEqual(st, 200)
        popup_js = mod_bytes.decode("utf-8")
        for marker in [
            "cd-f-today", "cd-f-yest", "cd-f-all", "cd-f-apply",
            "cd-pay-btn", "cd-wa-btn", "cd-pdf-btn", "cd-print-btn", "cd-edit-btn", "cd-close-btn",
            "cd-date-group", "cd-history-table", "Service / Payment", "Quantity", "Rate", "Amount", "Running Bal",
            "formatRs2", "formatMethodLabel",
        ]:
            self.assertIn(marker, popup_js)

        ws_js = (UI_DIR / "modules" / "ledger-workspace.js").read_text(encoding="utf-8")
        cust_js = (UI_DIR / "modules" / "customers.js").read_text(encoding="utf-8")
        app_js = (UI_DIR / "app.js").read_text(encoding="utf-8")
        self.assertIn("view-btn", ws_js)
        self.assertIn("openCustomerEntryPopup", ws_js)
        self.assertIn("openCustomerDetailsPopup", ws_js)
        self.assertIn("view-btn", cust_js)
        self.assertIn("openCustomerEntryPopup", cust_js)
        self.assertIn("Escape", app_js)

        # Serve shared quick-entry-panel.js over HTTP and verify controls
        st, qe_bytes = self._req("/modules/quick-entry-panel.js")
        self.assertEqual(st, 200)
        qe_js = qe_bytes.decode("utf-8")
        for marker in [
            "qe-date", "qe-service-tiles", "qe-add-custom", "qe-work-lines",
            "qe-prev-bal", "qe-work-tot", "qe-rec-amt", "qe-proj-bal",
            "qe-save-work", "qe-save-pay", "qe-add-amt", "qe-minus-amt",
            "cash", "phonepe", "upi", "draftsByCustomer",
        ]:
            self.assertIn(marker, qe_js)


if __name__ == "__main__":
    unittest.main()
