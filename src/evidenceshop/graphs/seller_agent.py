"""Deterministic non-LLM Seller Agent message-type router.

Design clarification:
- Only this router is strictly LLM-free (switch on ``message_type``).
- Downstream handler nodes use deterministic rules, retrieval, and optional
  vision/OCR models—never open-ended LLM policy judgment.
"""

from __future__ import annotations

from typing import Any, Protocol, TypedDict

from evidenceshop.contracts import MessageEnvelope, MessageType
from evidenceshop.exchange import MessageExchange


class SellerState(TypedDict, total=False):
    catalog: dict[str, dict[str, Any]]
    orders: dict[str, dict[str, Any]]
    issues_log: list[dict[str, Any]]


class SellerHandlers(Protocol):
    """Subteams plug their deterministic Seller handlers into this interface."""

    def handle_product_request(self, envelope: MessageEnvelope) -> list[MessageEnvelope]: ...
    def handle_order_confirmed(self, envelope: MessageEnvelope) -> list[MessageEnvelope]: ...
    def handle_support_ticket(self, envelope: MessageEnvelope) -> list[MessageEnvelope]: ...
    def handle_return_claim(self, envelope: MessageEnvelope) -> list[MessageEnvelope]: ...
    def handle_info_response(self, envelope: MessageEnvelope) -> list[MessageEnvelope]: ...


class UnimplementedSellerHandlers:
    """Default base handlers so every subteam can override only its own methods."""

    def handle_product_request(self, envelope: MessageEnvelope) -> list[MessageEnvelope]:
        return []

    def handle_order_confirmed(self, envelope: MessageEnvelope) -> list[MessageEnvelope]:
        return []

    def handle_support_ticket(self, envelope: MessageEnvelope) -> list[MessageEnvelope]:
        return []

    def handle_return_claim(self, envelope: MessageEnvelope) -> list[MessageEnvelope]:
        return []

    def handle_info_response(self, envelope: MessageEnvelope) -> list[MessageEnvelope]:
        return []


def route_message(
    envelope: MessageEnvelope,
    handlers: SellerHandlers,
    exchange: MessageExchange | None = None,
) -> list[MessageEnvelope]:
    """Dispatch an inbound message strictly by ``message_type`` (zero LLM)."""
    dispatch_map = {
        MessageType.PRODUCT_REQUEST: handlers.handle_product_request,
        MessageType.ORDER_CONFIRMED: handlers.handle_order_confirmed,
        MessageType.SUPPORT_TICKET: handlers.handle_support_ticket,
        MessageType.RETURN_CLAIM: handlers.handle_return_claim,
        MessageType.INFO_RESPONSE: handlers.handle_info_response,
    }
    handler = dispatch_map.get(envelope.message_type)
    if handler is None:
        raise ValueError(
            f"Seller router does not accept message_type='{envelope.message_type.value}'."
        )

    replies = handler(envelope)
    if exchange is not None:
        for reply in replies:
            exchange.publish(reply)
        exchange.mark_done(envelope.id)
    return replies
