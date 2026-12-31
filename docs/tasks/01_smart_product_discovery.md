# Subteam 1 Tasks: Smart Product Discovery (2 Members)

- **Feature:** Anonymous need discovery → claim verification → provenance-weighted reviews → fit ranking → `order_confirmed` handoff
- **Team Size:** 2 members (**Member 1: Buyer Discovery & LLM Lead** · **Member 2: Seller Catalog, Verification & Ranking Lead**)
- **Shared Skills Reference:** [00_shared_skills_guide.md](./00_shared_skills_guide.md)
- **Prerequisite:** Phase 0 Foundation (`contracts.py`, `exchange.py`, `untrusted.py`, Supabase migration + seed catalog)

---

## 1. Technologies & Services

| Layer | Technology | Purpose |
| --- | --- | --- |
| **Agent Orchestration** | `langgraph` (`StateGraph`, checkpointer, `interrupt()`) | Multi-turn clarification, `refine` loop, price-range consent pause |
| **Validation & Privacy** | `pydantic` v2 (`ProductRequestPayload`, `enforce_outbound_privacy`) | Strict allow-list outbound schema, PII & exact-budget blocking |
| **LLM (Buyer Side Only)** | Tool-calling / structured-output LLM (OpenAI / Gemini / local) | Extract attributes, ask 1 clarifying question, verify claims inside `<untrusted_source>` |
| **Seller Side (No LLM)** | Deterministic Python + SQL/JSONB queries | Filter `seller.catalog`, compute `unmatched_constraints`, return pinned hashes |
| **Database & Storage** | Supabase PostgreSQL (`buyer.orders`, `seller.catalog`, `exchange.artifacts`, `exchange.messages`) + Supabase Storage | Read specs/manuals/reviews by SHA-256 hash; record confirmed orders |
| **Testing** | `pytest` + `InMemoryExchange` + mocked LLM responses | Rule 1, 2, 3 contract & ranking verification |

---

## 2. Message Contracts Owned / Consumed

- **Produces (Buyer → Seller):** `product_request`, `order_confirmed`
- **Produces (Seller → Buyer):** `offer`
- **Reads (Shared Read-Only Store):** `spec`, `manual`, `review_bundle` artifacts (via `sha256_hash`)

---

## 3. Member Breakdown

### Member 1 — Buyer Discovery Flow, Privacy & Order Handoff
Owns the **Buyer-side LangGraph subgraph**, user conversation, Privacy Gate integration, and purchase confirmation.

- [ ] **T1.1 — Discovery `BuyerState` & Intent Entry Node**
  - Define Discovery subgraph state (`session_id`, `category`, `required_attrs`, `preferred_attrs`, `max_budget_private`, `share_price_range`, `price_bucket`, `question_count`, `offers`).
  - Ensure `max_budget_private` is **never** mapped into any outbound payload.
- [ ] **T1.2 — Need-Understanding & Capped Clarifying Loop**
  - Extract structured attributes from user message via LLM structured output.
  - Check `enough_detail?`; if missing critical attributes and `question_count < 3`, ask **one** focused clarifying question and loop back.
- [ ] **T1.3 — Price-Range Consent Toggle (`interrupt()`)**
  - Before sending `product_request`, pause with `interrupt()` to ask whether the buyer wants to share a **coarse price bucket** (e.g., `"200-400"`).
  - If declined, keep `share_price_range=False` and `price_bucket=None`.
- [ ] **T1.4 — Outbound Privacy Gate & `product_request` Publish**
  - Build `MessageEnvelope(message_type="product_request", sender="buyer_agent", recipient="seller_agent")` with an **ephemeral `session_id`**.
  - Pass through `enforce_outbound_privacy()` and publish to `exchange.messages`.
- [ ] **T1.5 — Zero-Match & `refine` Handling**
  - When Seller returns `offers=[]` with `unmatched_constraints`, explain clearly which constraint blocked results and let the buyer relax or refine.
  - Handle `Buyer's choice = refine` cleanly by looping back to attribute extraction (preserving session context, resetting turn cap cleanly).
