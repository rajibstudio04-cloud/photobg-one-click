# Smart Customer Ledger — Change History

## V1.0 — 2026-12-05
- Verified `Smart-Customer-Ledger-V1.0.pdf` and `Smart-Customer-Ledger-V1.0.docx` on `rajibstudio04-cloud/photobg-one-click` (`main` @ `4bed1b9`).
- Audited local PhotoBG-Web (`[local PhotoBG source folder]`) and Windows environment (Python 3.12.10, Node v24.18.0, Microsoft Edge, Google Chrome).
- Created isolated development branch `feat/smart-customer-ledger-v1` from `main`.
- **S01:** Implemented SQLite schema & migrations (`ledger/db.py`), Customer Master (`ledger/customers.py`), Service Rate Master (`ledger/services.py`), and Operator PIN/Audit Security (`ledger/security.py`).
- **S02:** Implemented integer-paise accounting, atomic saves, idempotency keys, payments (`cash`, `phonepe`, `upi`), signed adjustments, and single-use reversals (`ledger/accounting.py`).
- **S03:** Implemented WhatsApp Desktop preview, registry check, URI launch, copy/browser fallback without auto-send (`ledger/whatsapp.py`), and Evening Reminder with configurable time, snooze, dismiss, and overdue age (`ledger/reminders.py`).
- **S04:** Implemented paginated history & daily reports with separate Due/Advance totals (`ledger/reports.py`), pure-Python PDF 1.4 & HTML print statements (`ledger/pdf_statement.py`), and verified SHA-256 SQLite backup/restore with pre-restore safety copy (`ledger/backup.py`).
- **S05:** Implemented localhost HTTP server (`ledger/server.py`), Windows Edge/Chrome app-mode launcher (`ledger/__main__.py`, `Launch-Smart-Customer-Ledger.bat`), Premium Blue English-only 3-column UI with lazy-loaded route modules (`ledger/ui/`), PhotoBG integration adapter & rollback docs (`integration/`), and verified owner-test package (`dist/owner-test-package/`).

## Owner Correction — 2026-12-05
- Added prominent Business Date selector bar to Quick Ledger (`Prev Day`, Calendar Picker, `Next Day`, `Today`) defaulting to local current date.
- Added authorized backdated work & payment entry support (Operator PIN check when PIN configured + `backdated: true` audit log metadata).
- Updated Customer History & PDF/HTML statements to display both Date and Time for every transaction, plus date-wise presets (`Today`, `Yesterday`, `All Dates`) and filtered daily totals (`Work`, `Payments`, `Adjustments`, `Net`).
- Fixed `Due List (N)` counter mismatch by removing the 500-row cap in reminder outstanding lookup, updating the pill unconditionally in `refreshHomeHeader()`, and using local timezone date helpers.
- Styled `+ Add Amount` button blue (`btn-blue`) and `- Minus Amount` button red (`btn-red`).
- Added `tests/test_owner_correction_date_and_ui.py` (19/19 total tests passing) and rebuilt `dist/owner-test-package/`.

## Owner UI Correction — 2026-12-05
- Removed independent left sidebar (`<aside>`) and hamburger toggle buttons from `ledger/ui/index.html`, `ledger/ui/styles.css`, and `ledger/ui/app.js`.
- Moved all 8 navigation items (`Quick Ledger`, `Home Overview`, `Customers`, `Service Rates`, `History`, `Reports & PDF`, `Backup & Restore`, `Settings`) into a compact horizontal top navigation bar (`.top-nav`) with `Quick Ledger` active by default.
- Expanded the 3-column workspace (`310px 1fr 330px`) to utilize the full horizontal width and prepared the single-column `.ledger-shell` for future mounting inside PhotoBG's shared left sidebar.
- Added UI layout assertions in `tests/test_owner_correction_date_and_ui.py` (20/20 total tests passing) and rebuilt `dist/owner-test-package/`.

## Owner UI Correction 02 — 2026-12-05
- Added visible eye icon + `View` button (`👁 View`) on every customer row in Quick Ledger and Customer Master.
- Built shared Customer Details Popup (`ledger/ui/modules/customer-details-popup.js`) reusing `ReportService.get_customer_statement_data` via `GET /api/statements/<id>/json`.
- Displays customer name, mobile, Previous Due, Total Work, Total Received, Pending Due, Advance Balance, and complete date-wise history with individual service details, quantities, rates, payments, and running balance.
- Added `Today`, `Yesterday`, `All Dates`, and `Custom Date Range` filters plus `Receive Payment`, `WhatsApp`, `PDF Statement`, `Print`, `Edit Customer`, and `Close` buttons inside the popup.
- Added `Escape` and `X` modal close without losing unsaved work entries, and isolated unsaved drafts per customer (`state.draftsByCustomer`) to prevent accidental transfer between customers.
- Added regression test `test_customer_details_popup_endpoint_filters_edit_payment_and_ui` (21/21 total tests passing) and rebuilt `dist/owner-test-package/`.

