"""Rule 1: Two agents, two owners — pinned immutable artifacts & message exchange."""

from __future__ import annotations

from uuid import uuid4

import pytest

from evidenceshop.contracts import MessageEnvelope, MessageType
from evidenceshop.graphs.seller_agent import UnimplementedSellerHandlers, route_message


def test_pinned_artifact_hash_survives_catalog_update(seeded_env) -> None:
    store, catalog, seeded_order = seeded_env
    original_policy_hash = seeded_order["artifact_hashes"].policy_hash

    # Seller publishes a stricter policy version later.
    new_policy = store.put_json(
        {"product_id": "espresso-pro-x1", "return_window_days": 7, "clauses": []},
        artifact_type="policy",
        product_id="espresso-pro-x1",
        version="2.0",
    )
    catalog["espresso-pro-x1"]["current_hashes"].policy_hash = new_policy.sha256_hash

    assert seeded_order["artifact_hashes"].policy_hash == original_policy_hash
    assert seeded_order["artifact_hashes"].policy_hash != new_policy.sha256_hash
    assert store.get_json(original_policy_hash)["return_window_days"] == 30


def test_exchange_idempotency_prevents_duplicates(exchange, seeded_env) -> None:
    _, _, seeded_order = seeded_env
    corr_id = uuid4()
    env = MessageEnvelope(
        correlation_id=corr_id,
        idempotency_key="order-confirm-001",
        message_type=MessageType.ORDER_CONFIRMED,
        sender="buyer_agent",
        recipient="seller_agent",
        payload={
            "order_id": str(seeded_order["order_id"]),
            "product_id": seeded_order["product_id"],
            "serial_number": seeded_order["serial_number"],
            "artifact_hashes": seeded_order["artifact_hashes"].model_dump(mode="json"),
        },
    )
    first = exchange.publish(env)
    second = exchange.publish(env)

    assert first.id == second.id
    assert len(exchange.all_messages()) == 1


def test_seller_router_rejects_buyer_only_message_type(seeded_env) -> None:
    _, _, seeded_order = seeded_env
    offer = MessageEnvelope(
        correlation_id=uuid4(),
        idempotency_key="offer-1",
        message_type=MessageType.OFFER,
        sender="seller_agent",
        recipient="buyer_agent",
        payload={"session_id": str(seeded_order["session_id"]), "offers": []},
    )
    with pytest.raises(ValueError, match="does not accept"):
        route_message(offer, UnimplementedSellerHandlers())
