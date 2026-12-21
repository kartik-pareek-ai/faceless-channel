"""Views analysis loop: 10-12 din purani videos ke views padho, seekh nikalo.

posted_log.json me har video ke YouTube aur Instagram IDs hain. Ye module
un par views/likes leke (YouTube Data API + IG Graph insights, dono free),
AI coach se 1-2 seekhein nikaalta hai aur channel_lessons.json me jodta hai.
Taaki aane wali videos un topics/style par banen jin par log zyada ruke.

Rules:
- Video kam se kam ANALYZE_MIN_DAYS (default 10) din purani ho.
- Ek video ko ek baar hi analyse karo (state me last_analyzed_day).
- Koi bhi API fail ho to skip, loop rukta nahi.
- .env keys: ANALYZE_MIN_DAYS (default 10), IG_ACCESS_TOKEN + IG_USER_ID (pehle se hain).
"""
from __future__ import annotations

import json
from datetime import datetime

from . import config, lessons as channel_lessons, llm

ROOT = config.ROOT
POSTED_LOG = ROOT / "posted_log.json"
try:
    MIN_DAYS = int(config.get("ANALYZE_MIN_DAYS", "10") or 10)
except ValueError:
    MIN_DAYS = 10


def _parse_day(text: str):
    try:
        return datetime.strptime(str(text)[:10], "%Y-%m-%d").date()
    except Exception:  # noqa: BLE001
        return None


def _today():
    from . import schedule_clock
    return schedule_clock.today_ist()


