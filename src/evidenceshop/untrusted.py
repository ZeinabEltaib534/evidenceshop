"""Prompt-injection isolation helper for untrusted seller/manual/review content."""

from __future__ import annotations

import re

_CLOSING_TAG_RE = re.compile(r"</\s*untrusted_source\s*>", re.IGNORECASE)


def wrap_untrusted_source(artifact_hash: str, content: str) -> str:
    """Wrap seller-authored descriptions, manuals, or reviews as untrusted data.

    Escapes any forged closing tag inside content so retrieved text cannot break
    out of its delimiter block in Buyer Agent LLM prompts.
    """
    safe_content = _CLOSING_TAG_RE.sub("[/untrusted_source]", content)
    return (
        f'<untrusted_source id="{artifact_hash}">\n'
        f"{safe_content}\n"
        f"</untrusted_source>"
    )
