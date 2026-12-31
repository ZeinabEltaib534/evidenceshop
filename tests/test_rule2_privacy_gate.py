"""Rule 2: Private stays private — Outbound Privacy Gate enforcement."""

from __future__ import annotations

from uuid import uuid4

import pytest
from pydantic import ValidationError

from evidenceshop.contracts import (
    MessageEnvelope,
    MessageType,
    ProductRequestPayload,
)


def test_product_request_allows_clean_anonymous_payload() -> None:
    req = ProductRequestPayload(
        session_id=uuid4(),
        category="espresso-machines",
        required_attrs={"dual_boiler": True},
        share_price_range=True,
        price_bucket="200-400",
    )
    assert req.price_bucket == "200-400"


def test_price_bucket_rejected_without_consent() -> None:
    with pytest.raises(ValidationError, match="share_price_range=True"):
        ProductRequestPayload(
            session_id=uuid4(),
            category="espresso-machines",
            share_price_range=False,
            price_bucket="200-400",
        )


def test_extra_private_field_max_budget_rejected() -> None:
    with pytest.raises(ValidationError):
        ProductRequestPayload.model_validate(
            {
                "session_id": str(uuid4()),
                "category": "espresso-machines",
                "max_budget": 350,
            }
        )


@pytest.mark.parametrize(
    "pii_value",
    [
        "contact me at alice@example.com",
        "call +1 555-234-5678",
        "ship to 123 Main Street",
    ],
)
def test_pii_blocked_in_product_request(pii_value: str) -> None:
    with pytest.raises(ValidationError):
        ProductRequestPayload(
            session_id=uuid4(),
            category="espresso-machines",
            required_attrs={"notes": pii_value},
        )


def test_return_claim_requires_explicit_consent() -> None:
    with pytest.raises(ValidationError, match="consent_granted=True"):
        MessageEnvelope(
            correlation_id=uuid4(),
            idempotency_key="claim-no-consent",
            message_type=MessageType.RETURN_CLAIM,
            sender="buyer_agent",
            recipient="seller_agent",
            payload={
                "order_id": str(uuid4()),
                "consent_granted": False,
                "auth_result": "suspicious",
                "proof_refs": ["buyer-proof/1/receipt.jpg"],
                "reason_summary": "Serial mismatch on delivery",
            },
        )
