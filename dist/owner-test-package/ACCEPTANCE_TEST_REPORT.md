# Smart Customer Ledger — Local Acceptance Test Report

**Plan ID:** PLAN-RZ-PBG-LEDGER-001 V1.0
**Branch:** `feat/smart-customer-ledger-v1`
**Date:** 2026-12-05
**Environment:** Windows (Python 3.12.10, SQLite WAL, Microsoft Edge / Google Chrome)

## Automated Test Summary
- **Command:** `python tests/run_all_tests.py`
- **Total Tests Executed:** 29
- **Passed:** 29
- **Failed:** 0
- **Skipped:** 0
- **Total Duration:** 23.504s

### Breakdown by Step
| Suite | Scope | Passed | Notes |
| --- | --- | --- | --- |
| `test_s01_schema_customers_services.py` | S01 (F01, F02, F12) | 5 / 5 | Schema v1, 7 default services, phone normalization/masking, duplicate warning + override, archive, PIN hash/verify |
| `test_s02_accounting_quick_entry.py` | S02 (F03, F04, F05) | 3 / 3 | Exact Master Plan sequence (100+140-50=190, +20=210, -210=0, -30=-30 adv, +50=20 due, -10 reversal=10 due), double-reversal blocked, idempotency, restart persistence |
| `test_s03_whatsapp_reminders.py` | S03 (F06, F07) | 3 / 3 | WhatsApp Desktop URI encoding & launch, missing app copy/browser fallback, no auto-send, evening reminder overdue age, snooze persistence across restart, dismiss |
| `test_s04_history_reports_pdf_backup.py` | S04 (F08, F09, F10) | 3 / 3 | Daily report receipts by method, separate due & advance totals, valid `%PDF-1.4` statement, corrupted backup rejected, confirmed restore round-trip with safety copy |
| `test_s05_acceptance_perf_security.py` | S05 (F11, F12) | 3 / 3 | End-to-end HTTP API & all 8 lazy-loaded UI modules, PIN 403/201 enforcement, SQL injection safety, PhotoBG adapter, 10k-tx benchmark |
| `test_owner_correction_date_and_ui.py` | Owner Correction V1.0 | 4 / 4 | Business date selector, date rollover, backdated PIN auth & audit trail, date-wise history totals, Due List counter accuracy, date+time in PDF/HTML, Add Amount blue / Minus Amount red, horizontal top nav with zero left sidebar, Customer Details Popup (filters, edit, payment, running balance, per-customer draft isolation) |
| `test_owner_correction_04_and_05.py` | Owner Correction 04, 05 & 06 | 5 / 5 | 122x2+1x5=249 & 180+249=429 math + read-only integrity audit, Node.js interaction check, Daily Transaction Overview, modal scroll lock, 122px qty & 120px rate inputs, 3 WhatsApp templates with ₹ two-decimal formatting & balanced asterisks, Customer Master Data Entry / View / Edit / Archive buttons |
| `test_owner_correction_07_whatsapp_image.py` | Owner Correction 07, 08 & 09 | 3 / 3 | Compact Colour Statement image (`760px`), all daily transactions & 7-row reconciled summary, one-click Windows clipboard PNG copy + `whatsapp://send?phone=...` without `&text=` |

## Measured Performance (10,000 Synthetic Transactions)
- **Customer Search:** `60.72 ms` (target `< 500 ms`)
- **Quick Work Atomic Save:** `27.14 ms` (target `< 500 ms`)

## Owner Manual Acceptance Checklist (Pending Owner Verification)
- [ ] Double-click `dist/owner-test-package/Launch-Smart-Customer-Ledger.bat` on Windows 10/11 desktop.
- [ ] Verify Premium Blue 3-column UI, customer creation, quick work entry, and payment recording.
- [ ] Verify WhatsApp Desktop preview & launch (and copy fallback if app not installed).
- [ ] Verify PDF Statement download & Print Preview.
- [ ] Verify offline persistence after closing and reopening, and backup/restore round-trip.

## Final Windows Acceptance — WhatsApp Permanent Fix — 2026-12-06
**Environment:** Windows, Python 3.12.10, Git branch `feat/smart-customer-ledger-v1`, WhatsApp Desktop `5319275A.WhatsAppDesktop` 2.2647.101.0.
**Data protection:** live tests used an isolated acceptance DB (never `%LOCALAPPDATA%\PhotoBG\SmartCustomerLedger`), one synthetic customer, and the owner's own test number (masked here: [owner test number redacted]). Nothing was sent; every preview was discarded.

### Automated regression (Windows)
| Run | Ran | Pass | Fail | Skip |
| --- | --- | --- | --- | --- |
| Windows, before final fixes | 38 | 38 | 0 | 0 |
| Windows, final | 40 | 40 | 0 | 0 |

