"""Buffer + upload scheduler that works whenever the PC is ON.

No fixed morning time. Two simple commands run from Task Scheduler or by hand:

  python -m autopost.scheduler status            buffer + next slot
  python -m autopost.scheduler build --count 3   make 3 buffer videos, no upload
  python -m autopost.scheduler tick              upload one if due (for Task Scheduler)
  python -m autopost.scheduler tick --force      upload the oldest buffer video now
  python -m autopost.scheduler catchup           on PC ON: catch up missed uploads (max 1/day owed),
                                                   then top up buffer. Best for logon trigger.
  python -m autopost.scheduler loop              run forever: build buffer + daily upload

Rules (easy to understand):
- Upload days: every day by default (.env UPLOAD_DAYS, e.g. 0,1,2,3,4,5,6).
- Catchup: if PC was off on an upload day, the NEXT time PC is on it uploads
  one owed video, then tops up the buffer. One upload per calendar day max.
- 7-8 din chutti / laptop band: kuch upload nahi hoga (no cloud server).
  PC wapas on hote hi catchup ek owed video upload karega aur buffer bharega.
  Backlog ek saath nahi upload hoga (roz 1 hi, taaki spam/acount risk na ho).
- Buffer: PC ON time mein BUFFER_TARGET (default 3, holiday se pehle 5-7 badha sakte ho)
  videos pehle se bana kar rakhega.

.env keys: BUFFER_TARGET, UPLOAD_DAYS (e.g. 0,1,2,3,4,5,6 = har din)
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

from . import config, dm_pipeline, learn

ROOT = config.ROOT
READY = ROOT / "ready"
STATE_FILE = ROOT / "buffer_state.json"
POSTED_LOG = ROOT / "posted_log.json"

# Purani (drawing-less) videos jo buffer me atak gayi hain - slug prefix se.
# Inmein draw scenes nahi hain, isliye upload nahi honge. Nayi videos hamesha
# fresh slug se banti hain, inhe ye affect nahi karta.
SKIP_SLUGS = {"ganga-s-sacred-journey-20261212-174602"}


class StateError(RuntimeError):
    """State could not be saved. The run must not report success."""


class PostedLogError(RuntimeError):
    """posted_log.json could not be saved. A duplicate upload is possible."""


class BuildFailure(RuntimeError):
    """Every build attempt failed, so an empty buffer is not a success."""


def _atomic_write(path: Path, text: str) -> None:
    """Write a file in one step, so a crash never leaves half a JSON file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _is_blacklisted(meta: dict) -> bool:
    return (meta.get("slug") or "") in SKIP_SLUGS


def _purge_blacklisted() -> None:
    # ready_videos() blacklist wale videos pehle se skip kar deti hai,
    # isliye yahan seedha READY folder scan karo.
    if not READY.exists():
        return
    for d in READY.iterdir():
        if d.is_dir() and d.name in SKIP_SLUGS:
            for folder in (d, VIDEOS_DIR / d.name):
                if folder.exists() and folder.is_dir():
                    shutil.rmtree(folder, ignore_errors=True)
                    print(f"[purge] purani bina-drawing video hata di: {folder.name}")


def _load_state() -> dict:
    # Primary: buffer_state.json (git committed hai, har run me).
    # Cache file ab nahi aata, lekin purana cache wali file backup hai.
    unreadable: list[str] = []
    for path in (STATE_FILE, ROOT / ".buffer_state.cache.json"):
        if not path.exists():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            print(f"[state] {path.name} padha nahi gaya ({exc}); agla file try")
            unreadable.append(path.name)
            continue
        if isinstance(data, dict):
            return data
        print(f"[state] {path.name} me dict nahi mila")
        unreadable.append(path.name)
    if unreadable:
        # Khaali state se shuru karna khatarnak hai: last_upload_day gum ho jaye
        # to wahi din dobara upload ho sakta hai. Isliye run ko fail karo.
        raise StateError(
            f"stage=load_state: state file unreadable ({', '.join(unreadable)}). "
            "Run ruk gaya taaki duplicate upload na ho. File theek karo ya hatao."
        )
    return {}


