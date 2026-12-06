"""PhotoBG Integration Adapter (F11).

Provides read-only import/mapping from an external PhotoBG customer list
into Smart Customer Ledger without mutating existing PhotoBG databases.
"""

from __future__ import annotations

from typing import Any

from ledger.customers import CustomerService, DuplicateCustomerError, normalize_phone
from ledger.db import LedgerDB


def import_photobg_customers(
    db: LedgerDB,
    photobg_records: list[dict[str, Any]],
    actor: str = "photobg_adapter",
) -> dict[str, int]:
    """Safely map compatible PhotoBG customer records into Smart Customer Ledger.

    Never auto-merges or overwrites existing ledger customers.
    """
    svc = CustomerService(db)
    imported = 0
    skipped_duplicate = 0
    skipped_invalid = 0

    for rec in photobg_records:
        name = str(rec.get("name") or "").strip()
        phone = str(rec.get("phone") or rec.get("mobile") or "").strip()
        shared_id = str(rec.get("id") or rec.get("shared_customer_id") or "").strip() or None
        if not name or not phone:
            skipped_invalid += 1
            continue
        try:
            normalize_phone(phone)
            svc.create_customer(
                name=name,
                phone=phone,
                opening_balance_paise=0,
                shared_customer_id=shared_id,
                allow_duplicate=False,
                actor=actor,
            )
            imported += 1
        except DuplicateCustomerError:
            skipped_duplicate += 1
        except ValueError:
            skipped_invalid += 1

    return {
        "imported": imported,
        "skipped_duplicate": skipped_duplicate,
        "skipped_invalid": skipped_invalid,
    }


def enable_photobg_business_profile(load_photobg_profile) -> None:
    """PREPARED, NOT ACTIVE: call once during the approved PhotoBG integration.

    `load_photobg_profile()` must return PhotoBG's existing Business Profile, e.g.
    {"business_name": "...", "phone": "..."}. From then on WhatsApp captions, PDF/HTML
    statements, colour images and reports use PhotoBG's profile, and the ledger's own
    Business Name field becomes read-only (one shared profile, no duplicate settings).
    Standalone owner testing never calls this.
    """
    from ledger.business_profile import register_external_profile_provider

    register_external_profile_provider(load_photobg_profile)