Windows-only checks executed for real: native image clipboard (`ContainsImage=True, ContainsText=False`), CF_HDROP file list (`2|True|True`) and `Preferred DropEffect = 1 (Copy)`.

### Synthetic regression case
Previous due Rs 235.00 + work Rs 20.00 (Xerox 10 x 2.00) + adjustment Rs 100.00 (Lamination extra) - payment Rs 300.00 = **Rs 55.00** — verified in all 3 text templates, colour statement, PDF (`Rs 55.00`), and in the real WhatsApp text preview. Deduction, advance and zero balance covered by automated tests.

### Real WhatsApp Desktop evidence (rebuilt package, test DB, owner test chat)
| Mode | Recipient check | Result | Evidence |
| --- | --- | --- | --- |
| Colour Photo Only | Contact info showed [owner test number redacted] | **PASS** | Ctrl+V -> media editor with the colour statement image, 1 thumbnail, empty caption; no text in chat box |
| Statement PDF Only | same chat | **PASS** | Ctrl+V -> document preview `statement_Synthetic_Test_Customer_2026-12-06.pdf`, 2 kB PDF, 1 attachment, empty caption |
| Text Only | same chat | **PASS** | Message box contained full statement incl. `- Add Amount (Lamination extra): ₹100.00`, `Total Payable: ₹355.00`, `Pending Balance: ₹55.00` |
| Send All | same chat | **PASS** | Step 1 photo preview -> Step 2 PDF preview -> Step 3 text in message box; each staged only on its own click |
| Existing draft preserved | dummy draft typed first | **PASS** | Send All opened chat without `&text=`; draft untouched; discarding a preview restored it |
| Auto-send | — | **PASS (never)** | No Enter/Send pressed by code or tester |
| Duplicate attachments | — | **PASS** | Exactly one attachment per paste |
| Open File Folder fallback | — | **PASS after fix** | Was opening *Documents* (path-with-space bug); now opens `whatsapp_exports` with the files |
| Drag & drop from Explorer | — | **BLOCKED (tester)** | The automated tester has click-only access to Explorer, so drag-and-drop could not be performed; folder opening is verified, manual drag remains an owner check |

**Observed WhatsApp behaviour:** if the chat already has unsent text, WhatsApp moves it into the photo/PDF caption on paste. The paste instructions now tell the owner to clear the caption before Send.

### Package
`dist/owner-test-package/` rebuilt from source, `__pycache__` removed, SHA256SUMS regenerated and verified (33 files, 0 mismatches). Package launched from its own folder on a temporary DB: health 200 and new WhatsApp step UI served (verified).
**Double-click launcher:** `dist/owner-test-package/Launch-Smart-Customer-Ledger.bat`.

### Commit / rollback
Fix commit: `4540949` on `feat/smart-customer-ledger-v1` (local; not pushed).
Rollback: `git revert <fix commit>` then re-copy `ledger/` into the package.

### Locked
PhotoBG final integration, Railway, billing and production deployment untouched.

## Dynamic Business Profile & WhatsApp Caption — 2026-12-06
Only changed functionality was re-tested.

| Check | Result |
| --- | --- |
| Automated suite (Windows) | 47 run / 47 pass / 0 fail / 0 skip |
| No business name hardcoded in `ledger/` source | PASS (test) |
| Unset profile: sharing blocked, neutral statement title | PASS (test + UI) |
| Local profile -> caption, text, PDF, HTML, colour image, reports, header | PASS (test + UI) |
| PhotoBG profile overrides and is read-only; broken provider falls back | PASS (test) |
| Caption: due / zero / advance | PASS (test) |
| Real WhatsApp: chat opens with caption; Ctrl+V -> attachment preview carries caption | **PASS** - owner test chat ([owner test number redacted]): message box showed the 4-line caption with the profile name and ₹55.00; Ctrl+V opened the colour-photo preview with that caption. First paste attempt showed no preview while the automated tester held screen control; *Copy Colour Photo* + Ctrl+V then worked. Discarded, nothing sent. |
| Automatic attach without Ctrl+V | **BLOCKED** - UI Automation sees only `Microsoft.UI.Content.DesktopChildSiteBridge` (opaque WebView2 host); chat and message box cannot be verified; timed blind paste did not attach. Not shipped. |
| Auto-send | Never |

Package: rebuilt and verified (34 files, 0 checksum mismatches, launched from package: health + UI OK). Commit: `e7a1afc` (local; not pushed).
**Observed:** WhatsApp *adds* deep-link text to any unsent text already in the chat (it does not replace it); the checkbox wording says this and can be unticked.
**Owner note:** a database created before this change may still hold the old default name; set your Business Name once in Settings > Business Profile.
