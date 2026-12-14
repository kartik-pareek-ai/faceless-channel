"""Research settings, from environment variables.

All values are bounded. A bad or huge value falls back to a safe default, so
a typo in ``.env`` can never turn research into an unlimited crawl or a very
long wait.

Bounded by design for the 2 vCPU / 8 GB production runner: at most a handful
of search queries, a handful of pages, a few seconds per request, and a small
number of retries with capped backoff.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from .. import config

PROVIDERS = ("rss", "tavily", "brave")
DEPTHS = ("short", "long")


def _int(name: str, default: int, low: int, high: int) -> int:
    try:
        value = int(config.get(name) or default)
    except (TypeError, ValueError):
        return default
    return max(low, min(high, value))


def _float(name: str, default: float, low: float, high: float) -> float:
    try:
        value = float(config.get(name) or default)
    except (TypeError, ValueError):
        return default
    value = max(low, min(high, value))
    return value


def _bool(name: str, default: bool = False) -> bool:
    return config.flag(name, default)


@dataclass(frozen=True)
class ResearchSettings:
    """One immutable research configuration. Built from the environment."""

    provider: str = "rss"
    tavily_key: str = field(default="", repr=False)
    brave_key: str = field(default="", repr=False)

    # Depth is per-format and overridable: RESEARCH_DEPTH applies to both, and
    # RESEARCH_SHORT_DEPTH / RESEARCH_LONG_DEPTH override one format.
    depth_short: str = "short"
    depth_long: str = "long"

    # Bounds. Shorts stay small; long-form is deeper but still capped.
    queries_short: int = 3
    queries_long: int = 8
    sources_short: int = 5
    sources_long: int = 15
    claims_short: int = 6
    claims_long: int = 25
    page_chars: int = 20000
    excerpt_chars: int = 420
    timeout: float = 8.0
    retries: int = 2
    retry_delay: float = 0.5
    cache_seconds: int = 7 * 24 * 3600
    cache_dir: str = ""
    strict: bool = False
    min_evidence: int = 3

    def depth_for(self, fmt: str) -> str:
        return self.depth_long if fmt == "long" else self.depth_short

    def queries_for(self, fmt: str) -> int:
        return self.queries_long if fmt == "long" else self.queries_short

    def sources_for(self, fmt: str) -> int:
        return self.sources_long if fmt == "long" else self.sources_short

    def claims_for(self, fmt: str) -> int:
        return self.claims_long if fmt == "long" else self.claims_short

    def cache_key_parts(self, topic: str, fmt: str) -> dict:
        """Everything that must change the cache key when it changes."""
        return {
            "topic": " ".join(str(topic or "").lower().split()).strip(),
            "format": fmt,
            "provider": self.provider,
            "depth": self.depth_for(fmt),
            "queries": self.queries_for(fmt),
            "sources": self.sources_for(fmt),
            "claims": self.claims_for(fmt),
        }


def _depth(name: str, default: str) -> str:
    raw = (config.get(name) or "").strip().lower()
    return raw if raw in DEPTHS else default


def load() -> ResearchSettings:
    """Read settings once. Never raises, never reads a key into a log line."""
    provider = (config.get("RESEARCH_PROVIDER") or "rss").strip().lower()
    if provider not in PROVIDERS:
        provider = "rss"
    base_depth = _depth("RESEARCH_DEPTH", "")
    depth_short = _depth("RESEARCH_SHORT_DEPTH", base_depth or "short")
    depth_long = _depth("RESEARCH_LONG_DEPTH", base_depth or "long")
    # Depth only scales the caps. The numbers below are the hard ceiling.
    if depth_short == "long":
        q_s, s_s, c_s = 8, 15, 25
    else:
        q_s, s_s, c_s = 3, 5, 6
    if depth_long == "short":
        q_l, s_l, c_l = 3, 5, 6
    else:
        q_l, s_l, c_l = 8, 15, 25
    return ResearchSettings(
        provider=provider,
        tavily_key=config.get("TAVILY_API_KEY"),
        brave_key=config.get("BRAVE_API_KEY"),
        depth_short=depth_short,
        depth_long=depth_long,
        queries_short=_int("RESEARCH_SHORT_QUERIES", q_s, 1, 10),
        queries_long=_int("RESEARCH_LONG_QUERIES", q_l, 1, 12),
        sources_short=_int("RESEARCH_SHORT_SOURCES", s_s, 1, 20),
        sources_long=_int("RESEARCH_LONG_SOURCES", s_l, 1, 30),
        claims_short=_int("RESEARCH_SHORT_CLAIMS", c_s, 1, 40),
        claims_long=_int("RESEARCH_LONG_CLAIMS", c_l, 1, 80),
        page_chars=_int("RESEARCH_PAGE_CHARS", 20000, 2000, 80000),
        excerpt_chars=_int("RESEARCH_EXCERPT_CHARS", 420, 80, 2000),
        timeout=_float("RESEARCH_TIMEOUT", 8.0, 1.0, 60.0),
        retries=_int("RESEARCH_RETRIES", 2, 0, 4),
        retry_delay=_float("RESEARCH_RETRY_DELAY", 0.5, 0.0, 10.0),
        cache_seconds=_int("RESEARCH_CACHE_SECONDS", 7 * 86400, 0, 90 * 86400),
        cache_dir=config.get("RESEARCH_CACHE_DIR"),
        strict=_bool("RESEARCH_STRICT", False),
        min_evidence=_int("RESEARCH_MIN_EVIDENCE", 3, 1, 10),
    )
