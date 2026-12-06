"""WhatsApp Desktop preview, templates, validation, launch, and copy/browser fallback (F06).

Never automatically sends messages. Opening a chat is never marked as delivered.
"""

from __future__ import annotations

import os
import re
import subprocess
import urllib.parse
from typing import Any, Callable

from .accounting import AccountingService
from .customers import CustomerService, format_phone_display
from .db import LedgerDB, today_local

WHATSAPP_TEMPLATES = ("quick_reminder", "detailed_statement", "payment_receipt")
SHARE_ITEMS = ("photo", "pdf", "text")
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
EXPORT_MAX_AGE_SECONDS = 24 * 3600


def format_inr2(paise: int) -> str:
    """Format integer paise with ₹ symbol and two decimal places (e.g. ₹249.00)."""
    n = int(paise or 0)
    sign = "-" if n < 0 else ""
    abs_p = abs(n)
    rupees, rem = divmod(abs_p, 100)
    return f"{sign}\u20b9{rupees}.{rem:02d}"


def validate_whatsapp_recipient(phone_normalized: str) -> str:
    """Validate normalized phone with country code for WhatsApp URI."""
    digits = re.sub(r"\D", "", phone_normalized or "")
    if len(digits) < 11 or len(digits) > 15:
        raise ValueError("Recipient phone must include country code (11 to 15 digits).")
    return digits


def is_whatsapp_desktop_registered() -> bool:
    """Check Windows registry for whatsapp:// protocol handler."""
    if os.name != "nt":
        return False
    try:
        import winreg

        for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_CLASSES_ROOT):
            for subkey in (r"Software\Classes\whatsapp", "whatsapp"):
                try:
                    with winreg.OpenKey(root, subkey):
                        return True
                except OSError:
                    continue
    except Exception:
        return False
    return False


def build_whatsapp_uris(phone_digits: str, message: str | None = None) -> dict[str, str]:
    """Build UTF-8 encoded WhatsApp Desktop URI and explicit browser fallback URL.

    When message is None or empty, omits &text= so no plain text is inserted into WhatsApp.
    """
    if message:
        encoded = urllib.parse.quote(message, safe="", encoding="utf-8")
        return {
            "desktop_uri": f"whatsapp://send?phone={phone_digits}&text={encoded}",
            "browser_url": f"https://wa.me/{phone_digits}?text={encoded}",
        }
    return {
        "desktop_uri": f"whatsapp://send?phone={phone_digits}",
        "browser_url": f"https://wa.me/{phone_digits}",
    }


def copy_png_to_windows_clipboard(png_bytes: bytes) -> bool:
    """Copy PNG bytes to the Windows clipboard as a native image (CF_DIB/CF_BITMAP).

    Returns True only after reading the clipboard back and confirming it holds an image.
    """
    if os.name != "nt" or not png_bytes or not png_bytes.startswith(PNG_MAGIC):
        return False
    import tempfile

    tmp_path = None
    try:
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
            tf.write(png_bytes)
            tmp_path = tf.name
        escaped = tmp_path.replace("'", "''")
        ps_cmd = (
            "Add-Type -AssemblyName System.Windows.Forms,System.Drawing; "
            f"$img = [System.Drawing.Image]::FromFile('{escaped}'); "
            "try { $do = New-Object System.Windows.Forms.DataObject; $do.SetImage($img); "
            "[System.Windows.Forms.Clipboard]::SetDataObject($do, $true, 10, 100) } finally { $img.Dispose() }; "
            "if ([System.Windows.Forms.Clipboard]::ContainsImage()) { Write-Output 'CLIP_OK' }"
        )
        res = subprocess.run(
            ["powershell", "-STA", "-NoProfile", "-Command", ps_cmd],
            capture_output=True,
            text=True,
            timeout=15,
        )
        return res.returncode == 0 and "CLIP_OK" in (res.stdout or "")
    except Exception:
        return False
    finally:
        if tmp_path:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


