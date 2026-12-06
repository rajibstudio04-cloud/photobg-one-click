"""Owner Correction 07 tests: WhatsApp Premium Colour Statement image generator & verified totals."""

from __future__ import annotations

import json
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

from ledger.server import UI_DIR, create_server


class TestOwnerCorrection07WhatsAppImage(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test_corr_07.db"
        self.srv, self.ctx = create_server(db_path=self.db_path, port=0)
        self.port = self.srv.server_address[1]
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()
        self.ctx.db.set_setting("shop_name", "Synthetic Test Shop")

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

    def test_whatsapp_preview_statement_totals_and_image_ui(self) -> None:
        st, raw = self._req("/api/customers", "POST", {
            "name": "Colour Statement Customer",
            "phone": "9876566661",
            "opening_balance_paise": 18000,
        })
        self.assertEqual(st, 201)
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
            "method": "upi",
            "business_date": "2026-12-05",
        })

        st, p_raw = self._req(f"/api/whatsapp/preview/{cid}?date=2026-12-05")
        self.assertEqual(st, 200)
        prev = json.loads(p_raw)
        self.assertFalse(prev["auto_send"])
        stmt = prev["statement"]
        self.assertEqual(stmt["previous_due_paise"], 18000)
        self.assertEqual(stmt["today_work_paise"], 24900)
        self.assertEqual(stmt["today_payments_paise"], 10000)
        self.assertEqual(stmt["closing_balance_paise"], 32900)
        self.assertEqual(len(stmt["work_lines"]), 2)
        self.assertEqual(stmt["work_lines"][0]["line_total_paise"], 24400)

        # Serve colour statement generator module
        st, img_mod = self._req("/modules/whatsapp-statement-image.js")
        self.assertEqual(st, 200)
        img_js = img_mod.decode("utf-8")
        for marker in [
            "renderColourStatementCanvas", "#0b3d91", "#15803d", "#b91c1c",
            "Previous Due", "Today's Work", "Additional Amount", "Deductions",
            "Total Payable", "Payment Received", "Final Pending Due", "Advance Balance",
            "Add Amount", "Minus Amount", "PhonePe", "Cash", "UPI",
        ]:
            self.assertIn(marker, img_js)
        self.assertNotIn("press Send yourself", img_js)
        self.assertNotIn("PhotoBG Smart Customer Ledger", img_js)

        ws_js = (UI_DIR / "modules" / "ledger-workspace.js").read_text(encoding="utf-8")
        self.assertIn('let shareMode = "send_all"', ws_js)
        for marker in [
            "wa-mode-send-all", "wa-mode-photo", "wa-mode-pdf", "wa-mode-text",
            "wa-img-preview", "wa-save-png", "wa-save-jpg", "wa-copy-img", "wa-dl-pdf", "wa-open-whatsapp",
        ]:
            self.assertIn(marker, ws_js)

    def test_complete_daily_statement_with_adjustments_and_reconciliation(self) -> None:
        st, raw = self._req("/api/customers", "POST", {
            "name": "Complete Daily Customer",
            "phone": "9876566662",
            "opening_balance_paise": 18000,
        })
        self.assertEqual(st, 201)
        cid = json.loads(raw)["id"]

        self._req("/api/work", "POST", {
            "customer_id": cid,
            "lines": [
                {"service_snapshot": "Xerox", "quantity": 122, "rate_paise": 200},
                {"service_snapshot": "B&W Print", "quantity": 1, "rate_paise": 500},
            ],
            "business_date": "2026-12-05",
        })
        self._req("/api/adjustments", "POST", {
            "customer_id": cid,
            "signed_amount_paise": 3000,
            "reason": "Urgent design fee",
            "business_date": "2026-12-05",
        })
        self._req("/api/adjustments", "POST", {
            "customer_id": cid,
            "signed_amount_paise": -1000,
            "reason": "Loyalty discount",
            "business_date": "2026-12-05",
        })
        self._req("/api/payments", "POST", {
            "customer_id": cid,
            "amount_paise": 10000,
            "method": "phonepe",
            "business_date": "2026-12-05",
        })

        st, p_raw = self._req(f"/api/whatsapp/preview/{cid}?date=2026-12-05")
        self.assertEqual(st, 200)
        stmt = json.loads(p_raw)["statement"]
        self.assertTrue(stmt["reconciled"])
        self.assertEqual(stmt["previous_due_paise"], 18000)
        self.assertEqual(stmt["today_work_paise"], 24900)
        self.assertEqual(stmt["add_amount_paise"], 3000)
        self.assertEqual(stmt["minus_amount_paise"], 1000)
        self.assertEqual(stmt["total_payable_paise"], 44900)
        self.assertEqual(stmt["today_payments_paise"], 10000)
        self.assertEqual(stmt["closing_balance_paise"], 34900)
        self.assertEqual(len(stmt["transactions"]), 4)
        reasons = [t.get("reason") for t in stmt["transactions"] if t.get("reason")]
        self.assertIn("Urgent design fee", reasons)
        self.assertIn("Loyalty discount", reasons)

    def test_one_click_image_only_handoff_no_text_and_windows_clipboard(self) -> None:
        import base64
        import os
        from ledger.whatsapp import (
            WhatsAppHandoffService,
            build_whatsapp_uris,
            copy_files_to_windows_clipboard,
            copy_png_to_windows_clipboard,
        )

        # 1. colour_photo / statement_pdf URI must NOT include &text=
        uris = build_whatsapp_uris("919876566663", message=None)
        self.assertEqual(uris["desktop_uri"], "whatsapp://send?phone=919876566663")
        self.assertEqual(uris["browser_url"], "https://wa.me/919876566663")
        self.assertNotIn("text=", uris["desktop_uri"])

        # 2. Valid 1x1 PNG bytes
        tiny_png = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
        )
        if os.name == "nt":
            import subprocess
            self.assertTrue(copy_png_to_windows_clipboard(tiny_png))
            chk = subprocess.run(
                [
                    "powershell", "-STA", "-NoProfile", "-Command",
                    "Add-Type -AssemblyName System.Windows.Forms; "
                    "Write-Output ([System.Windows.Forms.Clipboard]::ContainsImage().ToString() + '|' + [System.Windows.Forms.Clipboard]::ContainsText().ToString())",
                ],
                capture_output=True, text=True, check=True,
            )
            self.assertEqual(chk.stdout.strip(), "True|False")

        # 3. End-to-end launch_handoff: send_all (Photo+Text+PDF), colour_photo, statement_pdf, and failure guard
        c = self.ctx.customers.create_customer("OneClick WA", "9876566663", opening_balance_paise=5000)
        launched = []
        copied_file_batches = []
        wa = WhatsAppHandoffService(
            self.ctx.db,
            desktop_detector=lambda: True,
            uri_launcher=lambda u: launched.append(u),
            clipboard_copier=lambda b: len(b) > 0,
            file_clipboard_copier=lambda files: (copied_file_batches.append(files) or True),
        )

        # send_all prepares BOTH .png and .pdf (valid %PDF-1.4) + complete text
        res_all = wa.launch_handoff(
            c["id"],
            share_mode="send_all",
            image_base64="data:image/png;base64," + base64.b64encode(tiny_png).decode("ascii"),
        )
        self.assertTrue(res_all["launched"])
        # Permanent fix: Send All opens chat WITHOUT text and stages only the photo first
        self.assertTrue(res_all["clipboard_image_copied"])
        self.assertFalse(res_all["clipboard_files_copied"])
        self.assertEqual(copied_file_batches, [])
        self.assertEqual([st["item"] for st in res_all["steps"]], ["photo", "pdf"])
        self.assertEqual(len(res_all["saved_files"]), 2)
        self.assertTrue(res_all["saved_files"][0].endswith(".png"))
        self.assertTrue(res_all["saved_files"][1].endswith(".pdf"))
        self.assertTrue(Path(res_all["saved_files"][1]).read_bytes().startswith(b"%PDF-1.4"))
        self.assertTrue(launched[0].startswith("whatsapp://send?phone=919876566663&text="))
        self.assertIn("Synthetic%20Test%20Shop", launched[0])

        # Verify real Windows FileDropList clipboard with both .png and .pdf
        if os.name == "nt":
            import subprocess
            self.assertTrue(copy_files_to_windows_clipboard(res_all["saved_files"]))
            chk_fd = subprocess.run(
                [
                    "powershell", "-STA", "-NoProfile", "-Command",
                    "Add-Type -AssemblyName System.Windows.Forms; "
                    "$f = [System.Windows.Forms.Clipboard]::GetFileDropList(); "
                    "Write-Output ($f.Count.ToString() + '|' + ($f[0] -like '*.png') + '|' + ($f[1] -like '*.pdf'))",
                ],
                capture_output=True, text=True, check=True,
            )
            self.assertEqual(chk_fd.stdout.strip(), "2|True|True")
            chk_eff = subprocess.run(
                [
                    "powershell", "-STA", "-NoProfile", "-Command",
                    "Add-Type -AssemblyName System.Windows.Forms; "
                    "$d = [System.Windows.Forms.Clipboard]::GetData('Preferred DropEffect'); "
                    "Write-Output ($d.ReadByte())",
                ],
                capture_output=True, text=True, check=True,
            )
            self.assertEqual(chk_eff.stdout.strip(), "1")

        # colour_photo -> no text
        res_po = wa.launch_handoff(
            c["id"],
            share_mode="colour_photo",
            image_base64="data:image/png;base64," + base64.b64encode(tiny_png).decode("ascii"),
        )
        self.assertTrue(res_po["launched"])
        self.assertTrue(res_po["clipboard_image_copied"])
        self.assertEqual(res_po["message"], "")
        self.assertIn("Total%20Balance%20Due", launched[1])

        # statement_pdf -> PDF only, no text
        res_pdf = wa.launch_handoff(c["id"], share_mode="statement_pdf")
        self.assertTrue(res_pdf["launched"])
        self.assertTrue(res_pdf["clipboard_files_copied"])
        self.assertEqual(copied_file_batches[-1], res_pdf["saved_files"])
        self.assertEqual(len(res_pdf["saved_files"]), 1)
        self.assertTrue(res_pdf["saved_files"][0].endswith(".pdf"))
        self.assertEqual(res_pdf["message"], "")
        self.assertIn("Total%20Balance%20Due", launched[2])

        # Clipboard failure must NOT silently omit attachments
        wa_fail = WhatsAppHandoffService(
            self.ctx.db,
            desktop_detector=lambda: True,
            uri_launcher=lambda u: launched.append(u),
            clipboard_copier=lambda b: False,
            file_clipboard_copier=lambda files: False,
        )
        res_fail = wa_fail.launch_handoff(
            c["id"],
            share_mode="send_all",
            image_base64="data:image/png;base64," + base64.b64encode(tiny_png).decode("ascii"),
        )
        self.assertFalse(res_fail["launched"])
        self.assertEqual(res_fail["channel"], "clipboard_error")
        self.assertEqual(len(launched), 3)

        ws_js = (UI_DIR / "modules" / "ledger-workspace.js").read_text(encoding="utf-8")
        self.assertIn('image_only: shareMode === "colour_photo"', ws_js)
        self.assertIn("image_base64:", ws_js)
        self.assertIn("wa-open-folder", ws_js)
        self.assertIn("wa-confirm-draft", ws_js)

        # Draft overwrite confirmation guard
        res_unconfirmed = wa.launch_handoff(
            c["id"],
            share_mode="text_message",
            confirm_overwrite_draft=False,
        )
        self.assertFalse(res_unconfirmed["launched"])
        self.assertTrue(res_unconfirmed["needs_confirmation"])


if __name__ == "__main__":
    unittest.main()