## Owner UI Correction 03 — 2026-12-05
- Built shared `ledger/ui/modules/quick-entry-panel.js` (`renderQuickEntryPanel` & `openCustomerEntryPopup`) reused by both Quick Ledger's center column and the Customer Data Entry Popup.
- Clicking a customer name now opens the Quick Data Entry Popup with business date, service tiles, quantity `+/-`, editable rate, custom service, live `Previous Balance`, `Current Work Total`, `Received Amount`, `Projected Pending`, `+ Add Amount` (blue), `- Minus Amount` (red), `Receive Payment` (Cash/PhonePe/UPI), and `Save Work`.
- Clicking the separate `👁 View` button opens the Customer Details and Transaction History Popup.
- Preserved per-customer drafts (`state.draftsByCustomer`), idempotency keys, and immediate balance refresh across all views (21/21 tests passing) and rebuilt `dist/owner-test-package/`.

## Owner Corrections 04 & 05 — 2026-12-05
- **Qty/Rate Sizing & Live Calculation Bug Fix:** Widened Quantity input to `122px` (`16px` bold) with `36px` `+/-` buttons, widened Rate input to `120px`, and fixed live `input` event state sync in `ledger/ui/modules/quick-entry-panel.js` so typing quantities/rates updates line totals & projections in-place without DOM rebuild or string-concatenation drift (`122 x 2 + 1 x 5 = Rs 249`, `180 + 249 = Rs 429`).
- **Integrity Audit:** Added read-only `AccountingService.audit_ledger_integrity()` and `GET /api/security/audit-integrity` without mutating posted records.
- **Main Quick Ledger Cleanup & Scroll Lock:** Removed duplicate Quick Work Entry & Receive Payment forms from main Quick Ledger page (`ledger/ui/modules/ledger-workspace.js`), replaced with Daily Transaction Overview (daily financial summary + recent transactions), and added `body.modal-open { overflow: hidden; }` scroll lock.
- **Premium WhatsApp Templates (`ledger/whatsapp.py`):** Added `quick_reminder` (default), `detailed_statement`, and `payment_receipt` templates using verified saved ledger amounts, `₹` two-decimal formatting (`₹249.00`), balanced `*` bold markers, UTF-8 URI encoding, and template selector + editor in the WhatsApp modal.
- **Verification:** Added `tests/test_owner_correction_04_and_05.py` (25/25 total tests passing) and rebuilt `dist/owner-test-package/`.

## Owner Correction 06 — 2026-12-05
- Updated Customer Master (`ledger/ui/modules/customers.js`): replaced `Ledger` redirect button with prominent blue `Data Entry` button (`btn-blue`), and added inline `Edit` modal alongside `👁 View` and `Archive`/`Restore`.
- Clicking `Data Entry` or customer name directly opens the shared `openCustomerEntryPopup` without redirecting to Quick Ledger, and refreshes all balances immediately on save.
- Added `test_customer_master_data_entry_view_edit_archive_buttons` (26/26 total tests passing) and rebuilt `dist/owner-test-package/`.

## Owner Correction 07 — 2026-12-05
- Added local high-resolution HTML5 Canvas Colour Account Statement generator (`ledger/ui/modules/whatsapp-statement-image.js`) with Premium Blue header (`#0b3d91`), green received amount (`#15803d`), red pending due (`#b91c1c`), itemized service table, previous due, payments, and closing balance from verified saved ledger records (`ledger/whatsapp.py`).
- Defaulted WhatsApp modal (`ledger/ui/modules/ledger-workspace.js`) to **Colour Statement** mode with `Save Image (PNG)`, `Save JPG`, `Copy Image` (with manual attachment fallback), `Open WhatsApp`, and `Text Message` alternative.
- Preserved approved PDF & Print Statement layout (`ledger/pdf_statement.py` untouched).
- Added `tests/test_owner_correction_07_whatsapp_image.py` (27/27 total tests passing) and rebuilt `dist/owner-test-package/`.

## Owner Correction 08 — 2026-12-06
- Updated `ledger/whatsapp.py` to include all saved daily transactions (`work`, `payment`, `adjustment`, `reversal`) with reasons, methods (`Cash`/`PhonePe`/`UPI`), `add_amount_paise`, `minus_amount_paise`, `total_payable_paise`, and pre-render accounting reconciliation check.
- Updated `ledger/ui/modules/whatsapp-statement-image.js` to render every daily transaction, 7-row Account Summary (`Previous Due`, `Today's Work`, `Additional Amount`, `Deductions`, `Total Payable`, `Payment Received`, `Final Pending Due` / `Advance Balance`), dynamic height, blue charges, green payments, red pending dues, and removed operator/promotional text.
- Preserved approved PDF & Print Statement layout (`ledger/pdf_statement.py` untouched).
- Added `test_complete_daily_statement_with_adjustments_and_reconciliation` (28/28 total tests passing) and rebuilt `dist/owner-test-package/`.

