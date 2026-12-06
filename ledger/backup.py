"""Consistent SQLite backup, SHA-256 checksums, rotation, and verified restore (F10)."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from .db import LedgerDB, default_data_dir, now_iso
from .security import AccessController


def compute_sha256(file_path: Path) -> str:
    h = hashlib.sha256()
    with file_path.open("rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


class BackupService:
    """Handles consistent SQLite snapshots, rotation, integrity checks, and safe restore."""

    def __init__(self, db: LedgerDB) -> None:
        self.db = db
        self.access = AccessController(db)

    def get_backup_dir(self) -> Path:
        configured = self.db.get_setting("backup_dir", "").strip()
        if configured:
            p = Path(configured)
        elif str(self.db.db_path) != ":memory:":
            p = self.db.db_path.parent / "backups"
        else:
            p = default_data_dir() / "backups"
        p.mkdir(parents=True, exist_ok=True)
        return p

    def set_backup_dir(self, path_str: str, actor: str = "owner") -> str:
        p = Path(path_str.strip())
        p.mkdir(parents=True, exist_ok=True)
        self.db.set_setting("backup_dir", str(p), actor=actor)
        return str(p)

    def create_backup(self, backup_dir: str | Path | None = None, actor: str = "owner") -> dict[str, Any]:
        target_dir = Path(backup_dir) if backup_dir else self.get_backup_dir()
        target_dir.mkdir(parents=True, exist_ok=True)

        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        backup_file = target_dir / f"ledger_backup_{stamp}.db"
        temp_file = target_dir / f".tmp_{stamp}.db"

        src_conn = self.db.connect()
        try:
            dst_conn = sqlite3.connect(str(temp_file))
            try:
                src_conn.backup(dst_conn)
            finally:
                dst_conn.close()
        finally:
            src_conn.close()

        # Verify snapshot integrity before committing filename
        check_conn = sqlite3.connect(str(temp_file))
        try:
            res = check_conn.execute("PRAGMA integrity_check").fetchone()
            if not res or str(res[0]).lower() != "ok":
                temp_file.unlink(missing_ok=True)
                raise RuntimeError("Backup snapshot failed SQLite integrity check.")
            cust_cnt = int(check_conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0])
            tx_cnt = int(check_conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0])
            ver = int(check_conn.execute("SELECT COALESCE(MAX(version), 0) FROM schema_migrations").fetchone()[0])
        finally:
            check_conn.close()

        temp_file.replace(backup_file)
        sha = compute_sha256(backup_file)
        meta = {
            "file_name": backup_file.name,
            "created_at": now_iso(),
            "sha256": sha,
            "size_bytes": backup_file.stat().st_size,
            "schema_version": ver,
            "customer_count": cust_cnt,
            "transaction_count": tx_cnt,
        }
        meta_file = backup_file.with_suffix(".db.meta.json")
        meta_file.write_text(json.dumps(meta, indent=2), encoding="utf-8")

        self._rotate_backups(target_dir)

        with self.db.transaction() as conn:
            self.db.write_audit(conn, actor, "backup_create", "backup", backup_file.name, meta)

        return {**meta, "path": str(backup_file)}

    def _rotate_backups(self, target_dir: Path) -> None:
        try:
            keep = max(3, min(int(self.db.get_setting("backup_retention", "10")), 50))
        except ValueError:
            keep = 10
        backups = sorted(
            target_dir.glob("ledger_backup_*.db"),
            key=lambda p: p.stat().st_mtime,
            reverse=True,
        )
        for old in backups[keep:]:
            old.unlink(missing_ok=True)
            old.with_suffix(".db.meta.json").unlink(missing_ok=True)

    def list_backups(self) -> list[dict[str, Any]]:
        bdir = self.get_backup_dir()
        items = []
        for p in sorted(bdir.glob("ledger_backup_*.db"), key=lambda x: x.stat().st_mtime, reverse=True):
            meta_path = p.with_suffix(".db.meta.json")
            meta: dict[str, Any] = {}
            if meta_path.exists():
                try:
                    meta = json.loads(meta_path.read_text(encoding="utf-8"))
                except Exception:
                    meta = {}
            items.append(
                {
                    "file_name": p.name,
                    "path": str(p),
                    "size_bytes": p.stat().st_size,
                    "created_at": meta.get("created_at", ""),
                    "sha256": meta.get("sha256", ""),
                    "customer_count": meta.get("customer_count"),
                    "transaction_count": meta.get("transaction_count"),
                    "schema_version": meta.get("schema_version"),
                }
            )
        return items

    def verify_backup(self, backup_path: str | Path) -> dict[str, Any]:
        p = Path(backup_path)
        if not p.exists() or not p.is_file():
            raise FileNotFoundError("Backup file not found.")

        actual_sha = compute_sha256(p)
        meta_path = p.with_suffix(".db.meta.json")
        if meta_path.exists():
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            expected_sha = meta.get("sha256")
            if expected_sha and expected_sha != actual_sha:
                raise ValueError("Backup checksum mismatch: file may be corrupted or modified.")
        else:
            meta = {}

        conn = sqlite3.connect(str(p))
        try:
            res = conn.execute("PRAGMA integrity_check").fetchone()
            if not res or str(res[0]).lower() != "ok":
                raise ValueError("Backup SQLite integrity check failed.")
            tables = {
                str(r[0])
                for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            }
            required = {"customers", "services", "transactions", "work_lines", "settings", "schema_migrations"}
            if not required.issubset(tables):
                raise ValueError("Backup is missing required Smart Customer Ledger tables.")
            cust_cnt = int(conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0])
            tx_cnt = int(conn.execute("SELECT COUNT(*) FROM transactions").fetchone()[0])
            ver = int(conn.execute("SELECT COALESCE(MAX(version), 0) FROM schema_migrations").fetchone()[0])
        except sqlite3.DatabaseError as exc:
            raise ValueError(f"Corrupted SQLite backup: {exc}") from exc
        finally:
            conn.close()

        return {
            "valid": True,
            "path": str(p),
            "sha256": actual_sha,
            "schema_version": ver,
            "customer_count": cust_cnt,
            "transaction_count": tx_cnt,
            "created_at": meta.get("created_at", ""),
        }

    def preview_restore(self, backup_path: str | Path) -> dict[str, Any]:
        return self.verify_backup(backup_path)

    def restore_backup(
        self,
        backup_path: str | Path,
        confirm: bool = False,
        pin: str = "",
        actor: str = "owner",
    ) -> dict[str, Any]:
        if not confirm:
            raise ValueError("Restore requires explicit confirmation.")
        self.access.require_authorized(pin, action="restore_backup")

        verified = self.verify_backup(backup_path)
        src_path = Path(backup_path)

        # Create safety copy of current live DB before overwriting
        safety_dir = self.get_backup_dir() / "safety"
        safety_dir.mkdir(parents=True, exist_ok=True)
        safety_file = safety_dir / f"safety_pre_restore_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.db"

        live_conn = self.db.connect()
        try:
            safety_conn = sqlite3.connect(str(safety_file))
            try:
                live_conn.backup(safety_conn)
            finally:
                safety_conn.close()
        finally:
            live_conn.close()

        # Copy verified backup into staging file in same dir, then restore into live DB
        staging = self.db.db_path.parent / f".restore_stage_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.db"
        src_conn = sqlite3.connect(str(src_path))
        try:
            stage_conn = sqlite3.connect(str(staging))
            try:
                src_conn.backup(stage_conn)
            finally:
                stage_conn.close()
        finally:
            src_conn.close()

        # Verify staging before atomic replace
        self.verify_backup(staging)

        dst_conn = self.db.connect()
        try:
            stage_conn = sqlite3.connect(str(staging))
            try:
                stage_conn.backup(dst_conn)
            finally:
                stage_conn.close()
        finally:
            dst_conn.close()
            staging.unlink(missing_ok=True)

        with self.db.transaction() as conn:
            self.db.write_audit(
                conn,
                actor,
                "backup_restore",
                "backup",
                src_path.name,
                {"safety_copy": str(safety_file), "sha256": verified["sha256"]},
            )

        return {
            "restored": True,
            "safety_copy": str(safety_file),
            **verified,
        }
