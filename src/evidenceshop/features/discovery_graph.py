"""Buyer-side LangGraph subgraph for Smart Product Discovery.

Flow:
  understand_need
    -> (missing & question_count < 3) ask_clarification [interrupt] -> understand_need
    -> price_range_consent [interrupt]
    -> send_request_and_receive_offers (Privacy Gate -> exchange.messages -> Seller router)
    -> verify_and_rank (untrusted-data wrapped, provenance-weighted, payment-blind)
    -> buyer_choice [interrupt]
         -> 'refine' -> understand_need
         -> 'buy'    -> confirm_order (new order_id != session_id, pinned hashes) -> END
         -> 'cancel' -> END

All fields stored inside ``DiscoveryState`` are JSON-friendly so you can swap
``MemorySaver`` for a PostgreSQL/Supabase checkpointer with zero node rewrites.
"""

from __future__ import annotations

from typing import Any, Literal, TypedDict
from uuid import UUID, uuid4

from evidenceshop.artifacts import ArtifactStore
from evidenceshop.contracts import MessageType, OfferItem, ProductRequestPayload
from evidenceshop.exchange import MessageExchange
from evidenceshop.features.discovery import (
    NeedExtractor,
    build_order_confirmed_envelope,
    extract_discovery_request,
    verify_and_rank_offers,
)
from evidenceshop.features.discovery_store import BuyerOrderRepository
from evidenceshop.graphs.buyer_agent import build_product_request_envelope
from evidenceshop.graphs.seller_agent import SellerHandlers, route_message

MAX_CLARIFY_QUESTIONS = 3


class DiscoveryState(TypedDict, total=False):
    # Identifiers (session_id stays ephemeral; order_id created only on buy)
    session_id: str
    correlation_id: str
    # Conversation & extracted need
    user_message: str
    category: str | None
    required_attrs: dict[str, Any]
    preferred_attrs: dict[str, Any]
    missing_fields: list[str]
    clarifying_question: str | None
    question_count: int
    # Privacy controls (max_budget_private is NEVER sent to Seller)
    max_budget_private: float | None
    share_price_range: bool
    price_bucket: str | None
    # Results
    offers: list[dict[str, Any]]
    unmatched_constraints: list[str]
    ranked_offers: list[dict[str, Any]]
    # Choice & confirmation
    choice: Literal["buy", "refine", "cancel"] | None
    selected_product_id: str | None
    serial_number: str | None
    order_confirmed_envelope: dict[str, Any] | None
    proof_checklist: dict[str, Any] | None
    turn_seq: int


