"""Shared environment configuration (no hard-coded secrets)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Settings:
    supabase_url: str = ""
    supabase_key: str = ""
    storage_bucket: str = "evidenceshop-artifacts"
    llm_provider: str = "gemini"
    google_api_key: str = ""
    llm_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    qwen_provider: str = "dashscope"
    qwen_api_key: str = ""
    qwen_base_url: str = ""
    tts_provider: str = "local_kokoro"
    tts_default_voice: str = "default_en_calm"
    visual_guide_max_steps: int = 8
    max_rfi_rounds: int = 2


def load_settings(*, load_env_file: bool = True) -> Settings:
    """Load current settings from environment variables at call time.

    Reading env vars here (instead of class-definition time) ensures ``.env``
    values loaded after import are always picked up.
    """
    if load_env_file:
        try:
            from dotenv import load_dotenv  # type: ignore[import-not-found]

            load_dotenv()
        except ImportError:
            pass

    google_key = os.getenv("GOOGLE_API_KEY", "")
    llm_key = os.getenv("LLM_API_KEY", "") or google_key
    return Settings(
        supabase_url=os.getenv("SUPABASE_URL", ""),
        supabase_key=os.getenv("SUPABASE_KEY", ""),
        storage_bucket=os.getenv("SUPABASE_STORAGE_BUCKET", "evidenceshop-artifacts"),
        llm_provider=os.getenv("LLM_PROVIDER", "gemini"),
        google_api_key=google_key or llm_key,
        llm_api_key=llm_key,
        gemini_model=os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
        qwen_provider=os.getenv("QWEN_PROVIDER", "dashscope"),
        qwen_api_key=os.getenv("QWEN_API_KEY", ""),
        qwen_base_url=os.getenv("QWEN_BASE_URL", ""),
        tts_provider=os.getenv("TTS_PROVIDER", "local_kokoro"),
        tts_default_voice=os.getenv("TTS_DEFAULT_VOICE", "default_en_calm"),
        visual_guide_max_steps=int(os.getenv("VISUAL_GUIDE_MAX_STEPS", "8")),
        max_rfi_rounds=int(os.getenv("MAX_RFI_ROUNDS", "2")),
    )


def create_supabase_client(settings: Settings | None = None) -> Any:
    """Lazily create a Supabase client (requires optional ``supabase`` extra)."""
    cfg = settings or load_settings()
    if not cfg.supabase_url or not cfg.supabase_key:
        raise RuntimeError(
            "SUPABASE_URL and SUPABASE_KEY must be set before creating a Supabase client."
        )
    from supabase import create_client  # type: ignore[import-not-found]

    return create_client(cfg.supabase_url, cfg.supabase_key)
