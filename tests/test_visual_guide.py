"""Unit tests for Subteam 2's Qwen Visual Video Guide contracts & SRT builder."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from evidenceshop.visual_guide import (
    MAX_VIDEO_STEPS,
    StepPlan,
    VisualGuideStep,
    build_ffmpeg_command,
    build_srt,
    compute_visual_guide_cache_key,
)


def _sample_steps() -> list[VisualGuideStep]:
    return [
        VisualGuideStep(
            step_no=1,
            verbatim_text="Unplug the machine and let the brew head cool.",
            page_ref="p. 14",
            warning="Hot surface risk.",
            visual_prompt="Hand unplugging black espresso machine cord on oak counter.",
        ),
        VisualGuideStep(
            step_no=2,
            verbatim_text="Fill the tank with descaler up to the MAX line.",
            page_ref="p. 15",
            visual_prompt="Pouring clear liquid into water tank up to mark.",
        ),
    ]


def test_cache_key_is_deterministic_and_sensitive_to_manual_hash() -> None:
    plan_a = StepPlan(
        product_id="espresso-pro-x1",
        manual_hash="sha256:v1",
        steps=_sample_steps(),
    )
    plan_a_copy = StepPlan(
        product_id="espresso-pro-x1",
        manual_hash="sha256:v1",
        steps=_sample_steps(),
    )
    plan_b = StepPlan(
        product_id="espresso-pro-x1",
        manual_hash="sha256:v2",
        steps=_sample_steps(),
    )
    assert compute_visual_guide_cache_key(plan_a) == compute_visual_guide_cache_key(plan_a_copy)
    assert compute_visual_guide_cache_key(plan_a) != compute_visual_guide_cache_key(plan_b)


def test_step_plan_rejects_too_many_steps() -> None:
    too_many = [
        VisualGuideStep(
            step_no=i,
            verbatim_text=f"Step {i}",
            page_ref="p. 1",
            visual_prompt="Clean product diagram.",
        )
        for i in range(1, MAX_VIDEO_STEPS + 2)
    ]
    with pytest.raises(ValidationError):
        StepPlan(product_id="espresso-pro-x1", manual_hash="sha256:v1", steps=too_many)


def test_build_srt_preserves_verbatim_text_and_min_hold() -> None:
    steps = _sample_steps()
    srt, holds = build_srt(steps, [1200, 4000], pad_ms=400, min_hold_ms=3000)

    assert holds == [3000, 4400]
    assert "00:00:00,000 --> 00:00:03,000" in srt
    assert "00:00:03,000 --> 00:00:07,400" in srt
    for step in steps:
        assert step.verbatim_text in srt


def test_ffmpeg_command_includes_h264_and_subtitles(tmp_path: Path) -> None:
    cmd = build_ffmpeg_command(
        tmp_path / "images.txt",
        tmp_path / "audio.txt",
        tmp_path / "subtitles.srt",
        tmp_path / "guide.mp4",
    )
    assert cmd[0] == "ffmpeg"
    assert "libx264" in cmd
    assert "yuv420p" in cmd
    assert any("subtitles=" in arg for arg in cmd)
