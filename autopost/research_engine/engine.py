"""The research pipeline: topic + format in, a validated brief out.

``gather_research(topic, fmt)`` is the one entry point both pipelines call.
It is deliberately boring:

1. brief from cache, if still fresh
2. research questions (deterministic templates, no LLM needed)
3. search with the configured provider (bounded)
4. retrieve each page with retries and a timeout (bounded, sequential)
5. extract claims (LLM when available, heuristic otherwise)
6. classify every claim from its evidence, flag contradictions
7. build and validate the brief; cache it; return it

Failure behaviour is explicit, never silent:

- Provider down after retries        -> brief.status "failed", findings empty
- Some pages unreadable              -> brief.status "partial", sources noted
- No page readable, snippets only    -> "partial", claims marked single-source
- Nothing usable at all              -> "failed" (caller decides what to do)

The cache only stores a *validated* brief, and a corrupt cache file is
discarded, so a bad write can never poison a later run.
"""
from __future__ import annotations

import time
from . import brief as brief_mod
from . import cache as cache_mod
from . import extract as extract_mod
from . import models
from .config import ResearchSettings, load as load_settings
from .providers import FetchError, ProviderError, SearchResult, make_provider


class ResearchError(RuntimeError):
    """Required research failed. Carries the reason, never a secret."""

    def __init__(self, message: str, brief: models.ResearchBrief | None = None):
        super().__init__(message)
        self.brief = brief


# ------------------------------------------------------------------ questions
def research_questions(topic: str, fmt: str, settings: ResearchSettings) -> list[str]:
    """Deterministic questions. Bounded by the format budget."""
    t = models.clean_space(topic)
    tail = " (official source)" if fmt == "long" else ""
    base = [
        f"{t} history key dates",
        f"{t} facts figures",
        f"{t}{tail}",
    ]
    if fmt == "long":
        base += [
            f"{t} beginning origin",
            f"{t} turning point",
            f"{t} impact today",
            f"{t} controversies disputes",
            f"{t} timeline",
        ]
    return base[:settings.queries_for(fmt)]


def _assign_chapters(claims: list[models.Claim], questions: list[str]) -> None:
    """Long-form only: spread claims across the five chapters.

    The source question index is the only honest signal we have before
    extraction, so chapters are assigned by round-robin over the claims that
    carry evidence, biased by question order. This is bookkeeping for the
    director, not a fact claim.
    """
    usable = [c for c in claims if c.status in models.STRONG]
    for i, claim in enumerate(usable):
        claim.chapter = (i % 5) + 1


# --------------------------------------------------------------------- helpers
def _with_retries(fn, settings: ResearchSettings, telemetry: dict, label: str):
    """Run ``fn`` with bounded retries. Returns (value, ok)."""
    attempts = settings.retries + 1
    last_exc: Exception | None = None
    for attempt in range(attempts):
        try:
            return fn(), True
        except Exception as exc:  # noqa: BLE001 - classified below
            last_exc = exc
            transient = isinstance(exc, (TimeoutError, ConnectionError, FetchError, ProviderError)) and \
                getattr(exc, "transient", True)
            telemetry["retries"] = telemetry.get("retries", 0) + (1 if attempt + 1 < attempts else 0)
            if attempt + 1 >= attempts or not transient:
                break
            time.sleep(min(10.0, settings.retry_delay * (2 ** attempt)))
    telemetry.setdefault("failures", []).append(
        {"stage": label, "error": f"{type(last_exc).__name__}"})
    return None, False


def _source_ids(results: list[SearchResult]) -> list[models.Source]:
    out: list[models.Source] = []
    seen_url: set[str] = set()
    seen_fp: set[str] = set()
    for i, r in enumerate(results, 1):
        src = r.to_source(f"S{i}")
        key = models.canonical_url(src.url)
        if key in seen_url:
            continue
        fp = models.content_fingerprint(src.text or src.title or src.url)
        if fp in seen_fp and src.title:
            continue
        seen_url.add(key)
        seen_fp.add(fp)
        out.append(src)
    return out


def _telemetry_base(settings: ResearchSettings, fmt: str) -> dict:
    return {
        "provider": settings.provider,
        "format": fmt,
        "queries": 0,
        "discovered": 0,
        "retrieved": 0,
        "failed_retrievals": 0,
        "claims": 0,
        "claims_with_evidence": 0,
        "contradictions": 0,
        "retries": 0,
        "cache": "miss",
        "seconds": 0.0,
        "failures": [],
    }