def _save_state(state: dict) -> None:
    """Save the state, or raise StateError.

    Pehle ye chup-chaap fail hota tha, isliye run success dikhta tha jabki
    last_upload_day save hi nahi hua tha (agle din duplicate upload ka khatra).
    """
    try:
        _atomic_write(STATE_FILE, json.dumps(state, indent=2))
    except OSError as exc:
        raise StateError(f"state write failed ({STATE_FILE.name}): {exc}") from exc
    # Cache backup bhi likho (.buffer_state.cache.json), taaki purani
    # cache-restore wali workflow runs me state kho na jaye. Ye backup hai,
    # isliye iska fail hona run nahi rokta.
    try:
        _atomic_write(ROOT / ".buffer_state.cache.json", json.dumps(state, indent=2))
    except OSError as exc:
        print(f"[state] warning: cache state backup failed: {exc}")


VIDEOS_DIR = ROOT / "docmachine" / "videos"


PLATFORMS = ("youtube", "instagram")


def _platform_done(meta: dict, platform: str) -> bool:
    """Kya is platform par video ja chuki hai (ya retry chhod diya hai)?"""
    posted = meta.get("posted") or {}
    return bool(posted.get(platform)) or bool(posted.get(f"{platform}_gave_up"))


def _all_done(meta: dict) -> bool:
    """Video tabhi poori maani jaati hai jab DONO platform par ja chuki ho."""
    return all(_platform_done(meta, p) for p in PLATFORMS)


def _post_error(meta: dict) -> str:
    posted = meta.get("posted") or {}
    return " ".join(str(posted.get(f"{p}_error") or "") for p in PLATFORMS).strip()


