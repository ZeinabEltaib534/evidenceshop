"""Subteam 2 workspace: Intelligent Product Support + Qwen Visual Video Guide (Members 3 & 4).

See docs/tasks/02_intelligent_product_support.md for full task assignments.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from evidenceshop.artifacts import ArtifactStore
from evidenceshop.contracts import MessageEnvelope
from evidenceshop.visual_guide import QwenImageProvider, StepPlan, TTSProvider


@dataclass(frozen=True)
class SupportAnswer:
    verbatim_steps: list[str]
    page_refs: list[str]
    safety_warnings: list[str]
    good_evidence: bool
    step_plan: StepPlan | None = None


@dataclass(frozen=True)
class VisualGuideResult:
    cache_key: str
    cache_hit: bool
    status: str  # "ready" | "fallback"
    video_path: str | None = None
    subtitle_path: str | None = None
    frame_paths: list[str] | None = None
    error: str | None = None


# --- Member 3: Support Graph, Manual RAG, Part Matching & Escalation ---


def answer_from_pinned_manual(
    order: dict[str, Any],
    question: str,
    artifacts: ArtifactStore,
    photo_bytes: bytes | None = None,
) -> SupportAnswer:
    """T3.2–T3.4: Search pinned manual_hash, optionally match part photo, emit StepPlan."""
    raise NotImplementedError("Subteam 2 / Member 3 — implement T3.2–T3.4")


def handle_support_escalation(ticket_envelope: MessageEnvelope) -> MessageEnvelope:
    """T3.5–T3.6: Emit support_reply or return_claim_draft (never open claim directly)."""
    raise NotImplementedError("Subteam 2 / Member 3 — implement T3.5–T3.6")


# --- Member 4: Qwen Image Chain, TTS, Subtitles & FFmpeg Video Guide ---


def generate_visual_guide(
    plan: StepPlan,
    catalog_image_bytes: bytes,
    qwen_provider: QwenImageProvider,
    tts_provider: TTSProvider,
    output_dir: Path,
) -> VisualGuideResult:
    """T4.1–T4.6: Cache check -> Qwen chain -> Pillow overlay -> TTS -> SRT -> FFmpeg."""
    raise NotImplementedError("Subteam 2 / Member 4 — implement T4.1–T4.6")
