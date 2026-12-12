"""Topic research + auto topic-pick for the faceless channel (free sources only).

- ``fetch_trends`` pulls headlines from free RSS feeds (Google News topics, HN).
- ``pick_topic`` asks the LLM a plain-text question (reuses autopost.llm._chat)
  to choose ONE topic; falls back to the first unused line in topics.txt,
  then to a built-in evergreen list. Never raises.
"""
from __future__ import annotations

import random
import re
import xml.etree.ElementTree as ET

import requests

from . import config, llm

FEEDS = [
    "https://news.google.com/rss/search?q=India+top+news&hl=en-IN&gl=IN&ceid=IN:en",
    "https://news.google.com/rss/search?q=world+news+today&hl=en-IN&gl=IN&ceid=IN:en",
    "https://news.google.com/rss/search?q=history+discovery+science+India&hl=en-IN&gl=IN&ceid=IN:en",
    "https://news.google.com/rss/search?q=AI+technology+India&hl=en-IN&gl=IN&ceid=IN:en",
    "https://hnrss.org/frontpage",
]

# Koi topic fix nahi hai. Dimaag me rakho: history, geography, science,
# politics (sawal jawab wala, gussa nahi), current news, sports, paisa,
# aur tech - jo sahi lage wahi lo. Video atlas map style me banegi.
EVERGREEN = [
    "How the internet reached India: the full story",
    "The story of UPI: how India pays without cash",
    "How the Ganga became holy: history of a river",
    "Why the Moon looks bigger near the horizon",
    "The real story of the first train in India",
    "How maps changed the world: a short history",
    "5 science facts that sound fake but are true",
    "What happened on the day the internet stopped in India",
    "The story of the rupee: from silver coin to phone",
    "How elections work in India in two minutes",
    "The city that sank: a lost port of India",
    "Why planes fly: simple science explained",
    "5 free AI tools students actually use in 2026",
    "How to make money with AI as a beginner in India",
]


def fetch_trends(limit: int = 30, timeout: float = 20) -> list[str]:
    """Headline titles from free RSS feeds. Returns [] when offline."""
    titles: list[str] = []
    headers = {"User-Agent": "Mozilla/5.0 (autopost research)"}
    for url in FEEDS:
        try:
            resp = requests.get(url, headers=headers, timeout=timeout)
            resp.raise_for_status()
            root = ET.fromstring(resp.content)
            for item in root.iter("item"):
                title = (item.findtext("title") or "").strip()
                if title:
                    titles.append(re.sub(r"\s+", " ", title))
                if len(titles) >= limit:
                    break
        except Exception as exc:  # noqa: BLE001 - research is best-effort
            print(f"[research] feed failed: {url[:48]} ({exc})")
        if len(titles) >= limit:
            break
    return titles[:limit]


def _topic_queue() -> list[str]:
    if not config.TOPICS_FILE.exists():
        return []
    used = set()
    if config.USED_TOPICS_FILE.exists():
        used = {ln.strip().lower() for ln in config.USED_TOPICS_FILE.read_text(encoding="utf-8").splitlines()}
    return [
        ln.strip()
        for ln in config.TOPICS_FILE.read_text(encoding="utf-8").splitlines()
        if ln.strip() and not ln.startswith("#") and ln.strip().lower() not in used
    ]


def _remember_topic(topic: str) -> None:
    """Chuna hua topic yaad rakho, taaki dobara na aaye (cloud par bhi).

    File chhoti text file hai (topics_used.txt); workflow ise cache aur
    git me rakhta hai, isliye cloud run bhi purane topics bhoolta nahi.
    """
    txt = re.sub(r"\s+", " ", (topic or "")).strip().lower()
    if not txt:
        return
    try:
        used = set()
        if config.USED_TOPICS_FILE.exists():
            used = {
                ln.strip().lower()
                for ln in config.USED_TOPICS_FILE.read_text(encoding="utf-8").splitlines()
                if ln.strip()
            }
        if txt in used:
            return
        with open(config.USED_TOPICS_FILE, "a", encoding="utf-8") as handle:
            handle.write(txt + "\n")
    except Exception as exc:  # noqa: BLE001 - history save fail ho to video ruke nahi
        print(f"[research] used-topic save fail ({exc})")


