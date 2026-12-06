"""Security, access control, masking, and audit helpers (F12)."""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from typing import Any

from .db import LedgerDB


class AuthorizationError(PermissionError):
    """Raised when an operator action requires authorization."""


def hash_pin(pin: str, salt: bytes | None = None) -> str:
    """Hash an operator PIN using PBKDF2-HMAC-SHA256."""
    pin_clean = pin.strip()
    if len(pin_clean) < 4 or len(pin_clean) > 12 or not pin_clean.isdigit():
        raise ValueError("Operator PIN must be 4 to 12 digits.")
    salt_bytes = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", pin_clean.encode("utf-8"), salt_bytes, 120_000)
    return f"pbkdf2_sha256${salt_bytes.hex()}${digest.hex()}"


def verify_pin(pin: str, stored_hash: str) -> bool:
    """Verify an operator PIN against a stored PBKDF2 hash."""
    if not stored_hash:
        return True
    try:
        scheme, salt_hex, digest_hex = stored_hash.split("$", 2)
        if scheme != "pbkdf2_sha256":
            return False
        salt_bytes = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
        actual = hashlib.pbkdf2_hmac("sha256", pin.strip().encode("utf-8"), salt_bytes, 120_000)
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


def mask_phone(phone_normalized: str) -> str:
    """Mask middle digits of a normalized phone number for safe display/export."""
    digits = "".join(ch for ch in str(phone_normalized) if ch.isdigit())
    if len(digits) <= 4:
        return "*" * len(digits)
    if len(digits) <= 8:
        return digits[:2] + "*" * (len(digits) - 4) + digits[-2:]
    return f"+{digits[:2]} {'*' * (len(digits) - 6)}{digits[-4:]}"


class AccessController:
    """Enforces local operator authorization for sensitive actions (restore, corrections, exports)."""

    def __init__(self, db: LedgerDB) -> None:
        self.db = db

    def is_pin_configured(self) -> bool:
        return bool(self.db.get_setting("operator_pin_hash", ""))

    def set_pin(self, new_pin: str, current_pin: str = "", actor: str = "owner") -> None:
        self.require_authorized(current_pin, action="set_pin")
        encoded = hash_pin(new_pin) if new_pin.strip() else ""
        self.db.set_setting("operator_pin_hash", encoded, actor=actor)

    def clear_pin(self, current_pin: str, actor: str = "owner") -> None:
        self.require_authorized(current_pin, action="clear_pin")
        self.db.set_setting("operator_pin_hash", "", actor=actor)

    def verify(self, pin: str = "") -> bool:
        stored = self.db.get_setting("operator_pin_hash", "")
        if not stored:
            return True
        return verify_pin(pin, stored)

    def require_authorized(self, pin: str = "", action: str = "sensitive_action") -> str:
        """Check local session / PIN authorization. Returns operator actor ID."""
        if not self.verify(pin):
            raise AuthorizationError(f"Valid operator PIN required for {action}.")
        return os.environ.get("USERNAME") or "owner"

    def list_audit_log(self, limit: int = 100) -> list[dict[str, Any]]:
        conn = self.db.connect()
        try:
            rows = conn.execute(
                """
                SELECT id, actor, action, entity_type, entity_id, details_json, created_at
                FROM audit_log
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (max(1, min(int(limit), 500)),),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()
