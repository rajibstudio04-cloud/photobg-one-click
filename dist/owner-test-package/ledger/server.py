"""Localhost-only HTTP API and static UI server for Smart Customer Ledger."""

from __future__ import annotations

import json
import mimetypes
import urllib.parse
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from .accounting import AccountingService, validate_business_date
from .backup import BackupService
from .customers import CustomerService, DuplicateCustomerError
from .db import LedgerDB, today_local
from .pdf_statement import generate_statement_html, generate_statement_pdf
from .reminders import EveningReminderService
from .reports import ReportService
from .security import AccessController, AuthorizationError
from .services import ServiceRateMaster
from .business_profile import BusinessProfileService
from .whatsapp import WhatsAppHandoffService

UI_DIR = Path(__file__).resolve().parent / "ui"


class LedgerAppContext:
    """Shared service container bound to a LedgerDB instance."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        self.db = LedgerDB(db_path)
        self.customers = CustomerService(self.db)
        self.services = ServiceRateMaster(self.db)
        self.acct = AccountingService(self.db)
        self.profile = BusinessProfileService(self.db)
        self.whatsapp = WhatsAppHandoffService(self.db)
        self.reminders = EveningReminderService(self.db)
        self.reports = ReportService(self.db)
        self.backup = BackupService(self.db)
        self.access = AccessController(self.db)


def make_handler(ctx: LedgerAppContext):
    class LedgerHandler(BaseHTTPRequestHandler):
        server_version = "SmartCustomerLedger/1.0"

        def log_message(self, format: str, *args: Any) -> None:
            # Suppress noisy stdout request logs in desktop mode
            return

        def _send_json(self, payload: Any, status: int = 200) -> None:
            raw = json.dumps(payload, ensure_ascii=True).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(raw)

        def _send_bytes(self, data: bytes, content_type: str, status: int = 200, filename: str | None = None) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            if filename:
                self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.end_headers()
            self.wfile.write(data)

        def _read_json(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0") or "0")
            if length <= 0:
                return {}
            if length > 2_000_000:
                raise ValueError("Request body too large.")
            raw = self.rfile.read(length)
            data = json.loads(raw.decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError("JSON object expected.")
            return data

        def _handle_error(self, exc: Exception) -> None:
            if isinstance(exc, DuplicateCustomerError):
                self._send_json({"error": str(exc), "duplicates": exc.duplicates}, HTTPStatus.CONFLICT)
            elif isinstance(exc, AuthorizationError):
                self._send_json({"error": str(exc)}, HTTPStatus.FORBIDDEN)
            elif isinstance(exc, KeyError):
                self._send_json({"error": str(exc).strip("'")}, HTTPStatus.NOT_FOUND)
            elif isinstance(exc, (ValueError, TypeError)):
                self._send_json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            elif isinstance(exc, FileNotFoundError):
                self._send_json({"error": str(exc)}, HTTPStatus.NOT_FOUND)
            else:
                self._send_json({"error": f"Internal error: {exc}"}, HTTPStatus.INTERNAL_SERVER_ERROR)

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path
            qs = urllib.parse.parse_qs(parsed.query)

            def q1(name: str, default: str = "") -> str:
                vals = qs.get(name)
                return vals[0] if vals else default

            try:
                if path == "/api/health":
                    self._send_json({"ok": True, "schema_version": ctx.db.get_schema_version()})
                    return
                if path == "/api/home":
                    selected_date = validate_business_date(q1("date") or None)
                    daily = ctx.reports.get_daily_report(selected_date, selected_date)
                    rem = ctx.reminders.get_status()
                    self._send_json(
                        {
                            "daily": daily,
                            "selected_date": selected_date,
                            "today_date": today_local(),
                            "reminder": {
                                "due_now": rem["due_now"],
                                "outstanding_count": rem["outstanding_count"],
                                "total_outstanding_paise": rem["total_outstanding_paise"],
                                "reminder_time": rem["reminder_time"],
                                "enabled": rem["enabled"],
                            },
                            "shop_name": ctx.profile.business_name(),
                            "business_profile": ctx.profile.get_profile(),
                            "last_autosave_at": ctx.db.get_setting("last_autosave_at", ""),
                            "pin_configured": ctx.access.is_pin_configured(),
                        }
                    )
                    return
                if path == "/api/customers":
                    items = ctx.customers.search_customers(
                        query=q1("q"),
                        include_archived=q1("include_archived") == "true",
                        only_outstanding=q1("only_outstanding") == "true",
                        limit=int(q1("limit", "100")),
                        offset=int(q1("offset", "0")),
                    )
                    self._send_json({"items": items})
                    return
                if path.startswith("/api/customers/") and path.endswith("/summary"):
                    cid = path.split("/")[3]
                    self._send_json(ctx.acct.get_customer_summary(cid, q1("date") or None))
                    return
                if path == "/api/services":
                    self._send_json({"items": ctx.services.list_services(include_inactive=q1("include_inactive") == "true")})
                    return
                if path == "/api/history":
                    self._send_json(
                        ctx.reports.get_history(
                            customer_id=q1("customer_id") or None,
                            start_date=q1("start_date") or None,
                            end_date=q1("end_date") or None,
                            tx_type=q1("tx_type") or None,
                            query=q1("q") or None,
                            limit=int(q1("limit", "50")),
                            offset=int(q1("offset", "0")),
                        )
                    )
                    return
                if path == "/api/reports/daily":
                    self._send_json(ctx.reports.get_daily_report(q1("start_date") or None, q1("end_date") or None))
                    return
                if path.startswith("/api/statements/") and path.endswith("/json"):
                    cid = path.split("/")[3]
                    stmt = ctx.reports.get_customer_statement_data(cid, q1("start_date") or None, q1("end_date") or None)
                    self._send_json(stmt)
                    return
                if path.startswith("/api/statements/") and path.endswith("/pdf"):
                    cid = path.split("/")[3]
                    stmt = ctx.reports.get_customer_statement_data(cid, q1("start_date") or None, q1("end_date") or None)
                    pdf = generate_statement_pdf(stmt)
                    self._send_bytes(pdf, "application/pdf", filename=f"statement_{cid[:8]}.pdf")
                    return
                if path.startswith("/api/statements/") and path.endswith("/html"):
                    cid = path.split("/")[3]
                    stmt = ctx.reports.get_customer_statement_data(cid, q1("start_date") or None, q1("end_date") or None)
                    html_doc = generate_statement_html(stmt)
                    self._send_bytes(html_doc.encode("utf-8"), "text/html; charset=utf-8")
                    return
                if path.startswith("/api/whatsapp/preview/"):
                    cid = path.split("/")[4]
                    self._send_json(
                        ctx.whatsapp.build_preview(
                            cid,
                            business_date=q1("date") or None,
                            mode=q1("template") or q1("mode", "quick_reminder"),
                        )
                    )
                    return
                if path == "/api/reminders/status":
                    self._send_json(ctx.reminders.get_status())
                    return
                if path == "/api/backups":
                    self._send_json(
                        {
                            "backup_dir": str(ctx.backup.get_backup_dir()),
                            "items": ctx.backup.list_backups(),
                        }
                    )
                    return
                if path == "/api/settings":
                    s = ctx.db.get_all_settings()
                    s.pop("operator_pin_hash", None)
                    s["pin_configured"] = "true" if ctx.access.is_pin_configured() else "false"
                    s["business_profile"] = ctx.profile.get_profile()
                    self._send_json(s)
                    return
                if path == "/api/security/audit":
                    self._send_json({"items": ctx.access.list_audit_log(limit=int(q1("limit", "100")))})
                    return
                if path == "/api/security/audit-integrity":
                    self._send_json(ctx.acct.audit_ledger_integrity())
                    return

                # Static UI files
                self._serve_static(path)
            except Exception as exc:
                self._handle_error(exc)

        def do_POST(self) -> None:
            path = urllib.parse.urlparse(self.path).path
            try:
                body = self._read_json()

                if path == "/api/customers":
                    res = ctx.customers.create_customer(
                        name=str(body.get("name", "")),
                        phone=str(body.get("phone", "")),
                        opening_balance_paise=int(body.get("opening_balance_paise", 0)),
                        shared_customer_id=body.get("shared_customer_id"),
                        allow_duplicate=bool(body.get("allow_duplicate", False)),
                    )
                    self._send_json(res, HTTPStatus.CREATED)
                    return
                if path.startswith("/api/customers/") and path.endswith("/archive"):
                    cid = path.split("/")[3]
                    res = ctx.customers.set_archived(cid, bool(body.get("archived", True)))
                    self._send_json(res)
                    return
                if path == "/api/services":
                    res = ctx.services.create_service(str(body.get("label", "")), int(body.get("rate_paise", 0)))
                    self._send_json(res, HTTPStatus.CREATED)
                    return
                if path == "/api/work":
                    b_date = validate_business_date(body.get("business_date"))
                    actor = "owner"
                    if b_date != today_local():
                        actor = ctx.access.require_authorized(str(body.get("pin", "")), action="backdated_work")
                    res = ctx.acct.record_work(
                        customer_id=str(body.get("customer_id", "")),
                        lines=list(body.get("lines") or []),
                        business_date=b_date,
                        idempotency_key=body.get("idempotency_key"),
                        note=body.get("note"),
                        actor=actor,
                    )
                    self._send_json(res, HTTPStatus.CREATED)
                    return
                if path == "/api/payments":
                    b_date = validate_business_date(body.get("business_date"))
                    actor = "owner"
                    if b_date != today_local():
                        actor = ctx.access.require_authorized(str(body.get("pin", "")), action="backdated_payment")
                    res = ctx.acct.record_payment(
                        customer_id=str(body.get("customer_id", "")),
                        amount_paise=int(body.get("amount_paise", 0)),
                        method=str(body.get("method", "")),
                        business_date=b_date,
                        reference=body.get("reference"),
                        idempotency_key=body.get("idempotency_key"),
                        actor=actor,
                    )
                    self._send_json(res, HTTPStatus.CREATED)
                    return
                if path == "/api/adjustments":
                    actor = ctx.access.require_authorized(str(body.get("pin", "")), action="adjustment")
                    res = ctx.acct.record_adjustment(
                        customer_id=str(body.get("customer_id", "")),
                        signed_amount_paise=int(body.get("signed_amount_paise", 0)),
                        reason=str(body.get("reason", "")),
                        business_date=body.get("business_date"),
                        idempotency_key=body.get("idempotency_key"),
                        actor=actor,
                    )
                    self._send_json(res, HTTPStatus.CREATED)
                    return
                if path.startswith("/api/transactions/") and path.endswith("/reverse"):
                    tx_id = path.split("/")[3]
                    actor = ctx.access.require_authorized(str(body.get("pin", "")), action="reverse_transaction")
                    res = ctx.acct.reverse_transaction(
                        transaction_id=tx_id,
                        reason=str(body.get("reason", "")),
                        idempotency_key=body.get("idempotency_key"),
                        actor=actor,
                    )
                    self._send_json(res, HTTPStatus.CREATED)
                    return
                if path.startswith("/api/whatsapp/launch/"):
                    cid = path.split("/")[4]
                    res = ctx.whatsapp.launch_handoff(
                        cid,
                        message=body.get("message"),
                        use_browser_fallback=bool(body.get("use_browser_fallback", False)),
                        business_date=body.get("business_date"),
                        mode=str(body.get("template") or body.get("mode") or "quick_reminder"),
                        share_mode=str(body.get("share_mode") or ("photo_only" if body.get("image_only") else "text_only")),
                        image_only=bool(body.get("image_only", False)),
                        image_base64=body.get("image_base64"),
                        confirm_overwrite_draft=bool(body.get("confirm_overwrite_draft", True)),
                        snapshot_id=body.get("snapshot_id") or None,
                    )
                    self._send_json(res)
                    return
                if path.startswith("/api/whatsapp/stage/"):
                    cid = path.split("/")[4]
                    self._send_json(
                        ctx.whatsapp.stage_item(
                            cid,
                            str(body.get("item", "")),
                            business_date=body.get("business_date"),
                            snapshot_id=body.get("snapshot_id") or None,
                            image_base64=body.get("image_base64"),
                            message=body.get("message"),
                            confirm_overwrite_draft=bool(body.get("confirm_overwrite_draft", True)),
                            use_browser_fallback=bool(body.get("use_browser_fallback", False)),
                        )
                    )
                    return
                if path.startswith("/api/whatsapp/confirm/"):
                    cid = path.split("/")[4]
                    self._send_json(ctx.whatsapp.confirm_item(cid, str(body.get("item", "")), bool(body.get("seen", False))))
                    return
                if path == "/api/whatsapp/open-folder":
                    from .whatsapp import open_export_folder

                    export_dir = ctx.whatsapp._export_dir().resolve()
                    req_file = body.get("file_path")
                    safe_file = None
                    if req_file:
                        try:
                            cand = Path(str(req_file)).resolve()
                            if cand.parent == export_dir:
                                safe_file = str(cand)
                        except OSError:
                            safe_file = None
                    opened = open_export_folder(file_path=safe_file, export_dir=str(export_dir))
                    self._send_json({"opened": opened})
                    return
                if path.startswith("/api/whatsapp/copied/"):
                    cid = path.split("/")[4]
                    self._send_json(ctx.whatsapp.record_copy_fallback(cid))
                    return
                if path == "/api/reminders/configure":
                    self._send_json(
                        ctx.reminders.configure(
                            str(body.get("reminder_time", "20:30")),
                            enabled=bool(body.get("enabled", True)),
                        )
                    )
                    return
                if path == "/api/reminders/dismiss":
                    self._send_json(ctx.reminders.dismiss_today())
                    return
                if path == "/api/reminders/snooze":
                    self._send_json(ctx.reminders.snooze(int(body.get("minutes", 30))))
                    return
                if path == "/api/backups/create":
                    self._send_json(ctx.backup.create_backup(), HTTPStatus.CREATED)
                    return
                if path == "/api/backups/dir":
                    new_dir = ctx.backup.set_backup_dir(str(body.get("backup_dir", "")))
                    self._send_json({"backup_dir": new_dir})
                    return
                if path == "/api/backups/preview-restore":
                    self._send_json(ctx.backup.preview_restore(str(body.get("path", ""))))
                    return
                if path == "/api/backups/restore":
                    res = ctx.backup.restore_backup(
                        backup_path=str(body.get("path", "")),
                        confirm=bool(body.get("confirm", False)),
                        pin=str(body.get("pin", "")),
                    )
                    self._send_json(res)
                    return
                if path == "/api/settings":
                    if "shop_name" in body or "shop_phone" in body:
                        ctx.profile.update_local(
                            business_name=str(body["shop_name"]) if "shop_name" in body else None,
                            business_phone=str(body["shop_phone"]) if "shop_phone" in body else None,
                        )
                    for k in ("reminder_time", "reminder_enabled"):
                        if k in body:
                            ctx.db.set_setting(k, str(body[k]))
                    self._send_json({"saved": True, "business_profile": ctx.profile.get_profile()})
                    return
                if path == "/api/security/pin":
                    new_pin = str(body.get("new_pin", ""))
                    current_pin = str(body.get("current_pin", ""))
                    if new_pin.strip():
                        ctx.access.set_pin(new_pin, current_pin=current_pin)
                    else:
                        ctx.access.clear_pin(current_pin=current_pin)
                    self._send_json({"pin_configured": ctx.access.is_pin_configured()})
                    return

                self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
            except Exception as exc:
                self._handle_error(exc)

        def do_PUT(self) -> None:
            path = urllib.parse.urlparse(self.path).path
            try:
                body = self._read_json()
                if path.startswith("/api/customers/"):
                    cid = path.split("/")[3]
                    res = ctx.customers.update_customer(
                        cid,
                        name=body.get("name"),
                        phone=body.get("phone"),
                        allow_duplicate=bool(body.get("allow_duplicate", False)),
                    )
                    self._send_json(res)
                    return
                if path.startswith("/api/services/"):
                    sid = path.split("/")[3]
                    res = ctx.services.update_service(
                        sid,
                        label=body.get("label"),
                        rate_paise=int(body["rate_paise"]) if "rate_paise" in body and body["rate_paise"] is not None else None,
                        active=body.get("active"),
                    )
                    self._send_json(res)
                    return
                self._send_json({"error": "Not found"}, HTTPStatus.NOT_FOUND)
            except Exception as exc:
                self._handle_error(exc)

        def _serve_static(self, req_path: str) -> None:
            clean = req_path.lstrip("/") or "index.html"
            target = (UI_DIR / clean).resolve()
            if not str(target).startswith(str(UI_DIR.resolve())) or not target.exists() or not target.is_file():
                target = UI_DIR / "index.html"
            mime, _ = mimetypes.guess_type(str(target))
            if target.suffix == ".js":
                mime = "application/javascript; charset=utf-8"
            elif target.suffix == ".css":
                mime = "text/css; charset=utf-8"
            elif target.suffix == ".html":
                mime = "text/html; charset=utf-8"
            self._send_bytes(target.read_bytes(), mime or "application/octet-stream")

    return LedgerHandler


def create_server(db_path: str | Path | None = None, port: int = 0) -> tuple[ThreadingHTTPServer, LedgerAppContext]:
    ctx = LedgerAppContext(db_path=db_path)
    srv = ThreadingHTTPServer(("127.0.0.1", port), make_handler(ctx))
    return srv, ctx
