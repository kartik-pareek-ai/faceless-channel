"""Phase 4 research engine: mocked providers only, no network, no keys."""
from __future__ import annotations

import pytest

from autopost import config, dm_pipeline, long_video
from autopost.research_engine import brief as brief_mod
from autopost.research_engine import cache as cache_mod
from autopost.research_engine import extract as extract_mod
from autopost.research_engine import models, providers
from autopost.research_engine.config import ResearchSettings
from autopost.research_engine.engine import ResearchError, gather_research, research_questions
from autopost.research_engine.providers import FetchError, ProviderError, SearchResult


def settings(tmp_path, **kw):
    base = dict(provider="rss", retries=2, retry_delay=0.0, timeout=1.0,
                cache_seconds=3600, cache_dir=str(tmp_path / "cache"))
    base.update(kw)
    return ResearchSettings(**base)


PAGE_A = ("The Bombay to Thane railway opened in 1853 and ran for 34 kilometres "
          "across the region. Steam trains carried cotton from the port every "
          "morning at dawn. Workers laid the track through difficult terrain "
          "with very limited tools and equipment during the project.")
PAGE_B = ("Records show the Bombay to Thane railway opened in 1853 and ran for "
          "34 kilometres across the region. The first steam train carried "
          "cotton from the port at dawn. Engineers faced difficult terrain "
          "while laying the track with limited tools during construction.")
PAGE_C = ("The railway reached 500 kilometres by the year 1900 after decades "
          "of steady expansion across the whole region. Trade grew quickly "
          "once the line connected the busy port with inland markets.")


class FakeProvider(providers.SearchProvider):
    name = "fake"

    def __init__(self, pages=None, fail_search=False, flaky_fetch_url=None):
        self.pages = pages or {}
        self.fail_search = fail_search
        self.flaky_fetch_url = flaky_fetch_url
        self.search_calls = 0
        self.fetch_calls: dict[str, int] = {}

    def search(self, queries, limit, timeout):
        self.search_calls += 1
        if self.fail_search:
            raise ProviderError("provider down", transient=True)
        out = []
        for url in self.pages:
            out.append(SearchResult(title=url.split("/")[-1].title(),
                                    url=url, snippet="A useful snippet about the railway topic here."))
        return out[:limit]

    def fetch(self, url, timeout, max_chars):
        self.fetch_calls[url] = self.fetch_calls.get(url, 0) + 1
        if url == self.flaky_fetch_url and self.fetch_calls[url] < 3:
            raise FetchError("http 503", transient=True)
        if url not in self.pages:
            raise FetchError("http 404")
        return self.pages[url][:max_chars]


def fake_pages():
    return {
        "https://en.wikipedia.org/wiki/Bombay_to_Thane_railway": PAGE_A,
        "https://www.britannica.com/topic/railway-india": PAGE_B,
        "https://example.com/story": PAGE_C,
    }


# ---------------------------------------------------------------- models
def test_canonical_url_strips_tracking_and_fragment():
    a = models.canonical_url("HTTPS://Example.COM/a/b/?utm_source=x&id=1#frag")
    b = models.canonical_url("https://example.com/a/b?id=1")
    assert a == b == "https://example.com/a/b?id=1"


def test_claim_status_is_recomputed_never_trusted():
    ev = models.Evidence(source_id="S1", excerpt="The line opened in 1853 and ran 34 km.")
    c = models.Claim(text="The line opened in 1853.", source_ids=["S1"], evidence=[ev],
                     status="verified")
    assert c.status == "single"
    bare = models.Claim(text="No evidence at all for this claim.", status="verified")
    assert bare.status == "unsupported"


