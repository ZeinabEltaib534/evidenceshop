"""Shared contracts and deterministic builders for Subteam 2's Qwen Visual Video Guide."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field, model_validator

MAX_VIDEO_STEPS = 8


class VisualGuideStep(BaseModel):
    model_config = ConfigDict(extra="forbid")

    step_no: int = Field(ge=1, le=MAX_VIDEO_STEPS)
    verbatim_text: str = Field(min_length=1)
    page_ref: str = Field(min_length=1)
    warning: str | None = None
    visual_prompt: str = Field(min_length=1)


class StepPlan(BaseModel):
    """Structured plan exported by Member 3 and consumed by Member 4."""

    model_config = ConfigDict(extra="forbid")

    product_id: str
    manual_hash: str
    language: str = "en"
    voice_id: str = "default_en_calm"
    style_anchor: str = (
        "Clean technical illustration, soft daylight, fixed front-3/4 camera angle, "
        "light oak countertop, no text or labels rendered inside the image."
    )
    steps: list[VisualGuideStep] = Field(min_length=1, max_length=MAX_VIDEO_STEPS)

    @model_validator(mode="after")
    def verify_contiguous_steps(self) -> "StepPlan":
        expected = list(range(1, len(self.steps) + 1))
        actual = [s.step_no for s in self.steps]
        if actual != expected:
            raise ValueError(f"step_no values must be contiguous {expected}, got {actual}")
        return self


class QwenImageProvider(Protocol):
    """Provider-agnostic interface for Qwen-Image / Qwen-Image-Edit."""

    def generate_step_image(self, prompt: str, ref_images: list[bytes]) -> bytes: ...


class TTSProvider(Protocol):
    """Provider-agnostic interface returning synthesized audio duration in ms."""

    def synthesize(self, text: str, voice_id: str, out_path: Path) -> int: ...


def compute_steps_hash(steps: list[VisualGuideStep]) -> str:
    payload = [s.model_dump(mode="json") for s in steps]
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def compute_visual_guide_cache_key(plan: StepPlan) -> str:
    """Deterministic Supabase Storage cache key for a visual guide video."""
    steps_hash = compute_steps_hash(plan.steps)
    key_input = (
        f"{plan.product_id}:{plan.manual_hash}:{steps_hash}:"
        f"{plan.language}:{plan.voice_id}"
    )
    return hashlib.sha256(key_input.encode("utf-8")).hexdigest()


def _format_srt_time(ms: int) -> str:
    total_seconds, millis = divmod(max(0, ms), 1000)
    minutes, seconds = divmod(total_seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d},{millis:03d}"


def build_srt(
    steps: list[VisualGuideStep],
    durations_ms: list[int],
    *,
    pad_ms: int = 400,
    min_hold_ms: int = 3000,
) -> tuple[str, list[int]]:
    """Build verbatim SRT subtitles aligned to per-step audio durations.

    Returns ``(srt_text, frame_hold_durations_ms)``.
    """
    if len(steps) != len(durations_ms):
        raise ValueError("steps and durations_ms must have the same length")

    blocks: list[str] = []
    holds_ms: list[int] = []
    cursor_ms = 0

    for idx, (step, audio_ms) in enumerate(zip(steps, durations_ms), start=1):
        hold_ms = max(min_hold_ms, audio_ms + pad_ms)
        start_str = _format_srt_time(cursor_ms)
        end_str = _format_srt_time(cursor_ms + hold_ms)
        blocks.append(f"{idx}\n{start_str} --> {end_str}\n{step.verbatim_text}")
        holds_ms.append(hold_ms)
        cursor_ms += hold_ms

    return "\n\n".join(blocks) + "\n", holds_ms


def build_ffmpeg_command(
    concat_list_path: Path,
    audio_list_path: Path,
    srt_path: Path,
    output_mp4_path: Path,
) -> list[str]:
    """Return a browser-compatible H.264/AAC FFmpeg command with burned-in subtitles."""
    escaped_srt = str(srt_path).replace("\\", "/").replace(":", r"\:")
    return [
        "ffmpeg",
        "-y",
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(concat_list_path),
        "-f",
        "concat",
        "-safe",
        "0",
        "-i",
        str(audio_list_path),
        "-vf",
        f"subtitles='{escaped_srt}':force_style='FontSize=18,Outline=2,Alignment=2'",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-shortest",
        str(output_mp4_path),
    ]
