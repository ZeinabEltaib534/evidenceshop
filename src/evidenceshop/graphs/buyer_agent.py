"""Shared Buyer Agent base state, intent router stub, and interrupt helpers.

Keep private Buyer fields (such as ``max_budget_private``) strictly inside this
schema. All outbound messages to Seller must go through ``enforce_outbound_privacy``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, TypedDict
from uuid import UUID

from evidenceshop.contracts import (
    ArtifactHashes,
    MessageEnvelope,
    MessageType,
    ProductRequestPayload,
)

BuyerIntent = Literal["discovery", "support", "returns", "clarify"]


class BuyerState(TypedDict, total=False):
    session_id: UUID
    order_id: UUID | None
    intent: BuyerIntent
    user_message: str
    # Private fields — NEVER sent directly to Seller
    max_budget_private: float | None
    share_price_range: bool
    price_bucket: str | None
    # Subgraph context
    question_count: int
    rfi_count: int
    pending_interrupt: dict[str, Any] | None
    offers: list[dict[str, Any]]
    pinned_hashes: ArtifactHashes
    support_solved: bool | None
    last_decision: dict[str, Any] | None


@dataclass(frozen=True)
class HumanInterruptRequest:
    """Standard payload passed to LangGraph ``interrupt()`` for buyer consent."""

    kind: Literal["price_range_consent", "return_claim_consent", "info_request"]
    summary: str
    options: list[str] = field(default_factory=lambda: ["approve", "decline"])
    metadata: dict[str, Any] = field(default_factory=dict)


def route_buyer_intent(user_message: str) -> BuyerIntent:
    """Deterministic fallback intent router stub.

    Replace or wrap with an LLM classifier in Phase 1/2; returns ``'clarify'``
    whenever confidence is low.
    """
    text = user_message.lower()
    if any(k in text for k in ("return", "refund", "fake", "counterfeit", "serial", "damaged")):
        return "returns"
    if any(k in text for k in ("how to", "manual", "descale", "clean", "part", "error", "broken", "leak")):
        return "support"
    if any(k in text for k in ("buy", "recommend", "looking for", "compare", "espresso", "price")):
        return "discovery"
    return "clarify"


def build_product_request_envelope(
    *,
    correlation_id: UUID,
    idempotency_key: str,
    payload: ProductRequestPayload,
) -> MessageEnvelope:
    """Create a Privacy-Gate-validated ``product_request`` envelope."""
    return MessageEnvelope(
        correlation_id=correlation_id,
        idempotency_key=idempotency_key,
        message_type=MessageType.PRODUCT_REQUEST,
        sender="buyer_agent",
        recipient="seller_agent",
        payload=payload.model_dump(mode="json"),
    )


def dispatch_inbound_for_buyer(state: BuyerState, envelope: MessageEnvelope) -> BuyerState:
    """Update BuyerState cleanly when polling messages addressed to buyer_agent."""
    next_state: BuyerState = dict(state)
    msg_type = envelope.message_type

    if msg_type == MessageType.OFFER:
        next_state["offers"] = envelope.payload.get("offers", [])
    elif msg_type == MessageType.RETURN_CLAIM_DRAFT:
        # Rule 4: Never open a claim automatically — always pause for buyer consent.
        next_state["pending_interrupt"] = {
            "kind": "return_claim_consent",
            "summary": envelope.payload.get("defect_summary", "Review draft return claim"),
            "draft": envelope.payload,
        }
    elif msg_type == MessageType.INFO_REQUEST:
        next_state["rfi_count"] = int(envelope.payload.get("rfi_round", 1))
        next_state["pending_interrupt"] = {
            "kind": "info_request",
            "summary": envelope.payload.get("prompt_text", "Additional evidence requested"),
            "request": envelope.payload,
        }
    elif msg_type == MessageType.DECISION:
        next_state["last_decision"] = envelope.payload
    elif msg_type == MessageType.SUPPORT_REPLY:
        next_state["support_solved"] = envelope.payload.get("resolved_hint", False)

    return next_state