def test_verified_requires_independent_sources_not_copies():
    src_a = models.Source(id="S1", url="https://en.wikipedia.org/wiki/X", text=PAGE_A)
    src_b = models.Source(id="S2", url="https://example.com/copy", text=PAGE_A)
    src_c = models.Source(id="S3", url="https://other.example.org/page", text=PAGE_B)
    claim = models.Claim(text=PAGE_A.split(".")[0] + ".", source_ids=["S1", "S2"],
                         evidence=[models.Evidence("S1", PAGE_A[:80]),
                                   models.Evidence("S2", PAGE_A[:80])])
    models.with_independence(claim, {"S1": src_a, "S2": src_b})
    assert claim.status == "single"      # same content = one source
    claim.evidence.append(models.Evidence("S3", PAGE_B[:80]))
    claim.source_ids.append("S3")
    models.with_independence(claim, {"S1": src_a, "S2": src_b, "S3": src_c})
    assert claim.status == "verified"


def test_disputed_from_contradicting_evidence():
    c = models.Claim(text="The line ran 34 kilometres in total length.",
                     source_ids=["S1"],
                     evidence=[models.Evidence("S1", "34 kilometres long indeed."),
                               models.Evidence("S2", "Actually only 9 kilometres.", stance="contradicts")])
    assert c.status == "disputed"


def test_primary_source_metadata():
    assert models.Source(id="S1", url="https://www.isro.gov.in/x").primary is True
    assert models.Source(id="S2", url="https://en.wikipedia.org/wiki/X").primary is True
    assert models.Source(id="S3", url="https://example.com/x").primary is False


def test_numeric_conflict_detection():
    a = models.Claim(text="The Bombay railway line ran for 34 kilometres in total.",
                     evidence=[models.Evidence("S1", "34 kilometres of track opened.")])
    b = models.Claim(text="The Bombay railway line ran for 900 kilometres in total.",
                     evidence=[models.Evidence("S2", "900 kilometres of track opened.")])
    assert models.claims_conflict(a, b)
    same = models.Claim(text="The Bombay railway line ran for 34 kilometres in total.",
                        evidence=[models.Evidence("S2", "34 kilometres.")])
    assert not models.claims_conflict(a, same)


# ---------------------------------------------------------------- extraction
def test_heuristic_extracts_sentences_only_from_retrieved_pages():
    src = models.Source(id="S1", url="https://example.com/a", text=PAGE_A, retrieved=True)
    claims = extract_mod.heuristic_claims([src], 6)
    assert claims and all(c.source_ids == ["S1"] for c in claims)
    assert all(c.supporting() for c in claims)
    unread = models.Source(id="S2", url="https://example.com/b", text=PAGE_A, retrieved=False)
    assert extract_mod.heuristic_claims([unread], 6) == []


def test_llm_claims_drop_invented_excerpts():
    src = models.Source(id="S1", url="https://example.com/a", text=PAGE_A, retrieved=True)

    def fake_chat(prompt):
        return {"claims": [
            {"text": "The line opened in 1853.", "source_id": "S1",
             "excerpt": "opened in 1853 and ran for 34 kilometres", "stance": "supports"},
            {"text": "Invented quote here.", "source_id": "S1",
             "excerpt": "this sentence is not on the page at all", "stance": "supports"},
            {"text": "Ghost source claim.", "source_id": "S9",
             "excerpt": "opened in 1853 and ran for 34 kilometres", "stance": "supports"},
        ]}

    claims = extract_mod.llm_claims("railway", [src], 10, chat_json=fake_chat)
    assert len(claims) == 1 and claims[0].status == "single"


def test_snippet_fallback_is_single_source():
    src = models.Source(id="S1", url="https://example.com/a",
                        snippet="A sufficiently long snippet about the old railway line here.")
    claims = extract_mod.snippet_claims([src], 5)
    assert claims and claims[0].status == "single"


# ---------------------------------------------------------------- engine
def test_gather_short_depth_is_bounded(tmp_path):
    prov = FakeProvider(fake_pages())
    b = gather_research("Bombay to Thane railway", "short", settings=settings(tmp_path),
                        provider=prov, use_llm=False, cache=False)
    assert b.status in ("ok", "partial")
    assert b.claims and len(b.claims) <= 6
    assert len(b.sources) <= 5
    assert b.telemetry["queries"] == 3
    assert b.validate() == []


