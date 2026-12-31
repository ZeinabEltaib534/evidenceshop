"""EvidenceShop shared base package."""

from evidenceshop.artifacts import (
    ArtifactRecord,
    ArtifactStore,
    InMemoryArtifactStore,
    SupabaseArtifactStore,
    compute_sha256,
)
from evidenceshop.config import Settings, create_supabase_client, load_settings
from evidenceshop.contracts import (
    ArtifactHashes,
    AuthResult,
    ClaimStatus,
    MessageEnvelope,
    MessageType,
    PrivacyViolationError,
    ProductRequestPayload,
    ReviewOutcome,
    enforce_outbound_privacy,
)
from evidenceshop.exchange import InMemoryExchange, MessageExchange, SupabaseExchange
from evidenceshop.seed_data import SEED_ORDER_ID, SEED_SESSION_ID, build_seed_environment
from evidenceshop.untrusted import wrap_untrusted_source
from evidenceshop.visual_guide import (
    MAX_VIDEO_STEPS,
    StepPlan,
    VisualGuideStep,
    build_ffmpeg_command,
    build_srt,
    compute_visual_guide_cache_key,
)

__all__ = [
    "ArtifactHashes",
    "ArtifactRecord",
    "ArtifactStore",
    "AuthResult",
    "ClaimStatus",
    "InMemoryArtifactStore",
    "InMemoryExchange",
    "MAX_VIDEO_STEPS",
    "MessageEnvelope",
    "MessageExchange",
    "MessageType",
    "PrivacyViolationError",
    "ProductRequestPayload",
    "ReviewOutcome",
    "SEED_ORDER_ID",
    "SEED_SESSION_ID",
    "Settings",
    "StepPlan",
    "SupabaseArtifactStore",
    "SupabaseExchange",
    "VisualGuideStep",
    "build_ffmpeg_command",
    "build_seed_environment",
    "build_srt",
    "compute_sha256",
    "compute_visual_guide_cache_key",
    "create_supabase_client",
    "enforce_outbound_privacy",
    "load_settings",
    "wrap_untrusted_source",
]
