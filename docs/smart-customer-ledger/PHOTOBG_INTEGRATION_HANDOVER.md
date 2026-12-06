# PhotoBG Integration Handover — Smart Customer Ledger V1.0

**Plan ID:** PLAN-RZ-PBG-LEDGER-001 V1.0 · **Status:** Local owner approved · **Integration:** NOT STARTED (LOCKED)
**Repository:** `rajibstudio04-cloud/photobg-one-click` · **Branch:** `feat/smart-customer-ledger-v1`
**Baseline:** `main` @ `4bed1b9` · **Head:** `1376597` (`137659746c1a97c05be4977e3a17f742409d8b25`) · 21 commits · not pushed
**Locked:** PhotoBG final integration, production, Railway, billing, deployment, live customer release.

## 0. How to read this document

Every item is labelled:

- **VERIFIED** — observed in this branch's source, its 47 automated tests, or real Windows runs on the owner's PC (Windows 10 Pro, Python 3.12.10, WhatsApp Desktop 2.2647.101.0).
- **PROPOSED** — integration work that has **not** been built or tested.
- **UNKNOWN** — depends on PhotoBG source that was **not inspected** during this work. The PhotoBG application source (sidebar, license, session, Business Profile, build command, installer, update system) was not available here. Anything about PhotoBG internals below is a requirement to check, not a fact.

---

## 1. Exact source files required for integration

| Path | Purpose | Required |
| --- | --- | --- |
| `ledger/__init__.py`, `ledger/__main__.py` | Package + CLI launcher (`python -m ledger --port N --db PATH --no-browser`) | Yes |
| `ledger/server.py` | Localhost HTTP API + static UI server (`create_server()`, `LedgerAppContext`) | Yes |
| `ledger/db.py` | SQLite connection, WAL, schema migrations, settings, audit log | Yes |
| `ledger/accounting.py` | Integer-paise accounting: work, payments, adjustments, reversals, idempotency | Yes |
| `ledger/customers.py` | Customer master, phone normalisation, duplicates, archive | Yes |
| `ledger/services.py` | Service rate master | Yes |
| `ledger/reports.py` | History, daily reports, statement data | Yes |
| `ledger/pdf_statement.py` | Pure-Python PDF 1.4 + HTML print statement | Yes |
| `ledger/whatsapp.py` | WhatsApp preview/caption, deep link, Windows clipboard, Explorer fallback | Yes |
| `ledger/business_profile.py` | Single shared Business Profile + external provider hook | Yes |
| `ledger/reminders.py`, `ledger/backup.py`, `ledger/security.py` | Evening reminder, backup/restore, operator PIN + audit | Yes |
| `ledger/ui/index.html`, `app.js`, `styles.css` | App shell, top navigation, lazy module loader | Yes |
| `ledger/ui/modules/*.js` (11 files) | Route modules, loaded on demand | Yes |
| `integration/photobg_adapter.py` | Customer import mapping + `enable_photobg_business_profile()` (inactive) | Yes |
| `integration/photobg_web_route_stub.tsx` | Example PhotoBG-Web route (iframe) — reference only | Optional |
| `integration/ROLLBACK.md`, `ROLLBACK.md` | Rollback | Docs |
| `tests/*.py` (47 tests in 10 files) | Regression suite | Yes (CI) |
| `Launch-Smart-Customer-Ledger.bat` | Standalone owner-test launcher | Standalone only |

No third-party Python packages. No build step for the UI (plain ES modules, no bundler).

## 2. Current architecture and entry points (VERIFIED)

```
Launch-Smart-Customer-Ledger.bat
  └─ python -m ledger --port 48120            (ledger/__main__.py)
       ├─ create_server(db_path, port)        (ledger/server.py)
       │    └─ LedgerAppContext: LedgerDB, CustomerService, ServiceRateMaster, AccountingService,
       │       BusinessProfileService, WhatsAppHandoffService, EveningReminderService,
       │       ReportService, BackupService, AccessController
       ├─ ThreadingHTTPServer on 127.0.0.1 only (offline)
       └─ opens Edge/Chrome --app=http://127.0.0.1:<port>/ (skipped with --no-browser)
UI: ledger/ui/index.html → app.js → dynamic import() of one module per route
API: /api/* JSON (GET/POST), static files with Cache-Control: no-store
```

- Programmatic entry points: `ledger.server.create_server(db_path=None, port=0) -> (server, ctx)`; `ledger.__main__.main(argv)`.
- Main API groups: `/api/health`, `/api/home`, `/api/customers*`, `/api/services*`, `/api/work`, `/api/payments`, `/api/adjustments`, `/api/transactions/<id>/reverse`, `/api/history`, `/api/reports/daily`, `/api/statements/<id>/{json,pdf,html}`, `/api/whatsapp/{preview,launch,stage,confirm,copied,open-folder}`, `/api/reminders/*`, `/api/backups/*`, `/api/settings`, `/api/security/{pin,audit,audit-integrity}`.
- UI routes (top navigation, no left sidebar): Quick Ledger, Home Overview, Customers, Service Rates, History, Reports & PDF, Backup & Restore, Settings.