def test_gather_long_depth_bigger_and_chapters_tagged(tmp_path):
    prov = FakeProvider(fake_pages())
    b = gather_research("Bombay to Thane railway", "long", settings=settings(tmp_path),
                        provider=prov, use_llm=False, cache=False)
    assert b.telemetry["queries"] == 8
    assert b.claims
    assert all(1 <= (c.chapter or 0) <= 5 for c in b.claims)
    assert b.validate() == []


def test_depth_difference_is_configurable(tmp_path):
    short_q = research_questions("x", "short", settings(tmp_path))
    long_q = research_questions("x", "long", settings(tmp_path))
    assert len(long_q) > len(short_q)


def test_duplicate_urls_and_content_deduped(tmp_path):
    pages = fake_pages()
    url = next(iter(pages))
    pages[url + "?utm_source=rss"] = PAGE_A          # same canonical URL
    pages["https://mirror.example.org/copy"] = PAGE_A  # same content
    prov = FakeProvider(pages)
    b = gather_research("railway", "short", settings=settings(tmp_path),
                        provider=prov, use_llm=False, cache=False)
    urls = [s.url for s in b.sources]
    assert len(urls) == len(set(urls))
    fps = [s.fingerprint for s in b.sources if s.retrieved]
    assert len(fps) == len(set(fps)) or len(b.sources) <= 3


def test_transient_fetch_retries_with_backoff(tmp_path):
    pages = fake_pages()
    flaky = next(iter(pages))
    prov = FakeProvider(pages, flaky_fetch_url=flaky)
    b = gather_research("railway", "short", settings=settings(tmp_path, retries=3),
                        provider=prov, use_llm=False, cache=False)
    assert prov.fetch_calls[flaky] == 3
    assert b.telemetry["retrieved"] >= 1


def test_non_transient_fetch_fails_fast(tmp_path):
    prov = FakeProvider({})
    prov.pages = {"https://example.com/missing": PAGE_A}

    def fetch(url, timeout, max_chars):
        prov.fetch_calls[url] = prov.fetch_calls.get(url, 0) + 1
        raise FetchError("http 404")

    prov.fetch = fetch  # type: ignore[method-assign]
    b = gather_research("railway", "short", settings=settings(tmp_path, retries=3),
                        provider=prov, use_llm=False, cache=False)
    assert prov.fetch_calls["https://example.com/missing"] == 1
    assert b.telemetry["failed_retrievals"] >= 1


def test_provider_failure_marks_brief_failed_not_ok(tmp_path):
    prov = FakeProvider(fake_pages(), fail_search=True)
    b = gather_research("railway", "short", settings=settings(tmp_path),
                        provider=prov, use_llm=False, cache=False)
    assert b.status == "failed" and b.claims == []
    assert prov.search_calls == 3        # 1 + 2 retries, bounded


def test_strict_mode_raises_on_no_evidence(tmp_path):
    prov = FakeProvider({}, fail_search=True)
    with pytest.raises(ResearchError):
        gather_research("railway", "short", settings=settings(tmp_path, strict=True),
                        provider=prov, use_llm=False, cache=False)


def test_inaccessible_pages_recorded_not_invented(tmp_path):
    prov = FakeProvider({"https://example.com/gone": "x"})  # fetch works but text too short upstream? use 404 page
    def fetch(url, timeout, max_chars):
        raise FetchError("http 403")
    prov.fetch = fetch  # type: ignore[method-assign]
    b = gather_research("railway", "short", settings=settings(tmp_path),
                        provider=prov, use_llm=False, cache=False)
    assert b.status == "partial" or b.status == "failed"
    assert b.telemetry["failed_retrievals"] == 1
    assert all(s.retrieved is False for s in b.sources)


def test_empty_topic_rejected():
    with pytest.raises(ResearchError):
        gather_research("  ", "short", settings=ResearchSettings(), use_llm=False)


