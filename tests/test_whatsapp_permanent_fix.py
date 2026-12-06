"""WhatsApp permanent fix (PLAN-RZ-PBG-LEDGER-001): one snapshot for photo/PDF/text, signed adjustments
in every format, staged owner-driven attachments, no blind auto-paste, no auto-send."""

from __future__ import annotations

import base64
import json
import os
import re
import tempfile
import threading
import time
import urllib.parse
import unittest
import urllib.request
import zlib
from pathlib import Path

from ledger import whatsapp as wa_mod
from ledger.pdf_statement import generate_statement_pdf
from ledger.reports import ReportService
from ledger.server import UI_DIR, create_server
from ledger.whatsapp import WhatsAppHandoffService, cleanup_old_exports

TINY_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
)
PNG_URL = "data:image/png;base64," + base64.b64encode(TINY_PNG).decode("ascii")
D = "2026-12-06"


def pdf_text(pdf: bytes) -> str:
    out = []
    for m in re.finditer(rb"stream\r?\n(.*?)endstream", pdf, re.S):
        chunk = m.group(1)
        try:
            chunk = zlib.decompress(chunk)
        except zlib.error:
            pass
        out.extend(re.findall(r"\((.*?)\) Tj", chunk.decode("latin-1")))
    return "\n".join(out)