## 3. Mandatory integration architecture — status per rule

| Rule | Ledger today (VERIFIED) | Integration work (PROPOSED / UNKNOWN) |
| --- | --- | --- |
| ONE MASTER SOURCE | Ledger lives in one package `ledger/` on one branch; `dist/owner-test-package` is a copy for owner testing only | Merge `ledger/` + `integration/` into the PhotoBG master source; delete the `dist/` copy from the integrated build (PROPOSED) |
| ONE UNIVERSAL HELPER | Ledger uses only built-in Windows PowerShell 5.1 for clipboard + Explorer; no helper exe | If PhotoBG already has a universal helper for clipboard/shell actions, route `copy_png_to_windows_clipboard`, `copy_files_to_windows_clipboard`, `open_export_folder` through it via the existing injectable callables in `WhatsAppHandoffService(...)` (PROPOSED; helper existence UNKNOWN) |
| ONE SHARED LEFT SIDEBAR | Ledger has **no** sidebar (UI test asserts this); single-column `.ledger-shell` ready to mount | Add one "Smart Customer Ledger" item to PhotoBG's existing left sidebar (PROPOSED; sidebar code UNKNOWN) |
| Keep Ledger's horizontal top navigation | `.top-nav` with 8 items, Quick Ledger default | Keep unchanged inside the PhotoBG content area |
| ONE BUSINESS PROFILE | `BusinessProfileService`; provider hook `integration.photobg_adapter.enable_photobg_business_profile(loader)`; test-verified override + read-only | Implement `loader()` reading PhotoBG's existing profile and call it once at PhotoBG start-up (PROPOSED; PhotoBG profile storage UNKNOWN) |
| ONE LICENSE SYSTEM | Ledger has no license code. Optional operator PIN (PBKDF2-SHA256, 120k iterations) protects adjustments/reversals/restores | Gate the Ledger sidebar item/route behind PhotoBG's existing license check; do not add a second license (PROPOSED; license API UNKNOWN) |
| ONE BUILD CMD / ONE INSTALLER / ONE UPDATE SYSTEM | Ledger needs no build; ships as source files | Add `ledger/` to PhotoBG's existing build command and single installer; updated by PhotoBG's existing updater. No separate installer, no separate updater (PROPOSED; build/installer tooling UNKNOWN — repo README says it hosts "official installers", v1.0.10 setup referenced in ROLLBACK) |
| Load Ledger only when opened | UI modules lazy-loaded via `import()` (VERIFIED, 8 route modules); server starts only when launched | Start/attach the Ledger only when the sidebar item is clicked (PROPOSED, see §5) |
| No duplicate processes/servers/DBs/engines/runtimes | Standalone today = 1 Python process with its own localhost HTTP server and its own SQLite file | See §5 decision. Ledger keeps its own isolated SQLite file by design (does not touch PhotoBG DBs) |
| Do not modify existing production software | Nothing in production was changed | Integration must happen on a branch with PhotoBG regression tests |

## 4. Existing PhotoBG components that can be reused

**VERIFIED from this repository only:**
- `integration/photobg_adapter.import_photobg_customers()` — maps PhotoBG customer dicts into the ledger without mutating PhotoBG data (test-covered).
- `integration/photobg_web_route_stub.tsx` — example `PhotoBG-Web/app/ledger/page.tsx` that embeds the ledger via iframe and links back to `/studio`. Reference only; **not** wired in.
- Ledger colour theme (`#0b3d91` blue) was designed to match PhotoBG's blue theme.

**UNKNOWN (inspect PhotoBG source first):** left sidebar component, license/session service, Business Profile store, Python runtime (if any) shipped by the PhotoBG installer, local web host/webview used by PhotoBG desktop, build script, installer project, update channel.

## 5. Navigation and route integration requirements (PROPOSED)

1. PhotoBG left sidebar → new item "Smart Customer Ledger" → opens a content view that shows the Ledger UI (top navigation stays inside the Ledger view).
2. Mounting options — choose after inspecting PhotoBG desktop architecture:
   - **A. In-process (preferred if PhotoBG desktop already runs Python):** import `ledger.server.create_server` in PhotoBG's existing Python process on first open; serve on 127.0.0.1 with port 0 (auto). No extra process. Shut down with PhotoBG.
   - **B. On-demand child process (if PhotoBG is not Python):** start `python -m ledger --port 0 --no-browser --db <path>` only when the item is first opened, read the port from stdout (`running at http://127.0.0.1:<port>/`), stop it when PhotoBG exits. One process only while the Ledger is in use. Requires a Python runtime inside the single installer (UNKNOWN whether PhotoBG already ships one — do not add a second runtime if it does).
   - **C. PhotoBG-Web route:** `integration/photobg_web_route_stub.tsx` (iframe to the local Ledger). Only applies where PhotoBG-Web runs on the same machine as the Ledger.
