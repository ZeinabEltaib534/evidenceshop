-- EvidenceShop MVP Schema (Supabase PostgreSQL)
-- Keeps buyer and seller mutable state in separate schemas.
-- Strict RLS policies and distinct DB roles are intentionally deferred to post-MVP.

create extension if not exists pgcrypto;

create schema if not exists exchange;
create schema if not exists buyer;
create schema if not exists seller;

-- 1. Typed cross-agent message bus (simple polling for MVP)
create table if not exists exchange.messages (
  id              uuid primary key default gen_random_uuid(),
  correlation_id  uuid not null,
  idempotency_key text not null unique,
  schema_version  text not null default '1.0',
  message_type    text not null check (message_type in (
    'product_request',
    'offer',
    'order_confirmed',
    'support_ticket',
    'support_reply',
    'return_claim_draft',
    'return_claim',
    'seller_evidence_packet',
    'buyer_verification',
    'info_request',
    'info_response',
    'decision'
  )),
  sender          text not null check (sender in ('buyer_agent', 'seller_agent', 'reviewer')),
  recipient       text not null check (recipient in ('buyer_agent', 'seller_agent', 'reviewer')),
  payload         jsonb not null,
  artifact_hashes jsonb not null default '{}'::jsonb,
  status          text not null default 'pending' check (status in ('pending', 'claimed', 'done', 'dead_letter')),
  retry_count     int not null default 0,
  created_at      timestamptz not null default now(),
  updated_at      timestamptz not null default now()
);

create index if not exists idx_exchange_poll
  on exchange.messages (recipient, status, created_at);

create index if not exists idx_exchange_corr
  on exchange.messages (correlation_id, created_at);

-- 2. Shared immutable artifact registry (metadata pointing to Supabase Storage)
create table if not exists exchange.artifacts (
  sha256_hash     text primary key,
  artifact_type   text not null check (artifact_type in ('spec', 'manual', 'policy', 'product_image', 'review_bundle')),
  product_id      text not null,
  version         text not null,
  storage_path    text not null,
  provenance      jsonb not null default '{}'::jsonb,
  created_at      timestamptz not null default now()
);

-- 3. Neutral review queue (dual-evidence packet)
create table if not exists exchange.return_reviews (
  claim_id               uuid primary key,
  correlation_id         uuid not null,
  seller_evidence_packet jsonb not null,
  buyer_verification     jsonb not null,
  rfi_count              int not null default 0 check (rfi_count <= 2),
  decision               text check (decision in ('approve', 'reject', 'request_more_info')),
  reviewer_notes         text,
  updated_at             timestamptz not null default now()
);

-- 4. Buyer-private state
create table if not exists buyer.orders (
  order_id        uuid primary key default gen_random_uuid(),
  session_id      uuid not null,
  product_id      text not null,
  seller_id       text not null,
  serial_number   text,
  artifact_hashes jsonb not null,
  purchased_at    timestamptz not null default now()
);

create table if not exists buyer.proofs (
  proof_id        uuid primary key default gen_random_uuid(),
  order_id        uuid not null references buyer.orders(order_id),
  auth_result     text not null check (auth_result in ('consistent', 'suspicious', 'inconclusive')),
  storage_paths   jsonb not null,
  shared_consent  boolean not null default false,
  created_at      timestamptz not null default now()
);

create table if not exists buyer.visual_guides (
  cache_key       text primary key,
  product_id      text not null,
  manual_hash     text not null references exchange.artifacts(sha256_hash),
  steps_hash      text not null,
  language        text not null default 'en',
  voice_id        text not null,
  step_count      int not null check (step_count between 1 and 8),
  video_path      text not null,
  subtitle_path   text not null,
  frame_paths     jsonb not null,
  created_at      timestamptz not null default now()
);

-- 5. Seller-private state
create table if not exists seller.catalog (
  product_id      text primary key,
  category        text not null,
  title           text not null,
  structured_spec jsonb not null,
  price_cents     int not null,
  current_hashes  jsonb not null,
  updated_at      timestamptz not null default now()
);

create table if not exists seller.orders (
  order_id        uuid primary key,
  product_id      text not null references seller.catalog(product_id),
  serial_number   text not null,
  artifact_hashes jsonb not null,
  created_at      timestamptz not null default now()
);

create table if not exists seller.issues_log (
  issue_id        uuid primary key default gen_random_uuid(),
  product_id      text not null references seller.catalog(product_id),
  source          text not null check (source in ('support_escalation', 'return_investigation')),
  reason_code     text not null,
  summary         text not null,
  created_at      timestamptz not null default now()
);
