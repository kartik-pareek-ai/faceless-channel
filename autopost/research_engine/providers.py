"""Search providers: one small interface, three implementations.

A provider only *discovers* pages. It never decides what is true. The engine
retrieves each page itself, so discovery and verification stay separate, and
a provider that returns a claim worded as fact cannot smuggle it into the
script.

Providers:
    rss     free, no key. Wikipedia + Google News RSS, the same feeds the
            channel already uses for trends. Default.
    tavily  Tavily Search API. Needs TAVILY_API_KEY. When the key is missing
            or the call fails, this falls back to rss instead of failing.
    brave   Brave Search API. Needs BRAVE_API_KEY. Same fallback.

Every provider honours the same bounds: a fixed query budget, a per-request
timeout, and a cap on the number of results. Nothing here crawls.
"""
from __future__ import annotations

import re
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

import requests

from .. import config
from . import models

_SUITE = {"session": None}


def _session() -> requests.Session:
    if _SUITE["session"] is None:
        _SUITE["session"] = requests.Session()
    return _SUITE["session"]


# --------------------------------------------------------------------- errors
class ProviderError(RuntimeError):
    """A search provider failed. ``transient`` says a retry may help."""

    def __init__(self, message: str, transient: bool = False):
        super().__init__(message)
        self.transient = transient


class FetchError(RuntimeError):
    """One page could not be read. The engine records it and moves on."""

    def __init__(self, message: str, transient: bool = False):
        super().__init__(message)
        self.transient = transient


def _is_transient(exc: Exception) -> bool:
    if isinstance(exc, (requests.Timeout, requests.ConnectionError)):
        return True
    resp = getattr(exc, "response", None)
    status = getattr(resp, "status_code", None)
    return status in (408, 429, 500, 502, 503, 504)


# -------------------------------------------------------------------- results
@dataclass
class SearchResult:
    title: str = ""
    url: str = ""
    snippet: str = ""
    published_at: str = ""
    source_name: str = ""

    def to_source(self, source_id: str) -> models.Source:
        return models.Source(
            id=source_id,
            title=models.short_text(self.title, 200),
            url=models.canonical_url(self.url),
            publisher=models.short_text(self.source_name or models.domain_of(self.url), 120),
            published_at=models.short_text(self.published_at, 40),
            snippet=models.short_text(self.snippet, 600),
        )


@dataclass
class ProviderStats:
    queries: int = 0
    results: int = 0
    failures: int = 0
    errors: list[str] = field(default_factory=list)


# ------------------------------------------------------------------- interface
class SearchProvider:
    """Discover candidate pages for a list of questions. Nothing more."""

    name = "base"

    def search(self, queries: list[str], limit: int, timeout: float) -> list[SearchResult]:
        raise NotImplementedError

    def fetch(self, url: str, timeout: float, max_chars: int) -> str:
        """Read one page and return clean plain text, or raise FetchError."""
        return fetch_page_text(url, timeout=timeout, max_chars=max_chars)


# ----------------------------------------------------------------- page reading
_HEADERS = {"User-Agent": "Mozilla/5.0 (autopost research engine; +https://github.com)"}
_BLOCKED = ("captcha", "are you a robot", "enable javascript", "access denied",
            "403 forbidden", "just a moment", "verify you are human")