## Owner Correction 09 — 2026-12-06
- Made Colour Statement (`760px` compact mobile-friendly PNG/JPG) the default WhatsApp output with zero plain text inserted (`whatsapp://send?phone=<digits>` without `&text=`).
- Added one-click Windows clipboard image copy (`copy_png_to_windows_clipboard` via built-in `.NET` `System.Windows.Forms.Clipboard` + browser `navigator.clipboard.write`) and WhatsApp Desktop chat launch, with `Ctrl+V` paste fallback and never auto-sending.
- Verified WhatsApp Desktop registration (`True`) and real Windows clipboard PNG copy on this Windows PC (`test_one_click_image_only_handoff_no_text_and_windows_clipboard`, 29/29 total tests passing) and rebuilt `dist/owner-test-package/`.

## Critical Bug Fix & Final WhatsApp Correction (Photo + Text) — 2026-12-06
- Added `Cache-Control: no-store` to static UI serving (`ledger/server.py`) to prevent Edge/Chrome from caching stale JS handlers.
- Added three WhatsApp sharing modes in `ledger/ui/modules/ledger-workspace.js` & `ledger/whatsapp.py`: **Photo + Text** (default), **Photo Only** (zero `&text=` in URI), and **Text Only**.
- Updated `detailed_statement` text template to include all work lines, additions, deductions, payments, and reconciled summary matching the Colour Statement image.
- Verified native Windows clipboard image data (`ContainsImage() == True`, `ContainsText() == False`) via `copy_png_to_windows_clipboard` and `5319275A.WhatsAppDesktop` presence on this Windows PC; no silent fallback to text-only on clipboard failure, and never auto-sends.
- Ran full regression suite (29/29 passing) and rebuilt `dist/owner-test-package/`.

## Final WhatsApp Correction (Photo + Text + PDF) — 2026-12-06
- Added four WhatsApp sharing options (`Send All` default, `Colour Photo`, `Statement PDF`, `Text Message`) in `ledger/ui/modules/ledger-workspace.js` and `ledger/whatsapp.py`.
- `Send All` prepares the Colour Statement `.png`, reuses `generate_statement_pdf` from `ledger/pdf_statement.py` for the `.pdf`, copies both files via Windows `FileDropList` (`copy_files_to_windows_clipboard`), and opens WhatsApp Desktop with the complete text statement.
- Verified real Windows `FileDropList` clipboard (`2|True|True`) and `ContainsImage() == True | ContainsText() == False` on this Windows PC; never silently omits attachments and never presses Send automatically.
- Ran full regression suite (29/29 passing) and rebuilt `dist/owner-test-package/`.

## Critical Final Fix (WhatsApp Real File Attachment Fallback & Draft Guard) — 2026-12-06
- Added `POST /api/whatsapp/open-folder` (`open_export_folder` using `explorer.exe /select,<file>`) and **Open File Folder (Drag & Drop)** button in WhatsApp modal as an instant file-selection/drag-and-drop fallback.
- Added `confirm_overwrite_draft` guard (`#wa-confirm-draft` checkbox + `window.confirm`) so existing unsent WhatsApp drafts are never overwritten without confirmation.
- Tested real `Send All` launch against installed `5319275A.WhatsAppDesktop` (`WhatsApp.Root`) with synthetic customer data (`launched: True`, `.png` + `.pdf` generated and copied to Windows `CF_HDROP` `FileDropList`), while keeping final visual attachment-preview check in the owner's logged-in WhatsApp Desktop session at the Owner Local Acceptance Gate.
- Ran full regression suite (29/29 passing) and rebuilt `dist/owner-test-package/`.

## WhatsApp Permanent Fix (ONE NEXT BIG) — 2026-12-06
**Root causes found (code audit, not guessed):**
1. *Text omitted the positive adjustment* — Text Message mode defaulted to the `quick_reminder` template, and both `quick_reminder` and `payment_receipt` never listed adjustment/reversal rows. 235 + 20 − 300 was shown with a ₹55 result, hiding the ₹100 Add Amount.
2. *Photo/PDF never reached the attachment preview* — after `os.startfile(whatsapp://…)` a `threading.Timer(1.6s)` fired `AppActivate` + `SendKeys ^v` blindly: before WhatsApp had loaded the chat/composer, without verifying the recipient, and with a duplicate-paste risk when the owner also pressed Ctrl+V. Send All additionally injected text through the URI and put photo+PDF on the clipboard together. Success was reported from launch/clipboard alone.

