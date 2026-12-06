# Smart Customer Ledger V1.0 — separate PhotoBG integration project

Plan: PLAN-RZ-PBG-LEDGER-001 V1.0. Standalone owner-approved source: 137659746c1a97c05be4977e3a17f742409d8b25. Original baseline: 4bed1b94e92b3d81515779541843c312984eed09.

This branch is an isolated Ledger handover, NOT the PhotoBG master application. At publication of this instruction, full source snapshot upload is pending. Do not treat this instruction commit as the complete source. Confirm the subsequent source snapshot commit and its manifest before integration.

## Approval boundary
Do not integrate in the Ledger project. Start a separate PhotoBG integration project. Audit the latest complete desktop master source and exact commit first; request separate local integration authorization before coding. Production, deployment, Railway, billing and live customer release remain locked.

## Source map and unchanged functionality
- `ledger/`: Python 3.10+ standard library domain services, SQLite, HTTP adapter, PDF, Windows clipboard and plain ES module UI.
- `integration/photobg_adapter.py`: customer import mapping and inactive shared Business Profile provider hook.
- `integration/photobg_web_route_stub.tsx`: illustrative route only; do not copy the iframe blindly into production or web hosting.
- `tests/`: regression suite; latest reported Windows result 47/47 PASS.
- `dist/owner-test-package/`: standalone owner-test reference copy, not another engine or installer to ship.
- Preserve the owner-approved English-only blue UI, horizontal top navigation, customer-click data entry popup, separate View/history popup, date selector, exact integer-paise accounting, corrections, payments, reports, backup and restore, and colour image/PDF/WhatsApp captions.
- WhatsApp attachment handoff uses owner-confirmed Ctrl+V (automatic attach without Ctrl+V is blocked). Never auto-send. Do not remove the known working fallback.

## Integration design requirements (not yet implemented)
1. Locate the actual latest full PhotoBG desktop source, shared shell, runtime, license/session, storage and build/installer/update entry points. Do not infer that this public repository is the complete desktop source.
2. One master source, one Universal Helper, one shared PhotoBG left sidebar, one Business Profile, one license/session, one existing build command, one installer and one updater. Add one Ledger entry; retain Ledger's approved internal top navigation.
3. Reuse the existing compatible runtime, clipboard and PDF infrastructure only after source audit; no duplicate runtime/engine, no external service, no new recurring bill. Start Ledger DB/API/UI only when its route is opened; do not add startup/background work. Prefer mounting existing services in the existing trusted local host, or an on-demand lifecycle-managed adapter if necessary.
4. The standalone HTTP handler binds 127.0.0.1 but does not authenticate every read/write route. Before integration, enforce the existing authorized PhotoBG session on every Ledger endpoint, validate Host/Origin and request types, protect against cross-origin/CSRF and restrict native clipboard/file actions. Operator PIN is not a replacement for host authorization. Keep financial data entirely local; never host Ledger on a public server.
5. Use PhotoBG's real Business Profile as the sole integrated source of truth. The current provider can fall back to local settings when missing/broken: in integrated mode, fail safely instead of reverting to a stale shop identity. Do not hardcode any shop name.
6. Keep local Ledger SQLite financial data separate from other tools. Preserve its existing data location/migrations, use verified backup and explicit migration consent. Reuse shared customer identifiers where compatible; no automatic merge, overwrite or upload. Check migration transaction boundaries and rollback on interrupted migration. Preserve transaction history, immutable corrections and exact paise.
7. Keep the standalone launcher out of integrated release; package only required canonical source/assets once using the existing build system. Do not duplicate the dist copy. Avoid hardcoded localhost ports; use a trusted existing route or a lifecycle-managed dynamic local endpoint, not a public iframe.
8. Run applicable Ledger tests and PhotoBG regression tests once after actual integration changes. Record idle startup/RAM/CPU before and after, first-open latency, offline behavior, authorization, data preservation, profile, print and WhatsApp attachment preview. Do not rerun unchanged accepted standalone tests repeatedly. Deliver one local owner-test candidate and rollback; no production changes.

## Completion gate
Verified source snapshot, full master source audit, separate owner approval, isolated integration branch, local test evidence, then owner acceptance. No merge or deployment without the separate approval gates.