def _html_to_text(html: str) -> str:
    """Very small, dependency-free HTML to text.

    The channel needs readable sentences, not perfect layout. Script and
    style blocks are dropped, tags become spaces, and entities are unescaped
    by hand so no extra package is needed.
    """
    text = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", html)
    text = re.sub(r"(?is)<!--.*?-->", " ", text)
    text = re.sub(r"(?i)<(br|/p|/div|/li|/h[1-6]|/tr)[^>]*>", "\n", text)
    text = re.sub(r"<[^>]+>", " ", text)
    import html as _h

    text = _h.unescape(text)
    lines = [models.clean_space(line) for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def fetch_page_text(url: str, timeout: float = 8.0, max_chars: int = 20000,
                    session: requests.Session | None = None) -> str:
    """Read one page. Raises FetchError on any problem; never returns junk."""
    url = str(url or "").strip()
    if not url.startswith(("http://", "https://")):
        raise FetchError(f"not an http url: {url[:60]!r}")
    sess = session or _session()
    try:
        resp = sess.get(url, headers=_HEADERS, timeout=timeout, stream=True)
    except Exception as exc:  # noqa: BLE001
        raise FetchError(f"{type(exc).__name__}: {exc}", transient=_is_transient(exc)) from exc
    try:
        if resp.status_code in (401, 403, 404, 410):
            raise FetchError(f"http {resp.status_code}")
        if resp.status_code in (408, 429, 500, 502, 503, 504):
            raise FetchError(f"http {resp.status_code}", transient=True)
        resp.raise_for_status()
        ctype = (resp.headers.get("Content-Type") or "").lower()
        if ctype and "html" not in ctype and "text" not in ctype:
            raise FetchError(f"not a text page ({ctype[:40]})")
        chunks: list[bytes] = []
        total = 0
        cap = max(4096, max_chars * 6)
        for chunk in resp.iter_content(chunk_size=8192):
            if not chunk:
                continue
            chunks.append(chunk)
            total += len(chunk)
            if total > cap:
                break
        raw = b"".join(chunks).decode(resp.encoding or "utf-8", errors="replace")
    except FetchError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise FetchError(f"{type(exc).__name__}: {exc}", transient=_is_transient(exc)) from exc
    finally:
        try:
            resp.close()
        except Exception:  # noqa: BLE001
            pass
    text = _html_to_text(raw)
    low = text.lower()[:2000]
    if any(marker in low for marker in _BLOCKED):
        raise FetchError("page blocked or bot wall")
    text = text[:max_chars]
    if len(models.clean_space(text)) < 240:
        raise FetchError("page text too short to use")
    return text


# ------------------------------------------------------------------ rss provider
GOOGLE_NEWS = "https://news.google.com/rss/search"
WIKIPEDIA_API = "https://en.wikipedia.org/w/api.php"


def _rss_items(xml_text: str, source_name: str) -> list[SearchResult]:
    out: list[SearchResult] = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return out
    for item in root.iter("item"):
        link = (item.findtext("link") or "").strip()
        title = (item.findtext("title") or "").strip()
        if not link or not title:
            continue
        desc = re.sub(r"<[^>]+>", " ", item.findtext("description") or "")
        out.append(SearchResult(
            title=models.clean_space(title),
            url=link,
            snippet=models.clean_space(desc),
            published_at=(item.findtext("pubDate") or "").strip(),
            source_name=source_name,
        ))
    return out


def _wiki_results(query: str, limit: int, timeout: float) -> list[SearchResult]:
    """Wikipedia search: free, stable URLs, and a good first source."""
    import json as _json

    params = {
        "action": "query", "list": "search", "srsearch": query,
        "srlimit": str(max(1, limit)), "format": "json",
        "srprop": "snippet|timestamp",
    }
    try:
        resp = _session().get(WIKIPEDIA_API, params=params, headers=_HEADERS, timeout=timeout)
        resp.raise_for_status()
        data = resp.json()
    except Exception as exc:  # noqa: BLE001
        raise ProviderError(f"wikipedia: {type(exc).__name__}", transient=_is_transient(exc)) from exc
    out: list[SearchResult] = []
    for hit in ((data.get("query") or {}).get("search") or []):
        title = str(hit.get("title") or "").strip()
        if not title:
            continue
        snippet = re.sub(r"<[^>]+>", " ", str(hit.get("snippet") or ""))
        out.append(SearchResult(
            title=title,
            url="https://en.wikipedia.org/wiki/" + title.replace(" ", "_"),
            snippet=models.clean_space(snippet),
            published_at=str(hit.get("timestamp") or "")[:19],
            source_name="Wikipedia",
        ))
    return out


class RssProvider(SearchProvider):
    """Free discovery: Wikipedia search, then Google News RSS per question."""

    name = "rss"

    def __init__(self, news: bool = True):
        self.news = news
        self.stats = ProviderStats()

    def search(self, queries: list[str], limit: int, timeout: float) -> list[SearchResult]:
        results: list[SearchResult] = []
        seen: set[str] = set()
        for query in queries[:max(1, limit)]:
            self.stats.queries += 1
            try:
                found = _wiki_results(query, 3, timeout)
            except ProviderError as exc:
                self.stats.failures += 1
                self.stats.errors.append(str(exc)[:160])
                found = []
            for r in found:
                key = models.canonical_url(r.url)
                if key and key not in seen:
                    seen.add(key)
                    results.append(r)
            if not self.news:
                continue
            try:
                resp = _session().get(
                    GOOGLE_NEWS,
                    params={"q": query, "hl": "en-IN", "gl": "IN", "ceid": "IN:en"},
                    headers=_HEADERS, timeout=timeout)
                resp.raise_for_status()
                found = _rss_items(resp.text, "Google News")
            except Exception as exc:  # noqa: BLE001
                self.stats.failures += 1
                self.stats.errors.append(f"rss: {type(exc).__name__}") 
                found = []
            for r in found:
                key = models.canonical_url(r.url)
                if key and key not in seen:
                    seen.add(key)
                    results.append(r)
            if len(results) >= limit:
                break
        self.stats.results = len(results)
        return results[:limit]


# ---------------------------------------------------------------- paid providers
class TavilyProvider(SearchProvider):
    """Tavily search. Falls back to free RSS when there is no key."""

    name = "tavily"

    def __init__(self, api_key: str = ""):
        self.api_key = api_key or config.get("TAVILY_API_KEY")
        self.fallback = RssProvider(news=False)
        self.stats = ProviderStats()

    def search(self, queries: list[str], limit: int, timeout: float) -> list[SearchResult]:
        if not self.api_key:
            return self.fallback.search(queries, limit, timeout)
        out: list[SearchResult] = []
        seen: set[str] = set()
        for query in queries:
            self.stats.queries += 1
            try:
                resp = _session().post(
                    "https://api.tavily.com/search",
                    json={"api_key": self.api_key, "query": query,
                          "max_results": max(1, min(10, limit)),
                          "include_answer": False, "search_depth": "basic"},
                    timeout=timeout)
                resp.raise_for_status()
                data = resp.json()
            except Exception as exc:  # noqa: BLE001
                self.stats.failures += 1
                self.stats.errors.append(f"tavily: {type(exc).__name__}")
                continue
            for hit in (data.get("results") or []):
                url = str(hit.get("url") or "")
                key = models.canonical_url(url)
                if not url or key in seen:
                    continue
                seen.add(key)
                out.append(SearchResult(
                    title=str(hit.get("title") or ""),
                    url=url,
                    snippet=str(hit.get("content") or ""),
                    published_at=str(hit.get("published_date") or ""),
                    source_name=str(hit.get("title") or models.domain_of(url)),
                ))
                if len(out) >= limit:
                    break
            if len(out) >= limit:
                break
        if not out:
            return self.fallback.search(queries, limit, timeout)
        self.stats.results = len(out)
        return out[:limit]


class BraveProvider(SearchProvider):
    """Brave Search API. Falls back to free RSS when there is no key."""

    name = "brave"

    def __init__(self, api_key: str = ""):
        self.api_key = api_key or config.get("BRAVE_API_KEY")
        self.fallback = RssProvider(news=False)
        self.stats = ProviderStats()

    def search(self, queries: list[str], limit: int, timeout: float) -> list[SearchResult]:
        if not self.api_key:
            return self.fallback.search(queries, limit, timeout)
        out: list[SearchResult] = []
        seen: set[str] = set()
        headers = {"X-Subscription-Token": self.api_key, **_HEADERS}
        for query in queries:
            self.stats.queries += 1
            try:
                resp = _session().get(
                    "https://api.search.brave.com/res/v1/web/search",
                    params={"q": query, "count": str(max(1, min(20, limit)))},
                    headers=headers, timeout=timeout)
                resp.raise_for_status()
                data = resp.json()
            except Exception as exc:  # noqa: BLE001
                self.stats.failures += 1
                self.stats.errors.append(f"brave: {type(exc).__name__}")
                continue
            for hit in (((data.get("web") or {}).get("results")) or []):
                url = str(hit.get("url") or "")
                key = models.canonical_url(url)
                if not url or key in seen:
                    continue
                seen.add(key)
                out.append(SearchResult(
                    title=str(hit.get("title") or ""),
                    url=url,
                    snippet=str(hit.get("description") or ""),
                    published_at=str(hit.get("age") or ""),
                    source_name=str(hit.get("title") or models.domain_of(url)),
                ))
                if len(out) >= limit:
                    break
            if len(out) >= limit:
                break
        if not out:
            return self.fallback.search(queries, limit, timeout)
        self.stats.results = len(out)
        return out[:limit]


def make_provider(name: str, settings) -> SearchProvider:
    """Build the provider for a settings object. Unknown names use free RSS."""
    key = (name or settings.provider or "rss").strip().lower()
    if key == "tavily":
        return TavilyProvider(settings.tavily_key)
    if key == "brave":
        return BraveProvider(settings.brave_key)
    return RssProvider()
