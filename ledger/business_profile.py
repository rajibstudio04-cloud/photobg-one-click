"""Single shared Business Profile (name + phone) for every customer-facing output.

Source order (first non-empty business name wins):
  1. PhotoBG Business Profile, via a provider registered by the PhotoBG integration
     (prepared only; the integration itself is LOCKED until approved).
  2. Local standalone profile: the existing `shop_name` / `shop_phone` settings
     (Settings > Business Profile). No duplicate settings keys.
  3. Unset: the business name is empty. Nothing is hardcoded; customer sharing asks
     the owner to set the Business Name first.
"""

from __future__ import annotations

from typing import Any, Callable

from .db import LedgerDB

ProfileProvider = Callable[[], dict[str, Any] | None]

_external_provider: ProfileProvider | None = None


def register_external_profile_provider(provider: ProfileProvider | None) -> None:
    """Called by the PhotoBG integration to make PhotoBG's Business Profile the source of truth."""
    global _external_provider
    _external_provider = provider


def _clean(value: Any) -> str:
    return " ".join(str(value or "").split())


class BusinessProfileService:
    def __init__(self, db: LedgerDB, external_provider: ProfileProvider | None = None) -> None:
        self.db = db
        self._provider = external_provider

    def _external(self) -> dict[str, Any] | None:
        provider = self._provider or _external_provider
        if not provider:
            return None
        try:
            data = provider() or {}
        except Exception:  # noqa: BLE001 - a broken provider must never break the ledger
            return None
        name = _clean(data.get("business_name") or data.get("name"))
        if not name:
            return None
        return {"business_name": name, "business_phone": _clean(data.get("phone") or data.get("business_phone"))}

    def get_profile(self) -> dict[str, Any]:
        ext = self._external()
        if ext:
            return {**ext, "source": "photobg", "editable": False, "configured": True}
        name = _clean(self.db.get_setting("shop_name", ""))
        phone = _clean(self.db.get_setting("shop_phone", ""))
        return {
            "business_name": name,
            "business_phone": phone,
            "source": "local" if name else "unset",
            "editable": True,
            "configured": bool(name),
        }

    def business_name(self) -> str:
        return self.get_profile()["business_name"]

    def update_local(self, business_name: str | None = None, business_phone: str | None = None, actor: str = "owner") -> dict[str, Any]:
        """Update the standalone profile. Ignored while PhotoBG's profile is the source."""
        if self._external():
            return {**self.get_profile(), "saved": False, "notice": "Business Profile is managed by PhotoBG."}
        if business_name is not None:
            name = _clean(business_name)
            if len(name) > 80:
                raise ValueError("Business name must be 80 characters or fewer.")
            self.db.set_setting("shop_name", name, actor=actor)
        if business_phone is not None:
            self.db.set_setting("shop_phone", _clean(business_phone)[:20], actor=actor)
        return {**self.get_profile(), "saved": True}
