"""Shared seeded fixtures matching supabase/seed/0001_seed_catalog_and_order.sql.

Allows all 3 subteams to develop and run offline tests against the exact same
category, 2 products, pinned artifacts, and standalone mock order.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import UUID

from evidenceshop.artifacts import InMemoryArtifactStore
from evidenceshop.contracts import ArtifactHashes

SEED_ORDER_ID = UUID("11111111-1111-1111-1111-111111111111")
SEED_SESSION_ID = UUID("22222222-2222-2222-2222-222222222222")
SEED_SERIAL_NUMBER = "EXPX1-2026-00042"
SEED_PURCHASED_AT = datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc)


def build_seed_environment() -> tuple[InMemoryArtifactStore, dict[str, dict[str, Any]], dict[str, Any]]:
    """Populate an InMemoryArtifactStore with 2 products + 1 mock order."""
    store = InMemoryArtifactStore()

    # Product 1: Espresso Pro X1
    x1_spec = store.put_json(
        {
            "product_id": "espresso-pro-x1",
            "pressure_bar": 15,
            "tank_liters": 2.0,
            "wattage": 1450,
            "width_cm": 28,
            "dual_boiler": True,
            "hidden_costs": {"filter_every_months": 2, "filter_price_cents": 1500},
        },
        artifact_type="spec",
        product_id="espresso-pro-x1",
        version="1.0",
        provenance={"source": "seller_catalog"},
    )
    x1_manual = store.put_json(
        {
            "product_id": "espresso-pro-x1",
            "chunks": [
                {
                    "page_ref": "p. 14",
                    "section": "Descaling",
                    "text": "Unplug the machine and wait until the brew head cools down completely.",
                    "safety_warnings": ["Hot surface / electrical shock risk."],
                },
                {
                    "page_ref": "p. 15",
                    "section": "Descaling",
                    "text": "Fill the water tank with descaling solution up to the MAX line and run the descale cycle.",
                    "safety_warnings": ["Use only manufacturer-approved descaler."],
                },
            ],
        },
        artifact_type="manual",
        product_id="espresso-pro-x1",
        version="1.0",
        provenance={"source": "manufacturer_manual"},
    )
    x1_policy = store.put_json(
        {
            "product_id": "espresso-pro-x1",
            "return_window_days": 30,
            "clauses": [
                {"clause_id": "POL-1", "text": "Returns accepted within 30 days of delivery."},
                {"clause_id": "POL-2", "text": "Defects and transit damage require photo + serial verification."},
                {"clause_id": "POL-3", "text": "Missing serial numbers are routed to manual review."},
            ],
        },
        artifact_type="policy",
        product_id="espresso-pro-x1",
        version="1.0",
        provenance={"source": "seller_policy"},
    )
    x1_img = store.put_bytes(
        b"PNG_PLACEHOLDER_ESPRESSO_PRO_X1",
        artifact_type="product_image",
        product_id="espresso-pro-x1",
        version="1.0",
        ext="png",
        provenance={"source": "seller_catalog"},
    )
    x1_reviews = store.put_json(
        {
            "reviews": [
                {"rating": 5, "text": "Consistent crema and solid steam wand.", "verified_purchase": True},
                {"rating": 4, "text": "Takes a minute to warm up.", "verified_purchase": True},
            ]
        },
        artifact_type="review_bundle",
        product_id="espresso-pro-x1",
        version="1.0",
        provenance={"source": "seller_supplied", "verified_purchase": True},
    )

    # Product 2: Brew Compact Mini
    mini_spec = store.put_json(
        {
            "product_id": "brew-compact-mini",
            "pressure_bar": 9,
            "tank_liters": 1.1,
            "wattage": 1100,
            "width_cm": 19,
            "dual_boiler": False,
            "hidden_costs": {"filter_every_months": 3, "filter_price_cents": 1200},
        },
        artifact_type="spec",
        product_id="brew-compact-mini",
        version="1.0",
        provenance={"source": "seller_catalog"},
    )
    mini_manual = store.put_json(
        {
            "product_id": "brew-compact-mini",
            "chunks": [
                {
                    "page_ref": "p. 8",
                    "section": "Cleaning",
                    "text": "Remove the portafilter and rinse under warm water after each brew.",
                    "safety_warnings": ["Wait for steam pressure to drop before unlocking."],
                }
            ],
        },
        artifact_type="manual",
        product_id="brew-compact-mini",
        version="1.0",
        provenance={"source": "manufacturer_manual"},
    )
    mini_policy = store.put_json(
        {
            "product_id": "brew-compact-mini",
            "return_window_days": 14,
            "clauses": [
                {"clause_id": "MINI-1", "text": "Returns accepted within 14 days of delivery."},
            ],
        },
        artifact_type="policy",
        product_id="brew-compact-mini",
        version="1.0",
        provenance={"source": "seller_policy"},
    )
    mini_img = store.put_bytes(
        b"PNG_PLACEHOLDER_BREW_COMPACT_MINI",
        artifact_type="product_image",
        product_id="brew-compact-mini",
        version="1.0",
        ext="png",
        provenance={"source": "seller_catalog"},
    )
    mini_reviews = store.put_json(
        {
            "reviews": [
                {"rating": 5, "text": "Best machine ever!!!", "verified_purchase": False},
            ]
        },
        artifact_type="review_bundle",
        product_id="brew-compact-mini",
        version="1.0",
        provenance={"source": "seller_supplied", "verified_purchase": False},
    )

    x1_hashes = ArtifactHashes(
        specs_hash=x1_spec.sha256_hash,
        manual_hash=x1_manual.sha256_hash,
        policy_hash=x1_policy.sha256_hash,
        product_image_hash=x1_img.sha256_hash,
        review_bundle_hash=x1_reviews.sha256_hash,
    )
    mini_hashes = ArtifactHashes(
        specs_hash=mini_spec.sha256_hash,
        manual_hash=mini_manual.sha256_hash,
        policy_hash=mini_policy.sha256_hash,
        product_image_hash=mini_img.sha256_hash,
        review_bundle_hash=mini_reviews.sha256_hash,
    )

    catalog: dict[str, dict[str, Any]] = {
        "espresso-pro-x1": {
            "product_id": "espresso-pro-x1",
            "category": "espresso-machines",
            "title": "Espresso Pro X1",
            "price_cents": 34900,
            "structured_spec": store.get_json(x1_spec.sha256_hash),
            "current_hashes": x1_hashes,
        },
        "brew-compact-mini": {
            "product_id": "brew-compact-mini",
            "category": "espresso-machines",
            "title": "Brew Compact Mini",
            "price_cents": 18900,
            "structured_spec": store.get_json(mini_spec.sha256_hash),
            "current_hashes": mini_hashes,
        },
    }

    seeded_order: dict[str, Any] = {
        "order_id": SEED_ORDER_ID,
        "session_id": SEED_SESSION_ID,
        "product_id": "espresso-pro-x1",
        "serial_number": SEED_SERIAL_NUMBER,
        "purchased_at": SEED_PURCHASED_AT,
        "artifact_hashes": x1_hashes.model_copy(deep=True),
    }

    return store, catalog, seeded_order
