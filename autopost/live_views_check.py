"""Live check (manual use): asal YouTube / Instagram views + LLM test.

Ye script sirf padhta hai. Koi video upload nahi karta.
GitHub Secrets se .env aur youtube_token.json runner par aata hai.
Koi secret print nahi hota.
"""
from __future__ import annotations

import json
import sys

from . import analytics, llm


def _posted_all() -> list[dict]:
    return analytics._posted()


def main() -> int:
    print("=== LIVE CHECK START ===")
    rows = _posted_all()
    print(f"posted_log entries: {len(rows)}")
    if not rows:
        print("SUMMARY: {\"ok\": false, \"reason\": \"posted_log khaali\"}")
        return 1

    results = []
    yt_ok = 0
    ig_ok = 0
    for row in rows:
        ids = row.get("posted") or {}
        yt_id = str(ids.get("youtube") or "")
        ig_id = str(ids.get("instagram") or "")
        item = {"title": row.get("title") or "", "uploaded_at": row.get("uploaded_at") or ""}

        if yt_id:
            yv = analytics._yt_views(yt_id)
            item["youtube_id"] = yt_id
            item["youtube"] = yv or None
            if yv:
                yt_ok += 1
                print(f"YT OK {yt_id}: views={yv.get('views')} likes={yv.get('likes')} comments={yv.get('comments')}")
            else:
                print(f"YT FAIL {yt_id}: koi data nahi mila")
        if ig_id:
            iv = analytics._ig_views(ig_id)
            item["instagram_id"] = ig_id
            item["instagram"] = iv or None
            if iv:
                ig_ok += 1
                print(f"IG OK {ig_id}: {iv}")
            else:
                print(f"IG FAIL {ig_id}: koi data nahi mila (insights metric/reel age check karo)")
        results.append(item)

    # Age gate check: analytics 10 din se pehle candidates nahi deta.
    cands = analytics._candidates()
    print(f"analytics candidates abhi (10+ din, bina analyse): {len(cands)}")

    # LLM providers live test (chhota prompt, koi secret print nahi).
    llm_ok = False
    try:
        providers = llm._providers()
        print(f"llm providers mile: {len(providers)}")
        text = llm.chat_any("Reply with exactly: OK")
        llm_ok = bool(text and "OK" in str(text).upper())
        print(f"LLM {'OK' if llm_ok else 'FAIL'}: {str(text)[:80]!r}")
    except Exception as exc:  # noqa: BLE001
        print(f"LLM FAIL: {exc}")

    summary = {
        "ok": bool(yt_ok and ig_ok and llm_ok),
        "youtube_ok_count": yt_ok,
        "instagram_ok_count": ig_ok,
        "llm_ok": llm_ok,
        "results": results,
    }
    print("SUMMARY: " + json.dumps(summary, ensure_ascii=False))
    print("=== LIVE CHECK END ===")
    # YouTube data aana sabse zaroori signal hai; IG fail alag se dikhta hai.
    return 0 if yt_ok else 1


if __name__ == "__main__":
    sys.exit(main())