- [ ] **T1.6 — `order_confirmed` Handoff & Proof Checklist Trigger**
  - When buyer selects `buy`, generate a **new `order_id`** (distinct from `session_id`), insert into `buyer.orders` with pinned `artifact_hashes` (`specs_hash`, `manual_hash`, `policy_hash`, `product_image_hash`).
  - Publish `order_confirmed` to `seller_agent` and emit the initial Proof-Saving Coach checklist event for **Subteam 3**.
- [ ] **T1.7 — Unit Tests (Rules 2 & 1)**
  - Add `tests/test_rule2_privacy_gate.py` checks: exact `max_budget`, email/phone, extra free-text fields, and unconsented `price_bucket` all rejected; `order_id != session_id`.

---

### Member 2 — Seller Catalog Matcher, Claim Verifier & Fit Ranker
Owns the **deterministic Seller catalog search**, **Buyer claim verification against pinned artifacts**, **review provenance weighting**, and **fit ranking**.

- [ ] **T2.1 — Seeded Artifact Loader (`exchange.artifacts` + Storage)**
  - Populate actual JSON manifests for the 2 seeded products (`espresso-pro-x1`, `brew-compact-mini`) covering specs, sample manual clauses, hidden-cost data (filters, descaling, shipping), and seller-supplied reviews with provenance flags (`verified_purchase: true/false`).
- [ ] **T2.2 — Deterministic Seller Matcher (`Match and Offer` — No LLM)**
  - Handle incoming `product_request` from Seller's `route_message()`.
  - Filter `seller.catalog` against `required_attrs` and optional `price_bucket`.
  - If 0 matches, compute `unmatched_constraints` listing which filters eliminated candidates.
  - Return `offer` message with structured `claims[]` and current `artifact_hashes`.
- [ ] **T2.3 — Seller `order_confirmed` Handler**
  - Receive `order_confirmed`, persist into `seller.orders` with the exact pinned `artifact_hashes` from the message (never overwritten by later catalog edits).
- [ ] **T2.4 — Claim Verification Engine (Buyer Side, Untrusted-Data Safe)**
  - Fetch pinned `spec` and `manual` text by `sha256_hash` and wrap every snippet via `wrap_untrusted_source()`.
  - Verify each seller claim and assign strict enum status: `verified`, `contradicted`, or `unverified` (include cited artifact hash + section).
- [ ] **T2.5 — Provenance-Weighted Review Insights & Hidden Costs**
  - Parse `review_bundle` artifacts; clearly tag and **discount** reviews where `verified_purchase=False`.
  - Extract recurring pros/cons and list hidden costs (consumables, warranty limits, accessories).
  - Leave a typed no-op placeholder node for `space_fit` (explicitly marked Phase 2 deferred).
- [ ] **T2.6 — Fit Ranking & Trade-Off Explanation**
  - Deterministic scoring formula (fit to `required_attrs`/`preferred_attrs` + review weight + penalty for `contradicted` claims; **never** weighted by payment or seller promotion).
  - Generate concise side-by-side trade-off explanation with claim status badges.
- [ ] **T2.7 — Unit Tests (Rules 1 & 3)**
  - Add `tests/test_rule3_evidence_claims.py` checks: contradicted claim flagged & ranked below accurate offer; unverified review discounted vs. verified; prompt-injection string inside spec/review cannot alter claim enum or ranking; pinned hashes stay unchanged after Seller updates catalog.

---

## 4. Suggested Execution Order

1. **Days 1–2 (Parallel):** Member 1 builds T1.1–T1.4 against mocked `offer` payloads; Member 2 builds T2.1–T2.3 (real catalog + `offer` + `order_confirmed`).
2. **Days 3–4 (Parallel):** Member 1 wires T1.5–T1.6 (`refine`, `order_confirmed`); Member 2 builds T2.4–T2.6 (claim verifier, reviews, hidden costs, ranking).
3. **Day 5 (Integration):** Connect both halves through `InMemoryExchange` → verify full flow on Supabase → merge T1.7 & T2.7 tests.

---

## 5. Definition of Done

- End-to-end anonymous query → `offer` → claim verification → ranking → `order_confirmed` runs on both `InMemoryExchange` and Supabase.
- Zero PII, zero raw free-text, and zero unconsented price ranges pass the Privacy Gate.
- At least one test case proves a **contradicted seller claim** is caught and downgraded.
- Order handoff pins `specs_hash`, `manual_hash`, and `policy_hash` in both `buyer.orders` and `seller.orders`.
