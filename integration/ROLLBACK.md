# Integration & Rollback Instructions (PLAN-RZ-PBG-LEDGER-001 V1.0)

## Current Status
- Developed in isolated branch `feat/smart-customer-ledger-v1` of `rajibstudio04-cloud/photobg-one-click`.
- **LOCKED:** PhotoBG final integration, production changes, Railway, billing, live customer release, and deployment.

## Integration Steps (Only After Owner Local Acceptance + Separate Integration Approval)
1. Verify all tests pass on `feat/smart-customer-ledger-v1` (`python -m tests.run_all_tests`).
2. Back up any existing PhotoBG installation and user data before integrating.
3. Include `ledger/` and `Launch-Smart-Customer-Ledger.bat` inside the single existing PhotoBG One Click installer package (no separate helper, runtime, or installer).
4. Optionally wire `integration/photobg_web_route_stub.tsx` into `PhotoBG-Web/app/ledger/page.tsx` and run the PhotoBG-Web regression suite (`npm test` / `npm run lint`).

## Rollback Instructions
1. **Git Rollback:**
   ```bash
   git checkout main
   git branch -D feat/smart-customer-ledger-v1
   ```
2. **Installed App Rollback:**
   - Re-run the prior verified `PhotoBG-One-Click-Setup.exe` (`v1.0.10`) from `rajibstudio04-cloud/photobg-one-click` releases.
   - Local ledger SQLite data in `%LOCALAPPDATA%\PhotoBG\SmartCustomerLedger\smart_customer_ledger.db` is completely isolated from PhotoBG's existing databases and can be archived or removed independently.
3. **Database Rollback:**
   - Every restore operation automatically saves a pre-restore safety snapshot under `<backup_dir>/safety/safety_pre_restore_*.db`.
