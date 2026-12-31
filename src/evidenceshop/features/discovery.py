"""Subteam 1 workspace: Smart Product Discovery (Members 1 & 2).

See docs/tasks/01_smart_product_discovery.md for full task assignments.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from evidenceshop.contracts import (
    ClaimStatus,
    MessageEnvelope,
    OfferItem,
    SellerClaim,
)


@dataclass(frozen=True)
class VerifiedClaim:
    claim: SellerClaim
    status: ClaimStatus
    evidence_note: str


@dataclass(frozen=True)
class RankedOffer:
    offer: OfferItem
    fit_score: float
    verified_claims: list[VerifiedClaim]
    trade_offs: str


# --- Member 1: Buyer Discovery Flow, Privacy & Order Handoff ---


def extract_discovery_request(user_message: str) -> dict[str, Any]:
    """T1.2: Extract structured required/preferred attrs and missing fields."""
    raise NotImplementedError("Subteam 1 / Member 1 — implement T1.2")


# --- Member 2: Seller Matcher, Claim Verifier & Fit Ranker ---


def match_catalog_offers(
    request_envelope: MessageEnvelope,
    catalog: dict[str, dict[str, Any]],
) -> MessageEnvelope:
    """T2.2: Deterministic catalog search returning offer + unmatched_constraints."""
    raise NotImplementedError("Subteam 1 / Member 2 — implement T2.2")


def verify_and_rank_offers(
    offers: list[OfferItem],
    required_attrs: dict[str, Any],
    preferred_attrs: dict[str, Any],
) -> list[RankedOffer]:
    """T2.4–T2.6: Verify claims in <untrusted_source>, weight reviews, rank by fit."""
    raise NotImplementedError("Subteam 1 / Member 2 — implement T2.4–T2.6")
