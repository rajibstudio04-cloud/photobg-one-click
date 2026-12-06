# ROLLBACK — Smart Customer Ledger V1.0 (PLAN-RZ-PBG-LEDGER-001)

Nothing has been pushed, merged, released or deployed. Production is untouched, so no production rollback is required today.

## 1. Source (Git) rollback
Branch `feat/smart-customer-ledger-v1`, baseline `main` @ `4bed1b9`, head `1376597`.

| Goal | Command (run in the repository) |
| --- | --- |
| Undo only the Business Profile/caption change | `git revert 1376597 965e9c4 e7a1afc` |
| Undo the WhatsApp permanent fix as well | additionally `git revert f4c976d 4540949` |
| Return to the state before this branch | `git checkout main` (branch left intact) |
| Discard the branch completely (owner decision only) | `git checkout main && git branch -D feat/smart-customer-ledger-v1` |

Full per-commit history: `git/branch_log.txt`; patch series: `git/patches/` (`git am` onto `4bed1b9` re-creates the branch; author e-mail redacted in this copy).

## 2. Owner-test package rollback
`dist/owner-test-package/` is a copy of `ledger/` + launcher. To roll back, check out the earlier commit and copy `ledger/` into the package again; verify with `SHA256SUMS.txt`.

## 3. Data rollback (Ledger database)
- Data lives only in `%LOCALAPPDATA%\PhotoBG\SmartCustomerLedger\smart_customer_ledger.db` — separate from every PhotoBG database.
- Restores always create a safety copy: `<backup_dir>/safety/safety_pre_restore_*.db`.
- Code rollbacks in this branch do not change the schema (`schema_migrations` version stays 1), so older code opens the same database.

## 4. After a future integration (PROPOSED)
Re-install the last verified PhotoBG One Click installer (v1.0.10 is the version referenced in `integration/ROLLBACK.md`); the Ledger data folder must be preserved by the uninstaller. See `integration/ROLLBACK.md`.