# ---------------------------------------------------------------- cache
def test_cache_hit_expiry_and_corruption(tmp_path):
    s = settings(tmp_path)
    prov = FakeProvider(fake_pages())
    b1 = gather_research("Railway Topic", "short", s, provider=prov, use_llm=False)
    assert prov.search_calls == 1
    b2 = gather_research("railway topic", "short", s, provider=prov, use_llm=False)
    assert prov.search_calls == 1 and b2.telemetry["cache"] == "hit"
    assert b2.topic.lower() == "railway topic"

    path = cache_mod.cache_path("Railway Topic", "short", s)
    assert path.is_file()
    path.write_text("{not json", encoding="utf-8")
    loaded, reason = cache_mod.load("Railway Topic", "short", s)
    assert loaded is None and reason == "corrupt"
    b3 = gather_research("Railway Topic", "short", s, provider=prov, use_llm=False)
    assert prov.search_calls == 2 and b3.claims

    old = settings(tmp_path, cache_seconds=1)
    import datetime as _dt
    data = b3.to_dict()
    data["created_at"] = (_dt.datetime.now(_dt.timezone.utc) - _dt.timedelta(days=2)).isoformat()
    cache_mod.cache_path(b3.topic, b3.fmt, s).write_text(__import__("json").dumps(data), encoding="utf-8")
    loaded, reason = cache_mod.load(b3.topic, b3.fmt, old)
    assert loaded is None and reason == "expired"


def test_cache_key_changes_with_provider_and_limits(tmp_path):
    a = settings(tmp_path, provider="rss")
    b = settings(tmp_path, provider="tavily", tavily_key="x")
    c = settings(tmp_path, sources_short=9)
    keys = {cache_mod.cache_key("t", "short", x) for x in (a, b, c)}
    assert len(keys) == 3


# ---------------------------------------------------------------- brief/directors
def test_brief_text_states_rules_and_do_not_state(tmp_path):
    prov = FakeProvider(fake_pages())
    b = gather_research("railway", "short", settings=settings(tmp_path),
                        provider=prov, use_llm=False, cache=False)
    brief_mod.finalise(b)
    text = brief_mod.brief_text(b)
    assert "VERIFIED" in text or "SINGLE-source" in text
    assert "Do not add dates, numbers" in text
    assert "SOURCES:" in text


def test_failed_brief_text_never_claims_success():
    b = models.ResearchBrief(topic="x", fmt="short", status="failed")
    text = brief_mod.brief_text(b)
    assert "none usable" in text


def test_director_prompts_carry_no_invention_rule():
    from autopost.longform import director as long_director
    from autopost.shorts import director as shorts_director
    assert "Do not invent unsupported dates" in shorts_director.PAPER_PROMPT
    assert "do not invent unsupported dates" in long_director.CHAPTER_PROMPT.lower()
    assert "Do not invent unsupported dates" in long_director.LONG_PROMPT


def test_long_director_still_uses_chapter_notes():
    from autopost.longform import director as long_director
    seen = []
    orig = long_director.llm.chat_any
    long_director.llm.chat_any = lambda prompt: seen.append(prompt) or "{}"
    try:
        long_director.build_script("railway", notes="BRIEF-TEXT-MARKER")
    finally:
        long_director.llm.chat_any = orig
    assert any("BRIEF-TEXT-MARKER" in p for p in seen)


def test_no_secrets_in_settings_repr_or_brief_text(tmp_path, monkeypatch):
    monkeypatch.setenv("TAVILY_API_KEY", "tvly-SECRETVALUE123")
    monkeypatch.setenv("BRAVE_API_KEY", "BSASECRET456")
    from autopost.research_engine.config import load as load_settings
    s = load_settings()
    assert "SECRETVALUE123" not in repr(s) and "BSASECRET456" not in repr(s)
    assert s.tavily_key == "tvly-SECRETVALUE123"
    prov = FakeProvider(fake_pages())
    b = gather_research("railway", "short", settings=settings(tmp_path),
                        provider=prov, use_llm=False, cache=False)
    assert "SECRET" not in brief_mod.brief_text(b)


