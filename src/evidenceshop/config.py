"""Shared environment configuration (no hard-coded secrets)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Settings:
    supabase_url: str = os.getenv("SUPABASE_URL", "")
    supabase_key: str = os.getenv("SUPABASE_KEY", "")
    storage_bucket: str = os.getenv("SUPABASE_STORAGE_BUCKET", "evidenceshop-artifacts")
    llm_provider: str = os.getenv("LLM_PROVIDER", "gemini")
    llm_api_key: str = os.getenv("LLM_API_KEY", "")
    qwen_provider: str = os.getenv("QWEN_PROVIDER", "dashscope")
    qwen_api_key: str = os.getenv("QWEN_API_KEY", "")
    qwen_base_url: str = os.getenv("QWEN_BASE_URL", "")
    tts_provider: str = os.getenv("TTS_PROVIDER", "local_kokoro")
    tts_default_voice: str = os.getenv("TTS_DEFAULT_VOICE", "default_en_calm")
    visual_guide_max_steps: int = int(os.getenv("VISUAL_GUIDE_MAX_STEPS", "8"))
    max_rfi_rounds: int = int(os.getenv("MAX_RFI_ROUNDS", "2"))


def load_settings() -> Settings:
    """Load current settings from environment variables."""
    return Settings()


def create_supabase_client(settings: Settings | None = None) -> Any:
    """Lazily create a Supabase client (requires optional ``supabase`` extra)."""
    cfg = settings or load_settings()
    if not cfg.supabase_url or not cfg.supabase_key:
        raise RuntimeError(
            "SUPABASE_URL and SUPABASE_KEY must be set before creating a Supabase client."
        )
    from supabase import create_client  # type: ignore[import-not-found]

    return create_client(cfg.supabase_url, cfg.supabase_key)
