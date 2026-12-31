# Subteam 2 Tasks: Intelligent Product Support + Qwen Visual Video Guide (2 Members)

- **Feature:** Pinned manual troubleshooting → photo-to-part matching → **on-demand Qwen step-by-step visual video guide (chained images + TTS + verbatim subtitles + FFmpeg + cache)** → Seller escalation & `return_claim_draft` handoff
- **Team Size:** 2 members (**Member 3: Manual RAG, Support Graph & Escalation Lead** · **Member 4: Qwen Image Chain, TTS, Subtitles & FFmpeg Video Lead**)
- **Shared Skills Reference:** [00_shared_skills_guide.md](./00_shared_skills_guide.md)
- **Prerequisite:** Phase 0 Foundation + seeded mock order (`11111111-1111-1111-1111-111111111111`) so this team can run **100% standalone** before Discovery is finished.

---

## 1. Technologies & Services

| Layer | Technology | Purpose |
| --- | --- | --- |
| **Agent Orchestration** | `langgraph` (`StateGraph`, checkpointer, `interrupt()`) | Support Q&A routing, `Solved?` loop, `return_claim_draft` buyer consent gate |
| **Manual Parsing & Search** | `pymupdf` / `pdfplumber` + keyword/BM25 (optional `pgvector`/embeddings) | Extract chunks with exact `page_ref` and safety warnings from pinned `manual_hash` |
| **Photo-to-Part Matching** | Multimodal Vision model / image embeddings | Match unknown-part photo against manual parts diagram pages before manual search |
| **Visual Step Generation** | **`Qwen-Image` / `Qwen-Image-Edit`** (DashScope / Replicate / Hugging Face / self-hosted GPU) | Generate sequential, visually consistent illustrations (catalog photo → step 1 → step `N`) |
| **Frame Overlays** | `Pillow` (PIL) | Stamp `Step N/M · p. X`, `"AI-illustrated from manual"` badge, and amber safety warning bar |
| **Voiceover (TTS)** | Local TTS (`kokoro` / `piper-tts`) or Cloud TTS API behind a clean interface | Synthesize per-step narration audio (`step_NN.wav`) |
| **Video & Subtitles** | **`ffmpeg` + `ffprobe`** + SRT generator | Measure exact audio lengths, build verbatim SRT subtitles, stitch crossfaded H.264/AAC MP4 |
| **Database & Storage** | Supabase PostgreSQL (`buyer.orders`, `buyer.visual_guides`, `seller.issues_log`, `exchange.messages`) + Supabase Storage (`visual-guides/{cache_key}/...`) | Pin manual version; cache generated images/audio/SRT/MP4 |
| **Testing** | `pytest` + mocked Qwen/TTS/Vision clients | Offline tests for escalation, consent `interrupt()`, cache hits, SRT alignment, fallback |

---

## 2. Message Contracts Owned / Consumed

- **Produces (Buyer → Seller):** `support_ticket`
- **Produces (Seller → Buyer):** `support_reply`, `return_claim_draft`
- **Reads / Writes Storage:** Reads `manual` & `product_image` by SHA-256 hash; writes/reads `visual-guides/{cache_key}/*`
- **Handoff to Subteam 3:** Approved `return_claim_draft` transitions into Trust & Returns after Buyer `interrupt()` consent

---

## 3. Member Breakdown

### Member 3 — Support Graph, Manual RAG, Part Matching & Escalation
Owns the **Support LangGraph subgraph**, pinned manual search, photo-to-part matching, Seller escalation, and `return_claim_draft` consent pause.

- [ ] **T3.1 — Sample Manual & Diagram Preparation**
  - Create/attach a clean PDF manual for `espresso-pro-x1` (descaling, cleaning, troubleshooting, error codes, parts diagram page, and explicit safety warnings) and upload its hash to `exchange.artifacts`.
- [ ] **T3.2 — Manual Parser & Pinned-Hash Search Index**
  - Parse manual into structured chunks (`text`, `page_ref`, `section`, `safety_warnings[]`, `manual_hash`).
  - Always load chunks matching `buyer.orders.artifact_hashes.manual_hash` (never the latest unpinned version).
  - Wrap retrieved snippets with `wrap_untrusted_source()`.
- [ ] **T3.3 — `Request Type` Router & Photo-to-Part Matching**
  - Classify input into `how_to`, `fault`, or `unknown_part`.
  - For `unknown_part`, compare buyer's photo against manual diagram pages using a vision/multimodal adapter to identify the part name/ID before searching the manual.
- [ ] **T3.4 — Grounded Answer, Evidence Gate & Step-Plan JSON Export**
  - Evaluate `good_evidence?` (minimum relevance + explicit citation check).
  - Output verbatim steps, exact `page_ref`, and visible safety warnings.
  - Emit a clean structured **`StepPlan` JSON** (`step_no`, `verbatim_text`, `page_ref`, `warning`, `visual_prompt`, capped at `<= 8` steps) for Member 4's video guide pipeline.
  - Offer on-demand `"Generate visual video guide?"` prompt after verified answers.
- [ ] **T3.5 — Escalation & `support_reply` Loop**
  - On `good_evidence? = no` or `Solved? = no`, send `support_ticket` via `enforce_outbound_privacy()`.
  - Implement Seller's `support_escalation` handler: log issue to `seller.issues_log` and classify `likely_defect?` (deterministic rules/keywords + optional vision check).
  - If `likely_defect = False`, send `support_reply` back to Buyer's `Solved?` node.