**Changes:**
- `ledger/whatsapp.py`: every text template now lists signed adjustments with descriptions; `snapshot_id` fingerprint of the saved date-filtered ledger added to preview and checked before every launch/step (photo, PDF and text come from the same snapshot; PDF closing is reconciled against it). Removed `try_focus_whatsapp_and_paste` and the timer (no blind auto-paste). New staged flow: attachment modes open the chat **without** `&text=` (drafts untouched) and put **one** item on the clipboard; `stage_item()` stages the next item only when the owner clicks; `confirm_item()` records the owner's own "I see it / not appearing" check. Clipboard helpers now set Explorer-equivalent `CF_HDROP` + `Preferred DropEffect=Copy` and return True only after reading the clipboard back. PNG validated by magic bytes. Own `statement_*` exports older than 24 h are cleaned up.
- `ledger/server.py`: `POST /api/whatsapp/stage/<id>`, `POST /api/whatsapp/confirm/<id>`, `snapshot_id` passthrough; `open-folder` only selects files inside the export folder.
- `ledger/ui/modules/ledger-workspace.js`: Text Message defaults to Detailed Statement; WhatsApp step checklist (Copy Photo → Copy PDF → Put Text in Chat, with "I see it in WhatsApp", "Not appearing" and per-file Open File Folder). UI layout and approved colour statement unchanged.
- `ledger/pdf_statement.py`: amounts and balances in two decimals (`Rs 55.00`), service rate shown (`Xerox 10x2.00`), multi-service work rows itemised, adjustments marked `+`/`-` with description. Layout/columns otherwise preserved.
- Tests: `tests/test_whatsapp_permanent_fix.py` (9 new); `test_owner_correction_07_whatsapp_image.py` updated to the new Send All contract and checks `Preferred DropEffect` on Windows.
- No new runtime, helper process, installer or server. Production, Railway, billing and PhotoBG final integration untouched.

**Rollback:** `git revert <this commit>` (or restore the 7 files above from the previous commit) and copy `ledger/` back into `dist/owner-test-package/`.

## Final Windows Acceptance fixes — 2026-12-06
- **Open File Folder fallback fixed:** `explorer.exe /select,<path>` was passed list-quoted, which breaks on paths with spaces (e.g. `C:\Users\Shop User\...`) and silently opened *Documents*. Now uses `explorer_select_command()` → `explorer.exe /select,"<path>"`. Verified on Windows: opens `whatsapp_exports` with the statement files.
- **Caption warning:** real WhatsApp Desktop moves any existing unsent chat text into the photo/PDF caption on paste. Paste instructions now say to clear the caption before Send.
- Test hygiene: HTTP open-folder test no longer opens a real Explorer window on Windows.
- Tests: 40 total (2 new).

## Dynamic Business Profile & WhatsApp Caption — 2026-12-06
- **No hardcoded business name:** removed every built-in shop name (seed default, WhatsApp, reports, home header, colour image fallback, page subtitle). New DBs start with an empty Business Name.
- **One shared Business Profile** (`ledger/business_profile.py`): reuses the existing `shop_name` / `shop_phone` settings (no duplicate keys). Settings screen now labels them *Business Profile*. Source order: PhotoBG profile (if registered) > local profile > unset.
- **PhotoBG reuse prepared, not active:** `integration/photobg_adapter.enable_photobg_business_profile(loader)` registers PhotoBG's profile as the single source; the ledger's field then becomes read-only. Not called in standalone mode (integration LOCKED).
- **Used everywhere:** WhatsApp caption and text header, PDF and HTML/print statements, colour statement image, reports, home header. If no name is set, statements show a neutral title and customer sharing is blocked with "Set your Business Name in Settings".
- **Short WhatsApp caption** for Colour Photo / PDF / Send All, with due, zero ("fully paid") and advance ("Advance Balance ... no dues") variants. Detailed transactions stay inside the attached statement; Send All = colour photo + PDF.
- **Caption delivery:** the chat opens through WhatsApp's supported deep link with the caption in the message box (observed: WhatsApp *appends* deep-link text to any unsent draft, so the checkbox says so and can be unticked to leave the box untouched); WhatsApp moves it into the attachment caption on Ctrl+V.
- **Automatic attach without Ctrl+V: BLOCKED (not shipped).** Probed on this PC: Windows UI Automation sees WhatsApp Desktop 2.2647's chat view only as an opaque WebView2 host pane (`Microsoft.UI.Content.DesktopChildSiteBridge`), so the app cannot verify the open chat or message box before pasting; a timed blind paste did not attach. Ctrl+V remains the single manual step.
- Tests: `tests/test_business_profile.py` (6 new); WhatsApp tests updated for the caption flow. Accounting, statement layouts and approved UI otherwise unchanged.