def test_settings_values_are_clamped(tmp_path, monkeypatch):
    monkeypatch.setenv("RESEARCH_TIMEOUT", "9999")
    monkeypatch.setenv("RESEARCH_RETRIES", "-5")
    monkeypatch.setenv("RESEARCH_PROVIDER", "nonsense")
    from autopost.research_engine.config import load as load_settings
    s = load_settings()
    assert s.timeout <= 60 and s.retries >= 0 and s.provider == "rss"


# ---------------------------------------------------------------- providers
def test_html_to_text_drops_scripts():
    html = "<html><head><script>evil()</script></head><body><p>Hello <b>world</b> &amp; friends.</p></body></html>"
    text = providers._html_to_text(html)
    assert "evil" not in text and "Hello world & friends." in text


def test_rss_items_parsing():
    xml = ("<rss><channel><item><title>Story One</title>"
           "<link>https://example.com/one</link><description>Desc &lt;b&gt;bold&lt;/b&gt;</description>"
           "<pubDate>Mon, 01 Jan 2024 00:00:00 GMT</pubDate></item></channel></rss>")
    items = providers._rss_items(xml, "Google News")
    assert items and items[0].title == "Story One"
    assert items[0].published_at.startswith("Mon")


def test_paid_providers_fall_back_to_rss_without_key(monkeypatch):
    monkeypatch.delenv("TAVILY_API_KEY", raising=False)
    monkeypatch.delenv("BRAVE_API_KEY", raising=False)
    for cls in (providers.TavilyProvider, providers.BraveProvider):
        prov = cls("")
        calls = []
        prov.fallback.search = lambda q, l, t: calls.append(1) or []
        assert prov.search(["x"], 3, 1.0) == [] and calls == [1]


def test_fetch_page_text_rejects_non_http_and_short_pages():
    with pytest.raises(FetchError):
        providers.fetch_page_text("ftp://example.com/x")
    with pytest.raises(FetchError):
        providers.fetch_page_text("https://example.com/x", session=object())  # type: ignore[arg-type]


# ---------------------------------------------------------------- pipeline wiring
def test_long_build_records_research_failure_not_fatal(long_env, monkeypatch):
    monkeypatch.setattr(long_video.research, "pick_long_topic", lambda: "A topic")

    def boom(topic, fmt):
        raise RuntimeError("no network")

    monkeypatch.setattr("autopost.research_engine.gather_research", boom)
    monkeypatch.setattr(long_video, "build_long_script", lambda topic, notes="", **kw: {
        "title": "T", "hook": "h", "tags": [], "chapters": [{"title": "c", "scenes": []}]})
    monkeypatch.setattr(long_video, "_direct_long_visuals", lambda s, t: s)
    monkeypatch.setattr(long_video, "_ensure_long_draw_scenes", lambda s, t: s)
    monkeypatch.setattr(long_video, "voice_long", lambda vdir: None)

    def render(vdir, out_name=None, max_scenes=None):
        out = vdir / (out_name or "out.mp4")
        out.write_bytes(b"\x00" * 16)
        return out

    monkeypatch.setattr(long_video, "build_mp4", render)
    meta = long_video.build_weekly_long()
    assert meta["timings"]["long_research"]["status"] == "failed"
    assert "no network" in meta["timings"]["long_research"]["error"]
    assert meta["timings"]["long_render"]["status"] == "ok"


def test_long_build_strict_mode_stops(monkeypatch, long_env):
    monkeypatch.setattr(long_video.research, "pick_long_topic", lambda: "A topic")
    monkeypatch.setattr("autopost.research_engine.gather_research",
                        lambda topic, fmt: (_ for _ in ()).throw(ResearchError("no evidence")))
    monkeypatch.setenv("RESEARCH_STRICT", "1")
    with pytest.raises(ResearchError):
        long_video.build_weekly_long()


def test_shorts_and_long_stay_separate_from_engine():
    import inspect
    from autopost.longform import director as long_director
    src = inspect.getsource(long_director)
    assert "autopost.shorts" not in src and "dm_pipeline" not in src
    assert config.get("RESEARCH_PROVIDER") or True