def copy_files_to_windows_clipboard(file_paths: list[str]) -> bool:
    """Copy local files to the Windows clipboard exactly like Explorer "Copy" (CF_HDROP + Preferred DropEffect=Copy).

    Returns True only after reading the clipboard back and confirming the same file count.
    """
    if os.name != "nt" or not file_paths:
        return False
    try:
        quoted = ",".join("'" + str(p).replace("'", "''") + "'" for p in file_paths)
        ps_cmd = (
            "Add-Type -AssemblyName System.Windows.Forms; "
            "$col = New-Object System.Collections.Specialized.StringCollection; "
            f"@({quoted}) | ForEach-Object {{ [void]$col.Add($_) }}; "
            "$do = New-Object System.Windows.Forms.DataObject; "
            "$do.SetFileDropList($col); "
            "$do.SetData('Preferred DropEffect', (New-Object System.IO.MemoryStream(,[byte[]](1,0,0,0)))); "
            "[System.Windows.Forms.Clipboard]::SetDataObject($do, $true, 10, 100); "
            "$chk = [System.Windows.Forms.Clipboard]::GetFileDropList(); "
            "if ($chk.Count -eq $col.Count) { Write-Output 'CLIP_OK' }"
        )
        res = subprocess.run(
            ["powershell", "-STA", "-NoProfile", "-Command", ps_cmd],
            capture_output=True,
            text=True,
            timeout=15,
        )
        return res.returncode == 0 and "CLIP_OK" in (res.stdout or "")
    except Exception:
        return False


def explorer_select_command(resolved_path: str) -> str:
    """Raw command line for Explorer to open a folder with the file selected (safe for spaces)."""
    return f'explorer.exe /select,"{resolved_path}"'


def open_export_folder(file_path: str | None = None, export_dir: str | None = None) -> bool:
    """Open Windows Explorer selecting the generated attachment file for drag-and-drop fallback."""
    from pathlib import Path

    if os.name != "nt":
        return False
    if file_path and Path(file_path).exists():
        # explorer.exe needs /select,"<path>" as ONE raw argument; list-form quoting breaks paths with spaces
        # (it silently opened Documents instead of selecting the file).
        subprocess.Popen(explorer_select_command(str(Path(file_path).resolve())))
        return True
    if export_dir and Path(export_dir).exists():
        subprocess.Popen(["explorer.exe", str(Path(export_dir).resolve())])
        return True
    return False


def build_share_caption(business_name: str, closing_balance_paise: int) -> str:
    """Short caption placed with photo/PDF attachments. Details stay inside the attached statement."""
    closing = int(closing_balance_paise or 0)
    amount = format_inr2(abs(closing)).replace("\u20b9", "")
    if closing > 0:
        balance_line = f"\U0001f4b0 Total Balance Due: \u20b9{amount}"
    elif closing < 0:
        balance_line = f"\U0001f4b0 Advance Balance: \u20b9{amount} (no dues)"
    else:
        balance_line = "\U0001f4b0 Total Balance Due: \u20b90.00 (fully paid)"
    return "\n".join([
        f"\U0001f3ea {business_name}",
        balance_line,
        "\U0001f64f Thank you for choosing us!",
        "We appreciate your support.",
    ])


def _snapshot_id(customer_id: str, b_date: str, prev_due: int, closing: int, txs: list[dict[str, Any]]) -> str:
    """Fingerprint of the saved, date-filtered ledger snapshot used for every share output."""
    import hashlib

    parts = [customer_id, b_date, str(prev_due), str(closing)]
    parts.extend(f"{t['id']}:{int(t['signed_amount_paise'])}" for t in txs)
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:16]


def cleanup_old_exports(export_dir, max_age_seconds: int = EXPORT_MAX_AGE_SECONDS) -> int:
    """Delete only this app's own old statement_*.png/.pdf exports. Returns count removed."""
    import time
    from pathlib import Path

    removed = 0
    d = Path(export_dir)
    if not d.is_dir():
        return 0
    cutoff = time.time() - max_age_seconds
    for f in d.glob("statement_*"):
        if f.suffix.lower() in (".png", ".pdf") and f.is_file():
            try:
                if f.stat().st_mtime < cutoff:
                    f.unlink()
                    removed += 1
            except OSError:
                continue
    return removed