class TestWhatsAppPermanentFix(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.srv, self.ctx = create_server(db_path=Path(self.tmp.name) / "wa_fix.db", port=0)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.ctx.db.set_setting("shop_name", "Synthetic Test Shop")
        self.launched: list[str] = []
        self.img_copies: list[bytes] = []
        self.file_copies: list[list[str]] = []
        self.wa = WhatsAppHandoffService(
            self.ctx.db,
            desktop_detector=lambda: True,
            uri_launcher=self.launched.append,
            clipboard_copier=lambda b: (self.img_copies.append(b) or True),
            file_clipboard_copier=lambda f: (self.file_copies.append(list(f)) or True),
        )

    def tearDown(self) -> None:
        self.srv.shutdown()
        self.srv.server_close()
        self.tmp.cleanup()

    def _req(self, path, method="GET", body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data,
                                     headers={"Content-Type": "application/json"} if data else {}, method=method)
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read() or b"{}")

    def _customer(self, opening: int, phone: str = "9876500001") -> str:
        return self.ctx.customers.create_customer("Synthetic Regression", phone, opening_balance_paise=opening)["id"]

    def _case_235_20_100_300(self) -> str:
        cid = self._customer(23500)
        self.ctx.acct.record_work(cid, [{"service_snapshot": "Xerox", "quantity": 10, "rate_paise": 200}], business_date=D)
        self.ctx.acct.record_adjustment(cid, 10000, "Lamination extra", business_date=D)
        self.ctx.acct.record_payment(cid, 30000, "cash", business_date=D)
        return cid

    # ---------------------------------------------------------------- accounting in all formats
    def test_regression_235_20_100_minus_300_is_55_in_text_image_data_and_pdf(self) -> None:
        cid = self._case_235_20_100_300()
        for tpl in ("quick_reminder", "detailed_statement", "payment_receipt"):
            msg = self.wa.build_preview(cid, D, tpl)["message"]
            self.assertIn("Add Amount (Lamination extra): \u20b9100.00", msg, tpl)
            self.assertIn("\u20b9235.00", msg, tpl)
            self.assertIn("\u20b920.00", msg, tpl)
            self.assertIn("\u20b9300.00", msg, tpl)
            self.assertIn("Pending Balance: \u20b955.00", msg, tpl)
            self.assertEqual(msg.count("*") % 2, 0, tpl)
        det = self.wa.build_preview(cid, D, "detailed_statement")["message"]
        self.assertIn("- Xerox: 10 x \u20b92.00 = \u20b920.00", det)
        self.assertIn("Total Payable: \u20b9355.00", det)
        self.assertIn("- CASH: \u20b9300.00", det)

        st = self.wa.build_preview(cid, D)["statement"]
        self.assertEqual((st["previous_due_paise"], st["today_work_paise"], st["add_amount_paise"],
                          st["today_payments_paise"], st["closing_balance_paise"]), (23500, 2000, 10000, 30000, 5500))

        txt = pdf_text(generate_statement_pdf(ReportService(self.ctx.db).get_customer_statement_data(cid, D, D)))
        for token in ("Opening Balance: Rs 235.00", "Xerox 10x2.00", "+ Lamination extra", "Rs 100.00",
                      "-Rs 300.00", "Closing Balance Due: Rs 55.00"):
            self.assertIn(token, txt)

    def test_deduction_advance_and_zero_balance(self) -> None:
        # deduction
        cid = self._customer(10000, "9876500002")
        self.ctx.acct.record_work(cid, [{"service_snapshot": "Print", "quantity": 122, "rate_paise": 200}], business_date=D)
        self.ctx.acct.record_adjustment(cid, -1050, "Loyalty discount", business_date=D)
        msg = self.wa.build_preview(cid, D, "quick_reminder")["message"]
        self.assertIn("Deduction (Loyalty discount): -\u20b910.50", msg)
        self.assertIn("Pending Balance: \u20b9333.50", msg)  # 100 + 244 - 10.50
        self.assertIn("- Loyalty discount", pdf_text(generate_statement_pdf(
            ReportService(self.ctx.db).get_customer_statement_data(cid, D, D))))
        # advance
        cid2 = self._customer(0, "9876500003")
        self.ctx.acct.record_payment(cid2, 5000, "upi", business_date=D)
        self.assertIn("Advance Balance: \u20b950.00", self.wa.build_preview(cid2, D, "detailed_statement")["message"])
        self.assertIn("Closing Advance Balance: Rs 50.00", pdf_text(generate_statement_pdf(
            ReportService(self.ctx.db).get_customer_statement_data(cid2, D, D))))
        # zero
        cid3 = self._customer(2000, "9876500004")
        self.ctx.acct.record_payment(cid3, 2000, "phonepe", business_date=D)
        self.assertIn("Final Balance: \u20b90.00 (Settled)", self.wa.build_preview(cid3, D, "quick_reminder")["message"])

    # ---------------------------------------------------------------- share flow
    def test_send_all_opens_chat_with_short_caption_and_stages_one_item_at_a_time(self) -> None:
        cid = self._case_235_20_100_300()
        prev = self.wa.build_preview(cid, D, "detailed_statement")
        res = self.wa.launch_handoff(cid, share_mode="send_all", image_base64=PNG_URL, business_date=D,
                                     snapshot_id=prev["snapshot_id"])
        self.assertTrue(res["launched"])
        self.assertEqual(len(self.launched), 1)
        uri = self.launched[0]
        self.assertTrue(uri.startswith("whatsapp://send?phone=919876500001&text="))
        caption = urllib.parse.unquote(uri.split("&text=", 1)[1])
        self.assertEqual(caption, prev["caption"])
        self.assertIn("Synthetic Test Shop", caption)
        self.assertIn("Total Balance Due: \u20b955.00", caption)
        self.assertNotIn("Xerox", caption)  # details stay inside the attached statement
        self.assertEqual(len(self.img_copies), 1)
        self.assertEqual(self.file_copies, [])
        self.assertEqual([(s["item"], s["status"]) for s in res["steps"]], [
            ("photo", "on_clipboard_pending_owner_paste"),
            ("pdf", "prepared_waiting_for_owner"),
        ])
        pdf_step = self.wa.stage_item(cid, "pdf", business_date=D, snapshot_id=prev["snapshot_id"])
        self.assertTrue(pdf_step["staged"])
        self.assertEqual(len(self.launched), 1)  # staging never relaunches or pastes
        self.assertEqual(self.wa.confirm_item(cid, "photo", True)["delivery_status"], "pending_owner_send")

    def test_caption_can_be_left_out_to_keep_existing_draft(self) -> None:
        cid = self._case_235_20_100_300()
        self.wa.launch_handoff(cid, share_mode="statement_pdf", business_date=D, confirm_overwrite_draft=False)
        self.assertEqual(self.launched, ["whatsapp://send?phone=919876500001"])

    def test_photo_only_and_pdf_only_carry_only_the_short_caption(self) -> None:
        cid = self._case_235_20_100_300()
        r1 = self.wa.launch_handoff(cid, share_mode="colour_photo", image_base64=PNG_URL, business_date=D)
        r2 = self.wa.launch_handoff(cid, share_mode="statement_pdf", business_date=D)
        for uri in self.launched:
            cap = urllib.parse.unquote(uri.split("&text=", 1)[1])
            self.assertNotIn("Work Details", cap)
            self.assertEqual(len(cap.splitlines()), 4)
        self.assertEqual(r1["message"], "")
        self.assertEqual(r2["message"], "")
        self.assertEqual([s["item"] for s in r1["steps"]], ["photo"])
        self.assertEqual([s["item"] for s in r2["steps"]], ["pdf"])
        self.assertEqual(self.img_copies[0], TINY_PNG)

    def test_text_only_defaults_to_complete_text_and_requires_draft_confirmation(self) -> None:
        cid = self._case_235_20_100_300()
        blocked = self.wa.launch_handoff(cid, share_mode="text_message", business_date=D, confirm_overwrite_draft=False)
        self.assertFalse(blocked["launched"])
        self.assertEqual(self.launched, [])
        ok = self.wa.launch_handoff(cid, share_mode="text_message", mode="detailed_statement", business_date=D)
        self.assertTrue(ok["launched"])
        self.assertIn("Lamination extra", ok["message"])
        js = (UI_DIR / "modules" / "ledger-workspace.js").read_text(encoding="utf-8")
        self.assertIn('shareMode = "text_message"; template = "detailed_statement"', js)

    def test_snapshot_change_bad_image_and_clipboard_failure_are_not_claimed_as_success(self) -> None:
        cid = self._case_235_20_100_300()
        snap = self.wa.build_preview(cid, D)["snapshot_id"]
        self.ctx.acct.record_payment(cid, 100, "cash", business_date=D)
        stale = self.wa.launch_handoff(cid, share_mode="send_all", image_base64=PNG_URL, business_date=D, snapshot_id=snap)
        self.assertEqual(stale["channel"], "snapshot_changed")
        bad_img = self.wa.launch_handoff(cid, share_mode="colour_photo", image_base64="data:image/png;base64,QUJD", business_date=D)
        self.assertFalse(bad_img["launched"])
        failing = WhatsAppHandoffService(self.ctx.db, desktop_detector=lambda: True, uri_launcher=self.launched.append,
                                         clipboard_copier=lambda b: False, file_clipboard_copier=lambda f: False)
        r = failing.launch_handoff(cid, share_mode="statement_pdf", business_date=D)
        self.assertEqual(r["channel"], "clipboard_error")
        self.assertEqual(self.launched, [])  # chat not opened with a false promise

    def test_no_blind_auto_paste_and_no_auto_send(self) -> None:
        self.assertFalse(hasattr(wa_mod, "try_focus_whatsapp_and_paste"))
        src = Path(wa_mod.__file__).read_text(encoding="utf-8")
        self.assertNotIn("SendKeys", src)
        self.assertNotIn("threading.Timer", src)
        self.assertNotIn("{ENTER}", src)

    def test_open_folder_quotes_path_with_spaces(self) -> None:
        p = r"C:\Users\Shop User\AppData\Local\x\statement_a_2026-12-06.pdf"
        self.assertEqual(wa_mod.explorer_select_command(p), f'explorer.exe /select,"{p}"')
        src = Path(wa_mod.__file__).read_text(encoding="utf-8")
        self.assertNotIn('["explorer.exe", f"/select,', src)

    def test_paste_instructions_warn_about_caption(self) -> None:
        self.assertIn("Ctrl+V", self.wa._paste_instruction("photo", "x.png"))
        self.assertIn("press Send yourself", self.wa._paste_instruction("pdf", "x.pdf"))

    def test_export_cleanup_only_removes_old_own_files(self) -> None:
        d = Path(self.tmp.name) / "exp"
        d.mkdir()
        old = d / "statement_x_2026-01-01.png"
        new = d / "statement_y_2026-12-06.pdf"
        other = d / "owner_notes.pdf"
        for f in (old, new, other):
            f.write_bytes(b"x")
        past = time.time() - 3 * 24 * 3600
        os.utime(old, (past, past))
        os.utime(other, (past, past))
        self.assertEqual(cleanup_old_exports(d), 1)
        self.assertFalse(old.exists())
        self.assertTrue(new.exists())
        self.assertTrue(other.exists())

    def test_http_stage_confirm_and_open_folder_guard(self) -> None:
        cid = self._case_235_20_100_300()
        st, prev = self._req(f"/api/whatsapp/preview/{cid}?date={D}&template=detailed_statement")
        self.assertTrue(prev["snapshot_id"])
        self.ctx.whatsapp._copy_files = lambda f: True  # no real clipboard in CI
        st, res = self._req(f"/api/whatsapp/stage/{cid}", "POST", {"item": "pdf", "business_date": D, "snapshot_id": prev["snapshot_id"]})
        self.assertTrue(res["staged"])
        st, res = self._req(f"/api/whatsapp/confirm/{cid}", "POST", {"item": "pdf", "seen": True})
        self.assertTrue(res["owner_confirmed_preview"])
        opened_calls = []
        real_open = wa_mod.open_export_folder
        wa_mod.open_export_folder = lambda file_path=None, export_dir=None: (opened_calls.append((file_path, export_dir)) or True)
        try:
            st, res = self._req("/api/whatsapp/open-folder", "POST", {"file_path": "C:/Windows/System32/notepad.exe"})
        finally:
            wa_mod.open_export_folder = real_open
        self.assertEqual(st, 200)
        self.assertEqual(opened_calls[0][0], None)  # file outside export dir is never selected


if __name__ == "__main__":
    unittest.main()
