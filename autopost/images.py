"""Real photos for atlas videos — free/public-domain sources only.

Pinterest se photos uthana theek nahi hai (un par copyright hota hai, aur
channel delete/block ho sakta hai). Isliye sirf free source use hota hai:

  Wikimedia Commons (commons.wikimedia.org) — aksar public domain ya CC,
  aur API bilkul free hai, key nahi lagti.

API: generator=search, prop=imageinfo, iiurlwidth=1200 -> thumbnail URL.
Har photo file <vdir>/images/ me save hoti hai, aur scene me
show.image = "images/xxx.jpg" naam diya jaata hai. Player (film.js)
usko pehle se load kar leta hai — network render ke time nahi chahiye.

Agar photo na mile ya net band ho to kuch nahi hota: scene bina photo
ke map/backdrop se hi chalega (fallback khud style.js me hai).
"""
from __future__ import annotations

import re
import time
from urllib.parse import urlencode

import requests

UA = {"User-Agent": "FacelessAtlasBot/1.0 (personal project; python-requests)"}
COMMONS_API = "https://commons.wikimedia.org/w/api.php"
# Openverse (WordPress foundation) — CC photos ka free search, key nahi lagti.
OPENVERSE_API = "https://api.openverse.org/v1/images/"


def _valid_image(url: str, timeout: float = 25) -> bool:
    """URL se asal photo aati hai ya nahi — maang pakki hai to hi haan."""
    try:
        r = requests.head(url, headers=UA, timeout=timeout, allow_redirects=True)
        if r.status_code != 200:
            return False
        ct = (r.headers.get("Content-Type") or "").lower()
        low = url.lower()
        if "image/svg" in ct or low.split("?")[0].endswith(".svg"):
            return False
        if not (ct.startswith("image/") or low.split("?")[0].endswith((".jpg", ".jpeg", ".png", ".webp"))):
            return False
        clen = int(r.headers.get("Content-Length") or 0)
        return clen == 0 or clen >= 15000
    except Exception:  # noqa: BLE001
        return False


def _commons(query: str, want: int = 3) -> list[str]:
    params = {
        "action": "query", "generator": "search",
        "gsrsearch": f"{query} filetype:bitmap",
        "gsrnamespace": 6, "gsrlimit": 10,
        "prop": "imageinfo", "iiprop": "url|size|mime",
        "iiurlwidth": 1200, "format": "json",
    }
    try:
        r = requests.get(COMMONS_API, params=params, headers=UA, timeout=30)
        r.raise_for_status()
        pages = (r.json().get("query") or {}).get("pages") or {}
    except Exception:  # noqa: BLE001
        return []
    out: list[str] = []
    # Search order = relevance. Sirf asal photo (jpg/png), kam se kam 800px chaudi.
    for page in sorted(pages.values(), key=lambda p: p.get("index", 99)):
        info = (page.get("imageinfo") or [{}])[0]
        url = info.get("thumburl") or info.get("url") or ""
        mime = (info.get("mime") or "").lower()
        if not url or "image/" not in mime or "svg" in mime:
            continue
        if (info.get("width") or 0) < 900:
            continue
        if (info.get("height") or 0) < 500:
            continue
        if _rejected(url, page.get("title") or ""):
            continue
        if not _valid_image(url):
            continue
        title = (page.get("title") or "").lower()
        if any(w in title for w in ("painting", "pissarro", "monet", "van gogh", "map", ".svg", "logo", "diagram", "chart", "flag", "coat of arms")):
            continue
        out.append(url)
        if len(out) >= want:
            break
    return out


def _openverse(query: str, want: int = 3) -> list[str]:
    try:
        r = requests.get(OPENVERSE_API, params={"q": query, "page_size": 10, "license_type": "all"},
                         headers=UA, timeout=30)
        r.raise_for_status()
        results = (r.json() or {}).get("results") or []
    except Exception:  # noqa: BLE001
        return []
    out: list[str] = []
    for it in results:
        url = it.get("url") or ""
        if not url or (it.get("width") or 0) < 900:
            continue
        if _rejected(url, it.get("title") or ""):
            continue
        if not _valid_image(url):
            continue
        out.append(url)
        if len(out) >= want:
            break
    return out


def find_photo(query: str) -> str | None:
    """Ek search word ke liye ek free photo URL, ya None."""
    q = re.sub(r"\s+", " ", (query or "")).strip()
    if not q or _rejected(q):
        return None
    low = q.lower()
    # Query me and/aur/waala ho to sirf pehla asal shabd lo (Mumbai and Delhi cityscape -> Mumbai cityscape)
    q = re.sub(r"\b(and|aur|the)\b", "", low)
    q = re.sub(r"\s+", " ", q).strip()
    for src in (_commons, _openverse):
        try:
            urls = src(q, want=3)
        except Exception:  # noqa: BLE001
            urls = []
        for u in urls:
            if _rejected(u):
                continue
            if _valid_image(u):
                return u
    return None


def photo_for_scene(topic: str, caption: str, index: int) -> str | None:
    """Scene ke liye photo dhundho: pehle caption, phir topic."""
    for q in (caption, topic):
        url = find_photo(q)
        if url:
            time.sleep(0.3)  # free API ko saans lene do
            return url
    return None


def _rejected(url: str, title: str = "") -> bool:
    txt = ((title or "") + " " + (url or "")).lower()
    bad = (
        "painting", "pissarro", "monet", "vangogh", "van_gogh", ".svg",
        "map", "logo", "diagram", "chart", "flag", "coat_of_arms",
        "street_scene", "boulevard", "beraud", "beraud", "madeleine",
        "jean_bera", "paris_", "paris", "shirt", "dress", "garment",
        "sari", "shirt_", "_shirt", "textile", "fabric", " fc ", "_fc", "fc_vs", "football", "soccer", "versus", "campaign", "poster", "banner", "screenshot",
    )
    return any(w in txt for w in bad)


def download(url: str, dest) -> bool:
    """Photo download karke dest (path) par save karo."""
    try:
        r = requests.get(url, headers=UA, timeout=60, stream=True)
        r.raise_for_status()
        dest.parent.mkdir(parents=True, exist_ok=True)
        with open(dest, "wb") as f:
            for chunk in r.iter_content(65536):
                if chunk:
                    f.write(chunk)
        return dest.exists() and dest.stat().st_size > 5000
    except Exception:  # noqa: BLE001
        return False
