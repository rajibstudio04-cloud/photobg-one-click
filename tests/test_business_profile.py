"""Dynamic Business Profile: one shared source for WhatsApp caption, PDF/HTML statement, colour image and reports."""

from __future__ import annotations

import json
import re
import tempfile
import threading
import unittest
import urllib.request
import zlib
from pathlib import Path

from ledger.business_profile import BusinessProfileService, register_external_profile_provider
from ledger.pdf_statement import generate_statement_html, generate_statement_pdf
from ledger.server import create_server
from ledger.whatsapp import WhatsAppHandoffService, build_share_caption

ROOT = Path(__file__).resolve().parent.parent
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


class TestBusinessProfile(unittest.TestCase):
    def setUp(self) -> None:
        register_external_profile_provider(None)
        self.tmp = tempfile.TemporaryDirectory()
        self.srv, self.ctx = create_server(db_path=Path(self.tmp.name) / "bp.db", port=0)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.launched: list[str] = []
        self.wa = WhatsAppHandoffService(self.ctx.db, desktop_detector=lambda: True, uri_launcher=self.launched.append,
                                         clipboard_copier=lambda b: True, file_clipboard_copier=lambda f: True)

    def tearDown(self) -> None:
        register_external_profile_provider(None)
        self.srv.shutdown()
        self.srv.server_close()
        self.tmp.cleanup()

    def _req(self, path, method="GET", body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data,
                                     headers={"Content-Type": "application/json"} if data else {}, method=method)
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read() or b"{}")

    def _customer(self, opening=23500):
        cid = self.ctx.customers.create_customer("Synthetic BP Customer", "9876500011", opening_balance_paise=opening)["id"]
        self.ctx.acct.record_work(cid, [{"service_snapshot": "Xerox", "quantity": 10, "rate_paise": 200}], business_date=D)
        return cid

    def test_no_business_name_hardcoded_in_source(self) -> None:
        for f in list((ROOT / "ledger").rglob("*.py")) + list((ROOT / "ledger").rglob("*.js")) + list((ROOT / "ledger").rglob("*.html")):
            self.assertNotIn("RZ Digital", f.read_text(encoding="utf-8"), str(f))
        self.assertEqual(self.ctx.db.get_setting("shop_name", "x"), "")

    def test_unset_profile_blocks_customer_sharing_and_never_invents_a_name(self) -> None:
        cid = self._customer()
        prof = self.ctx.profile.get_profile()
        self.assertEqual((prof["source"], prof["configured"], prof["business_name"]), ("unset", False, ""))
        res = self.wa.launch_handoff(cid, share_mode="statement_pdf", business_date=D)
        self.assertEqual(res["channel"], "business_profile_missing")
        self.assertEqual(self.launched, [])
        stmt = self.ctx.reports.get_customer_statement_data(cid, D, D)
        txt = pdf_text(generate_statement_pdf(stmt))
        self.assertIn("ACCOUNT STATEMENT", txt)
        self.assertNotIn(" - ACCOUNT STATEMENT", txt)

    def test_local_profile_flows_to_caption_pdf_html_image_data_report_and_header(self) -> None:
        saved = self._req("/api/settings", "POST", {"shop_name": "  Synthetic   Test Shop ", "shop_phone": "9000000000"})
        self.assertEqual(saved["business_profile"]["business_name"], "Synthetic Test Shop")
        cid = self._customer()
        prev = self.wa.build_preview(cid, D, "detailed_statement")
        self.assertTrue(prev["message"].startswith("*Synthetic Test Shop*"))
        self.assertTrue(prev["caption"].startswith("\U0001f3ea Synthetic Test Shop"))
        self.assertEqual(prev["statement"]["shop_name"], "Synthetic Test Shop")  # colour image header
        stmt = self.ctx.reports.get_customer_statement_data(cid, D, D)
        self.assertIn("Synthetic Test Shop - ACCOUNT STATEMENT", pdf_text(generate_statement_pdf(stmt)))
        self.assertIn("Synthetic Test Shop", generate_statement_html(stmt))
        self.assertEqual(self._req(f"/api/home?date={D}")["shop_name"], "Synthetic Test Shop")
        self.assertEqual(self._req("/api/settings")["business_profile"]["source"], "local")

    def test_photobg_profile_is_single_source_and_read_only_here(self) -> None:
        self.ctx.db.set_setting("shop_name", "Local Name")
        register_external_profile_provider(lambda: {"business_name": "PhotoBG Shop", "phone": "9111111111"})
        prof = BusinessProfileService(self.ctx.db).get_profile()
        self.assertEqual((prof["business_name"], prof["source"], prof["editable"]), ("PhotoBG Shop", "photobg", False))
        res = self._req("/api/settings", "POST", {"shop_name": "Changed Here"})
        self.assertEqual(res["business_profile"]["business_name"], "PhotoBG Shop")
        self.assertEqual(self.ctx.db.get_setting("shop_name"), "Local Name")
        cid = self._customer()
        self.assertIn("PhotoBG Shop", self.wa.build_preview(cid, D)["caption"])
        register_external_profile_provider(lambda: (_ for _ in ()).throw(RuntimeError("down")))
        self.assertEqual(BusinessProfileService(self.ctx.db).business_name(), "Local Name")  # broken provider never breaks ledger

    def test_caption_due_zero_and_advance(self) -> None:
        self.assertEqual(build_share_caption("Shop A", 5500).splitlines(), [
            "\U0001f3ea Shop A",
            "\U0001f4b0 Total Balance Due: ₹55.00",
            "\U0001f64f Thank you for choosing us!",
            "We appreciate your support.",
        ])
        self.assertIn("Total Balance Due: ₹0.00 (fully paid)", build_share_caption("Shop A", 0))
        adv = build_share_caption("Shop A", -5000)
        self.assertIn("Advance Balance: ₹50.00 (no dues)", adv)
        self.assertNotIn("Due: ₹-", adv)

    def test_photobg_adapter_hook_is_prepared_not_active(self) -> None:
        src = (ROOT / "integration" / "photobg_adapter.py").read_text(encoding="utf-8")
        self.assertIn("def enable_photobg_business_profile", src)
        for f in (ROOT / "ledger").rglob("*.py"):
            self.assertNotIn("enable_photobg_business_profile(", f.read_text(encoding="utf-8"))
        self.assertEqual(BusinessProfileService(self.ctx.db).get_profile()["source"], "unset")


if __name__ == "__main__":
    unittest.main()
