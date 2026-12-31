"""Typed Pydantic v2 message contracts and deterministic Outbound Privacy Gate."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

AgentRole = Literal["buyer_agent", "seller_agent", "reviewer"]

MAX_RFI_ROUNDS = 2

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_PHONE_RE = re.compile(r"(?:\+?\d[\d\s\-()]{7,}\d)")
_STREET_RE = re.compile(
    r"\b\d{1,5}\s+[A-Za-z0-9.\s]{2,30}\s+(?:st|street|ave|avenue|rd|road|blvd|boulevard|ln|lane|dr|drive)\b",
    re.IGNORECASE,
)


class MessageType(str, Enum):
    PRODUCT_REQUEST = "product_request"
    OFFER = "offer"
    ORDER_CONFIRMED = "order_confirmed"
    SUPPORT_TICKET = "support_ticket"
    SUPPORT_REPLY = "support_reply"
    RETURN_CLAIM_DRAFT = "return_claim_draft"
    RETURN_CLAIM = "return_claim"
    SELLER_EVIDENCE_PACKET = "seller_evidence_packet"
    BUYER_VERIFICATION = "buyer_verification"
    INFO_REQUEST = "info_request"
    INFO_RESPONSE = "info_response"
    DECISION = "decision"


class ClaimStatus(str, Enum):
    VERIFIED = "verified"
    CONTRADICTED = "contradicted"
    UNVERIFIED = "unverified"


class AuthResult(str, Enum):
    CONSISTENT = "consistent"
    SUSPICIOUS = "suspicious"
    INCONCLUSIVE = "inconclusive"


class ReviewOutcome(str, Enum):
    APPROVE = "approve"
    REJECT = "reject"
    REQUEST_MORE_INFO = "request_more_info"


class ArtifactHashes(BaseModel):
    """Immutable SHA-256 pointers into the shared read-only artifact store."""

    model_config = ConfigDict(extra="forbid")

    specs_hash: str | None = None
    manual_hash: str | None = None
    policy_hash: str | None = None
    product_image_hash: str | None = None
    review_bundle_hash: str | None = None


class PrivacyViolationError(ValueError):
    """Raised when an outbound Buyer->Seller payload violates Rule 2."""


def _iter_strings(obj: Any):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield str(k)
            yield from _iter_strings(v)
    elif isinstance(obj, (list, tuple, set)):
        for item in obj:
            yield from _iter_strings(item)


def assert_no_pii(data: Any) -> None:
    """Block obvious emails, phone numbers, and street addresses in outbound payloads."""
    for text in _iter_strings(data):
        if _EMAIL_RE.search(text):
            raise PrivacyViolationError("Email address detected in outbound payload.")
        if _PHONE_RE.search(text):
            raise PrivacyViolationError("Phone-like number detected in outbound payload.")
        if _STREET_RE.search(text):
            raise PrivacyViolationError("Street address pattern detected in outbound payload.")


# --- 1. Discovery payloads ---


class ProductRequestPayload(BaseModel):
    """Strict allow-list payload for anonymous Buyer -> Seller discovery."""

    model_config = ConfigDict(extra="forbid")

    session_id: UUID
    category: str = Field(min_length=1, max_length=64)
    required_attrs: dict[str, str | int | float | bool] = Field(default_factory=dict)
    preferred_attrs: dict[str, str | int | float | bool] = Field(default_factory=dict)
    share_price_range: bool = False
    price_bucket: str | None = Field(default=None, pattern=r"^\d+-\d+$")

    @model_validator(mode="after")
    def enforce_privacy(self) -> "ProductRequestPayload":
        if self.price_bucket is not None and not self.share_price_range:
            raise PrivacyViolationError(
                "price_bucket cannot be sent unless share_price_range=True."
            )
        assert_no_pii(self.model_dump())
        return self


class SellerClaim(BaseModel):
    model_config = ConfigDict(extra="forbid")

    field: str
    value: str | int | float | bool
    cited_artifact_hash: str | None = None
    cited_section: str | None = None


class OfferItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: str
    title: str
    price_cents: int = Field(ge=0)
    claims: list[SellerClaim] = Field(default_factory=list)
    artifact_hashes: ArtifactHashes


class OfferPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_id: UUID
    offers: list[OfferItem] = Field(default_factory=list)
    unmatched_constraints: list[str] = Field(default_factory=list)


# --- 2. Order confirmation payload ---


class OrderConfirmedPayload(BaseModel):
    """Links an ephemeral session_id to an order_id and pins artifact hashes."""

    model_config = ConfigDict(extra="forbid")

    order_id: UUID
    product_id: str
    serial_number: str = Field(min_length=1)
    artifact_hashes: ArtifactHashes

    @model_validator(mode="after")
    def require_pinned_hashes(self) -> "OrderConfirmedPayload":
        if not (
            self.artifact_hashes.specs_hash
            and self.artifact_hashes.manual_hash
            and self.artifact_hashes.policy_hash
        ):
            raise ValueError("order_confirmed must pin specs_hash, manual_hash, and policy_hash.")
        return self


# --- 3. Support payloads ---


class SupportTicketPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticket_id: UUID = Field(default_factory=uuid4)
    order_id: UUID
    product_id: str
    issue_category: Literal["how_to", "fault", "unknown_part", "other"]
    manual_query_summary: str = Field(max_length=500)
    photo_refs: list[str] = Field(default_factory=list)


class SupportReplyPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    order_id: UUID
    ticket_id: UUID
    resolution_text: str
    resolved_hint: bool = False


class ReturnClaimDraftPayload(BaseModel):
    """Seller proposes a draft claim; Buyer Agent must pause at interrupt() for consent."""

    model_config = ConfigDict(extra="forbid")

    order_id: UUID
    ticket_id: UUID
    defect_summary: str
    cited_manual_refs: list[str] = Field(default_factory=list)
    artifact_hashes: ArtifactHashes


# --- 4. Trust & Returns payloads ---


class ReturnClaimPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_id: UUID = Field(default_factory=uuid4)
    order_id: UUID
    consent_granted: bool
    auth_result: AuthResult
    proof_refs: list[str] = Field(default_factory=list)
    reason_summary: str = Field(max_length=600)

    @model_validator(mode="after")
    def require_explicit_consent(self) -> "ReturnClaimPayload":
        if not self.consent_granted:
            raise PrivacyViolationError("return_claim requires explicit buyer consent_granted=True.")
        return self


class SellerEvidencePacketPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_id: UUID
    serial_match: bool
    damage_findings: list[str] = Field(default_factory=list)
    cited_clause_ids: list[str] = Field(default_factory=list)
    risk_score: float = Field(ge=0.0, le=1.0)
    recommendation: Literal["recommend_approval", "list_inconsistencies"]
    gaps: list[str] = Field(default_factory=list)


class BuyerVerificationPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_id: UUID
    policy_hash_match: bool
    window_math_ok: bool
    discrepancies: list[str] = Field(default_factory=list)
    counter_evidence_refs: list[str] = Field(default_factory=list)


class InfoRequestPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_id: UUID
    rfi_round: int = Field(ge=1, le=MAX_RFI_ROUNDS)
    missing_items: list[str] = Field(min_length=1)
    prompt_text: str


class InfoResponsePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_id: UUID
    rfi_round: int = Field(ge=1, le=MAX_RFI_ROUNDS)
    added_proof_refs: list[str] = Field(default_factory=list)
    notes: str = Field(default="", max_length=600)


class DecisionPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    claim_id: UUID
    outcome: Literal["approve", "reject"]
    rationale: str
    cited_clause_ids: list[str] = Field(default_factory=list)
    evidence_summary: str


PAYLOAD_REGISTRY: dict[MessageType, type[BaseModel]] = {
    MessageType.PRODUCT_REQUEST: ProductRequestPayload,
    MessageType.OFFER: OfferPayload,
    MessageType.ORDER_CONFIRMED: OrderConfirmedPayload,
    MessageType.SUPPORT_TICKET: SupportTicketPayload,
    MessageType.SUPPORT_REPLY: SupportReplyPayload,
    MessageType.RETURN_CLAIM_DRAFT: ReturnClaimDraftPayload,
    MessageType.RETURN_CLAIM: ReturnClaimPayload,
    MessageType.SELLER_EVIDENCE_PACKET: SellerEvidencePacketPayload,
    MessageType.BUYER_VERIFICATION: BuyerVerificationPayload,
    MessageType.INFO_REQUEST: InfoRequestPayload,
    MessageType.INFO_RESPONSE: InfoResponsePayload,
    MessageType.DECISION: DecisionPayload,
}


class MessageEnvelope(BaseModel):
    """Typed cross-agent message envelope stored in exchange.messages."""

    model_config = ConfigDict(extra="forbid")

    id: UUID = Field(default_factory=uuid4)
    correlation_id: UUID
    idempotency_key: str = Field(min_length=1)
    schema_version: str = "1.0"
    message_type: MessageType
    sender: AgentRole
    recipient: AgentRole
    payload: dict[str, Any]
    artifact_hashes: ArtifactHashes = Field(default_factory=ArtifactHashes)
    status: Literal["pending", "claimed", "done", "dead_letter"] = "pending"
    retry_count: int = 0
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @model_validator(mode="after")
    def validate_payload_and_authority(self) -> "MessageEnvelope":
        model_cls = PAYLOAD_REGISTRY[self.message_type]
        validated = model_cls.model_validate(self.payload)
        self.payload = validated.model_dump(mode="json")

        # Rule 4: Only the neutral reviewer may issue final return decisions or RFI requests.
        if self.message_type in (MessageType.DECISION, MessageType.INFO_REQUEST):
            if self.sender != "reviewer":
                raise ValueError(
                    f"Only 'reviewer' may emit '{self.message_type.value}', got '{self.sender}'."
                )

        # Rule 2: Enforce outbound privacy gate for buyer_agent -> seller_agent.
        if self.sender == "buyer_agent" and self.recipient == "seller_agent":
            enforce_outbound_privacy(self.message_type, self.payload)

        return self


def enforce_outbound_privacy(message_type: MessageType, payload: dict[str, Any]) -> None:
    """Deterministic gate run on every Buyer -> Seller message."""
    if message_type == MessageType.PRODUCT_REQUEST:
        ProductRequestPayload.model_validate(payload)
    elif message_type == MessageType.RETURN_CLAIM:
        ReturnClaimPayload.model_validate(payload)
        assert_no_pii(payload.get("reason_summary", ""))
    elif message_type == MessageType.SUPPORT_TICKET:
        assert_no_pii(payload.get("manual_query_summary", ""))
    elif message_type == MessageType.INFO_RESPONSE:
        assert_no_pii(payload.get("notes", ""))