def _posted_log() -> list[dict]:
    # posted_log.json git me durable hai; har upload yahi record hota hai.
    if not POSTED_LOG.exists():
        return []
    try:
        data = json.loads(POSTED_LOG.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        # Khaali list se shuru karna purana record mita deta hai. Fail karo.
        raise PostedLogError(
            f"stage=load_posted_log: posted_log.json unreadable: {exc}"
        ) from exc
    if not isinstance(data, list):
        raise PostedLogError("stage=load_posted_log: posted_log.json me list nahi hai")
    return data


def _record_posted(meta: dict) -> None:
    # Ek platform upload hote hi turant likho, taaki cache kho jaye
    # to bhi agle run me duplicate upload na ho.
    posted = dict(meta.get("posted") or {})
    if not posted:
        return
    slug = meta.get("slug") or ""
    log = _posted_log()
    for entry in log:
        if entry.get("slug") == slug:
            entry["posted"] = posted
            entry["gave_up"] = [p for p in PLATFORMS if posted.get(p + "_gave_up")]
            break
    else:
        log.append({
            "title": meta.get("title"),
            "slug": slug,
            "posted": posted,
            "gave_up": [p for p in PLATFORMS if posted.get(p + "_gave_up")],
            "uploaded_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        })
    try:
        _atomic_write(POSTED_LOG, json.dumps(log, indent=2, ensure_ascii=False))
    except OSError as exc:
        stage = "record_posted"
        raise PostedLogError(
            f"stage={stage} slug={slug}: posted_log.json write failed: {exc}"
        ) from exc


def _remove_posted_video(meta: dict) -> None:
    """Dono platform par upload ke baad hi video folder hatao (space saaf).

    Ek platform baaki hai to folder rakha jaata hai, taaki agle run me
    wahi video us platform par dobara try ho. Folder hatne se pehle meta
    ka chhota record posted_log.json me jaata hai (title + ids).
    """
    if not _all_done(meta):
        print("[cleanup] ek platform baaki hai, video rakhi gayi hai")
        return
    _record_posted(meta)
    # 2) ready/ aur docmachine/videos/ dono copy hatao
    slug = meta.get("slug", "")
    for folder in [
        Path(meta.get("_ready_dir") or str(READY / slug)),
        VIDEOS_DIR / slug if slug else None,
    ]:
        if folder and folder.exists() and folder.is_dir():
            try:
                shutil.rmtree(folder)
                print(f"[cleanup] hata diya: {folder.name}")
            except Exception as exc:
                print(f"[cleanup] hata nahi paya {folder}: {exc}")


def clean_space() -> int:
    """Purane posted videos aur bade faltu files hatao (manual safety)."""
    removed = 0
    for meta in ready_videos():
        if _all_done(meta):
            _remove_posted_video(meta)
            removed += 1
    # docmachine/videos me renders/cache junk (voice rakho, renders hatao)
    if VIDEOS_DIR.exists():
        for vdir in VIDEOS_DIR.iterdir():
            if not vdir.is_dir():
                continue
            for sub in ("renders", "renders-preview", ".assemble", "stills"):
                p = vdir / sub
                if p.exists():
                    shutil.rmtree(p, ignore_errors=True)
    print(f"[cleanup] {removed} posted video(s) saaf ki")
    return 0


def ready_videos() -> list[dict]:
    """Buffer entries (videos with a final mp4) oldest first."""
    out = []
    if not READY.exists():
        return out
    log_posted = {e.get("slug"): (e.get("posted") or {}) for e in _posted_log()}
    for d in sorted(READY.iterdir(), key=lambda p: p.stat().st_mtime):
        if not d.is_dir():
            continue
        meta_file = d / "meta.json"
        if not meta_file.exists():
            continue
        try:
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        saved = log_posted.get(meta.get("slug"))
        if saved:
            merged = dict(meta.get("posted") or {})
            merged.update(saved)
            meta["posted"] = merged
        video = Path(meta.get("video") or "")
        # ready/ copies keep the mp4; meta["video"] still points at docmachine/videos/<slug>
        if not video.exists():
            candidates = sorted(d.glob("*.mp4"))
            if candidates:
                video = candidates[0]
                meta["video"] = str(video)
        if video.exists() and not _is_blacklisted(meta):
            meta["_ready_dir"] = str(d)
            out.append(meta)
    return out


def pending_videos() -> list[dict]:
    """Videos jinme kuch upload baaki hai (ek ya dono platform)."""
    return [m for m in ready_videos() if not _all_done(m)]


def _next_for(platform: str, skip: set[str] | None = None) -> dict | None:
    """Sabse purani video jis par ye platform baaki hai (dobara wahi try)."""
    skip = skip or set()
    for meta in ready_videos():
        if meta.get("slug") in skip:
            continue
        if not _platform_done(meta, platform):
            return meta
    return None


def buffer_target() -> int:
    try:
        return max(1, int(config.get("BUFFER_TARGET", "3") or 3))
    except ValueError:
        return 3


def upload_days() -> list[int]:
    raw = config.get("UPLOAD_DAYS", "0,1,2,3,4,5,6") or "0,1,2,3,4,5,6"
    days = []
    for part in raw.split(","):
        part = part.strip()
        if part.isdigit() and 0 <= int(part) <= 6:
            days.append(int(part))
    return days or [0, 1, 2, 3, 4, 5, 6]


def upload_hour() -> int:
    try:
        return int(config.get("UPLOAD_HOUR", "7") or 7) % 24
    except ValueError:
        return 7


def upload_minute() -> int:
    try:
        return int(config.get("UPLOAD_MINUTE", "0") or 0) % 60
    except ValueError:
        return 0


def next_slot(now: datetime | None = None) -> datetime:
    now = now or datetime.now()
    days = set(upload_days())
    h, m = upload_hour(), upload_minute()
    for offset in range(8):
        day = (now + timedelta(days=offset)).date()
        if day.weekday() not in days:
            continue
        slot = datetime(day.year, day.month, day.day, h, m)
        if slot > now:
            return slot
    return now + timedelta(days=1)


def _resume_pending_shorts() -> int:
    """Voice fail karke atke Shorts vdirs ko resume_build se complete karo.

    docmachine/videos/<slug> me script.json hai par meta.json nahi = adhoora
    video. Long videos (style paper16x9) ka alag flow hai, unhe chhedo nahi.
    """
    n = 0
    vroot = dm_pipeline.VIDEOS
    if not vroot.exists():
        return 0
    for vdir in sorted(vroot.iterdir()):
        if not vdir.is_dir() or (vdir / "meta.json").exists() or not (vdir / "script.json").exists():
            continue
        try:
            style = json.loads((vdir / "script.json").read_text(encoding="utf-8")).get("style") or "paper9x16"
        except Exception:  # noqa: BLE001
            continue
        if style == "paper16x9":
            continue
        try:
            dm_pipeline.resume_build(vdir)
            n += 1
        except Exception as exc:  # noqa: BLE001 - fail ho to agli baar phir try
            print(f"[buffer] resume fail {vdir.name}: {exc}")
    return n


def top_up(target: int | None = None) -> int:
    """Build videos until the buffer holds `target` unposted videos."""
    target = target or buffer_target()
    made = 0
    tries = 0
    failures: list[str] = []
    resumed = _resume_pending_shorts()
    if resumed:
        print(f"[buffer] {resumed} pending video(s) resume ho gayi")
    while len(pending_videos()) + made < target and tries < target + 2:
        tries += 1
        print(f"[buffer] building video {len(pending_videos()) + made + 1}/{target}...")
        try:

            result = dm_pipeline.build()

            if isinstance(result, dict) and result.get("pending"):
                # Voice fail — video adhoori hai, par counted nahi hogi;
                # agle top_up me _resume_pending_shorts use ise complete karega.
                print("[buffer] voice fail — video pending, agle run me resume hogi")
            else:
                made += 1

        except Exception as exc:  # noqa: BLE001 - ek build fail ho to din ruke nahi
            failures.append(f"{type(exc).__name__}: {exc}")
            print(f"[buffer] build fail [{tries}] ({type(exc).__name__}: {exc}); agla try...")

    print(f"[buffer] ready: {len(pending_videos())} unposted video(s) in buffer "
          f"(made {made}, failed {len(failures)})")
    if made == 0 and failures:
        # Khaali buffer success nahi hai: har build fail hua. Caller ise
        # failure ki tarah dikhaye, warna ghante bhar ka run "pass" lagta hai.
        raise BuildFailure(f"{len(failures)} build attempt(s) failed: {failures[-1]}")
    return made


def _owed_upload_days(state: dict, now: datetime | None = None) -> list[str]:
    """Upload days (YYYY-MM-DD) since last upload that had no upload yet."""
    now = now or datetime.now()
    days = set(upload_days())
    last = state.get("last_upload_day", "")
    if not last:
        # First run: purane din ginna nahi hai. Sirf kal + aaj dekho.
        start = (now - timedelta(days=1)).date()
        owed = []
        for offset in (1, 0):
            d = (now - timedelta(days=offset)).date()
            if d >= start and d.weekday() in days:
                owed.append(d.strftime("%Y-%m-%d"))
        return sorted(owed)
    # Search back from today; anything after last upload that was an upload day is owed.
    owed = []
    for offset in range(0, 31):
        d = (now - timedelta(days=offset)).date()
        if d.weekday() not in days:
            continue
        key = d.strftime("%Y-%m-%d")
        if key <= last:
            continue
        owed.append(key)
    return sorted(owed)[:1]  # status me sirf ye dikhao ki owed hai ya nahi; catchup roz 1 hi upload karega


def run_weekly_learn() -> int:
    result = learn.run_trial_once()
    print(f"[learn] weekly winner={result.get('last_trial', {}).get('winner')}")
    return 0


def _maybe_weekly_learn(state: dict) -> None:
    """Hafte me ek baar style trial chalao (Monday ya 7 din baad).

    Alag FacelessLearn task ki zaroorat nahi — catchup (logon) se hi
    chalega. Trial fail ho to bhi catchup nahi rukta.
    """
    today = datetime.now().date()
    last = state.get("last_learn_day", "")
    try:
        last_date = datetime.strptime(last, "%Y-%m-%d").date() if last else None
    except Exception:
        last_date = None
    due = last_date is None or (today - last_date).days >= 7
    if not due:
        return
    print("[learn] weekly trial chal raha hai...")
    try:
        result = learn.run_trial_once()
    except Exception as exc:  # noqa: BLE001 - trial fail ho to catchup nahi rukta
        # Date yahan update NAHI hoti: agar date likh di to agla trial 7 din
        # baad hi chalega, chahe aaj kuch seekha hi na ho.
        print(f"[learn] trial fail (last_learn_day same rahega): {type(exc).__name__}: {exc}")
        return
    print(f"[learn] winner={result.get('last_trial', {}).get('winner')}")
    state["last_learn_day"] = today.strftime("%Y-%m-%d")
    _save_state(state)


def _upload_day(state: dict, today_key: str, only: tuple[str, ...] | None = None) -> int:
    """Ek din ka upload: har platform par max 1 video.

    - YouTube: sabse purani video jis par YouTube baaki hai.
    - Instagram: sabse purani video jis par Instagram baaki hai.
      Isliye kal Instagram fail hua ho to aaj WAHI video Instagram par
      dobara jayegi, aur YouTube par aaj ki nayi video — dono atakti nahi.
    - Video tabhi delete hoti hai jab DONO platform par upload ho jaye.
    """
    if not pending_videos():
        print("[upload] buffer empty, pehle video banao")
        try:
            top_up()
        except BuildFailure as exc:
            print(f"[buffer] top-up failed: {exc}")
    # Privacy config ek hi jagah padho. Galat value ho to upload hi na karo.
    try:
        privacy = config.yt_privacy()
    except ValueError as exc:
        print(f"[upload] config error (stage=upload_prepare): {exc}")
        return 2
    print(f"[upload] youtube privacy: {privacy}")
    posted_any = False
    last_slug = ""
    failed: list[str] = []
    for platform in (only or PLATFORMS):
        meta = _next_for(platform)
        if not meta:
            continue
        print(f"[upload] {platform}: {meta.get('title')}")
        try:
            result = dm_pipeline.post(meta, privacy, platform == "youtube", platform == "instagram")
        except Exception as exc:  # noqa: BLE001 - ek file ki galti se din ruke nahi
            print(f"[upload] {platform} crash (slug={meta.get('slug')}): "
                  f"{type(exc).__name__}: {exc}")
            continue
        if _platform_done(result, platform):
            _record_posted(result)
            posted_any = True
            last_slug = meta.get("slug", last_slug)
            print(f"[upload] {platform} done: {meta.get('title')}")
            if _all_done(result):
                print("[upload] dono platform done, folder saaf kiya ja raha hai")
                _remove_posted_video(result)
            else:
                print(f"[upload] {platform} done, doosra platform pending — video rakhi")
        else:
            failed.append(platform)
            print(f"[upload] {platform} fail (slug={meta.get('slug')}), agle run par dobara: {_post_error(result)}")
    # Fail wala platform yaad rakho: shaam wale slot me sirf wahi dobara try hoga.
    if failed:
        state["fail_day"] = today_key
        state["fail_platforms"] = failed
    else:
        state["fail_day"] = ""
        state["fail_platforms"] = []
    if not posted_any:
        _save_state(state)
        return 1
    state["last_upload_day"] = today_key
    state["last_upload_slug"] = last_slug
    _save_state(state)
    return 0


def _derive_failed_today(state: dict, today_key: str) -> None:
    """posted_log se partial upload dhundho aur fail_platforms banao.

    Purane code ke run me `fail_day` save nahi hua hota. Log ki aakhri entry
    sirf ek platform par hai to doosra platform retry list me daal do.
    Entry kal ki ho tab bhi retry karo — warna partial video hamesha atki rahegi.
    """
    if state.get("fail_day") and state.get("fail_day") != today_key:
        # Kal ki fail_day: aaj retry hoga (retry_day aaj par set hoga).
        # Yahan rukna nahi hai — warna partial upload hamesha atak jayega.
        pass
    log = _posted_log()
    for entry in reversed(log):
        posted = entry.get("posted") or {}
        gave_up = set(entry.get("gave_up") or [])
        missing = [p for p in PLATFORMS if not posted.get(p) and p not in gave_up]
        if missing and posted:
            state["fail_day"] = today_key
            state["fail_platforms"] = missing
            _save_state(state)
            print(f"[catchup] log se partial upload mila, retry platform: {missing}")
            return


def _retry_failed_today(state: dict, today_key: str) -> None:
    """Aaj ek platform fail hua to agle run me SIRF wahi platform dobara try karo.

    YouTube par dobara upload nahi hoga, sirf fail wala platform jayega.
    Har din ek retry hota hai (andar 5 tries). Agle din, kal ki fail_day
    ke saath, retry_day aage badhta hai taaki partial upload hamesha
    atka na rahe. Aaj already retry ho chuka ho to agle din tak ruko.
    """
    _derive_failed_today(state, today_key)
    if not state.get("fail_day"):
        return
    platforms = tuple(p for p in (state.get("fail_platforms") or []) if p in PLATFORMS)
    if not platforms:
        return
    if state.get("retry_day") == today_key:
        print(f"[catchup] aaj ka retry ho chuka hai, kal dobara")
        return
    print(f"[catchup] retry: {', '.join(platforms)}")
    state["retry_day"] = today_key
    _save_state(state)
    _upload_day(state, today_key, only=platforms)


def _weekly_analytics() -> None:
    """Hafton me ek baar views analysis (10+ din purani videos). Fail-safe."""
    try:
        from . import analytics, lessons as channel_lessons
        state = channel_lessons.load_state()
        last = str(state.get("last_analyzed_day") or "")
        from datetime import datetime
        try:
            gap = (datetime.now().date() - datetime.strptime(last[:10], "%Y-%m-%d").date()).days if last else 99
        except Exception:  # noqa: BLE001
            gap = 99
        if gap >= 7:
            analytics.analyze()
    except Exception as exc:  # noqa: BLE001 - analysis fail ho to catchup nahi rukta
        print(f"[analytics] skip ({exc})")


def _maybe_weekly_long() -> bool:
    """Hafta me 2 baar long video (Wed + Sun IST default, LONG_DAYS env).

    Shorts/upload flow se alag hai: iska fail hona Shorts ko nahi rokta, lekin
    chupaya bhi nahi jaata. False return par catchup run ko fail dikhata hai,
    taaki state ki galti green run ke peeche na chhupe.
    """
    from . import long_video
    try:
        long_video.maybe_long()
    except long_video.LongStateError as exc:
        print(f"[long] weekly long FAILED (state): {type(exc).__name__}: {exc}")
        print(f"::error title=Long video state::state error: {exc}")
        return False
    except Exception as exc:  # noqa: BLE001 - long fail ho to Shorts chalta rahe
        print(f"[long] weekly long FAILED: {type(exc).__name__}: {exc}")
        print(f"::error title=Long video::build or upload failed: {type(exc).__name__}: {exc}")
        return False
    return True




def _top_up_safe() -> bool:
    """Top up the buffer. True on success, False when every build failed."""
    try:
        top_up()
    except BuildFailure as exc:
        print(f"[buffer] top-up failed: {exc}")
        return False
    return True


def catchup() -> int:
    """PC ON hote hi chalao: owed upload (max 1 per platform) + buffer top-up."""
    state = _load_state()

    _purge_blacklisted()

    _maybe_weekly_learn(state)

    now = datetime.now()
    today_key = now.strftime("%Y-%m-%d")
    owed = _owed_upload_days(state, now)
    print(f"[catchup] owed upload days: {owed or 'none'} buffer={len(pending_videos())}/{buffer_target()}")
    _weekly_analytics()
    # Ek din mein max ek upload, chahe kitne din miss hue hon
    if not owed or state.get("last_upload_day", "") == today_key:
        print("[catchup] no upload owed today")
        _retry_failed_today(state, today_key)
        ok = _top_up_safe()
        long_ok = _maybe_weekly_long()
        return 0 if (ok and long_ok) else 1
    code = _upload_day(state, today_key)
    ok = _top_up_safe()
    long_ok = _maybe_weekly_long()
    return code or (0 if (ok and long_ok) else 1)


def tick(force: bool = False) -> int:
    """Upload the oldest buffered video if an upload slot is due (or --force)."""
    state = _load_state()
    now = datetime.now()
    today_key = now.strftime("%Y-%m-%d")
    last_day = state.get("last_upload_day", "")
    due = force or (last_day != today_key and now.weekday() in upload_days()
                    and (now.hour, now.minute) >= (upload_hour(), upload_minute()))
    if not due:
        print(f"[tick] no upload due now (next slot {next_slot(now)})")
        return 0
    return _upload_day(state, today_key)


def loop() -> int:
    """Forever: top up the buffer, then sleep until the next slot/tick check."""
    print("[loop] scheduler started (Ctrl+C to stop)")
    while True:
        try:
            top_up()
            tick()
        except Exception as exc:  # noqa: BLE001 - keep the loop alive
            print(f"[loop] error: {exc}")
        now = datetime.now()
        wake = min(next_slot(now), now + timedelta(minutes=30))
        wait = max(60, int((wake - now).total_seconds()))
        print(f"[loop] next check in {wait // 60} min")
        time.sleep(wait)


def status() -> int:
    pend = pending_videos()
    print(f"buffer: {len(pend)} pending video(s) (target {buffer_target()})")
    for m in pend:
        left = [p for p in PLATFORMS if not _platform_done(m, p)]
        print(f"  - {m.get('created', '?')}  {m.get('title')}  [baaki: {', '.join(left) or '-'}]")
    print(f"upload days: {upload_days()} (Mon=0 .. Sun=6)")
    print(f"owed uploads: {_owed_upload_days(_load_state()) or 'none'}")
    print(f"next upload slot: {next_slot()}  (agar PC on hua to catchup turant upload karega)")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="scheduler", description="Buffer + weekly upload scheduler")
    sub = parser.add_subparsers(dest="command", required=True)

    p_status = sub.add_parser("status", help="show buffer and next slot")
    p_status.set_defaults(func=lambda a: status())

    p_build = sub.add_parser("build", help="top up the buffer (build videos, no upload)")
    p_build.add_argument("--count", type=int, default=0, help="buffer target to reach")
    p_build.set_defaults(func=lambda a: (top_up(a.count or None), 0)[1])

    p_tick = sub.add_parser("tick", help="upload one due video (Task Scheduler entry point)")
    p_tick.add_argument("--force", action="store_true", help="upload now regardless of slot")
    p_tick.set_defaults(func=lambda a: tick(a.force))

    p_learn = sub.add_parser("learn", help="run a style trial and update learnings (weekly)")
    p_learn.set_defaults(func=lambda a: run_weekly_learn())

    p_catchup = sub.add_parser("catchup", help="on PC ON: upload one owed video (if any) + top up buffer")
    p_catchup.set_defaults(func=lambda a: catchup())

    p_clean = sub.add_parser("clean", help="purane posted videos hatao, space saaf karo")
    p_clean.set_defaults(func=lambda a: clean_space())




    p_loop = sub.add_parser("loop", help="run forever (build buffer + daily upload)")
    p_loop.set_defaults(func=lambda a: loop())

    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except (StateError, PostedLogError) as exc:
        # State likha nahi gaya: run ko fail dikhao, warna agla run duplicate
        # upload kar sakta hai.
        print(f"[scheduler] FATAL {type(exc).__name__}: {exc}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