# ---------------------------------------------------------------------- engine
def gather_research(topic: str, fmt: str = "short", settings: ResearchSettings | None = None,
                    provider=None, *, use_llm: bool | None = None,
                    cache: bool = True) -> models.ResearchBrief:
    """Research one topic for one format. Returns a validated brief.

    ``provider`` may be injected for tests. ``use_llm`` chooses LLM claim
    extraction; ``None`` means "use it when an LLM key exists".

    Raises ``ResearchError`` only when ``settings.strict`` is set and no
    usable evidence exists, or when the topic is empty. Otherwise a failed
    research comes back as a brief with ``status="failed"`` and no claims,
    so the caller can decide (and the failure is visible, not hidden).
    """
    settings = settings or load_settings()
    fmt = "long" if str(fmt).lower().startswith("l") else "short"
    topic = models.clean_space(topic)
    if not topic:
        raise ResearchError("research topic is empty")
    telemetry = _telemetry_base(settings, fmt)
    started = time.perf_counter()

    if cache:
        cached, reason = cache_mod.load(topic, fmt, settings)
        telemetry["cache"] = reason
        if cached is not None:
            cached.telemetry = {**telemetry, **(cached.telemetry or {}), "cache": "hit",
                                "seconds": round(time.perf_counter() - started, 3)}
            print(f"[research] cache hit for {fmt} topic ({len(cached.claims)} claims)")
            return cached

    questions = research_questions(topic, fmt, settings)
    telemetry["queries"] = len(questions)
    search_limit = settings.sources_for(fmt)
    prov = provider or make_provider(settings.provider, settings)

    def _search():
        result = prov.search(questions, search_limit, settings.timeout)
        if result is None:
            raise ProviderError("provider returned no result", transient=True)
        return result

    results, ok = _with_retries(_search, settings, telemetry, "search")
    if not ok or not results:
        brief = models.ResearchBrief(topic=topic, fmt=fmt, questions=questions,
                                     status="failed", created_at=models.now_iso())
        brief.uncertainties.append("Search provider returned nothing usable.")
        brief.missing.append("No sources could be discovered.")
        telemetry["seconds"] = round(time.perf_counter() - started, 3)
        brief.telemetry = telemetry
        print(f"[research] FAILED ({fmt}): provider gave no sources for {topic[:60]!r}")
        if settings.strict:
            raise ResearchError("research provider failed", brief)
        return brief

    sources = _source_ids(results)[:search_limit]
    telemetry["discovered"] = len(sources)

    # Retrieve pages sequentially. Bounded, and no parallel hammering.
    # Duplicate *retrieved content* under a different URL is dropped here:
    # a copied page is not an independent source.
    retrieved = 0
    seen_fps: set[str] = set()
    kept: list[models.Source] = []
    for src in sources:
        def _fetch(s=src):
            text = prov.fetch(s.url, settings.timeout, settings.page_chars)
            return text

        text, ok_fetch = _with_retries(_fetch, settings, telemetry, f"fetch:{src.id}")
        if ok_fetch and text:
            fp = models.content_fingerprint(text)
            if fp in seen_fps:
                continue
            seen_fps.add(fp)
            src.text = text
            src.retrieved = True
            src.retrieved_at = models.now_iso()
            src.fingerprint = fp
            retrieved += 1
            kept.append(src)
        else:
            telemetry["failed_retrievals"] += 1
            kept.append(src)
    sources = kept
    telemetry["retrieved"] = retrieved

    claim_limit = settings.claims_for(fmt)
    claims: list[models.Claim] = []
    extract_mode = "heuristic"
    use_it = use_llm
    if use_it is None:
        from .. import llm as _llm
        use_it = bool(_llm._providers())
    if use_it and retrieved:
        try:
            claims = extract_mod.llm_claims(topic, sources, claim_limit)
            if claims:
                extract_mode = "llm"
            else:
                telemetry.setdefault("failures", []).append(
                    {"stage": "llm_extract", "error": "no_usable_claims"})
        except Exception as exc:  # noqa: BLE001 - fall back, keep the pages
            telemetry.setdefault("failures", []).append(
                {"stage": "llm_extract", "error": type(exc).__name__})
            print(f"[research] llm extraction failed ({type(exc).__name__}); using heuristic")
            claims = []
    if not claims:
        claims = extract_mod.heuristic_claims(sources, claim_limit)
    if not claims:
        claims = extract_mod.snippet_claims(sources, claim_limit)
        extract_mode = "snippet"

    brief = models.ResearchBrief(
        topic=topic, fmt=fmt,
        scope=models.short_text(topic, 200),
        questions=questions,
        claims=claims,
        sources=sources,
        status="partial" if retrieved < len(sources) else "ok",
        created_at=models.now_iso(),
    )
    if fmt == "long":
        _assign_chapters(claims, questions)
    brief_mod.finalise(brief)

    telemetry["claims"] = len(brief.claims)
    telemetry["claims_with_evidence"] = sum(1 for c in brief.claims if c.supporting())
    telemetry["contradictions"] = len(brief.contradictions)
    telemetry["extract_mode"] = extract_mode
    telemetry["seconds"] = round(time.perf_counter() - started, 3)
    brief.telemetry = telemetry

    if not brief.claims:
        brief.status = "failed"
        brief.missing.append("Extraction found no claim with usable evidence.")
        print(f"[research] FAILED ({fmt}): no usable evidence for {topic[:60]!r}")
        if settings.strict:
            raise ResearchError("no usable evidence", brief)
    else:
        print(f"[research] {brief.status} ({fmt}): {len(brief.claims)} claims, "
              f"{telemetry['claims_with_evidence']} with evidence, "
              f"{len(brief.contradictions)} contradictions, "
              f"{telemetry['seconds']}s, cache={telemetry['cache']}")
        if cache and brief.validate() == []:
            cache_mod.store(brief, settings)
    return brief


def get_research_brief_text(topic: str, fmt: str = "short",
                            settings: ResearchSettings | None = None) -> str:
    """What to paste into a director prompt. Never raises."""
    try:
        brief = gather_research(topic, fmt, settings=settings)
    except Exception as exc:  # noqa: BLE001 - research must not stop a build here
        print(f"[research] brief failed ({type(exc).__name__}); continuing without it")
        return brief_mod.brief_text(models.ResearchBrief(topic=topic, fmt=fmt, status="failed"))
    return brief_mod.brief_text(brief)
