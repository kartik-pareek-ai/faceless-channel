"""Data shapes for research: sources, claims, evidence, and the brief.

One rule runs through this file: a claim may only say what its evidence
supports. ``classify_claim`` recomputes the status from the evidence that is
actually attached, so a caller cannot hand-write ``status="verified"`` and
have it believed. The search provider's own "verified" flag is never trusted
either; it is data, not proof.

Verification states:
    verified   2+ independent supporting sources, no contradiction
    single     exactly 1 supporting source, no contradiction
    disputed   a source contradicts it, or supports and contradicts split
    unsupported no usable evidence (dropped before a brief is built)
    context    interpretation or one-source background, marked as such
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

STATUSES = ("verified", "single", "disputed", "unsupported", "context")
# Statuses a director may state as fact. "context" must be qualified.
STRONG = ("verified", "single")

# Hosts that count as a primary source for a topic. The rest are secondary.
PRIMARY_HOSTS = {
    "gov.in", "nic.in", "pib.gov.in", "isro.gov.in", "un.org", "who.int",
    "worldbank.org", "imf.org", "unesco.org", "nasa.gov", "wikipedia.org",
    "wikidata.org", "britannica.com", "archive.org", "loc.gov",
    "si.edu", "smithsonianmag.com", "ourworldindata.org",
}

_TRACKING = {"utm_source", "utm_medium", "utm_campaign", "utm_term",
             "utm_content", "fbclid", "gclid", "ref", "referrer"}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def clean_space(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def short_text(text: str, limit: int) -> str:
    text = clean_space(text)
    return text[:limit].rstrip()


def canonical_url(url: str) -> str:
    """Normal form for dedupe: lower host, no fragment, no tracking params."""
    raw = str(url or "").strip()
    if not raw:
        return ""
    try:
        parts = urlsplit(raw)
    except ValueError:
        return raw.lower()
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
             if k.lower() not in _TRACKING and not k.lower().startswith("utm_")]
    path = parts.path.rstrip("/") or "/"
    return urlunsplit((parts.scheme.lower() or "https", parts.netloc.lower(),
                       path, urlencode(sorted(query)), ""))


def domain_of(url: str) -> str:
    try:
        host = urlsplit(str(url or "")).netloc.lower()
    except ValueError:
        return ""
    return host.split(":")[0].removeprefix("www.")


def content_fingerprint(text: str) -> str:
    """Hash of the first meaningful words, to spot the same text twice."""
    body = unicodedata.normalize("NFKC", str(text or "")).lower()
    body = re.sub(r"[^a-z0-9 ]+", " ", body)
    words = [w for w in body.split() if len(w) > 2][:80]
    return hashlib.sha256(" ".join(words).encode("utf-8")).hexdigest()[:16]


@dataclass
class Evidence:
    """One piece of support (or contradiction) for a claim."""

    source_id: str
    excerpt: str = ""
    stance: str = "supports"   # supports | contradicts
    locator: str = ""          # page heading/anchor when known

    def to_dict(self) -> dict:
        return {"source_id": self.source_id,
                "excerpt": short_text(self.excerpt, 600),
                "stance": self.stance if self.stance in ("supports", "contradicts") else "supports",
                "locator": short_text(self.locator, 120)}

    @classmethod
    def from_dict(cls, data: dict) -> "Evidence":
        return cls(source_id=str(data.get("source_id") or ""),
                   excerpt=str(data.get("excerpt") or ""),
                   stance=str(data.get("stance") or "supports"),
                   locator=str(data.get("locator") or ""))


@dataclass
class Source:
    """One retrieved page (or search result when retrieval failed)."""

    id: str
    title: str = ""
    url: str = ""
    domain: str = ""
    publisher: str = ""
    published_at: str = ""
    retrieved_at: str = ""
    snippet: str = ""
    text: str = ""
    primary: bool = False
    retrieved: bool = False
    fingerprint: str = ""

    def __post_init__(self):
        self.url = canonical_url(self.url)
        if not self.domain and self.url:
            self.domain = domain_of(self.url)
        if not self.publisher and self.domain:
            self.publisher = self.domain
        if self.id and not self.fingerprint:
            self.fingerprint = content_fingerprint(self.text or self.title or self.url)
        if not self.primary and self.domain:
            host = self.domain
            self.primary = any(host == d or host.endswith("." + d) for d in PRIMARY_HOSTS)

    def public_dict(self) -> dict:
        """What goes in the brief and logs. Never the full page text."""
        return {
            "id": self.id,
            "title": short_text(self.title, 200),
            "url": self.url,
            "domain": self.domain,
            "publisher": short_text(self.publisher, 120),
            "published_at": short_text(self.published_at, 40),
            "retrieved_at": self.retrieved_at,
            "primary": bool(self.primary),
            "retrieved": bool(self.retrieved),
        }

    def to_dict(self) -> dict:
        out = self.public_dict()
        out.update({"snippet": short_text(self.snippet, 600),
                    "text": self.text,
                    "fingerprint": self.fingerprint})
        return out

    @classmethod
    def from_dict(cls, data: dict) -> "Source":
        return cls(id=str(data.get("id") or ""),
                   title=str(data.get("title") or ""),
                   url=str(data.get("url") or ""),
                   domain=str(data.get("domain") or ""),
                   publisher=str(data.get("publisher") or ""),
                   published_at=str(data.get("published_at") or ""),
                   retrieved_at=str(data.get("retrieved_at") or ""),
                   snippet=str(data.get("snippet") or ""),
                   text=str(data.get("text") or ""),
                   primary=bool(data.get("primary")),
                   retrieved=bool(data.get("retrieved")),
                   fingerprint=str(data.get("fingerprint") or ""))


@dataclass
class Claim:
    """One factual statement, its evidence, and a recomputed status."""

    text: str
    source_ids: list[str] = field(default_factory=list)
    evidence: list[Evidence] = field(default_factory=list)
    status: str = "unsupported"
    chapter: int | None = None     # long-form only, 1..5
    important: bool = False         # numbers, dates, names, quotes

    def __post_init__(self):
        self.text = short_text(self.text, 400)
        self.source_ids = [s for s in (self.source_ids or []) if s]
        self.status = classify_claim(self)

    def supporting(self) -> list[Evidence]:
        return [e for e in self.evidence if e.stance == "supports" and e.excerpt]

    def contradicting(self) -> list[Evidence]:
        return [e for e in self.evidence if e.stance == "contradicts" and e.excerpt]

    def to_dict(self) -> dict:
        return {"text": self.text,
                "source_ids": list(dict.fromkeys(self.source_ids)),
                "evidence": [e.to_dict() for e in self.evidence],
                "status": self.status,
                "chapter": self.chapter,
                "important": bool(self.important)}

    @classmethod
    def from_dict(cls, data: dict) -> "Claim":
        claim = cls.__new__(cls)
        claim.text = short_text(str(data.get("text") or ""), 400)
        claim.source_ids = [str(s) for s in (data.get("source_ids") or []) if s]
        claim.evidence = [Evidence.from_dict(e) for e in (data.get("evidence") or [])
                          if isinstance(e, dict)]
        claim.status = "unsupported"
        claim.chapter = data.get("chapter") if isinstance(data.get("chapter"), int) else None
        claim.important = bool(data.get("important"))
        claim.status = classify_claim(claim)
        return claim


def independent_support(claim: Claim, sources: dict[str, Source]) -> int:
    """Count supporting sources, ignoring copies of the same page.

    Two URLs with the same content fingerprint count once. That is the
    difference between independent corroboration and one report repeated.
    """
    seen_fp: set[str] = set()
    seen_ids: set[str] = set()
    for ev in claim.evidence:
        if ev.stance != "supports" or not ev.excerpt or ev.source_id in seen_ids:
            continue
        src = sources.get(ev.source_id)
        if src is None:
            continue
        fp = src.fingerprint or content_fingerprint(src.text or src.url)
        if fp in seen_fp:
            continue
        seen_fp.add(fp)
        seen_ids.add(ev.source_id)
    return len(seen_ids)


def classify_claim(claim: Claim) -> str:
    """Recompute a claim's status from its evidence. Never trust a label."""
    if not claim.text:
        return "unsupported"
    exits = [e for e in claim.evidence if e.excerpt]
    supports = [e for e in exits if e.stance == "supports"]
    contradicts = [e for e in exits if e.stance == "contradicts"]
    if not supports:
        return "unsupported"
    if contradicts:
        return "disputed"
    # Two supports from the same page are one source, checked by caller via
    # independent_support(). Here we only know the evidence rows.
    ids = {e.source_id for e in supports}
    if len(ids) >= 2:
        return "verified"
    return "single"


