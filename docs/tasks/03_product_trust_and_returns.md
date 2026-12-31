# Subteam 3 Tasks: Product Trust and Return Investigation (2 Members)

- **Feature:** Proof-Saving Coach → authenticity check (`consistent` / `suspicious` / `inconclusive`) → consent-gated `return_claim` → Seller linear investigation pipeline → Buyer independent verification → **Neutral Human Reviewer** (`approve` / `reject` / `request_more_info` capped loop)
- **Team Size:** 2 members (**Member 5: Buyer Proof Coach, Authenticity & Independent Verification Lead** · **Member 6: Seller Linear Pipeline, Policy Rules & Neutral Review Lead**)
- **Shared Skills Reference:** [00_shared_skills_guide.md](./00_shared_skills_guide.md)
- **Prerequisite:** Phase 0 Foundation + seeded mock order (full integration tested with Subteam 1's `order_confirmed` and Subteam 2's `return_claim_draft`)

---

## 1. Technologies & Services

| Layer | Technology | Purpose |
| --- | --- | --- |
| **Agent Orchestration** | `langgraph` (`StateGraph`, checkpointer, `interrupt()`) | Photo retry loop, consent gate, capped RFI (`request_more_info`) resume loop |
| **OCR & Barcodes** | `pyzbar` + `EasyOCR` / `PaddleOCR` / `pytesseract` (or vision fallback) | Extract serial numbers, barcodes, and receipt details from buyer photos |
| **Image Quality & Comparison** | `OpenCV` (`cv2`) / `Pillow` + image embeddings or vision model | Detect blurry/dark photos (1 retry); compare item photos against catalog reference & flag visible damage |
| **Policy & Risk Scoring** | Deterministic Python rule engine (no black-box LLM) | Match pinned `policy_hash` clauses, verify return window math, compute transparent `risk_score` |
| **Database & Storage** | Supabase PostgreSQL (`buyer.proofs`, `buyer.orders`, `seller.orders`, `seller.issues_log`, `exchange.return_reviews`, `exchange.messages`) + Supabase Storage (`buyer-proof/{order_id}/`) | Store buyer proof separately until consented; store dual-evidence packet for neutral reviewer |
| **Testing** | `pytest` + `InMemoryExchange` + synthetic proof/policy fixtures | Rules 1, 2, 4 tests: consent gating, `never "fake"`, dual-evidence verification, RFI cap (`<= 2`) |

---

## 2. Message Contracts Owned / Consumed

- **Consumes (from Subteam 1 / 2):** `order_confirmed` (seed in MVP tests), `return_claim_draft`
- **Produces (Buyer → Seller):** `return_claim`, `info_response`
- **Produces (Seller → Reviewer):** `seller_evidence_packet`
- **Produces (Buyer → Reviewer):** `buyer_verification`
- **Produces (Reviewer → Buyer/Seller):** `info_request`, `decision`

---

## 3. Member Breakdown

### Member 5 — Proof-Saving Coach, Authenticity Check & Buyer Verification
Owns the **Buyer-side Trust & Returns subgraph**, proof storage, authenticity triage, consent gates, independent verification, and `info_response` loop.

- [ ] **T5.1 — Proof-Saving Coach Checklist & Private Upload**
  - Prompt buyer for receipt photo, serial/barcode photo, and product angle photos.
  - Upload files privately to Supabase Storage (`buyer-proof/{order_id}/{proof_id}.jpg`) and record metadata in `buyer.proofs` with `shared_consent=False`.
- [ ] **T5.2 — Image Quality Check & 1-Retry Loop**
  - Run basic blur/brightness check (`cv2` Laplacian variance / luminance).
  - If `unclear` and `retry_count == 0`, request better photos once; if still unclear after retry, mark `inconclusive` (no infinite loop).
- [ ] **T5.3 — Authenticity Check (OCR + Barcode + Image Check)**
  - Extract barcode/serial via `pyzbar` + OCR adapter; cross-check against `buyer.orders.serial_number` and catalog reference photo (`product_image_hash`).
  - Output **strictly** `AuthResult`: `"consistent"`, `"suspicious"`, or `"inconclusive"` — **never** a flat `"fake"` (no reliable counterfeit dataset).
- [ ] **T5.4 — Explicit Consent Gate (`interrupt()`) & `return_claim` Publish**
  - Entry points: `suspicious`/`inconclusive` proof, `later problem`, or approved `return_claim_draft` from **Subteam 2**.
  - Pause via `interrupt()` showing exact proof files to be shared; only when buyer explicitly consents (`shared_consent=True`), set `consent_granted=True`, scrub PII via `enforce_outbound_privacy()`, and send `return_claim`.
  - If declined, close cleanly without transmitting any proof reference.
- [ ] **T5.5 — Independent `buyer_verification` Packet (Dual-Evidence Rule)**
  - When Seller produces `seller_evidence_packet`, independently verify:
    - `policy_hash_match`: Seller cited the **exact** pinned `policy_hash` from `buyer.orders`.
    - `window_math_ok`: Recompute days since `purchased_at` vs. policy return window.
    - Collect any `discrepancies[]` and `counter_evidence_refs[]`.
  - Publish `buyer_verification` to `reviewer`.
