"""Claim classification, contradiction checks, and the brief text.

The engine fills a ``ResearchBrief``; this module turns it into the words a
director reads. The text is deliberately strict:

- VERIFIED facts (2+ independent sources) may be stated.
- SINGLE-source facts must be said with care ("one report says...").
- DISPUTED facts must be presented as disputed, or left out.
- Unsupported claims are listed as "do not state as fact".

That text is injected into both director prompts, next to the existing notes,
so the script stage gets evidence instead of headlines.
"""
from __future__ import annotations

import re

from . import models

DIRECTOR_RULES = (
    "RESEARCH BRIEF RULES (follow these exactly):\n"
    "- Use facts ONLY from the research brief below. Do not add dates, numbers,\n"
    "  names, places or quotes from your own memory.\n"
    "- VERIFIED facts may be stated plainly. SINGLE-source facts must be softened\n"
    '  (for example "one report says", "it is said").\n'
    "- DISPUTED facts must be shown as disputed, or left out entirely.\n"
    "- Anything under DO NOT STATE AS FACT must never be said as a fact.\n"
    "- If the brief is thin, keep the narration general instead of inventing\n"
    "  dramatic detail to fill the scene.\n"
)


def is_important(claim: models.Claim) -> bool:
    """Numbers, dates, and quoted speech get the strictest treatment."""
    text = claim.text or ""
    return bool(re.search(r"\d", text) or re.search(r"[\"“”]", text))


def classify_all(claims: list[models.Claim], sources: list[models.Source]) -> list[models.Claim]:
    """Recompute every status, then flag numeric/support contradictions."""
    smap = {s.id: s for s in sources if s.id}
    for claim in claims:
        claim.important = claim.important or is_important(claim)
        models.with_independence(claim, smap)
    # Cross-claim contradiction: same subject, different numbers.
    for i, a in enumerate(claims):
        for b in claims[i + 1:]:
            if models.claims_conflict(a, b):
                if a.status in models.STRONG:
                    a.status = "disputed"
                if b.status in models.STRONG:
                    b.status = "disputed"
                for ev in b.evidence:
                    if ev.stance == "supports":
                        ev.stance = "contradicts"
                models.with_independence(b, smap)
    return claims


def build_structure(brief: models.ResearchBrief) -> list[str]:
    """Suggested narrative shape, from the claims that actually exist."""
    years = sorted({m for c in brief.claims for m in re.findall(r"\b(1[5-9]\d\d|20[0-2]\d)\b", c.text)})
    places = sorted({s.domain for s in brief.sources if s.domain})
    if brief.fmt == "long":
        out = []
        for i in range(1, 6):
            here = [c for c in brief.claims if c.chapter == i]
            out.append(f"Chapter {i}: {len(here)} supported claim(s) available.")
        if years:
            out.append("Timeline anchors in evidence: " + ", ".join(years[:12]) + ".")
        return out
    out = ["One clear hook, then the strongest supported facts in order."]
    if years:
        out.append("Use these years only: " + ", ".join(years[:8]) + ".")
    if places:
        out.append("Strongest sources: " + ", ".join(places[:4]) + ".")
    return out


def finalise(brief: models.ResearchBrief) -> models.ResearchBrief:
    """Fill contradictions, do-not-state list, and structure. In place."""
    smap = brief.source_map()
    brief.claims = classify_all(brief.claims, brief.sources)
    brief.claims = [c for c in brief.claims if c.status != "unsupported" and c.text]
    disputed = [c for c in brief.claims if c.status == "disputed"]
    brief.contradictions = []
    for c in disputed:
        sup = [e.source_id for e in c.contradicting()]
        brief.contradictions.append(
            f"Disputed: {c.text[:180]} (contradicted by {', '.join(sup) or 'another source'}).")
    brief.do_not_state = []
    for c in brief.claims:
        if c.status == "disputed":
            brief.do_not_state.append(c.text[:220])
    brief.uncertainties = []
    for c in brief.claims:
        if c.status == "single" and c.important:
            brief.uncertainties.append(
                f"Single source only, treat with care: {c.text[:180]}")
    brief.missing = []
    if brief.fmt == "long":
        have = {c.chapter for c in brief.claims if c.chapter}
        for i in range(1, 6):
            if i not in have:
                brief.missing.append(f"Chapter {i} has no supported claim yet.")
    if not brief.questions:
        brief.missing.append("No research questions were recorded.")
    brief.structure = build_structure(brief)
    if brief.claims and all(c.status == "single" for c in brief.claims):
        brief.status = "partial"
    elif brief.claims:
        brief.status = brief.status if brief.status == "partial" else "ok"
    else:
        brief.status = "failed"
    return brief


def _cite(brief: models.ResearchBrief, claim: models.Claim) -> str:
    smap = brief.source_map()
    bits = []
    for sid in claim.source_ids:
        src = smap.get(sid)
        if src:
            bits.append(f"{sid} ({src.title or src.domain})")
    return "; ".join(bits) if bits else "no source"


def brief_text(brief: models.ResearchBrief, max_chars: int = 6000) -> str:
    """The text a director prompt reads. Bounded, and honest about its limits."""
    if brief is None or brief.status == "failed":
        return ("RESEARCH BRIEF: none usable. Do not state specific dates, numbers "
                "or quotes; keep the narration general and say so plainly.")
    lines = [
        f"RESEARCH BRIEF for topic: {brief.topic}",
        f"Status: {brief.status}. Sources retrieved: "
        f"{sum(1 for s in brief.sources if s.retrieved)}/{len(brief.sources)}.",
        "",
    ]
    verified = [c for c in brief.claims if c.status == "verified"]
    single = [c for c in brief.claims if c.status == "single"]
    disputed = [c for c in brief.claims if c.status == "disputed"]
    for title, group in (("VERIFIED facts (may be stated):", verified),
                         ("SINGLE-source facts (soften the wording):", single),
                         ("DISPUTED facts (show as disputed or leave out):", disputed)):
        if not group:
            continue
        lines.append(title)
        for c in group[:30]:
            chap = f" [chapter {c.chapter}]" if c.chapter else ""
            lines.append(f"- {c.text}{chap}  [{_cite(brief, c)}]")
        lines.append("")
    if brief.do_not_state:
        lines.append("DO NOT STATE AS FACT:")
        for item in brief.do_not_state[:15]:
            lines.append(f"- {item}")
        lines.append("")
    if brief.missing:
        lines.append("MISSING / UNVERIFIED:")
        for item in brief.missing[:10]:
            lines.append(f"- {item}")
        lines.append("")
    if brief.sources:
        lines.append("SOURCES:")
        for src in brief.sources[:20]:
            kind = "primary" if src.primary else "secondary"
            got = "read" if src.retrieved else "not read"
            lines.append(f"- {src.id} {src.title[:80]} — {src.domain} ({kind}, {got})")
            if src.url:
                lines.append(f"  {src.url}")
        lines.append("")
    text = DIRECTOR_RULES + "\n" + "\n".join(lines)
    return text[:max_chars]
