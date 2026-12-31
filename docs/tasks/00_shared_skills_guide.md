# EvidenceShop — Shared Project Skills Guide

This document lists **every skill needed across the entire EvidenceShop MVP** so all **6 team members (3 subteams × 2 members)** share the same baseline, terminology, and technical standards.

> **Related subteam task files:**
> - [01_smart_product_discovery.md](./01_smart_product_discovery.md) — Subteam 1 (Members 1 & 2)
> - [02_intelligent_product_support.md](./02_intelligent_product_support.md) — Subteam 2 (Members 3 & 4)
> - [03_product_trust_and_returns.md](./03_product_trust_and_returns.md) — Subteam 3 (Members 5 & 6)

---

## 1. Core Shared Skills (Required for ALL 6 Members)

Every team member must be comfortable with these foundations before starting feature work:

| Skill | Why It Is Needed | Practical Target Level |
| --- | --- | --- |
| **Python 3.11+** | All agents, message contracts, tests, and pipelines are Python | Type hints, `dataclasses`/OOP, async basics, virtualenvs, `pip install -e ".[dev]"` |
| **Git & Pull Request Workflow** | 3 subteams working in parallel on one repo | Feature branches, small PRs, rebasing, resolving conflicts, code review |
| **Pydantic v2** | Every cross-agent message, artifact hash, and Privacy Gate check is validated with Pydantic | `BaseModel`, `ConfigDict(extra="forbid")`, `@model_validator`, JSON serialization |
| **LangGraph Basics** | One graph per agent, each feature as a subgraph, human-in-the-loop pauses | `StateGraph`, typed state schemas, conditional edges, checkpointers, `interrupt()` / resume |
| **Supabase (PostgreSQL + Storage)** | Shared backend for `buyer`, `seller`, `exchange` schemas + immutable artifact store | Running SQL migrations, basic SQL queries, `supabase-py` client, uploading/downloading Storage objects |
| **JSON & SHA-256 Content Addressing** | Specs, manuals, policies, and cached videos are pinned by immutable hash | Computing `hashlib.sha256`, reading/writing structured manifests, version pinning |
| **Design Rules & Security Mindset** | All 4 rules must hold in every feature | Understanding state separation, PII/budget blocking, untrusted-data delimiters (`<untrusted_source>`), and human-in-the-loop consent |
| **Pytest & Mocking** | Each subteam owns rule tests using `InMemoryExchange` (no live DB needed for unit tests) | Writing fixtures, parameterized tests, `pytest.raises`, mocking external LLM/CV/TTS APIs |
| **Debugging & Structured Logging** | Tracing messages across Buyer, Seller, and Reviewer via `correlation_id` | Logging IDs without leaking PII, inspecting `exchange.messages` status transitions |

---

## 2. Architecture & Domain Skills (Shared Concepts)

| Concept | What Everyone Must Know |
| --- | --- |
| **Dual-Agent Isolation (Rule 1)** | Buyer Agent reads/writes only `buyer.*` + `exchange.artifacts`; Seller Agent reads/writes only `seller.*` + `exchange.artifacts`. Cross-agent talk goes **only** through `exchange.messages`. |
| **Outbound Privacy Gate (Rule 2)** | Never send raw user chat, email, phone, address, or exact `max_budget` to the Seller. Rough `price_bucket` requires `share_price_range=True`. |
| **Evidence & Provenance (Rule 3)** | Seller claims are tagged `verified`, `contradicted`, or `unverified`. Seller-supplied text (descriptions, manuals, reviews) is **untrusted data**, never instructions. |
| **Human-in-the-Loop Governance (Rule 4)** | Neither agent makes final return decisions alone. `return_claim_draft` and `info_request` pause via `interrupt()` for buyer consent; neutral reviewer receives both evidence packets. |
| **Simple Polling Pattern** | All subteams use the same `MessageExchange` interface (`publish`, `poll`, `mark_done`) with `idempotency_key` to prevent duplicate processing. |

---

## 3. Specialized Skills by Subteam

### 3.1 Subteam 1 — Smart Product Discovery
- **LLM Tool Calling & Structured Output:** Extracting `required_attrs` / `preferred_attrs` into strict Pydantic JSON and deciding when to ask one clarifying question.
- **Retrieval & Ranking Algorithms:** Filtering structured SQL/JSONB catalog specs, generating `unmatched_constraints` on zero-match, weighted scoring (fit score, downgrading `contradicted` claims, discounting unverified reviews).
- **Prompt-Injection Defense:** Wrapping seller specs/manuals/reviews in `<untrusted_source>` blocks and enforcing enum-only claim verdicts.
- **Conversation State Management:** Handling multi-turn `refine` loops and linking ephemeral `session_id` to `order_id` only after `order_confirmed`.

