"""Subteam 1 implementation: Smart Product Discovery (Members 1 & 2).

Design principles:
- Completely decoupled from seed data and Supabase (works with any catalog dict
  or ``SellerCatalogRepository`` + any ``ArtifactStore``).
- Seller matching & order recording are 100% deterministic (zero LLM).
- Buyer side uses Gemini (``langchain-google-genai``) behind ``NeedExtractor``
  for structured attribute extraction, with a generic offline fallback.
- All retrieved seller text/specs/reviews are wrapped with ``wrap_untrusted_source``.
- Ranking is strictly by fit, review provenance, and claim accuracy — never payment.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Protocol
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field

from evidenceshop.artifacts import ArtifactStore
from evidenceshop.config import Settings, load_settings
from evidenceshop.contracts import (
    ArtifactHashes,
    ClaimStatus,
    MessageEnvelope,
    MessageType,
    OfferItem,
    OfferPayload,
    OrderConfirmedPayload,
    SellerClaim,
)
from evidenceshop.features.discovery_store import (
    BuyerOrderRepository,
    InMemorySellerCatalogRepository,
    SellerCatalogRepository,
)
from evidenceshop.graphs.seller_agent import UnimplementedSellerHandlers
from evidenceshop.untrusted import wrap_untrusted_source

_KEY_VALUE_RE = re.compile(r"\b([a-z][a-z0-9_]*)\s*(?:=|:)\s*([^\s,;]+)", re.IGNORECASE)
_CATEGORY_RE = re.compile(r"\bcategory\s*(?:=|:)\s*([a-z0-9_-]+)", re.IGNORECASE)
_PRICE_BUCKET_RE = re.compile(r"^(\d+)-(\d+)$")

# Scoring weights (transparent, deterministic, zero payment bias)
_REQUIRED_MATCH_WEIGHT = 0.45
_PREFERRED_MATCH_WEIGHT = 0.25
_REVIEW_WEIGHT = 0.30
_CONTRADICTED_PENALTY = 0.35
_UNVERIFIED_PENALTY = 0.05


# ---------------------------------------------------------------------------
# Public dataclasses & structured extraction schema
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class VerifiedClaim:
    claim: SellerClaim
    status: ClaimStatus
    evidence_note: str


@dataclass(frozen=True)
class ReviewInsights:
    weighted_rating: float | None
    verified_count: int
    unverified_count: int
    highlights: list[str] = field(default_factory=list)
    low_data: bool = True


@dataclass(frozen=True)
class RankedOffer:
    offer: OfferItem
    fit_score: float
    verified_claims: list[VerifiedClaim]
    trade_offs: str
    review_insights: ReviewInsights | None = None
    hidden_costs: dict[str, Any] = field(default_factory=dict)
    space_fit_note: str = "deferred_phase_2"


class ExtractedNeed(BaseModel):
    """Structured need extracted from a buyer message (used with Gemini)."""

    model_config = ConfigDict(extra="forbid")

    category: str | None = Field(
        default=None,
        description="Product category slug, e.g. 'espresso-machines', 'laptops', etc.",
    )
    required_attrs: dict[str, str | int | float | bool] = Field(
        default_factory=dict,
        description="Hard must-have attribute constraints expressed as key-value pairs.",
    )
    preferred_attrs: dict[str, str | int | float | bool] = Field(
        default_factory=dict,
        description="Nice-to-have preferences expressed as key-value pairs.",
    )
    missing_fields: list[str] = Field(
        default_factory=list,
        description="Critical missing details needed before searching the catalog.",
    )
    clarifying_question: str | None = Field(
        default=None,
        description="One concise clarifying question if missing_fields is non-empty.",
    )


class NeedExtractor(Protocol):
    def extract(
        self,
        user_message: str,
        *,
        existing_context: dict[str, Any] | None = None,
    ) -> ExtractedNeed: ...


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


def parse_price_bucket(price_bucket: str) -> tuple[int, int]:
    """Convert whole-USD ``'min-max'`` string to inclusive ``(min_cents, max_cents)``."""
    match = _PRICE_BUCKET_RE.match(price_bucket.strip())
    if not match:
        raise ValueError(f"Invalid price_bucket format '{price_bucket}'; expected '<min>-<max>'.")
    low_usd, high_usd = int(match.group(1)), int(match.group(2))
    if low_usd > high_usd:
        raise ValueError(f"Invalid price_bucket '{price_bucket}': min exceeds max.")
    return low_usd * 100, high_usd * 100


def _coerce_scalar(raw: str) -> str | int | float | bool:
    lower = raw.lower()
    if lower in ("true", "yes"):
        return True
    if lower in ("false", "no"):
        return False
    try:
        return int(raw)
    except ValueError:
        pass
    try:
        return float(raw)
    except ValueError:
        return raw


def _values_match(expected: Any, actual: Any) -> bool:
    """Generic equality comparison tolerant of int/float and string casing."""
    if isinstance(expected, bool) or isinstance(actual, bool):
        return bool(expected) is bool(actual) and type(expected) is type(actual)
    if isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
        return float(expected) == float(actual)
    if isinstance(expected, str) and isinstance(actual, str):
        return expected.strip().lower() == actual.strip().lower()
    return expected == actual


def _to_hashes(raw: Any) -> ArtifactHashes:
    if isinstance(raw, ArtifactHashes):
        return raw.model_copy(deep=True)
    if isinstance(raw, dict):
        return ArtifactHashes.model_validate(raw)
    return ArtifactHashes()


def _default_claims_builder(product: dict[str, Any], hashes: ArtifactHashes) -> list[SellerClaim]:
    """Generate structured SellerClaim entries generically from ``structured_spec``."""
    spec = product.get("structured_spec", {})
    claims: list[SellerClaim] = []
    for key, value in spec.items():
        if key == "product_id":
            continue
        if isinstance(value, (str, int, float, bool)):
            claims.append(
                SellerClaim(
                    field=key,
                    value=value,
                    cited_artifact_hash=hashes.specs_hash,
                    cited_section="structured_spec",
                )
            )
    return claims


# ---------------------------------------------------------------------------
# Member 1: Buyer Need Extraction (Gemini + deterministic generic fallback)
# ---------------------------------------------------------------------------


class GeminiNeedExtractor:
    """Buyer-side structured attribute extractor powered by Google Gemini.

    Uses ``langchain-google-genai`` with structured output so the Buyer LLM
    only emits ``ExtractedNeed`` fields (never PII/private budget to Seller).
    """

    def __init__(
        self,
        *,
        settings: Settings | None = None,
        model: str | None = None,
        temperature: float = 0.0,
    ) -> None:
        cfg = settings or load_settings()
        api_key = cfg.google_api_key or cfg.llm_api_key
        if not api_key:
            raise RuntimeError(
                "GOOGLE_API_KEY (or LLM_API_KEY) must be set to use GeminiNeedExtractor."
            )
        from langchain_google_genai import ChatGoogleGenerativeAI  # type: ignore[import-not-found]

        llm = ChatGoogleGenerativeAI(
            model=model or cfg.gemini_model,
            google_api_key=api_key,
            temperature=temperature,
        )
        self._structured_llm = llm.with_structured_output(ExtractedNeed)

    def extract(
        self,
        user_message: str,
        *,
        existing_context: dict[str, Any] | None = None,
    ) -> ExtractedNeed:
        ctx_json = json.dumps(existing_context or {}, sort_keys=True)
        prompt = (
            "You are the Buyer Agent's Discovery need extractor.\n"
            "Extract product category, required_attrs (must-have key-value constraints), "
            "and preferred_attrs (nice-to-have key-value preferences).\n"
            "Do NOT include emails, phone numbers, street addresses, or exact max budget "
            "in required_attrs or preferred_attrs.\n"
            "If category is unclear, leave category=null, list 'category' in missing_fields, "
            "and ask ONE short clarifying_question.\n"
            f"Existing context: {ctx_json}\n"
            f"Buyer message: {user_message}"
        )
        result = self._structured_llm.invoke(prompt)
        return result if isinstance(result, ExtractedNeed) else ExtractedNeed.model_validate(result)


def _fallback_extract(
    user_message: str,
    existing_context: dict[str, Any] | None = None,
) -> ExtractedNeed:
    """Generic offline extractor (no product-specific hardcoding).

    Supports explicit ``category:<slug>`` and ``attr=val`` / ``attr:val`` syntax
    for deterministic local testing without an LLM API key.
    """
    ctx = existing_context or {}
    category = ctx.get("category")
    required_attrs: dict[str, str | int | float | bool] = dict(ctx.get("required_attrs", {}))
    preferred_attrs: dict[str, str | int | float | bool] = dict(ctx.get("preferred_attrs", {}))

    cat_match = _CATEGORY_RE.search(user_message)
    if cat_match:
        category = cat_match.group(1).lower()

    for key, raw_val in _KEY_VALUE_RE.findall(user_message):
        norm_key = key.lower()
        if norm_key in ("category", "max_budget", "budget", "email", "phone", "address"):
            continue
        required_attrs[norm_key] = _coerce_scalar(raw_val)

    missing_fields: list[str] = []
    clarifying_question: str | None = None
    if not category:
        missing_fields.append("category")
        clarifying_question = "Which product category are you shopping for?"

    return ExtractedNeed(
        category=category,
        required_attrs=required_attrs,
        preferred_attrs=preferred_attrs,
        missing_fields=missing_fields,
        clarifying_question=clarifying_question,
    )


def extract_discovery_request(
    user_message: str,
    *,
    extractor: NeedExtractor | None = None,
    existing_context: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """T1.2: Extract structured required/preferred attrs and missing fields.

    Pass ``GeminiNeedExtractor()`` in live runs, or leave ``extractor=None`` for
    offline deterministic parsing.
    """
    if extractor is not None:
        extracted = extractor.extract(user_message, existing_context=existing_context)
    else:
        extracted = _fallback_extract(user_message, existing_context=existing_context)
    return extracted.model_dump(mode="json")


def build_order_confirmed_envelope(
    offer: OfferItem,
    *,
    session_id: UUID,
    serial_number: str,
    correlation_id: UUID | None = None,
    buyer_repo: BuyerOrderRepository | None = None,
    seller_id: str = "default-seller",
    idempotency_key: str | None = None,
) -> tuple[MessageEnvelope, dict[str, Any]]:
    """T1.6: Create ``order_confirmed`` linking a NEW ``order_id`` (!= ``session_id``).

    Pins ``artifact_hashes`` in both the outbound message and ``buyer_repo`` and
    returns a starter Proof-Saving Coach checklist for Subteam 3.
    """
    order_id = uuid4()
    while order_id == session_id:
        order_id = uuid4()

    pinned = offer.artifact_hashes.model_copy(deep=True)
    payload = OrderConfirmedPayload(
        order_id=order_id,
        product_id=offer.product_id,
        serial_number=serial_number,
        artifact_hashes=pinned,
    )

    if buyer_repo is not None:
        buyer_repo.save_order(
            {
                "order_id": order_id,
                "session_id": session_id,
                "product_id": offer.product_id,
                "seller_id": seller_id,
                "serial_number": serial_number,
                "artifact_hashes": pinned,
                "purchased_at": datetime.now(timezone.utc),
            }
        )

    envelope = MessageEnvelope(
        correlation_id=correlation_id or uuid4(),
        idempotency_key=idempotency_key or f"order-confirmed:{order_id}",
        message_type=MessageType.ORDER_CONFIRMED,
        sender="buyer_agent",
        recipient="seller_agent",
        payload=payload.model_dump(mode="json"),
        artifact_hashes=pinned,
    )
    proof_checklist = {
        "order_id": str(order_id),
        "product_id": offer.product_id,
        "required_proofs": ["receipt_photo", "serial_barcode_photo", "product_angle_photos"],
        "pinned_hashes": pinned.model_dump(mode="json"),
    }
    return envelope, proof_checklist


# ---------------------------------------------------------------------------
# Member 2: Seller Deterministic Matcher & Order Recorder (NO LLM)
# ---------------------------------------------------------------------------


def match_catalog_offers(
    request_envelope: MessageEnvelope,
    catalog: dict[str, dict[str, Any]],
    *,
    claims_builder: Callable[[dict[str, Any], ArtifactHashes], list[SellerClaim]] | None = None,
) -> MessageEnvelope:
    """T2.2: Deterministic catalog search returning ``offer`` + ``unmatched_constraints``.

    Works on any category and attribute dictionary (zero LLM, zero hardcoding).
    """
    if request_envelope.message_type != MessageType.PRODUCT_REQUEST:
        raise ValueError(
            f"match_catalog_offers expects 'product_request', got '{request_envelope.message_type.value}'."
        )

    req = request_envelope.payload
    session_id = UUID(str(req["session_id"]))
    category = str(req["category"]).strip().lower()
    required_attrs: dict[str, Any] = req.get("required_attrs", {})
    share_price_range = bool(req.get("share_price_range", False))
    price_bucket = req.get("price_bucket")

    price_range_cents: tuple[int, int] | None = None
    if share_price_range and price_bucket:
        price_range_cents = parse_price_bucket(str(price_bucket))

    # Step 1: filter by category
    category_candidates = [
        item
        for item in catalog.values()
        if str(item.get("category", "")).strip().lower() == category
    ]

    unmatched: set[str] = set()
    if not category_candidates:
        unmatched.add(f"category={category}")

    matched_items: list[OfferItem] = []
    build_claims = claims_builder or _default_claims_builder

    # Track per-constraint failures across category candidates to explain 0-match clearly
    attr_passed = {k: False for k in required_attrs}
    price_passed = price_range_cents is None

    for item in category_candidates:
        spec = item.get("structured_spec", {})
        price_cents = int(item.get("price_cents", 0))
        all_ok = True

        for key, expected in required_attrs.items():
            if key in spec and _values_match(expected, spec[key]):
                attr_passed[key] = True
            else:
                all_ok = False

        if price_range_cents is not None:
            low_c, high_c = price_range_cents
            if low_c <= price_cents <= high_c:
                price_passed = True
            else:
                all_ok = False

        if all_ok:
            hashes = _to_hashes(item.get("current_hashes", {}))
            matched_items.append(
                OfferItem(
                    product_id=item["product_id"],
                    title=item["title"],
                    price_cents=price_cents,
                    claims=build_claims(item, hashes),
                    artifact_hashes=hashes,
                )
            )

    if not matched_items and category_candidates:
        for key, passed in attr_passed.items():
            if not passed:
                unmatched.add(f"{key}={required_attrs[key]}")
        if not price_passed and price_bucket:
            unmatched.add(f"price_bucket={price_bucket}")
        # Edge case: every constraint matched at least one product individually,
        # but no single product satisfied all constraints together.
        if not unmatched:
            unmatched.add("combined_constraints")

    offer_payload = OfferPayload(
        session_id=session_id,
        offers=matched_items,
        unmatched_constraints=sorted(unmatched),
    )
    return MessageEnvelope(
        correlation_id=request_envelope.correlation_id,
        idempotency_key=f"offer:{request_envelope.id}",
        message_type=MessageType.OFFER,
        sender="seller_agent",
        recipient="buyer_agent",
        payload=offer_payload.model_dump(mode="json"),
    )


class DiscoverySellerHandlers(UnimplementedSellerHandlers):
    """Seller-side Discovery handler plug-in for ``seller_agent.route_message()``."""

    def __init__(
        self,
        catalog_repo: SellerCatalogRepository | dict[str, dict[str, Any]],
        *,
        claims_builder: Callable[[dict[str, Any], ArtifactHashes], list[SellerClaim]] | None = None,
    ) -> None:
        if isinstance(catalog_repo, dict):
            self._repo: SellerCatalogRepository = InMemorySellerCatalogRepository(catalog_repo)
        else:
            self._repo = catalog_repo
        self._claims_builder = claims_builder

    @property
    def repo(self) -> SellerCatalogRepository:
        return self._repo

    def handle_product_request(self, envelope: MessageEnvelope) -> list[MessageEnvelope]:
        catalog = self._repo.list_catalog()
        return [
            match_catalog_offers(envelope, catalog, claims_builder=self._claims_builder)
        ]

    def handle_order_confirmed(self, envelope: MessageEnvelope) -> list[MessageEnvelope]:
        payload = envelope.payload
        self._repo.save_order(
            {
                "order_id": UUID(str(payload["order_id"])),
                "product_id": payload["product_id"],
                "serial_number": payload["serial_number"],
                "artifact_hashes": _to_hashes(payload["artifact_hashes"]),
            }
        )
        return []


# ---------------------------------------------------------------------------
# Member 2: Buyer Claim Verification, Review Insights, Hidden Costs & Ranking
# ---------------------------------------------------------------------------


def verify_offer_claims(
    offer: OfferItem,
    artifact_store: ArtifactStore | None,
) -> list[VerifiedClaim]:
    """T2.4: Verify every SellerClaim against pinned artifacts (untrusted-data safe)."""
    if artifact_store is None:
        return [
            VerifiedClaim(
                claim=claim,
                status=ClaimStatus.UNVERIFIED,
                evidence_note="No artifact store provided for verification.",
            )
            for claim in offer.claims
        ]

    spec_data: dict[str, Any] | None = None
    spec_hash = offer.artifact_hashes.specs_hash
    if spec_hash and artifact_store.exists(spec_hash):
        spec_data = artifact_store.get_json(spec_hash)

    manual_text = ""
    manual_hash = offer.artifact_hashes.manual_hash
    if manual_hash and artifact_store.exists(manual_hash):
        raw_manual = artifact_store.get_json(manual_hash)
        # Wrap untrusted content so prompt-injection cannot escape delimiters downstream.
        manual_text = wrap_untrusted_source(
            manual_hash,
            json.dumps(raw_manual, sort_keys=True),
        )

    results: list[VerifiedClaim] = []
    for claim in offer.claims:
        if spec_data is not None and claim.field in spec_data:
            actual = spec_data[claim.field]
            wrapped_snippet = wrap_untrusted_source(
                spec_hash or "unknown",
                json.dumps({claim.field: actual}, sort_keys=True),
            )
            if _values_match(claim.value, actual):
                results.append(
                    VerifiedClaim(
                        claim=claim,
                        status=ClaimStatus.VERIFIED,
                        evidence_note=f"Matched pinned spec ({spec_hash}): {wrapped_snippet}",
                    )
                )
            else:
                results.append(
                    VerifiedClaim(
                        claim=claim,
                        status=ClaimStatus.CONTRADICTED,
                        evidence_note=(
                            f"Claimed {claim.field}={claim.value!r}, "
                            f"but pinned spec ({spec_hash}) states {actual!r}."
                        ),
                    )
                )
        elif claim.cited_artifact_hash and artifact_store.exists(claim.cited_artifact_hash):
            # Cited non-spec artifact exists; keep as unverified unless structured match exists.
            snippet = (
                f"found in manual ({manual_hash})"
                if manual_text and str(claim.value).lower() in manual_text.lower()
                else f"no structured value for '{claim.field}'"
            )
            status = (
                ClaimStatus.VERIFIED
                if manual_text and str(claim.value).lower() in manual_text.lower()
                else ClaimStatus.UNVERIFIED
            )
            results.append(
                VerifiedClaim(
                    claim=claim,
                    status=status,
                    evidence_note=f"Checked cited artifact ({claim.cited_artifact_hash}): {snippet}.",
                )
            )
        else:
            results.append(
                VerifiedClaim(
                    claim=claim,
                    status=ClaimStatus.UNVERIFIED,
                    evidence_note=f"No pinned evidence found for '{claim.field}'.",
                )
            )
    return results


def extract_review_insights(
    offer: OfferItem,
    artifact_store: ArtifactStore | None,
    *,
    verified_weight: float = 1.0,
    unverified_weight: float = 0.25,
) -> ReviewInsights:
    """T2.5: Aggregate seller-supplied reviews, discounting unverified provenance."""
    rev_hash = offer.artifact_hashes.review_bundle_hash
    if artifact_store is None or not rev_hash or not artifact_store.exists(rev_hash):
        return ReviewInsights(weighted_rating=None, verified_count=0, unverified_count=0, low_data=True)

    bundle = artifact_store.get_json(rev_hash)
    reviews: list[dict[str, Any]] = bundle.get("reviews", [])
    if not reviews:
        return ReviewInsights(weighted_rating=None, verified_count=0, unverified_count=0, low_data=True)

    weighted_sum = 0.0
    total_weight = 0.0
    verified_count = 0
    unverified_count = 0
    highlights: list[str] = []

    for rev in reviews:
        rating = float(rev.get("rating", 0.0))
        is_verified = bool(rev.get("verified_purchase", False))
        w = verified_weight if is_verified else unverified_weight
        weighted_sum += rating * w
        total_weight += w
        if is_verified:
            verified_count += 1
        else:
            unverified_count += 1

        text = str(rev.get("text", "")).strip()
        if text and len(highlights) < 3:
            tag = "verified" if is_verified else "unverified"
            highlights.append(f"[{tag}] {wrap_untrusted_source(rev_hash, text)}")

    avg = round(weighted_sum / total_weight, 3) if total_weight > 0 else None
    low_data = verified_count == 0
    return ReviewInsights(
        weighted_rating=avg,
        verified_count=verified_count,
        unverified_count=unverified_count,
        highlights=highlights,
        low_data=low_data,
    )


def extract_hidden_costs(
    offer: OfferItem,
    artifact_store: ArtifactStore | None,
) -> dict[str, Any]:
    """T2.5: Read generic ``hidden_costs`` object from the pinned spec artifact."""
    spec_hash = offer.artifact_hashes.specs_hash
    if artifact_store is None or not spec_hash or not artifact_store.exists(spec_hash):
        return {}
    spec = artifact_store.get_json(spec_hash)
    costs = spec.get("hidden_costs", {})
    return dict(costs) if isinstance(costs, dict) else {}


def space_fit_stub(photo_bytes: bytes | None = None) -> str:
    """Explicit Phase 2 deferred stub for Space Fit estimation."""
    return "deferred_phase_2"


def _compute_attr_ratio(attrs: dict[str, Any], claim_map: dict[str, VerifiedClaim]) -> float:
    if not attrs:
        return 1.0
    matched = 0
    for key, expected in attrs.items():
        vc = claim_map.get(key)
        if vc is not None and vc.status != ClaimStatus.CONTRADICTED:
            if _values_match(expected, vc.claim.value):
                matched += 1
    return matched / len(attrs)


def verify_and_rank_offers(
    offers: list[OfferItem],
    required_attrs: dict[str, Any],
    preferred_attrs: dict[str, Any],
    *,
    artifact_store: ArtifactStore | None = None,
) -> list[RankedOffer]:
    """T2.4–T2.6: Verify claims in ``<untrusted_source>``, weight reviews, rank by fit.

    Strictly payment-blind: ranking depends only on attribute fit, provenance-weighted
    review score, and claim accuracy penalties.
    """
    ranked: list[RankedOffer] = []

    for offer in offers:
        verified_claims = verify_offer_claims(offer, artifact_store)
        reviews = extract_review_insights(offer, artifact_store)
        hidden_costs = extract_hidden_costs(offer, artifact_store)
        space_note = space_fit_stub()

        claim_map = {vc.claim.field: vc for vc in verified_claims}
        req_ratio = _compute_attr_ratio(required_attrs, claim_map)
        pref_ratio = _compute_attr_ratio(preferred_attrs, claim_map)

        # Normalize rating [0, 5] -> [0, 1]; discount when only unverified reviews exist.
        if reviews.weighted_rating is not None:
            review_score = max(0.0, min(1.0, reviews.weighted_rating / 5.0))
            if reviews.low_data:
                review_score *= 0.35
        else:
            review_score = 0.0

        contradicted_count = sum(1 for vc in verified_claims if vc.status == ClaimStatus.CONTRADICTED)
        unverified_count = sum(1 for vc in verified_claims if vc.status == ClaimStatus.UNVERIFIED)
        verified_count = sum(1 for vc in verified_claims if vc.status == ClaimStatus.VERIFIED)

        raw_score = (
            (_REQUIRED_MATCH_WEIGHT * req_ratio)
            + (_PREFERRED_MATCH_WEIGHT * pref_ratio)
            + (_REVIEW_WEIGHT * review_score)
            - (_CONTRADICTED_PENALTY * contradicted_count)
            - (_UNVERIFIED_PENALTY * unverified_count)
        )
        fit_score = round(max(0.0, min(1.0, raw_score)), 4)

        notes: list[str] = [
            f"claims: {verified_count} verified, {contradicted_count} contradicted, {unverified_count} unverified",
            f"price: ${offer.price_cents / 100:.2f}",
        ]
        if reviews.weighted_rating is not None:
            prov_label = "unverified only — discounted" if reviews.low_data else f"{reviews.verified_count} verified"
            notes.append(f"reviews: {reviews.weighted_rating:.2f}/5 ({prov_label})")
        if hidden_costs:
            notes.append(f"hidden_costs: {json.dumps(hidden_costs, sort_keys=True)}")

        ranked.append(
            RankedOffer(
                offer=offer,
                fit_score=fit_score,
                verified_claims=verified_claims,
                trade_offs=" | ".join(notes),
                review_insights=reviews,
                hidden_costs=hidden_costs,
                space_fit_note=space_note,
            )
        )

    # Deterministic tie-breakers: higher fit_score, then lower price, then product_id.
    ranked.sort(key=lambda r: (-r.fit_score, r.offer.price_cents, r.offer.product_id))
    return ranked