def _default_uri_launcher(uri: str) -> None:
    if os.name == "nt":
        os.startfile(uri)  # type: ignore[attr-defined]
    else:
        subprocess.Popen(["xdg-open", uri])


class WhatsAppHandoffService:
    """Generate customer-specific bill/reminder previews and launch WhatsApp Desktop safely."""

    def __init__(
        self,
        db: LedgerDB,
        desktop_detector: Callable[[], bool] | None = None,
        uri_launcher: Callable[[str], None] | None = None,
        clipboard_copier: Callable[[bytes], bool] | None = None,
        file_clipboard_copier: Callable[[list[str]], bool] | None = None,
    ) -> None:
        self.db = db
        self.customers = CustomerService(db)
        self.acct = AccountingService(db)
        self._detect_desktop = desktop_detector or is_whatsapp_desktop_registered
        self._launch_uri = uri_launcher or _default_uri_launcher
        self._copy_image = clipboard_copier or copy_png_to_windows_clipboard
        self._copy_files = file_clipboard_copier or copy_files_to_windows_clipboard

    def build_preview(
        self,
        customer_id: str,
        business_date: str | None = None,
        mode: str = "quick_reminder",
    ) -> dict[str, Any]:
        """Build customer-specific WhatsApp message from verified saved ledger transactions."""
        cust = self.customers.get_customer(customer_id)
        if not cust:
            raise KeyError("Customer not found.")
        b_date = business_date or today_local()
        template = mode if mode in WHATSAPP_TEMPLATES else "quick_reminder"

        summary = self.acct.get_customer_summary(customer_id, b_date)
        from .business_profile import BusinessProfileService

        profile = BusinessProfileService(self.db).get_profile()
        shop_name = profile["business_name"]

        conn = self.db.connect()
        try:
            tx_rows = conn.execute(
                """
                SELECT id, receipt_id, tx_type, signed_amount_paise, business_date, created_at, reason, method, reference
                FROM transactions
                WHERE customer_id = ? AND business_date = ?
                ORDER BY created_at ASC, rowid ASC
                """,
                (customer_id, b_date),
            ).fetchall()

            daily_transactions: list[dict[str, Any]] = []
            work_rows: list[dict[str, Any]] = []
            payment_rows: list[dict[str, Any]] = []
            add_amount_paise = 0
            minus_amount_paise = 0

            for tr in tx_rows:
                td = dict(tr)
                amt = int(td["signed_amount_paise"])
                if td["tx_type"] == "work":
                    lines_q = conn.execute(
                        """
                        SELECT service_snapshot, quantity, rate_paise, line_total_paise
                        FROM work_lines
                        WHERE transaction_id = ?
                        ORDER BY rowid ASC
                        """,
                        (td["id"],),
                    ).fetchall()
                    td["lines"] = [dict(lr) for lr in lines_q]
                    work_rows.extend(td["lines"])
                elif td["tx_type"] == "payment":
                    td["lines"] = []
                    payment_rows.append(
                        {
                            "receipt_id": td["receipt_id"],
                            "amount_paise": -amt,
                            "method": td["method"],
                            "reference": td["reference"],
                        }
                    )
                else:
                    td["lines"] = []
                    if amt > 0:
                        add_amount_paise += amt
                    elif amt < 0:
                        minus_amount_paise += abs(amt)
                daily_transactions.append(td)
        finally:
            conn.close()

        prev_due = int(summary["previous_due_paise"])
        today_work = int(summary["today_work_paise"])
        today_payments = int(summary["today_payments_paise"])
        total_payable = prev_due + today_work + add_amount_paise - minus_amount_paise
        closing = int(summary["closing_balance_paise"])
        if total_payable - today_payments != closing:
            raise RuntimeError("Statement reconciliation mismatch against saved ledger.")
        if closing > 0:
            final_line = f"*Pending Balance: {format_inr2(closing)}*"
        elif closing < 0:
            final_line = f"*Advance Balance: {format_inr2(abs(closing))}*"
        else:
            final_line = f"*Final Balance: {format_inr2(0)} (Settled)*"

        adj_rows = [t for t in daily_transactions if t["tx_type"] in ("adjustment", "reversal")]
        adj_text_lines: list[str] = []
        for ar in adj_rows:
            amt = int(ar["signed_amount_paise"])
            reason = str(ar.get("reason") or "").strip() or ("Reversal" if ar["tx_type"] == "reversal" else "-")
            tag = "Add Amount" if amt >= 0 else "Deduction"
            adj_text_lines.append(f"- {tag} ({reason}): {format_inr2(amt)}")

        lines: list[str] = [
            *([f"*{shop_name}*"] if shop_name else []),
            f"Customer: {cust['name']}",
            f"Date: {b_date}",
            "",
        ]

        if template == "quick_reminder":
            lines.extend([
                f"Previous Due: {format_inr2(summary['previous_due_paise'])}",
                f"Work Total: {format_inr2(summary['today_work_paise'])}",
                *adj_text_lines,
                f"Received: {format_inr2(summary['today_payments_paise'])}",
                final_line,
                "",
                "Please clear the pending balance at your convenience.",
                "Thank you!",
            ])
        elif template == "detailed_statement":
            if work_rows:
                lines.append("*Work Details:*")
                for wr in work_rows:
                    lines.append(
                        f"- {wr['service_snapshot']}: {wr['quantity']} x {format_inr2(int(wr['rate_paise']))} = {format_inr2(int(wr['line_total_paise']))}"
                    )
                lines.append("")
            else:
                lines.append("No new work recorded on this date.")
                lines.append("")
            if adj_text_lines:
                lines.append("*Additions / Deductions:*")
                lines.extend(adj_text_lines)
                lines.append("")
            if payment_rows:
                lines.append("*Payments Received:*")
                for pr in payment_rows:
                    m = str(pr["method"] or "").upper()
                    ref = f" ({pr['reference']})" if pr["reference"] else ""
                    lines.append(f"- {m}{ref}: {format_inr2(int(pr['amount_paise']))}")
                lines.append("")
            lines.extend([
                f"Previous Due: {format_inr2(prev_due)}",
                f"Today's Work: {format_inr2(today_work)}",
                f"Additional Amount: {format_inr2(add_amount_paise)}",
                f"Deductions: {format_inr2(-minus_amount_paise)}",
                f"Total Payable: {format_inr2(total_payable)}",
                f"Payment Received: {format_inr2(-today_payments)}",
                final_line,
                "",
                "Thank you for your business!",
            ])
        else:  # payment_receipt
            lines.append("*Payment Receipt*")
            if payment_rows:
                for pr in payment_rows:
                    m = str(pr["method"] or "").upper()
                    ref = f" ({pr['reference']})" if pr["reference"] else ""
                    lines.append(f"- {pr['receipt_id']}: {format_inr2(int(pr['amount_paise']))} via {m}{ref}")
                lines.append("")
            lines.extend([
                f"Previous Due: {format_inr2(summary['previous_due_paise'])}",
                f"Work Total: {format_inr2(summary['today_work_paise'])}",
                *adj_text_lines,
                f"Received: {format_inr2(summary['today_payments_paise'])}",
                final_line,
                "",
                "Thank you for your payment!",
            ])

        message = "\n".join(lines)
        snapshot_id = _snapshot_id(customer_id, b_date, prev_due, closing, daily_transactions)
        digits = validate_whatsapp_recipient(cust["phone_normalized"])
        uris = build_whatsapp_uris(digits, message)
        desktop_installed = bool(self._detect_desktop())

        return {
            "customer_id": customer_id,
            "customer_name": cust["name"],
            "phone_digits": digits,
            "phone_display": format_phone_display(digits),
            "business_date": b_date,
            "template": template,
            "message": message,
            "desktop_uri": uris["desktop_uri"],
            "browser_url": uris["browser_url"],
            "desktop_installed": desktop_installed,
            "auto_send": False,
            "delivery_status": "preview_only",
            "snapshot_id": snapshot_id,
            "caption": build_share_caption(shop_name, closing),
            "business_profile": profile,
            "statement": {
                "shop_name": shop_name,
                "customer_name": cust["name"],
                "phone_display": format_phone_display(digits),
                "business_date": b_date,
                "previous_due_paise": prev_due,
                "today_work_paise": today_work,
                "add_amount_paise": add_amount_paise,
                "minus_amount_paise": minus_amount_paise,
                "total_payable_paise": total_payable,
                "today_payments_paise": today_payments,
                "today_adjustments_paise": int(summary["today_adjustments_paise"]),
                "closing_balance_paise": closing,
                "reconciled": True,
                "transactions": daily_transactions,
                "work_lines": work_rows,
                "payments": payment_rows,
            },
        }

    # ------------------------------------------------------------------ share flow
    def _export_dir(self):
        from .db import default_data_dir

        export_dir = (
            self.db.db_path.parent / "whatsapp_exports"
            if str(self.db.db_path) != ":memory:"
            else default_data_dir() / "whatsapp_exports"
        )
        export_dir.mkdir(parents=True, exist_ok=True)
        return export_dir

    @staticmethod
    def _resolve_share_mode(share_mode: str | None, image_only: bool, image_base64: str | None) -> str:
        valid_modes = ("send_all", "colour_photo", "statement_pdf", "text_message", "photo_text", "photo_only", "text_only")
        if image_only:
            return "colour_photo"
        if share_mode in valid_modes:
            return {"photo_text": "send_all", "photo_only": "colour_photo", "text_only": "text_message"}.get(share_mode, share_mode)
        if share_mode is None and image_base64:
            return "send_all"
        return "text_message"

    @staticmethod
    def _items_for_mode(effective_mode: str) -> list[str]:
        return {
            "send_all": ["photo", "pdf"],
            "colour_photo": ["photo"],
            "statement_pdf": ["pdf"],
            "text_message": ["text"],
        }[effective_mode]

    def _write_png(self, preview: dict[str, Any], image_base64: str | None) -> str:
        import base64

        if not image_base64:
            raise ValueError("Colour statement image was not provided. Wait for the preview to finish and try again.")
        try:
            png_bytes = base64.b64decode(image_base64.split(",", 1)[-1], validate=False)
        except Exception as exc:  # noqa: BLE001
            raise ValueError(f"Colour statement image could not be decoded ({exc}).") from exc
        if not png_bytes.startswith(PNG_MAGIC):
            raise ValueError("Colour statement image is not a valid PNG.")
        p_img = self._export_dir() / f"statement_{self._safe_name(preview)}_{preview['business_date']}.png"
        p_img.write_bytes(png_bytes)
        return str(p_img)

    def _write_pdf(self, preview: dict[str, Any]) -> str:
        from .pdf_statement import generate_statement_pdf
        from .reports import ReportService

        b_date = preview["business_date"]
        stmt_data = ReportService(self.db).get_customer_statement_data(preview["customer_id"], b_date, b_date)
        if int(stmt_data["closing_balance_paise"]) != int(preview["statement"]["closing_balance_paise"]):
            raise RuntimeError("PDF statement does not reconcile with the WhatsApp statement snapshot.")
        p_pdf = self._export_dir() / f"statement_{self._safe_name(preview)}_{b_date}.pdf"
        p_pdf.write_bytes(generate_statement_pdf(stmt_data))
        return str(p_pdf)

    @staticmethod
    def _safe_name(preview: dict[str, Any]) -> str:
        return re.sub(r"[^a-zA-Z0-9_-]+", "_", preview["customer_name"]).strip("_") or "customer"

    @staticmethod
    def _paste_instruction(item: str, file_path: str | None) -> str:
        name = os.path.basename(file_path) if file_path else ""
        if item == "photo":
            return (
                "Colour photo is ready. In the opened WhatsApp chat (check it is the correct customer) press Ctrl+V: "
                "the photo preview opens with the short caption. Check it, then press Send yourself. "
                f"If no preview appears, use Open File Folder and drag {name} into the chat."
            )
        if item == "pdf":
            return (
                f"PDF {name} is ready. In the opened WhatsApp chat (check it is the correct customer) press Ctrl+V: "
                "the PDF preview opens (with the short caption if it is still in the message box). Check it, then press Send yourself. "
                "If no preview appears, use Open File Folder and drag the PDF into the chat "
                "(or WhatsApp Attach > Document and choose the file)."
            )
        return "Statement text has been placed in the WhatsApp message box. Check the chat and text, then press Send yourself."

    def _check_snapshot(self, preview: dict[str, Any], snapshot_id: str | None) -> dict[str, Any] | None:
        if snapshot_id and snapshot_id != preview["snapshot_id"]:
            return {
                "launched": False,
                "staged": False,
                "channel": "snapshot_changed",
                "delivery_status": "not_sent_snapshot_changed",
                "notice": "Ledger changed after this preview was built. Close and reopen WhatsApp preview so photo, PDF and text match.",
            }
        return None

    def _copy_item_to_clipboard(self, item: str, file_path: str) -> bool:
        from pathlib import Path

        if item == "photo":
            return bool(self._copy_image(Path(file_path).read_bytes()))
        return bool(self._copy_files([file_path]))

    def launch_handoff(
        self,
        customer_id: str,
        message: str | None = None,
        use_browser_fallback: bool = False,
        business_date: str | None = None,
        mode: str = "quick_reminder",
        share_mode: str | None = None,
        image_only: bool = False,
        image_base64: str | None = None,
        confirm_overwrite_draft: bool = True,
        snapshot_id: str | None = None,
        actor: str = "owner",
    ) -> dict[str, Any]:
        """Open the customer's WhatsApp chat and stage ONLY the first item. Never auto-sends or auto-pastes.

        Attachment modes (send_all / colour_photo / statement_pdf) open the chat WITHOUT text so an
        existing unsent draft is never overwritten. Each further item is staged by the owner with
        stage_item(), so the clipboard is only replaced right before its intended paste.
        """
        effective_mode = self._resolve_share_mode(share_mode, image_only, image_base64)
        items = self._items_for_mode(effective_mode)
        preview_mode = "detailed_statement" if effective_mode == "send_all" else mode
        preview = self.build_preview(customer_id, business_date=business_date, mode=preview_mode)
        bad = self._check_snapshot(preview, snapshot_id)
        if bad:
            return bad
        if not preview["business_profile"]["configured"]:
            return {
                "launched": False,
                "channel": "business_profile_missing",
                "share_mode": effective_mode,
                "delivery_status": "not_sent_business_profile_missing",
                "notice": "Set your Business Name in Settings > Business Profile before sharing with customers.",
            }
        export_dir = self._export_dir()
        cleanup_old_exports(export_dir)

        base: dict[str, Any] = {
            "share_mode": effective_mode,
            "snapshot_id": preview["snapshot_id"],
            "browser_url": preview["browser_url"],
            "clipboard_image_copied": False,
            "clipboard_files_copied": False,
            "attachments_confirmed": False,
        }

        # 1. Prepare every selected file from the same snapshot first (fail before opening anything).
        files: dict[str, str] = {}
        try:
            if "photo" in items:
                files["photo"] = self._write_png(preview, image_base64)
            if "pdf" in items:
                files["pdf"] = self._write_pdf(preview)
        except Exception as exc:  # noqa: BLE001
            missing = "photo" if "photo" in items and "photo" not in files else "pdf"
            return {
                **base,
                "launched": False,
                "channel": "missing_attachment" if missing == "photo" and not image_base64 else "attachment_error",
                "desktop_installed": bool(self._detect_desktop()),
                "copy_fallback_recommended": True,
                "saved_files": list(files.values()),
                "message": "",
                "delivery_status": f"not_sent_{missing}_error",
                "notice": f"Could not prepare {('colour photo' if missing == 'photo' else 'PDF statement')}: {exc}",
            }
        saved_files = [files[i] for i in ("photo", "pdf") if i in files]

        text_message = ""
        if "text" in items:
            text_message = message if (message and message.strip()) else preview["message"]

        # 2. Text-only: open chat with text (needs explicit draft-overwrite confirmation).
        if effective_mode == "text_message":
            if not confirm_overwrite_draft:
                return {
                    **base,
                    "launched": False,
                    "channel": "confirmation_required",
                    "needs_confirmation": True,
                    "desktop_installed": bool(self._detect_desktop()),
                    "saved_files": saved_files,
                    "message": "",
                    "delivery_status": "not_sent_confirmation_required",
                    "notice": "Please confirm replacing any existing unsent WhatsApp draft before opening with text.",
                }
            uris = build_whatsapp_uris(preview["phone_digits"], text_message)
        elif confirm_overwrite_draft:
            # Supported deep link: the short caption goes into the verified customer chat; WhatsApp moves it
            # into the attachment caption when the owner pastes (Ctrl+V). Details stay in the statement.
            uris = build_whatsapp_uris(preview["phone_digits"], preview["caption"])
        else:
            uris = build_whatsapp_uris(preview["phone_digits"], message=None)
        base["browser_url"] = uris["browser_url"]
        base["caption"] = preview["caption"] if (effective_mode != "text_message" and confirm_overwrite_draft) else ""

        desktop_installed = bool(self._detect_desktop())
        if not use_browser_fallback and not desktop_installed:
            self._audit(customer_id, actor, "whatsapp_desktop_missing", {"phone_digits": preview["phone_digits"], "share_mode": effective_mode})
            return {
                **base,
                "launched": False,
                "channel": "unavailable",
                "desktop_installed": False,
                "copy_fallback_recommended": True,
                "saved_files": saved_files,
                "message": text_message,
                "delivery_status": "not_sent_desktop_missing",
                "notice": f"WhatsApp Desktop not installed. Files saved in {export_dir} for Browser Fallback or manual attach.",
            }

        # 3. Stage the FIRST attachment on the clipboard (verified read-back) before opening the chat.
        first = items[0]
        steps = []
        if first in files:
            ok = self._copy_item_to_clipboard(first, files[first])
            if not ok:
                return {
                    **base,
                    "launched": False,
                    "channel": "clipboard_error",
                    "desktop_installed": desktop_installed,
                    "copy_fallback_recommended": True,
                    "saved_files": saved_files,
                    "message": "",
                    "delivery_status": "not_sent_clipboard_failed",
                    "notice": f"Could not put the {first} on the Windows clipboard. Use Open File Folder and drag {os.path.basename(files[first])} into the chat.",
                }
            base["clipboard_image_copied"] = first == "photo"
            base["clipboard_files_copied"] = first == "pdf"
        for idx, item in enumerate(items):
            if idx == 0:
                status = "in_composer_pending_owner_review" if item == "text" else "on_clipboard_pending_owner_paste"
            else:
                status = "prepared_waiting_for_owner"
            steps.append({"item": item, "file": files.get(item), "status": status, "confirmed": False})

        # 4. Open the chat (desktop, or explicit browser fallback). No auto-paste, no auto-send.
        target = uris["browser_url"] if use_browser_fallback else uris["desktop_uri"]
        try:
            self._launch_uri(target)
        except Exception as exc:  # noqa: BLE001
            self._audit(customer_id, actor, "whatsapp_desktop_launch_failed", {"error": str(exc)})
            return {
                **base,
                "launched": False,
                "channel": "error",
                "desktop_installed": desktop_installed,
                "copy_fallback_recommended": True,
                "saved_files": saved_files,
                "message": text_message,
                "delivery_status": "not_sent_launch_failed",
                "notice": f"Could not open WhatsApp ({exc}). Use Open File Folder or Browser Fallback.",
            }
        channel = "browser" if use_browser_fallback else "desktop"
        self._audit(
            customer_id,
            actor,
            "whatsapp_browser_fallback_opened" if use_browser_fallback else "whatsapp_desktop_opened",
            {"phone_digits": preview["phone_digits"], "share_mode": effective_mode, "saved_files": saved_files, "staged_first": first},
        )
        notice = self._paste_instruction(first, files.get(first))
        if len(items) > 1:
            notice += " Then come back here and click the next step."
        return {
            **base,
            "launched": True,
            "channel": channel,
            "desktop_installed": desktop_installed,
            "copy_fallback_recommended": False,
            "saved_files": saved_files,
            "files": files,
            "steps": steps,
            "message": text_message if effective_mode == "text_message" else "",
            "text_pending": text_message if effective_mode == "send_all" else "",
            "delivery_status": "chat_opened_pending_user_send",
            "notice": notice,
        }

    def stage_item(
        self,
        customer_id: str,
        item: str,
        business_date: str | None = None,
        snapshot_id: str | None = None,
        image_base64: str | None = None,
        message: str | None = None,
        confirm_overwrite_draft: bool = True,
        use_browser_fallback: bool = False,
        actor: str = "owner",
    ) -> dict[str, Any]:
        """Owner-triggered next step: put ONE item (photo / pdf / text) into WhatsApp's reach.

        photo/pdf -> verified clipboard only (owner pastes with Ctrl+V into the checked chat).
        text      -> reopens the same customer chat with the text in the message box.
        """
        if item not in SHARE_ITEMS:
            raise ValueError("item must be photo, pdf or text.")
        preview = self.build_preview(customer_id, business_date=business_date, mode="detailed_statement")
        bad = self._check_snapshot(preview, snapshot_id)
        if bad:
            return bad
        if item in ("photo", "pdf"):
            try:
                path = self._write_png(preview, image_base64) if item == "photo" else self._write_pdf(preview)
            except Exception as exc:  # noqa: BLE001
                return {"staged": False, "item": item, "channel": "attachment_error", "notice": f"Could not prepare {item}: {exc}"}
            if not self._copy_item_to_clipboard(item, path):
                return {
                    "staged": False,
                    "item": item,
                    "file": path,
                    "channel": "clipboard_error",
                    "notice": f"Could not put the {item} on the clipboard. Use Open File Folder and drag {os.path.basename(path)} into the chat.",
                }
            self._audit(customer_id, actor, "whatsapp_item_staged", {"item": item, "file": path})
            return {
                "staged": True,
                "item": item,
                "file": path,
                "status": "on_clipboard_pending_owner_paste",
                "attachments_confirmed": False,
                "notice": self._paste_instruction(item, path),
            }
        # text
        if not confirm_overwrite_draft:
            return {
                "staged": False,
                "item": "text",
                "channel": "confirmation_required",
                "needs_confirmation": True,
                "notice": "Please confirm replacing any existing unsent WhatsApp draft before placing text.",
            }
        text_message = message if (message and message.strip()) else preview["message"]
        uris = build_whatsapp_uris(preview["phone_digits"], text_message)
        if not use_browser_fallback and not self._detect_desktop():
            return {"staged": False, "item": "text", "channel": "unavailable", "browser_url": uris["browser_url"], "notice": "WhatsApp Desktop not installed. Use Copy Text or Browser Fallback."}
        try:
            self._launch_uri(uris["browser_url"] if use_browser_fallback else uris["desktop_uri"])
        except Exception as exc:  # noqa: BLE001
            return {"staged": False, "item": "text", "channel": "error", "notice": f"Could not open WhatsApp ({exc}). Use Copy Text."}
        self._audit(customer_id, actor, "whatsapp_item_staged", {"item": "text"})
        return {
            "staged": True,
            "item": "text",
            "status": "in_composer_pending_owner_review",
            "message": text_message,
            "notice": self._paste_instruction("text", None),
        }

    def confirm_item(self, customer_id: str, item: str, seen: bool, actor: str = "owner") -> dict[str, Any]:
        """Record the owner's own visual confirmation (or failure) of a WhatsApp preview. Never 'delivered'."""
        if item not in SHARE_ITEMS:
            raise ValueError("item must be photo, pdf or text.")
        action = "whatsapp_preview_owner_confirmed" if seen else "whatsapp_preview_owner_not_seen"
        self._audit(customer_id, actor, action, {"item": item})
        return {"item": item, "owner_confirmed_preview": bool(seen), "delivery_status": "pending_owner_send"}

    def record_copy_fallback(self, customer_id: str, actor: str = "owner") -> dict[str, Any]:
        self._audit(customer_id, actor, "whatsapp_message_copied", {})
        return {"copied": True, "delivery_status": "copied_to_clipboard_not_sent"}

    def _audit(self, customer_id: str, actor: str, action: str, details: dict[str, Any]) -> None:
        with self.db.transaction() as conn:
            self.db.write_audit(conn, actor, action, "customers", customer_id, details)
