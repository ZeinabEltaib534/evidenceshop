"""Rule 4: Return results are recommendations — human-in-the-loop & reviewer authority."""

from __future__ import annotations

from uuid import uuid4

import pytest
from pydantic import ValidationError

from evidenceshop.contracts import MAX_RFI_ROUNDS, MessageEnvelope, MessageType
from evidenceshop.graphs.buyer_agent import BuyerState, dispatch_inbound_for_buyer


def test_seller_cannot_emit_final_decision() -> None:
    with pytest.raises(ValueError, match="Only 'reviewer' may emit 'decision'"):
        MessageEnvelope(
            correlation_id=uuid4(),
            idempotency_key="seller-decision-forbidden",
            message_type=MessageType.DECISION,
            sender="seller_agent",
            recipient="buyer_agent",
            payload={
                "claim_id": str(uuid4()),
                "outcome": "reject",
                "rationale": "Auto rejected",
                "cited_clause_ids": ["POL-1"],
                "evidence_summary": "Seller unilaterally rejected",
            },
        )


def test_return_claim_draft_triggers_buyer_consent_interrupt(seeded_env) -> None:
    _, _, seeded_order = seeded_env
    draft = MessageEnvelope(
        correlation_id=uuid4(),
        idempotency_key="draft-001",
        message_type=MessageType.RETURN_CLAIM_DRAFT,
        sender="seller_agent",
        recipient="buyer_agent",
        payload={
            "order_id": str(seeded_order["order_id"]),
            "ticket_id": str(uuid4()),
            "defect_summary": "Pump valve defect confirmed from pressure symptoms.",
            "cited_manual_refs": ["p. 14"],
            "artifact_hashes": seeded_order["artifact_hashes"].model_dump(mode="json"),
        },
    )

    state: BuyerState = {"session_id": seeded_order["session_id"]}
    updated = dispatch_inbound_for_buyer(state, draft)

    assert updated["pending_interrupt"] is not None
    assert updated["pending_interrupt"]["kind"] == "return_claim_consent"


def test_rfi_round_capped_at_max() -> None:
    with pytest.raises(ValidationError):
        MessageEnvelope(
            correlation_id=uuid4(),
            idempotency_key="rfi-over-cap",
            message_type=MessageType.INFO_REQUEST,
            sender="reviewer",
            recipient="buyer_agent",
            payload={
                "claim_id": str(uuid4()),
                "rfi_round": MAX_RFI_ROUNDS + 1,
                "missing_items": ["clear serial photo"],
                "prompt_text": "One more photo please",
            },
        )