- [ ] **T5.6 — `info_request` → `interrupt()` → `info_response` Handler**
  - On receiving `info_request` (`rfi_round <= 2`), pause for buyer to attach missing proof, then send `info_response` to `seller_agent`.
- [ ] **T5.7 — Unit Tests (Consent, Auth Labels & Dual Verification)**
  - Verify `return_claim` fails if `consent_granted=False`, retry cap stops at 1 retake, no `"fake"` output ever exists, and tampered/outdated Seller `policy_hash` is flagged in `buyer_verification.discrepancies`.

---

### Member 6 — Seller Linear Pipeline, Policy Rules & Neutral Human Reviewer
Owns the **Seller-side Return Investigation linear pipeline**, **pinned policy retrieval**, **rule-based risk scoring**, and **neutral human reviewer interface & decision routing**.

- [ ] **T6.1 — Policy Document Manifest & Clause IDs**
  - Create structured policy JSON for the 2 seeded products (`clause_id`, `return_window_days`, `covers_defect`, `covers_damage`, `requires_serial`, `restocking_rules`) and upload under `exchange.artifacts` (`policy_hash`).
- [ ] **T6.2 — Step 1 & 2: Serial Match + Image/Damage Comparison**
  - Handle `return_claim` and `info_response` in Seller's deterministic `route_message()`.
  - Match submitted serial against `seller.orders.serial_number`; explicitly record `serial_mismatch` (never crash or silently deny).
  - Run image comparison / damage detection adapter against catalog reference image (`damage_findings[]`, gracefully marking `unavailable` if optional CV model is offline).
- [ ] **T6.3 — Step 3 & 4: Pinned Policy Clause Retrieval & Rule-Based Risk Score**
  - Load policy strictly by the order's **pinned `policy_hash`** (never latest catalog version).
  - Compute transparent deterministic `risk_score` (`0.0–1.0`) from rule weights (serial match, photo completeness, return window, damage/authenticity flags).
  - Emit `recommendation = "recommend_approval"` when low risk & complete; otherwise `"list_inconsistencies"` with explicit `gaps[]`.
  - Log return reason into `seller.issues_log` (`source='return_investigation'`).
- [ ] **T6.4 — Emit `seller_evidence_packet`**
  - Publish typed `seller_evidence_packet` (`serial_match`, `damage_findings`, `cited_clause_ids`, `risk_score`, `recommendation`, `gaps`) to `reviewer`.
- [ ] **T6.5 — Neutral Human Review Queue & `exchange.return_reviews`**
  - Assemble **both** `seller_evidence_packet` and `buyer_verification` in `exchange.return_reviews`.
  - Build a minimal CLI/Streamlit/FastAPI review action helper allowing the human reviewer to choose:
    - `approve`
    - `reject`
    - `request_more_info` (only allowed when `rfi_count < 2`; increments `rfi_count` and sends `info_request`)
  - When `rfi_count == 2`, force final `approve` or `reject` based on available evidence.
- [ ] **T6.6 — Final `decision` Fan-Out (Both Sides See Evidence)**
  - Publish `decision` **only** with `sender="reviewer"` (enforced by `MessageEnvelope`).
  - Deliver identical `decision` + `cited_clause_ids` + `evidence_summary` to **both** `buyer_agent` and `seller_agent`.
- [ ] **T6.7 — Unit Tests (Rule 4 & Linear Pipeline)**
  - Verify `tests/test_rule4_human_in_loop.py`: Seller cannot emit `decision`, `serial_mismatch` produces `list_inconsistencies` with explicit gap, `request_more_info` loops cleanly and blocks round 3 (`rfi_count <= 2`), and both agents receive final evidence.

---

## 4. Suggested Execution Order

1. **Days 1–2 (Parallel):** Member 5 builds T5.1–T5.4 (proof coach, OCR/auth mockable, consent gate); Member 6 builds T6.1–T6.4 (policy JSON + linear pipeline + `seller_evidence_packet`).
2. **Days 3–4 (Parallel):** Member 5 builds T5.5–T5.6 (`buyer_verification` + `info_response`); Member 6 builds T6.5–T6.6 (neutral reviewer queue + `decision` fan-out).
3. **Day 5 (Integration):** Test all 3 paths end-to-end: (a) low-risk auto-recommended approval, (b) `serial_mismatch` / outdated policy discrepancy caught by Buyer verification, (c) `request_more_info` loop hitting the 2-round cap. Plug in Subteam 2's `return_claim_draft`.

---

## 5. Definition of Done

- Both serial/policy checks work first without requiring heavy CV models; optional image/damage adapters plug in cleanly.
- Authenticity output is strictly `"consistent"`, `"suspicious"`, or `"inconclusive"` (never `"fake"`).
- Neutral reviewer always sees **both** `seller_evidence_packet` and `buyer_verification`.
- `request_more_info` terminates cleanly at `rfi_count == 2`.
- Only `sender="reviewer"` can emit `decision` or `info_request`, and both sides receive the final decision plus cited clause IDs.
