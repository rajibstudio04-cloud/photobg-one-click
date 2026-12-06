# Source snapshot handover — PLAN-RZ-PBG-LEDGER-001 V1.0

Original approved local source: `137659746c1a97c05be4977e3a17f742409d8b25`. Original baseline `4bed1b94e92b3d81515779541843c312984eed09`.
Original handover ZIP SHA-256: `68e8ab5119075a9c02a6f100b2cd3fa9a381e5f10a9e28ddad5358ec247ad1a4`.

Original ZIP integrity: 122 files, 121 listed checksums verified; original owner-test package: 34 listed checksums verified. Master PDF and DOCX Git blob hashes match the original remote baseline. Latest Windows regression evidence in the supplied report: 47/47 PASS. No new product tests or Windows runs were performed in this handover preparation.

## Public snapshot policy
All 85 original tracked files retained at their repository paths. Runtime, UI, test and adapter bytes are unchanged. The public acceptance report and its package copy have the remaining masked real test-number suffix replaced with a nonidentifying placeholder; the changelog's local development folder is redacted; the package manifest is rehashed. Four additional integration/source documents and this guide are stored under `docs/smart-customer-ledger/`. Older private Git patches and local history are retained only in the original handover ZIP, not replayed to the public repository. Synthetic test inputs in source are not real customer records. No database, customer export, backup, log, temporary acceptance file, real customer record or secret should be committed.

Public publication is a new snapshot commit with its own SHA, not the original local Git commit or history. The original owner-approved ZIP remains unchanged. The public snapshot manifest is authoritative for this publication. Do not overwrite or force-push the original owner's local branch; use a fresh clone of the verified remote snapshot for the separate integration project.

## Integration boundary and known issues
Standalone source handover only. Actual PhotoBG integration is not performed here. The complete current desktop master source still needs inspection. Existing localhost HTTP handlers do not enforce host session authorization on all routes; the external business-profile loader can fall back to local settings on failure; the example iframe is not a production-ready integration. These are explicit integration gates. WhatsApp automatic attach without Ctrl+V is blocked; the working manual paste fallback and manual Send must remain. Real drag-and-drop acceptance is not verified. Production, Railway, billing, live customer release and deployment remain locked.