3. Remove the standalone Edge/Chrome `--app` window in integrated mode (`--no-browser`), so the Ledger appears only inside PhotoBG.
4. Port: default 48120 is hard-coded only in the standalone `.bat`; integrated mode should use port 0 (auto) to avoid conflicts.

## 6. Shared Business Profile integration

- **VERIFIED:** One profile for every output (WhatsApp caption/text header, PDF, HTML print, colour statement image, reports, header). Uses existing settings keys `shop_name`/`shop_phone`; no duplicate keys. No business name is hardcoded anywhere in `ledger/` (test-enforced). If unset, sharing is blocked with "Set your Business Name…", statements show a neutral title.
- **VERIFIED:** `register_external_profile_provider(fn)` makes the provider the single source; the Ledger's own field becomes read-only; a failing provider falls back to the local value (tests).
- **PROPOSED:** In PhotoBG start-up: `from integration.photobg_adapter import enable_photobg_business_profile; enable_photobg_business_profile(lambda: {"business_name": <PhotoBG name>, "phone": <PhotoBG phone>})`.
- **Owner note:** a ledger DB created before commit `e7a1afc` may still hold an old default name in `shop_name`; it is shown until the owner edits it or the PhotoBG provider is enabled.

## 7. Shared local customer master — compatibility and mapping

- **VERIFIED:** `customers` table has `shared_customer_id` for linking to a PhotoBG customer id. Import mapping in `import_photobg_customers()`:

| PhotoBG field | Ledger field | Rule |
| --- | --- | --- |
| `name` | `name` | required, 2–100 chars |
| `phone` or `mobile` | `phone_normalized` | normalised to country-code digits (default +91); invalid → skipped |
| `id` or `shared_customer_id` | `shared_customer_id` | stored as link |
| — | `opening_balance_paise` | always 0 on import |

  Never auto-merges or overwrites; duplicates by phone are counted as `skipped_duplicate`.
- **PROPOSED:** decide master direction. Recommended: PhotoBG customer list stays the master for identity; Ledger keeps money data. Sync = read-only import/link (existing adapter) plus a "link existing ledger customer" action if needed. Do **not** write ledger balances into PhotoBG tables.

## 8. SQLite database — location, schema, safe migration

- **VERIFIED location:** `%LOCALAPPDATA%\PhotoBG\SmartCustomerLedger\smart_customer_ledger.db` (override: `--db` or env `SMART_LEDGER_DATA_DIR`). Exports: `<db dir>\whatsapp_exports\` (own `statement_*` files auto-cleaned after 24 h). Backups: configurable `backup_dir`, SHA-256 verified, pre-restore safety copy.
- **VERIFIED schema:** see `database/schema.sql` (tables: `schema_migrations`, `customers`, `services`, `transactions`, `work_lines`, `settings`, `audit_log` + indexes). `schema_migrations` version = 1. WAL mode, foreign keys ON, all money in integer paise.
- **Safe migration strategy (PROPOSED):**
  1. Keep the Ledger DB as its own file — never merge into PhotoBG databases.
  2. Before any upgrade: run the built-in backup (SHA-256 verified) automatically.
  3. Add future changes as `_apply_v2()` … guarded by `schema_migrations`; additive only (new tables/columns with defaults); never drop or rewrite posted transactions.
  4. Run `AccountingService.audit_ledger_integrity()` (read-only, `/api/security/audit-integrity`) before and after migration; refuse to continue on mismatch.
  5. Installer/updater must not delete `%LOCALAPPDATA%\PhotoBG\SmartCustomerLedger\`.

## 9. WhatsApp Desktop integration and clipboard requirements

**VERIFIED on the owner's Windows PC (WhatsApp Desktop 2.2647.101.0):**
- Recipient selection: official deep link `whatsapp://send?phone=<digits>[&text=<caption>]` opened the correct chat every time.
- Colour photo: PNG placed on the clipboard as a native image (CF_DIB via .NET `DataObject.SetImage`, read back before reporting success) → Ctrl+V shows the photo preview.
- PDF: file placed as CF_HDROP **plus** `Preferred DropEffect = Copy` (Explorer-equivalent, read back) → Ctrl+V shows the document preview.
- Caption: deep-link text placed in the message box is moved by WhatsApp into the attachment caption on Ctrl+V. WhatsApp **appends** deep-link text to any unsent text already in that chat (UI says so; can be unticked).
- Open File Folder: `explorer.exe /select,"<path>"` (quoted for paths with spaces) opens the export folder with the file selected.
- Never sends. Never presses Enter. No unofficial APIs, no paid services.