def _clean_topic(s: str) -> str:
    """LLM topic ko saaf karo: JSON ghusa ho ya quotes hon to sirf topic rakho."""
    import json as _json
    txt = (s or "").strip()
    if txt.startswith("{"):
        try:
            obj = _json.loads(txt)
            if isinstance(obj, dict):
                for k in ("topic", "title", "video_title"):
                    if obj.get(k):
                        txt = str(obj[k]).strip()
                        break
        except Exception:
            m = re.search(r'"(?:topic|title)"\s*:\s*"([^"]+)"', txt)
            if m:
                txt = m.group(1).strip()
    return txt.strip("-• \"'")


def _llm_pick(candidates: list[str], trends: list[str]) -> str:
    nvidia_key = config.get("NVIDIA_API_KEY")
    openrouter_key = config.get("OPENROUTER_API_KEY")
    prompt = (
        "You run a faceless YouTube Shorts + Instagram Reels channel for Indian viewers. "
        "Videos are made in an atlas map documentary style (maps, routes, pins, years). "
        "NO fixed topic. Pick ONE short-video topic (under 12 words) that fits that style best. "
        "Good fits: history, geography, science, current affairs explained simply, "
        "politics explained simply (neutral, no anger, no party attack), sports stories, money stories, "
        "and tech ONLY if it has a map/place/time story. "
        "Prefer topics people search for right now; a surprising or useful angle wins. "
        "Reply with ONLY the topic text, nothing else.\n\n"
        f"Trending headlines:\n" + "\n".join(f"- {t}" for t in trends[:20]) +
        "\n\nCandidate topics:\n" + "\n".join(f"- {t}" for t in candidates)
    )
    if nvidia_key:
        for model in ([config.get("NVIDIA_MODEL")] if config.get("NVIDIA_MODEL") else llm.NVIDIA_MODELS):
            try:
                out = llm._chat(llm.NVIDIA_URL, nvidia_key, model, prompt).strip()
                out = _clean_topic(out.splitlines()[0] if out else "")
                if 3 <= len(out) <= 140 and "{" not in out and len(out.split()) <= 20:
                    return out
            except Exception as exc:  # noqa: BLE001
                print(f"[research] LLM pick failed ({model}): {exc}")
                break
    if openrouter_key:
        try:
            out = llm._chat(
                llm.OPENROUTER_URL, openrouter_key,
                config.get("OPENROUTER_MODEL", llm.OPENROUTER_MODEL), prompt,
                {"HTTP-Referer": "https://localhost", "X-Title": "autopost"},
            ).strip()
            out = _clean_topic(out.splitlines()[0] if out else "")
            if 3 <= len(out) <= 140 and "{" not in out and len(out.split()) <= 20:
                return out
        except Exception as exc:  # noqa: BLE001
            print(f"[research] LLM pick failed: {exc}")
    return ""


def pick_topic() -> str:
    """One unused topic: LLM choice from trends+queue, else queue, else evergreen."""
    queue = _topic_queue()
    trends = fetch_trends()
    used = set()
    if config.USED_TOPICS_FILE.exists():
        used = {
            ln.strip().lower()
            for ln in config.USED_TOPICS_FILE.read_text(encoding="utf-8").splitlines()
            if ln.strip()
        }
    fresh = [t for t in EVERGREEN if t.strip().lower() not in used]
    candidates = list(dict.fromkeys((fresh or EVERGREEN) + queue))
    picked = _llm_pick(candidates, trends)
    if picked:
        print(f"[research] picked: {picked}")
        _remember_topic(picked)
        return picked
    if queue:
        print(f"[research] picked from queue: {queue[0]}")
        _remember_topic(queue[0])
        return queue[0]
    topic = random.choice(EVERGREEN)
    print(f"[research] picked evergreen: {topic}")
    return topic
