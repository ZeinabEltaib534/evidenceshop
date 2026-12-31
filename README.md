# EvidenceShop — Phase 0 Foundation

Hardened MVP scaffold implementing the **EvidenceShop: Enhanced Agent Workflow** blueprint:

- **Strict separation:** `buyer`, `seller`, and `exchange` Supabase schemas (`supabase/migrations/0001_initial_schema.sql`).
- **Seeded demo data:** 1 category (`espresso-machines`), 2 products, pinned immutable artifacts, provenance-tagged reviews, and 1 seeded mock order so **Product Support** runs standalone before Discovery (`supabase/seed/0001_seed_catalog_and_order.sql`).
- **Typed contracts + Outbound Privacy Gate:** All 12 cross-agent Pydantic v2 messages and PII/budget allow-list checks (`src/evidenceshop/contracts.py`).
- **Untrusted-content isolation:** Prompt-injection data wrapper (`src/evidenceshop/untrusted.py`).
- **Exchange polling bus:** `InMemoryExchange` for local tests and `SupabaseExchange` ready for live Supabase polling (`src/evidenceshop/exchange.py`).
- **Agent stubs:** Buyer intent/feature stubs (`src/evidenceshop/graphs/buyer_agent.py`) and deterministic non-LLM Seller router (`src/evidenceshop/graphs/seller_agent.py`).
- **Qwen Visual Video Guide pipeline:** Cache key, step-plan validation, verbatim SRT subtitle generator, and FFmpeg assembly command builder (`src/evidenceshop/visual_guide.py`).
- **Rule test suite:** 4 Design Rule tests + visual guide tests (`tests/`).

## Quickstart

If you already have the team virtual environment (matching `requirements.txt`):

```bash
pip install -e . --no-deps
pytest
```

For a fresh environment:

```bash
pip install -r requirements.txt
pip install -e . --no-deps
pytest
```

Or minimal offline tests only:

```bash
pip install -e ".[dev]"
pytest
```

Optional Supabase client (when moving off `InMemory*`):

```bash
pip install -e ".[supabase]"
```

Set `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` (or scoped keys post-MVP) to use `SupabaseExchange` after applying the SQL migration and seed file to your Supabase project.

## Storage Bucket Layout (`evidenceshop-artifacts`)

```text
/artifacts/{sha256_hash}/manifest.json
/artifacts/{sha256_hash}/file.{pdf|png|jpg}
/buyer-proof/{order_id}/{proof_id}.jpg
/visual-guides/{cache_key}/step_{01..NN}.png
/visual-guides/{cache_key}/step_{01..NN}.wav
/visual-guides/{cache_key}/subtitles.srt
/visual-guides/{cache_key}/guide.mp4
```

## Build Order

1. **Phase 0 (this scaffold):** Supabase schemas, seeded catalog + mock order, contracts, Privacy Gate, exchange, agent stubs, rule tests.
2. **Phase 1:** Intelligent Product Support + photo-to-part matching + on-demand Qwen visual video guide runner.
3. **Phase 2:** Smart Product Discovery + claim verification + provenance-weighted reviews + `order_confirmed`.
4. **Phase 3:** Trust & Return Investigation + dual-evidence packet + neutral reviewer (`approve` / `reject` / `request_more_info`).