def _posted() -> list[dict]:
    try:
        data = json.loads(POSTED_LOG.read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return []
    if isinstance(data, dict):
        data = data.get("videos") or []
    return data if isinstance(data, list) else []


def _yt_views(video_id: str) -> dict:
    """YouTube Data API v3: ek video ke statistics (views, likes, comments)."""
    if not video_id:
        return {}
    try:
        from .youtube import get_service
        svc = get_service(interactive=False)
        resp = svc.videos().list(part="statistics,snippet", id=video_id).execute()
        items = resp.get("items") or []
        if not items:
            return {}
        st = items[0].get("statistics") or {}
        return {
            "views": int(st.get("viewCount") or 0),
            "likes": int(st.get("likeCount") or 0),
            "comments": int(st.get("commentCount") or 0),
        }
    except Exception as exc:  # noqa: BLE001
        print(f"[analytics] youtube views fail ({video_id}): {exc}")
        return {}


def _ig_views(media_id: str) -> dict:
    """Instagram views/likes/comments.

    Pehle insights try karta hai. Agar app ko insights permission nahi ho
    (error #10), to basic fields se likes/comments le leta hai.
    Views ke liye instagram_business_basic permission chahiye hota hai.
    """
    if not media_id:
        return {}
    try:
        import requests
        from .instagram import _check, _token, _version
        version, token = _version(), _token()
        try:
            data = _check(
                requests.get(
                    f"https://graph.facebook.com/{version}/{media_id}/insights",
                    params={"metric": "views,likes,comments", "access_token": token},
                    timeout=60,
                ),
                "ig insights",
            )
            out = {}
            for row in data.get("data") or []:
                name = row.get("name")
                vals = row.get("values") or []
                if name and vals:
                    out[name] = int(vals[-1].get("value") or 0)
            if out:
                return out
        except Exception as exc:  # noqa: BLE001 - permission na ho to fallback
            print(f"[analytics] ig insights nahi mila ({media_id}): {exc}")
        # Fallback: basic media fields (insights permission ke bina bhi milte hain).
        basic = _check(
            requests.get(
                f"https://graph.facebook.com/{version}/{media_id}",
                params={"fields": "like_count,comments_count", "access_token": token},
                timeout=60,
            ),
            "ig basic counts",
        )
        out = {}
        if basic.get("like_count") is not None:
            out["likes"] = int(basic.get("like_count") or 0)
        if basic.get("comments_count") is not None:
            out["comments"] = int(basic.get("comments_count") or 0)
        out["source"] = "basic_fields"
        return out
    except Exception as exc:  # noqa: BLE001
        print(f"[analytics] ig views fail ({media_id}): {exc}")
        return {}


def _candidates() -> list[dict]:
    """10+ din purani, pehle kabhi analyse na hui videos."""
    state = channel_lessons.load_state()
    done = set(state.get("analyzed_ids") or [])
    today = _today()
    out = []
    for row in _posted():
        ids = row.get("posted") or {}
        yt, ig = str(ids.get("youtube") or ""), str(ids.get("instagram") or "")
        day = _parse_day(row.get("uploaded_at") or "")
        if not day or (today - day).days < MIN_DAYS:
            continue
        key = yt or ig or row.get("slug") or ""
        if not key or key in done:
            continue
        out.append({"key": key, "title": row.get("title") or "", "day": str(day),
                    "yt": yt, "ig": ig})
    return out


def analyze(max_videos: int = 5) -> dict:
    """Purani videos ke views lo, AI seekh nikalo, state me mark karo."""
    state = channel_lessons.load_state()
    done = list(state.get("analyzed_ids") or [])
    findings = []
    for cand in _candidates()[:max_videos]:
        yv = _yt_views(cand["yt"]) if cand["yt"] else {}
        iv = _ig_views(cand["ig"]) if cand["ig"] else {}
        total_views = (yv.get("views") or 0) + (iv.get("views") or 0)
        findings.append({
            "title": cand["title"], "published": cand["day"],
            "youtube_views": yv.get("views"), "youtube_likes": yv.get("likes"),
            "instagram_views": iv.get("views") or iv.get("reach"),
            "instagram_likes": iv.get("likes"), "total_views": total_views,
        })
        # Sirf tab done mark karo jab kam se kam ek platform ka asal views
        # number mila ho. API fail ({} khaali) par video agle baar phir try
        # hogi - warna ek glitch se seekh hamesha ke liye kho jayegi.
        if (yv.get("views") is not None or iv.get("views") is not None
                or iv.get("reach") is not None) and cand["key"] not in done:
            done.append(cand["key"])
    if not findings:
        print("[analytics] koi 10+ din purani nayi video nahi mili, skip")
        return {"analyzed": 0}
    blob = "\n".join(
        f"- '{f['title']}' ({f['published']}): YT views={f['youtube_views']} likes={f['youtube_likes']}, "
        f"IG views={f['instagram_views']} likes={f['instagram_likes']}"
        for f in findings
    )
    today = _today().isoformat()
    try:
        text = llm.chat_any(
            "You are the AUDIENCE ANALYST of a faceless vertical short video channel.\n"
            "Neeche kuch purani videos ke asli views/likes hain. Inse 1-2 concrete seekhein nikalo:\n"
            "kaun sa topic/style zyada chala, kya aane wali videos me zyada banao, kya kam karo.\n"
            "Answer with ONE JSON object only, no markdown:\n"
            '{"lessons": ["short concrete lesson", "at most 160 characters each"]}\n\n'
            f"Video results:\n{blob}\n\nAaj: {today}"
        )
        data = llm._extract_json(text) or {}
        new = [str(x).strip()[:220] for x in ((data.get("lessons") or [])[:2]) if str(x).strip()]
    except Exception as exc:  # noqa: BLE001
        print(f"[analytics] AI seekh fail ({exc}); numbers save kar raha hoon")
        new = []
    channel_lessons.append_state({
        "analyzed_ids": done[-200:],
        "last_analyzed_day": today,
        "views_snapshot": findings,
    })
    if new:
        channel_lessons.append_lessons([f"VIEWS: {x}" for x in new])
        print(f"[analytics] {len(findings)} videos analyse, seekh: {new}")
    else:
        print(f"[analytics] {len(findings)} videos analyse, koi nayi seekh nahi")
    return {"analyzed": len(findings), "lessons": new}