**BLOCKED / not shipped:** automatic attach without Ctrl+V. Windows UI Automation exposes WhatsApp's chat view only as an opaque WebView2 host (`Microsoft.UI.Content.DesktopChildSiteBridge`), so the app cannot verify the open chat or message box before pasting; a timed blind paste did not attach. Owner presses Ctrl+V once.

**Requirements for integration:** Windows 10/11, `powershell.exe` (Windows PowerShell 5.1, STA) available, WhatsApp Desktop (Store) installed; clipboard helper functions are injectable (`WhatsAppHandoffService(clipboard_copier=..., file_clipboard_copier=..., uri_launcher=...)`) so a PhotoBG universal helper can replace PowerShell without changing the flow.

## 10. PDF and colour statement rendering requirements

- **VERIFIED PDF:** `pdf_statement.generate_statement_pdf()` — pure Python, PDF 1.4, A4, Courier core fonts, two-decimal amounts, service rate per line, signed adjustments with description, running balance. Latin-1 only (₹ shown as "Rs" in PDF). HTML print view: `generate_statement_html()`.
- **VERIFIED colour statement:** `ui/modules/whatsapp-statement-image.js` renders on an HTML5 Canvas in the Ledger web view (760 px wide, dynamic height, 7-row summary). Requires a Chromium-class webview with Canvas `toDataURL`. The PNG is posted to `/api/whatsapp/launch|stage`, validated (PNG magic bytes) and saved server-side.
- All three outputs and the text come from one saved, date-filtered snapshot (`snapshot_id` checked on every launch/step; PDF closing balance reconciled).
- Approved designs must remain unchanged during integration.

## 11. License and session integration requirements (PROPOSED)

- Ledger contains no license/session code (VERIFIED). It must be reached only through PhotoBG's existing licensed session; no second login or licence prompt.
- Ledger listens on `127.0.0.1` only. If PhotoBG needs request-level protection, pass PhotoBG's session token to the Ledger and check it in `server.py`'s handler (not implemented).
- Optional operator PIN remains a Ledger-level lock for adjustments, reversals and restores.

## 12. Lazy loading and performance requirements

- **VERIFIED:** route modules loaded with dynamic `import()` only when opened; static files served `no-store` to avoid stale handlers. 10,000-transaction benchmark: customer search 4.5–353 ms and atomic save 3–120 ms across runs (target < 500 ms; slowest numbers from the owner's Windows PC).
- **PROPOSED:** do not import `ledger` at PhotoBG start-up; create the Ledger context only on first click; keep one instance for the session.

## 13. Dependencies and potential conflicts

| Item | Status |
| --- | --- |
| Python | 3.10+ required; tested 3.12.10 (Windows) and 3.13 (Linux CI). Standard library only — no pip packages |
| Windows PowerShell 5.1 | Clipboard + port tools (built into Windows) |
| Microsoft Edge or Google Chrome | Standalone app-mode window only (not needed when embedded) |
| WhatsApp Desktop (Microsoft Store) | Sharing; tested 2.2647.101.0 |
| Node.js | Only for one test (`test_js_live_typing...`); tested v24.18.0; not a runtime dependency |
| SQLite | Python built-in `sqlite3`, WAL |
| Conflicts to check (UNKNOWN) | Python version/runtime already shipped by PhotoBG; port 48120 (use port 0); `%LOCALAPPDATA%\PhotoBG\` folder ownership by the installer/uninstaller; antivirus rules for PowerShell clipboard calls; WebView2 version used by PhotoBG for Canvas rendering |

## 14. Regression test requirements

- Command: `python tests/run_all_tests.py` (unittest discovery) — **47 tests, all PASS on the owner's Windows PC (54.7 s)**; Windows-only clipboard assertions run for real there.
- Coverage: S01–S05 (schema, customers, services, accounting, idempotency, reminders, history, reports, PDF, backup/restore, HTTP API, lazy UI modules, PIN, SQL injection, 10k-tx performance), owner corrections (dates, UI, qty/rate math 122×2+1×5=249, colour statement), WhatsApp permanent fix (235+20+100−300=55 in all formats, staged flow, snapshot, Explorer quoting), Business Profile.
- Integration must add: PhotoBG sidebar/route test, licence-gate test, profile-provider test with real PhotoBG profile, installer/uninstall data-preservation test, and run PhotoBG's own regression suite.
- Real-device acceptance still needed after integration: one WhatsApp photo + PDF preview check on a test chat (never send).

## 15. Rollback procedure

See `ROLLBACK.md` (root) and `integration/ROLLBACK.md`.
