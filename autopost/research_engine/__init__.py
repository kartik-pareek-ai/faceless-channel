"""Research engine: source-backed facts go to both video directors.

This is Phase 4. Before this, the directors got a few RSS headlines as free
text and had to fill every fact from the model's own memory. Now a topic goes
through a fixed, testable path:

    topic + format -> research questions -> search -> retrieve pages ->
    extract claims with evidence -> classify each claim -> research brief ->
    director prompt

The package is split by job so each part is easy to test with no network:

``config``    settings from environment variables (depth, limits, retries)
``models``    Source, Claim, Evidence, ResearchBrief dataclasses + validation
``providers`` the provider interface and the three search providers
``cache``     on-disk JSON cache, keyed by topic + format + settings
``brief``     claim classification, contradiction checks, brief text for prompts
``engine``    ``gather_research(topic, format)`` that runs the whole path

Nothing here invents a fact. A claim with no usable evidence is dropped, and a
topic with no usable evidence at all marks the brief as failed, so the caller
can stop loudly instead of publishing a made-up story.
"""
from __future__ import annotations

from .engine import ResearchError, gather_research, get_research_brief_text
from .models import Claim, Evidence, ResearchBrief, Source

__all__ = [
    "Claim",
    "Evidence",
    "ResearchBrief",
    "ResearchError",
    "Source",
    "gather_research",
    "get_research_brief_text",
]