def with_independence(claim: Claim, sources: dict[str, Source]) -> Claim:
    """Downgrade 'verified' when the supports are copies of one page."""
    n = independent_support(claim, sources)
    if n == 0:
        claim.status = "unsupported"
    elif n == 1 and claim.status == "verified":
        claim.status = "single"
    elif claim.evidence and not claim.contradicting():
        claim.status = classify_claim(claim)
    return claim


_NORM_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _numbers(text: str) -> set[str]:
    return {m.replace(",", "") for m in _NORM_NUM.findall(text or "")}


def claims_conflict(a: Claim, b: Claim) -> bool:
    """True when two claims give different numbers for the same subject.

    A cheap, deterministic check. It only fires when both claims carry
    numbers and the number sets are disjoint, which is a strong signal that
    at least one is wrong.
    """
    if not a.text or not b.text:
        return False
    na, nb = _numbers(a.text), _numbers(b.text)
    if not na or not nb or na & nb:
        return False
    wa = set(re.findall(r"[a-z]{4,}", a.text.lower()))
    wb = set(re.findall(r"[a-z]{4,}", b.text.lower()))
    if not wa or not wb:
        return False
    overlap = wa & wb
    return len(overlap) >= max(2, min(len(wa), len(wb)) // 3)


@dataclass
class ResearchBrief:
    """What the director reads. Built by the engine, validated by ``validate``."""

    topic: str = ""
    fmt: str = "short"
    scope: str = ""
    questions: list[str] = field(default_factory=list)
    claims: list[Claim] = field(default_factory=list)
    sources: list[Source] = field(default_factory=list)
    contradictions: list[str] = field(default_factory=list)
    uncertainties: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    structure: list[str] = field(default_factory=list)
    do_not_state: list[str] = field(default_factory=list)
    status: str = "ok"          # ok | partial | failed
    created_at: str = ""
    telemetry: dict = field(default_factory=dict)

    def source_map(self) -> dict[str, Source]:
        return {s.id: s for s in self.sources if s.id}

    def sources_for(self, claim: Claim) -> list[Source]:
        smap = self.source_map()
        return [smap[sid] for sid in claim.source_ids if sid in smap]

    def ok_claims(self) -> list[Claim]:
        return [c for c in self.claims if c.status in STRONG]

    def to_dict(self) -> dict:
        return {
            "schema": 1,
            "topic": self.topic,
            "format": self.fmt,
            "scope": self.scope,
            "status": self.status,
            "created_at": self.created_at or now_iso(),
            "questions": list(self.questions),
            "claims": [c.to_dict() for c in self.claims],
            "sources": [s.to_dict() for s in self.sources],
            "contradictions": list(self.contradictions),
            "uncertainties": list(self.uncertainties),
            "missing": list(self.missing),
            "structure": list(self.structure),
            "do_not_state": list(self.do_not_state),
            "telemetry": dict(self.telemetry),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ResearchBrief":
        if not isinstance(data, dict) or data.get("schema") != 1:
            raise ValueError("not a valid research brief")
        claims = [Claim.from_dict(c) for c in (data.get("claims") or []) if isinstance(c, dict)]
        sources = [Source.from_dict(s) for s in (data.get("sources") or []) if isinstance(s, dict)]
        smap = {s.id: s for s in sources if s.id}
        for claim in claims:
            with_independence(claim, smap)
        brief = cls(
            topic=str(data.get("topic") or ""),
            fmt=str(data.get("format") or "short"),
            scope=str(data.get("scope") or ""),
            questions=[str(q) for q in (data.get("questions") or [])],
            claims=claims,
            sources=sources,
            contradictions=[str(x) for x in (data.get("contradictions") or [])],
            uncertainties=[str(x) for x in (data.get("uncertainties") or [])],
            missing=[str(x) for x in (data.get("missing") or [])],
            structure=[str(x) for x in (data.get("structure") or [])],
            do_not_state=[str(x) for x in (data.get("do_not_state") or [])],
            status=str(data.get("status") or "ok"),
            created_at=str(data.get("created_at") or ""),
            telemetry=dict(data.get("telemetry") or {}),
        )
        return brief

    def validate(self) -> list[str]:
        """Return problems, never raise. An empty list means usable."""
        problems: list[str] = []
        if not self.topic.strip():
            problems.append("brief has no topic")
        if self.status == "failed":
            problems.append("brief status is failed")
        if not self.claims:
            problems.append("brief has no claims")
        smap = self.source_map()
        for claim in self.claims:
            if claim.status in STRONG:
                if not claim.supporting():
                    problems.append(f"claim without evidence: {claim.text[:50]!r}")
                for sid in claim.source_ids:
                    if sid not in smap:
                        problems.append(f"claim cites unknown source {sid!r}")
        return problems
