"""Subteam 3 workspace: Product Trust and Return Investigation (Members 5 & 6).

See docs/tasks/03_product_trust_and_returns.md for full task assignments.
"""

from __future__ import annotations

from typing import Any

from evidenceshop.artifacts import ArtifactStore
from evidenceshop.contracts import AuthResult, MessageEnvelope


# --- Member 5: Proof Coach, Authenticity Check & Buyer Verification ---


def check_item_authenticity(
    order: dict[str, Any],
    proof_photos: list[bytes],
    retry_count: int = 0,
) -> AuthResult:
    """T5.2–T5.3: Return consistent | suspicious | inconclusive (never flat 'fake')."""
    raise NotImplementedError("Subteam 3 / Member 5 — implement T5.2–T5.3")


def verify_seller_packet(
    buyer_order: dict[str, Any],
    seller_packet_envelope: MessageEnvelope,
    artifacts: ArtifactStore,
) -> MessageEnvelope:
    """T5.5: Independently check pinned policy_hash + return window math -> buyer_verification."""
    raise NotImplementedError("Subteam 3 / Member 5 — implement T5.5")


# --- Member 6: Seller Linear Pipeline, Policy Rules & Neutral Review ---


def run_seller_return_investigation(
    claim_envelope: MessageEnvelope,
    seller_order: dict[str, Any],
    artifacts: ArtifactStore,
) -> MessageEnvelope:
    """T6.2–T6.4: Linear pipeline (serial -> image -> pinned policy -> risk) -> seller_evidence_packet."""
    raise NotImplementedError("Subteam 3 / Member 6 — implement T6.2–T6.4")


def submit_reviewer_action(
    *,
    claim_id: str,
    outcome: str,
    rfi_count: int,
    rationale: str,
) -> list[MessageEnvelope]:
    """T6.5–T6.6: Enforce rfi_count <= 2; emit info_request or decision to both sides."""
    raise NotImplementedError("Subteam 3 / Member 6 — implement T6.5–T6.6")