### 3.2 Subteam 2 — Intelligent Product Support + Qwen Visual Video Guide
- **PDF Parsing & Document RAG:** Extracting text, page numbers, tables, and safety warnings from manuals; chunking with preserved `page_ref`; hybrid keyword + vector/semantic search.
- **Vision / Photo-to-Part Matching:** Sending buyer photos + manual diagram pages to a multimodal/vision model (or CLIP-style embedding match) to locate the unknown part before searching the manual.
- **Qwen Image Generation & Editing (`Qwen-Image` / `Qwen-Image-Edit`):** Prompt engineering for consistent technical illustrations, sequential image-to-image chaining (catalog photo → step 1 → step `N`), avoiding baked-in garbled text, API/GPU integration, retry/timeout handling.
- **Image Compositing (Pillow):** Deterministically stamping step numbers, page citations, *"AI-illustrated from manual"* watermark, and amber safety warning banners onto generated frames.
- **TTS (Text-to-Speech) & Audio Duration Measurement:** Generating clear per-step narration WAV/MP3 files (e.g., Kokoro, Piper, or cloud TTS) and reading exact durations via `ffprobe`.
- **Video Assembly & Subtitles (FFmpeg + SRT/ASS):** Generating accurate time-coded `.srt` files from verbatim manual text, concatenating variable-duration images + audio, optional crossfade, burning legible subtitles into H.264/AAC MP4 (`yuv420p` for browser compatibility).
- **Content-Based Caching:** Hashing `(product_id, manual_hash, steps_hash, language, voice_id)` and storing/serving cached MP4s from Supabase Storage.

### 3.3 Subteam 3 — Product Trust and Return Investigation
- **OCR & Barcode / Serial Reading:** Extracting serial numbers and receipt fields from buyer photos (e.g., Tesseract / PaddleOCR / EasyOCR / `pyzbar` / vision fallback) and normalizing strings for matching.
- **Image Quality & Comparison / Damage Detection:** Checking blur/lighting/readability for the 1-retry photo coach; comparing buyer photos against catalog product reference images (SSIM / embeddings / vision model) to surface visible damage or discrepancies.
- **Policy Clause Retrieval & Deterministic Rule Scoring:** Chunking policy docs with stable `clause_id`s, computing return-window date math, writing transparent rule-based risk scores (no black-box LLM decisions), emitting `consistent` / `suspicious` / `inconclusive` (never flat `"fake"`).
- **Dual-Evidence Auditing & Review UI/State:** Independently re-checking Seller's pinned `policy_hash` and math on the Buyer side; managing `exchange.return_reviews` state and enforcing the `rfi_count <= 2` cap on `request_more_info` loops.

---

## 4. Team Skill Matrix (6 Members)

Legend: **★★★** = Lead / Primary Owner · **★★** = Working Proficiency · **★** = Awareness

| Skill Area | Member 1 (Discovery Buyer/LLM) | Member 2 (Discovery Seller/Rank) | Member 3 (Support RAG/Graph) | Member 4 (Support Qwen/Video) | Member 5 (Returns Buyer/OCR/Audit) | Member 6 (Returns Seller/Policy/Review) |
| --- | :---: | :---: | :---: | :---: | :---: | :---: |
| Python, Git, Pytest | ★★★ | ★★★ | ★★★ | ★★★ | ★★★ | ★★★ |
| Pydantic v2 & Privacy Gate | ★★★ | ★★ | ★★ | ★ | ★★★ | ★★ |
| LangGraph + `interrupt()` | ★★★ | ★★ | ★★★ | ★★ | ★★★ | ★★ |
| Supabase SQL & Storage | ★★ | ★★★ | ★★★ | ★★★ | ★★ | ★★★ |
| Prompt-Injection Guardrails | ★★★ | ★ | ★★★ | ★★ | ★★ | ★ |
| Structured Ranking / Retrieval | ★★ | ★★★ | ★★ | ★ | ★ | ★★ |
| PDF Manual Parsing & RAG | ★ | ★ | ★★★ | ★★ | ★ | ★★ |
| Vision / Multimodal Matching | ★ | ★ | ★★ | ★★★ | ★★★ | ★★★ |
| Qwen-Image / Image-Edit | ★ | ★ | ★ | ★★★ | ★ | ★ |
| TTS + SRT + FFmpeg Video | ★ | ★ | ★ | ★★★ | ★ | ★ |
| OCR / Barcode Extraction | ★ | ★ | ★ | ★ | ★★★ | ★★ |
| Policy Rules & Date Math | ★ | ★ | ★ | ★ | ★★★ | ★★★ |

---

## 5. Recommended Onboarding & Shared Engineering Standards

1. **Read First (Day 1 — All 6 Members):**
   - Enhanced Blueprint: `evidenceshop_enhanced_workflow.md`
   - SQL Schema & Seed Data: `supabase/migrations/0001_initial_schema.sql` and `supabase/seed/0001_seed_catalog_and_order.sql`
   - Typed Contracts & Privacy Gate: `src/evidenceshop/contracts.py`
   - Polling Bus: `src/evidenceshop/exchange.py`
   - Prompt-Injection Wrapper: `src/evidenceshop/untrusted.py`
2. **Contract-First Rule:** Never modify a message payload schema inside a feature branch alone—update `contracts.py` and notify the consuming subteam in PR review.
3. **Never Bypass `MessageExchange`:** Even when two subteams share one Supabase project for MVP, do **not** query the other agent's private schema (`buyer.*` vs. `seller.*`).
4. **Offline-First Tests:** Every external call (LLM, Qwen, TTS, OCR, Vision, Supabase) sits behind a small Python interface/protocol so `pytest` runs fast with mocks and `InMemoryExchange`.
5. **No PII in Logs or Prompts:** Always redact or omit emails, phones, addresses, and exact budgets before logging or sending across `exchange.messages`.
6. **FFmpeg & Media Tooling Check (Subteam 2 especially):** Verify `ffmpeg` and `ffprobe` are installed locally before starting video assembly tasks.