def build_discovery_graph(
    *,
    exchange: MessageExchange,
    artifact_store: ArtifactStore | None = None,
    buyer_repo: BuyerOrderRepository | None = None,
    seller_handlers: SellerHandlers | None = None,
    need_extractor: NeedExtractor | None = None,
    seller_id: str = "default-seller",
    checkpointer: Any | None = None,
):
    """Compile the Buyer Discovery LangGraph ``StateGraph``.

    Pass ``seller_handlers`` for local single-process runs; leave ``None`` when
    a separate Seller worker polls ``exchange.messages`` (e.g. on Supabase).
    """
    from langgraph.checkpoint.memory import MemorySaver  # type: ignore[import-not-found]
    from langgraph.graph import END, START, StateGraph  # type: ignore[import-not-found]
    from langgraph.types import interrupt  # type: ignore[import-not-found]

    # --- Nodes ---

    def understand_need(state: DiscoveryState) -> DiscoveryState:
        existing_ctx = {
            "category": state.get("category"),
            "required_attrs": state.get("required_attrs", {}),
            "preferred_attrs": state.get("preferred_attrs", {}),
        }
        extracted = extract_discovery_request(
            state.get("user_message", ""),
            extractor=need_extractor,
            existing_context=existing_ctx,
        )
        return {
            "session_id": state.get("session_id") or str(uuid4()),
            "correlation_id": state.get("correlation_id") or str(uuid4()),
            "category": extracted.get("category"),
            "required_attrs": extracted.get("required_attrs", {}),
            "preferred_attrs": extracted.get("preferred_attrs", {}),
            "missing_fields": extracted.get("missing_fields", []),
            "clarifying_question": extracted.get("clarifying_question"),
            "question_count": int(state.get("question_count", 0)),
            "turn_seq": int(state.get("turn_seq", 0)),
        }

    def ask_clarification(state: DiscoveryState) -> DiscoveryState:
        # Pure interrupt node (zero side effects before interrupt()).
        answer = interrupt(
            {
                "kind": "clarification",
                "question": state.get("clarifying_question")
                or "Could you share a bit more detail about what you need?",
                "missing_fields": state.get("missing_fields", []),
            }
        )
        return {
            "user_message": str(answer),
            "question_count": int(state.get("question_count", 0)) + 1,
        }

    def price_range_consent(state: DiscoveryState) -> DiscoveryState:
        # Pure interrupt node — exact max_budget_private stays inside Buyer state.
        decision = interrupt(
            {
                "kind": "price_range_consent",
                "summary": "Share a coarse USD price range (e.g. '200-400') with the Seller?",
                "options": ["share", "decline"],
            }
        )
        if isinstance(decision, dict) and decision.get("share_price_range"):
            return {
                "share_price_range": True,
                "price_bucket": decision.get("price_bucket"),
            }
        return {"share_price_range": False, "price_bucket": None}

    def send_request_and_receive_offers(state: DiscoveryState) -> DiscoveryState:
        session_id = UUID(str(state["session_id"]))
        correlation_id = UUID(str(state["correlation_id"]))
        turn_seq = int(state.get("turn_seq", 0)) + 1

        req_payload = ProductRequestPayload(
            session_id=session_id,
            category=state.get("category") or "general",
            required_attrs=state.get("required_attrs", {}),
            preferred_attrs=state.get("preferred_attrs", {}),
            share_price_range=bool(state.get("share_price_range", False)),
            price_bucket=state.get("price_bucket") if state.get("share_price_range") else None,
        )
        req_env = build_product_request_envelope(
            correlation_id=correlation_id,
            idempotency_key=f"product-request:{session_id}:{turn_seq}",
            payload=req_payload,
        )
        exchange.publish(req_env)

        if seller_handlers is not None:
            for incoming in exchange.poll("seller_agent"):
                route_message(incoming, seller_handlers, exchange)

        offers_list: list[dict[str, Any]] = []
        unmatched: list[str] = []
        for incoming in exchange.poll("buyer_agent"):
            if (
                incoming.message_type == MessageType.OFFER
                and incoming.correlation_id == correlation_id
            ):
                offers_list = list(incoming.payload.get("offers", []))
                unmatched = list(incoming.payload.get("unmatched_constraints", []))
                exchange.mark_done(incoming.id)

        return {
            "offers": offers_list,
            "unmatched_constraints": unmatched,
            "turn_seq": turn_seq,
        }

    def verify_and_rank(state: DiscoveryState) -> DiscoveryState:
        offer_items = [OfferItem.model_validate(raw) for raw in state.get("offers", [])]
        ranked = verify_and_rank_offers(
            offer_items,
            state.get("required_attrs", {}),
            state.get("preferred_attrs", {}),
            artifact_store=artifact_store,
        )
        serialized = [
            {
                "product_id": r.offer.product_id,
                "title": r.offer.title,
                "price_cents": r.offer.price_cents,
                "fit_score": r.fit_score,
                "trade_offs": r.trade_offs,
                "claim_statuses": [
                    {
                        "field": vc.claim.field,
                        "value": vc.claim.value,
                        "status": vc.status.value,
                        "evidence_note": vc.evidence_note,
                    }
                    for vc in r.verified_claims
                ],
                "hidden_costs": r.hidden_costs,
                "space_fit_note": r.space_fit_note,
                "offer": r.offer.model_dump(mode="json"),
            }
            for r in ranked
        ]
        return {"ranked_offers": serialized}

    def buyer_choice(state: DiscoveryState) -> DiscoveryState:
        response = interrupt(
            {
                "kind": "buyer_choice",
                "ranked_offers": state.get("ranked_offers", []),
                "unmatched_constraints": state.get("unmatched_constraints", []),
                "options": ["buy", "refine", "cancel"],
            }
        )
        if not isinstance(response, dict):
            return {"choice": "cancel"}

        action = response.get("action", "cancel")
        if action == "refine":
            return {
                "choice": "refine",
                "user_message": str(response.get("message", "")),
                "category": response.get("category", state.get("category")),
                "required_attrs": response.get("required_attrs", {}),
                "preferred_attrs": response.get("preferred_attrs", {}),
                "offers": [],
                "ranked_offers": [],
                "unmatched_constraints": [],
                "question_count": 0,
            }
        if action == "buy":
            return {
                "choice": "buy",
                "selected_product_id": response.get("product_id"),
                "serial_number": response.get("serial_number"),
            }
        return {"choice": "cancel"}

    def confirm_order(state: DiscoveryState) -> DiscoveryState:
        selected_id = state.get("selected_product_id")
        match = next(
            (r["offer"] for r in state.get("ranked_offers", []) if r["product_id"] == selected_id),
            None,
        )
        if match is None:
            raise ValueError(f"Selected product_id '{selected_id}' not found in ranked_offers.")

        offer = OfferItem.model_validate(match)
        serial = state.get("serial_number") or f"SN-{offer.product_id.upper()}-{uuid4().hex[:6]}"
        env, checklist = build_order_confirmed_envelope(
            offer,
            session_id=UUID(str(state["session_id"])),
            serial_number=serial,
            correlation_id=UUID(str(state["correlation_id"])),
            buyer_repo=buyer_repo,
            seller_id=seller_id,
        )
        exchange.publish(env)

        if seller_handlers is not None:
            for incoming in exchange.poll("seller_agent"):
                route_message(incoming, seller_handlers, exchange)

        return {
            "order_confirmed_envelope": env.model_dump(mode="json"),
            "proof_checklist": checklist,
        }

    # --- Conditional routers ---

    def after_understand(state: DiscoveryState) -> str:
        missing = state.get("missing_fields", [])
        q_count = int(state.get("question_count", 0))
        if missing and q_count < MAX_CLARIFY_QUESTIONS:
            return "ask_clarification"
        return "price_range_consent"

    def after_choice(state: DiscoveryState) -> str:
        choice = state.get("choice")
        if choice == "refine":
            return "understand_need"
        if choice == "buy":
            return "confirm_order"
        return END

    # --- Graph assembly ---

    builder = StateGraph(DiscoveryState)
    builder.add_node("understand_need", understand_need)
    builder.add_node("ask_clarification", ask_clarification)
    builder.add_node("price_range_consent", price_range_consent)
    builder.add_node("send_request_and_receive_offers", send_request_and_receive_offers)
    builder.add_node("verify_and_rank", verify_and_rank)
    builder.add_node("buyer_choice", buyer_choice)
    builder.add_node("confirm_order", confirm_order)

    builder.add_edge(START, "understand_need")
    builder.add_conditional_edges(
        "understand_need",
        after_understand,
        {
            "ask_clarification": "ask_clarification",
            "price_range_consent": "price_range_consent",
        },
    )
    builder.add_edge("ask_clarification", "understand_need")
    builder.add_edge("price_range_consent", "send_request_and_receive_offers")
    builder.add_edge("send_request_and_receive_offers", "verify_and_rank")
    builder.add_edge("verify_and_rank", "buyer_choice")
    builder.add_conditional_edges(
        "buyer_choice",
        after_choice,
        {
            "understand_need": "understand_need",
            "confirm_order": "confirm_order",
            END: END,
        },
    )
    builder.add_edge("confirm_order", END)

    return builder.compile(checkpointer=checkpointer or MemorySaver())
