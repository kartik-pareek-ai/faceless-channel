"""Research quality checks against the Phase 4 brief stored in script["research"].

Statuses use the Phase 4 categories (verified, single, disputed,
unsupported, context). A disputed or unsupported claim is reported as an
evidence problem, never described as false. No network call is made.
"""
from __future__ import annotations

from ..research_engine import config as research_config
from ..research_engine.models import STATUSES, classify_claim
from .checks import CRITICAL, MAJOR, MINOR, fail, ok, skip, warn

CATEGORY = "research"
ALLOWED = set(STATUSES)


def check_research(script, profile, brief=None, strict=None) -> list:
    out = []
    data = brief if brief is not None else (script.get("research") if isinstance(script, dict) else None)
    if data is None:
        # No research was used for this script. That is a fact to report,
        # not a silent pass: strict mode makes it critical.
        strict_flag = _strict(strict)
        sev = CRITICAL if strict_flag else MINOR
        status_msg = "no research brief is attached to this script"
        if strict_flag:
            out.append(fail("research.missing", CATEGORY, status_msg,
                            expected="research brief in strict mode", actual=None,
                            ref="script.research", severity=CRITICAL,
                            action="Run research first, or turn RESEARCH_STRICT off."))
        else:
            out.append(warn("research.missing", CATEGORY, status_msg,
                            expected="research brief", actual=None, ref="script.research",
                            action="Attach a research brief if this script states facts."))
        return out

    # Accept a ResearchBrief object or its to_dict() form.
    if hasattr(data, "to_dict"):
        data = data.to_dict()
    if not isinstance(data, dict):
        out.append(fail("research.structure", CATEGORY, "research brief is not a dict",
                        expected="brief dict", actual=type(data).__name__, ref="script.research",
                        action="Regenerate the research brief."))
        return out
    if data.get("schema") not in (None, 1):
        out.append(fail("research.schema", CATEGORY, "research brief schema is not 1",
                        expected=1, actual=data.get("schema"), ref="script.research",
                        action="Regenerate the research brief with the current engine."))

    topic = str(data.get("topic") or "").strip()
    if not topic:
        out.append(fail("research.topic", CATEGORY, "research brief has no topic",
                        expected="non-empty topic", actual=data.get("topic"),
                        ref="script.research", action="Regenerate the research brief."))
    status = str(data.get("status") or "").strip().lower()
    if status == "failed":
        out.append(fail("research.failed", CATEGORY, "research brief status is failed",
                        expected="ok or partial", actual=status, ref="script.research",
                        action="Fix research before stating facts from it."))
    elif status in {"ok", "partial", ""}:
        out.append(ok("research.present", CATEGORY, "research brief is present",
                      expected="brief with claims", actual=status or "(unset)",
                      ref="script.research"))
    else:
        out.append(warn("research.status", CATEGORY, "research brief has an unknown status",
                        expected="ok/partial/failed", actual=status, ref="script.research"))

    claims = data.get("claims") or []
    sources = data.get("sources") or []
    if not isinstance(claims, list) or not claims:
        out.append(warn("research.claims", CATEGORY, "research brief has no claims",
                        expected=">=1 claim", actual=0, ref="script.research",
                        action="Do not state researched facts without claims."))
        return out
    source_ids = {str(s.get("id")) for s in sources if isinstance(s, dict) and s.get("id")}
    out.append(ok("research.claims_present", CATEGORY, f"research brief has {len(claims)} claims",
                  expected=">=1 claim", actual=len(claims), ref="script.research"))

    strict_flag = _strict(strict)
    counts = {"verified": 0, "single": 0, "disputed": 0, "unsupported": 0, "context": 0}
    for i, claim in enumerate(claims):
        if not isinstance(claim, dict):
            out.append(fail("research.claim_shape", CATEGORY, "claim is not a dict",
                            expected="claim dict", actual=type(claim).__name__,
                            ref=f"claim {i + 1}", action="Regenerate the research brief."))
            continue
        ref = f"claim {i + 1}"
        text = str(claim.get("text") or "").strip()
        stated = str(claim.get("status") or "").strip().lower()
        evidence = claim.get("evidence") or []
        excerpts = [e for e in evidence if isinstance(e, dict) and str(e.get("excerpt") or "").strip()]
        supports = [e for e in excerpts if str(e.get("stance") or "supports") == "supports"]
        contradicts = [e for e in excerpts if str(e.get("stance") or "") == "contradicts"]
        cited = [str(x) for x in (claim.get("source_ids") or [])]

        if stated not in ALLOWED:
            out.append(fail("research.claim_status", CATEGORY,
                            "claim status is not a Phase 4 category",
                            expected=sorted(ALLOWED), actual=stated or None, ref=ref,
                            action="Recompute the claim status from its evidence."))
            stated = ""
        if stated:
            counts[stated] = counts.get(stated, 0) + 1

        # Recomputed status from evidence rows (same rule as Phase 4).
        if not text:
            recomputed = "unsupported"
        elif contradicts and supports:
            recomputed = "disputed"
        elif not supports:
            recomputed = "unsupported"
        else:
            recomputed = "verified" if len({str(e.get("source_id")) for e in supports}) >= 2 else "single"
        if stated and recomputed != stated and stated in {"verified", "single"}:
            out.append(fail("research.status_not_supported", CATEGORY,
                            "claim is labelled stronger than its evidence supports",
                            expected=recomputed, actual=stated, ref=ref,
                            action="Qualify the claim or add independent evidence."))
        if cited:
            missing = [c for c in cited if c not in source_ids]
            if missing:
                out.append(fail("research.evidence_refs", CATEGORY,
                                "claim cites sources that are not in the brief",
                                expected="all citations present", actual=missing[:5], ref=ref,
                                action="Attach the cited sources or remove the citations."))
        if not excerpts:
            if recomputed == "unsupported" or stated == "unsupported":
                out.append(fail("research.unsupported", CATEGORY,
                                "claim has no usable supporting evidence (not proven false)",
                                expected="supported claim", actual="unsupported", ref=ref,
                                action="Remove, qualify, or obtain supporting evidence."))
            elif recomputed == "context" or stated == "context":
                out.append(warn("research.context", CATEGORY,
                                "claim is background context and must be qualified",
                                expected="qualified presentation", actual="context", ref=ref,
                                action="Qualify this claim when the script states it."))
            else:
                sev = CRITICAL if strict_flag else MAJOR
                out.append(fail("research.evidence_excerpt", CATEGORY,
                                "claim has no evidence excerpt", expected=">=1 excerpt",
                                actual=0, ref=ref, severity=sev,
                                action="Add evidence or drop the claim."))
            continue
        if recomputed == "unsupported":
            out.append(fail("research.unsupported", CATEGORY,
                            "claim has no usable supporting evidence (not proven false)",
                            expected="supported claim", actual="unsupported", ref=ref,
                            action="Remove, qualify, or obtain supporting evidence."))
        elif recomputed == "disputed":
            out.append(warn("research.disputed", CATEGORY,
                            "sources disagree on this claim (status disputed, not false)",
                            expected="undisputed claim", actual="disputed", ref=ref,
                            action="Present both sides or qualify the claim."))
    out.append(ok("research.claim_counts", CATEGORY, "claim status counts",
                  expected="counts by status", actual=counts, ref="script.research"))
    return out


def _strict(strict) -> bool:
    if strict is not None:
        return bool(strict)
    try:
        return bool(research_config.load().strict)
    except Exception:  # noqa: BLE001 - a config read must not fail a check
        return False