- [ ] **T3.6 — `return_claim_draft` Handoff + `interrupt()` Consent**
  - If `likely_defect = True`, Seller emits `return_claim_draft` with diagnosis + pinned artifact hashes.
  - Buyer Agent **pauses at `interrupt()`** to display the draft and require explicit buyer approval + proof-sharing consent before handing off to **Subteam 3**.
- [ ] **T3.7 — Unit Tests (Support & Rule 4)**
  - Test pinned manual lookup (ignores newer unpinned manual), `support_reply` looping back to `Solved?`, and `return_claim_draft` never opening a return claim without buyer consent.

---

### Member 4 — Qwen Visual Step-by-Step Video Guide Pipeline
Owns **multi-step image generation (`Qwen-Image` / `Qwen-Image-Edit`)**, **consistency chaining**, **frame badges**, **TTS narration**, **verbatim subtitles**, **FFmpeg MP4 assembly**, and **Supabase caching**.

- [ ] **T4.1 — Pipeline Contracts, Cache Key & Supabase Cache Helper**
  - Implement `compute_cache_key(product_id, manual_hash, steps_hash, language, voice_id)`.
  - Check `buyer.visual_guides` before running generation; on cache hit return signed/public Storage URLs immediately.
  - Enforce MVP guardrail: `1 <= len(steps) <= 8`.
- [ ] **T4.2 — Qwen Provider Adapter & Sequential Consistency Chaining**
  - Wrap `Qwen-Image` / `Qwen-Image-Edit` behind a clean Python protocol (`generate_step_image(prompt, ref_images) -> bytes`).
  - Lock a shared **style & scene anchor** across every step (same countertop, lighting, camera angle, clean technical illustration, **"no text or labels in image"**).
  - Step 1 conditions on the **catalog product reference image** (`product_image_hash` from Supabase Storage).
  - Step `N` conditions on **Step `N-1`** (+ catalog image if API accepts multiple refs) so objects/parts evolve smoothly across frames.
- [ ] **T4.3 — Deterministic Overlay Compositor (Pillow)**
  - Overlay crisp UI bars onto each generated PNG:
    - Top-left: `Step N/M · p. X`
    - Bottom-right: `AI-illustrated from manual`
    - Top amber banner (when `warning` is present): verbatim warning text (stays legible even muted).
- [ ] **T4.4 — TTS Narration Adapter & Duration Probe**
  - Wrap TTS behind a clean protocol (`synthesize(text, voice_id, out_path) -> int duration_ms`) with exact `ffprobe` duration measurement.
  - Read **verbatim** `step.verbatim_text` (no hallucinated paraphrasing).
- [ ] **T4.5 — Verbatim SRT Subtitle Builder**
  - Build time-coded `subtitles.srt` matching cumulative step timestamps (`audio_duration_ms + 400ms` trailing pad, minimum `3.0s` hold per frame).
  - Guarantee 1:1 exact match between subtitle text and `StepPlan.steps[i].verbatim_text`.
- [ ] **T4.6 — FFmpeg Video Assembler & Graceful Fallback**
  - Stitch frames + WAV audio + burned-in legible SRT subtitles into `guide.mp4` (`libx264`, `yuv420p`, `aac`, optional `0.25s` crossfade).
  - Add timeout/error fallback: if Qwen, TTS, or FFmpeg fails, return clean status directing Buyer UI to show text steps + original manual diagrams.
  - Upload frames, WAVs, SRT, and MP4 to Supabase Storage (`visual-guides/{cache_key}/`) and upsert `buyer.visual_guides`.
- [ ] **T4.7 — Unit & Smoke Tests**
  - Mock Qwen + TTS to verify: cache hit skips generation, >8 steps rejected, Step `N` receives Step `N-1` bytes, SRT timestamps align monotonically with audio durations, subtitles equal verbatim manual text, and failure triggers fallback.
  - Run one real end-to-end sample generation to verify visual consistency, voice clarity, and readable subtitles on `espresso-pro-x1`.

---

## 4. Suggested Execution Order

1. **Days 1–2 (Parallel):** Member 3 builds T3.1–T3.4 (defines & freezes `StepPlan` JSON contract on Day 1); Member 4 builds T4.1, T4.3, T4.5 (cache key, Pillow badges, SRT builder) using placeholder PNGs/WAVs.
2. **Days 3–4 (Parallel):** Member 3 completes T3.5–T3.6 (escalation + `return_claim_draft` consent); Member 4 wires T4.2 (Qwen chaining), T4.4 (TTS), and T4.6 (FFmpeg + Storage upload).
3. **Day 5 (Integration):** Connect T3.4's `StepPlan` JSON directly into T4.6 → test cache miss + cache hit + fallback + mock order escalation end-to-end.

---

## 5. Definition of Done

- Support runs standalone using the seeded mock order (`11111111-1111-1111-1111-111111111111`).
- Requesting a visual guide produces **1 coherent MP4** with consistent Qwen step images, clear TTS narration, burned-in verbatim subtitles, safety warning banners, and page citations.
- Re-requesting the same steps hits the Supabase cache without calling Qwen/TTS again.
- Defect escalation emits `return_claim_draft` and **never** starts a return claim without buyer consent via `interrupt()`.
