"""Turn retrieved pages into claims with evidence.

Two extractors:

``heuristic_claims``  No LLM. Splits page text into sentences, keeps the ones
that carry a number, a date, or a strong factual shape, and attaches the
sentence itself as the evidence excerpt. Deterministic and free, so it runs
in CI and on the small runner. This is the fallback and the default.

``llm_claims``        One LLM call (reusing ``autopost.llm.chat_json``) that
returns claims with ``source_id`` and ``excerpt`` fields. Every returned
claim is checked here: the excerpt must appear in that source's text, and
the source must exist. A claim whose excerpt is not in the page is dropped.
That check is what stops the model inventing a quote.

An LLM but no API key, or an LLM failure, falls back to the heuristic
extractor. A heuristic failure falls back to claims built from the search
snippets, marked clearly as snippet evidence.
"""
from __future__ import annotations

import re

from . import models
from .providers import ProviderError

_SENT = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'])")
_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")
_YEAR = re.compile(r"\b(1[5-9]\d\d|20[0-2]\d)\b")
_QUOTE = re.compile(r"[\"“”].{8,}?[\"“”]")

# Sentences that read like navigation, menus, or calls to action. Not facts.
_JUNK = ("subscribe", "sign up", "log in", "cookie", "privacy policy",
         "terms of use", "read more", "advertisement", "menu", "home page")


def sentences(text: str) -> list[str]:
    flat = models.clean_space(text)
    if not flat:
        return []
    out = []
    for part in _SENT.split(flat):
        s = models.clean_space(part)
        if 40 <= len(s) <= 420:
            out.append(s)
    return out


def _important(sentence: str) -> bool:
    return bool(_NUM.search(sentence) or _YEAR.search(sentence) or _QUOTE.search(sentence))


def _letter_ratio(text: str) -> float:
    alpha = sum(1 for c in text if c.isalpha())
    return alpha / max(1, len(text))


def heuristic_claims(sources: list[models.Source], limit: int) -> list[models.Claim]:
    """Sentence claims from retrieved pages. No LLM, fully deterministic."""
    claims: list[models.Claim] = []
    seen: set[str] = set()
    # Primary sources first: they are usually the stronger evidence.
    ordered = sorted(sources, key=lambda s: (not s.primary, s.id))
    for src in ordered:
        if not src.retrieved or not src.text:
            continue
        for sentence in sentences(src.text):
            low = sentence.lower()
            if any(j in low for j in _JUNK):
                continue
            if _letter_ratio(sentence) < 0.55:
                continue
            key = models.content_fingerprint(sentence)
            if key in seen:
                continue
            seen.add(key)
            ev = models.Evidence(source_id=src.id, excerpt=sentence, stance="supports")
            claims.append(models.Claim(
                text=sentence[:400],
                source_ids=[src.id],
                evidence=[ev],
                important=_important(sentence),
            ))
            if len(claims) >= limit:
                return claims
    return claims


def snippet_claims(sources: list[models.Source], limit: int) -> list[models.Claim]:
    """Last resort: claims from search snippets only (marked by the brief)."""
    claims: list[models.Claim] = []
    for src in sources:
        text = models.clean_space(src.snippet or src.title)
        if len(text) < 40:
            continue
        ev = models.Evidence(source_id=src.id, excerpt=text[:420], stance="supports")
        claims.append(models.Claim(text=text[:400], source_ids=[src.id],
                                   evidence=[ev], important=_important(text)))
        if len(claims) >= limit:
            break
    return claims


def _normalise_excerpt(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip().lower()


def llm_claims(topic: str, sources: list[models.Source], limit: int,
               chat_json=None) -> list[models.Claim]:
    """Ask the LLM for claims, then verify every excerpt against its page."""
    if chat_json is None:
        from .. import llm as _llm

        chat_json = _llm.chat_json
    retrieved = [s for s in sources if s.retrieved and s.text]
    if not retrieved:
        raise ProviderError("no retrieved pages for llm extraction")
    smap = {s.id: s for s in retrieved}
    blocks = []
    total = 0
    for src in retrieved:
        excerpt = models.clean_space(src.text)[:3000]
        total += len(excerpt)
        if total > 24000:
            break
        blocks.append(f"[{src.id}] {src.title}\n{excerpt}")
    prompt = (
        "You extract factual claims from source pages for a video script.\n"
        f"Topic: {topic}\n\n"
        "Rules:\n"
        "- Return ONLY claims that a page below supports, word for word.\n"
        "- Each claim needs source_id (one of the bracketed ids) and excerpt\n"
        "  copied EXACTLY from that page. Never paraphrase the excerpt.\n"
        "- If a page contradicts another, add a second claim with stance\n"
        '  "contradicts" for the other view.\n'
        "- Prefer numbers, dates, names and places. Skip opinions and menus.\n"
        f"- At most {limit} claims.\n"
        'Answer with ONE JSON object: {"claims":[{"text":"...","source_id":"S1",'
        '"excerpt":"...exact words from the page...","stance":"supports",'
        '"important":true}]}\n\n'
        "Pages:\n" + "\n\n".join(blocks)
    )
    data = chat_json(prompt)
    if not isinstance(data, dict):
        raise ProviderError("llm extraction returned no object")
    page_text = {s.id: _normalise_excerpt(s.text) for s in retrieved}
    claims: list[models.Claim] = []
    by_text: dict[str, models.Claim] = {}
    for raw in data.get("claims") or []:
        if not isinstance(raw, dict):
            continue
        text = models.clean_space(str(raw.get("text") or ""))
        sid = str(raw.get("source_id") or "").strip()
        excerpt = models.clean_space(str(raw.get("excerpt") or ""))
        if not text or sid not in smap or len(excerpt) < 24:
            continue
        # The hard check: the excerpt must really be on that page.
        if _normalise_excerpt(excerpt) not in page_text[sid]:
            continue
        stance = "contradicts" if str(raw.get("stance") or "").lower().startswith("contra") else "supports"
        ev = models.Evidence(source_id=sid, excerpt=excerpt[:600], stance=stance)
        key = models.content_fingerprint(text)
        if key in by_text:
            claim = by_text[key]
            if ev not in claim.evidence:
                claim.evidence.append(ev)
                if sid not in claim.source_ids:
                    claim.source_ids.append(sid)
            if stance == "contradicts" and claim.status != "disputed":
                pass  # status is recomputed below
            continue
        claim = models.Claim(text=text[:400], source_ids=[sid], evidence=[ev],
                             important=bool(raw.get("important")) or _important(text))
        by_text[key] = claim
        claims.append(claim)
        if len(claims) >= limit:
            break
    for claim in claims:
        claim.status = models.classify_claim(claim)
    return claims
