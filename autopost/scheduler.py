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
import re
import shutil
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

from . import config, dm_pipeline, job_identity, learn, schedule_clock, state_io

ROOT = config.ROOT
READY = ROOT / "ready"
STATE_FILE = ROOT / "buffer_state.json"
POSTED_LOG = ROOT / "posted_log.json"

# Purani (drawing-less) videos jo buffer me atak gayi hain - slug prefix se.
# Inmein draw scenes nahi hain, isliye upload nahi honge. Nayi videos hamesha
# fresh slug se banti hain, inhe ye affect nahi karta.
SKIP_SLUGS = {"ganga-s-sacred-journey-20261212-174602"}

# Purane repeated note-style buffer titles jo aage upload nahi hone chahiye.
# Partial-upload (pending platform retry) wale entries safe rehte hain.
BLOCKED_REPEAT_TITLES = {
    "secret notes and library meetings",
    "notes between classes",
    "a note between classes",
}


def _key(value) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(value or "").lower()).strip()


def _slug_base(value) -> str:
    text = str(value or "").strip().lower()
    text = re.sub(r"-\d{8}-\d{6}$", "", text)
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def _has_upload_progress(meta: dict) -> bool:
    """True when a platform receipt/intent exists (partial retry must be kept)."""
    posted = meta.get("posted") or {}
    return any(bool(v) for v in posted.values())


def _protected_retry_slugs() -> set[str]:
    """Active partial-upload slug(s) from buffer state (today's retry must stay)."""
    try:
        state = _load_state()
    except Exception:  # noqa: BLE001 - corrupt state is handled by the caller
        return set()
    last = str(state.get("last_upload_slug") or "").strip()
    if last and (state.get("fail_platforms") or state.get("fail_day") or state.get("retry_day")):
        return {last}
    return set()


def _meta_sequence(meta: dict, folder: Path | None = None) -> tuple:
    seq = meta.get("scene_sequence")
    if not seq and folder is not None:
        try:
            script = json.loads((folder / "script.json").read_text(encoding="utf-8"))
            from .shorts import director
            seq = director.scene_sequence(script)
        except Exception:  # noqa: BLE001
            seq = []
    return tuple(str(x) for x in (seq or []) if str(x).strip())


def _is_blocked_repeat_note(meta: dict) -> bool:
    title = _key(meta.get("title"))
    slug = _slug_base(meta.get("slug"))
    return title in BLOCKED_REPEAT_TITLES or slug in BLOCKED_REPEAT_TITLES


def _purge_repeated_buffer() -> int:
    """Remove duplicate/repeated note-style buffer videos, keeping partial uploads."""
    removed = 0
    if not READY.exists():
        return 0
    log = _posted_log()
    logged_slugs = {str(e.get("slug") or "") for e in log if isinstance(e, dict)}
    seen_titles = {_key(e.get("title")) for e in log if isinstance(e, dict) and e.get("title")}
    seen_slugs = {_slug_base(e.get("slug")) for e in log if isinstance(e, dict) and e.get("slug")}
    seen_concepts: set[str] = set()
    seen_sequences: set[tuple] = set()
    protected = _protected_retry_slugs()
    for d in sorted(READY.iterdir(), key=lambda p: p.stat().st_mtime):
        if not d.is_dir() or d.name == "long":
            continue
        meta = _read_meta(d)
        if not meta or meta.get("pipeline_type") == "longform":
            continue
        slug = str(meta.get("slug") or d.name)
        title = _key(meta.get("title") or slug)
        slug_base = _slug_base(slug)
        concept = _key(meta.get("concept"))
        seq = _meta_sequence(meta, d)
        progress = _has_upload_progress(meta) or slug in logged_slugs
        duplicate = (title in seen_titles or slug_base in seen_slugs
                     or (concept and concept in seen_concepts)
                     or (seq and seq in seen_sequences))
        blocked = _is_blocked_repeat_note(meta)
        keep_blocked = slug in protected
        if (blocked and not keep_blocked) or (duplicate and not progress and not keep_blocked):
            for folder in (d, VIDEOS_DIR / slug if slug else None):
                if folder and Path(folder).exists() and Path(folder).is_dir():
                    shutil.rmtree(folder, ignore_errors=True)
            print(f"[purge] repeated note/duplicate buffer video hata di: {slug}")
            removed += 1
            continue
        if title:
            seen_titles.add(title)
        if slug_base:
            seen_slugs.add(slug_base)
        if concept:
            seen_concepts.add(concept)
        if seq:
            seen_sequences.add(seq)
    return removed


def _read_meta(folder: Path) -> dict | None:
    try:
        meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        return meta if isinstance(meta, dict) else None
    except Exception:  # noqa: BLE001
        return None


class StateError(RuntimeError):
    """State could not be saved. The run must not report success."""


class PostedLogError(RuntimeError):
    """posted_log.json could not be saved. A duplicate upload is possible."""


class BuildFailure(RuntimeError):
    """Every build attempt failed, so an empty buffer is not a success."""


def _atomic_write(path: Path, text: str) -> None:
    """Write a file in one step, so a crash never leaves half a JSON file."""
    state_io.atomic_write_text(path, text, backup=True)


def _is_blacklisted(meta: dict) -> bool:
    return (meta.get("slug") or "") in SKIP_SLUGS


def _is_old_style(meta: dict, ready_dir=None) -> bool:
    """True for pre-inkreel buffer entries (no ink handwriting renderer).

    New inkreel videos carry ``inkreel_timeline.json`` / ``inkreel_story.py``
    in their ready folder or a ``renderer == "inkreel"`` meta field. Anything
    else in the Shorts buffer is the legacy paper renderer and must not upload.
    """
    if not isinstance(meta, dict):
        return False
    if (meta.get("pipeline_type") or "") == "long":
        return False
    if meta.get("renderer") == "inkreel":
        return False
    rd = None
    if ready_dir is not None:
        rd = Path(ready_dir)
    else:
        for key in ("_ready_dir", "ready_dir"):
            if meta.get(key):
                rd = Path(meta[key])
                break
    if rd is not None and (
        (rd / "inkreel_timeline.json").exists()
        or (rd / "inkreel_story.py").exists()
    ):
        return False
    ptype = meta.get("pipeline_type")
    if ptype not in (None, "shorts"):
        return False
    return True


def _purge_old_style() -> int:
    """Remove legacy (pre-inkreel) videos from the buffer. Returns count."""
    removed = 0
    if not READY.exists():
        return 0
    for d in list(READY.iterdir()):
        if not d.is_dir() or d.name == "long":
            continue
        meta_file = d / "meta.json"
        if not meta_file.exists():
            continue
        try:
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        if not _is_old_style(meta, d):
            continue
        slug = meta.get("slug") or d.name
        for folder in (d, VIDEOS_DIR / slug if slug else None):
            if folder and Path(folder).exists() and Path(folder).is_dir():
                shutil.rmtree(folder, ignore_errors=True)
                print(f"[purge] old-style (pre-inkreel) video hata di: {Path(folder).name}")
        removed += 1
    return removed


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


def _purge_stale_story() -> int:
    """Remove buffer videos that belong to an older story.

    When the multi-part story changes, ready/ can still hold videos from the
    previous story. Those stale videos claim future upload slots and delay the
    new story, so drop them before top-up or upload.
    """
    removed = 0
    try:
        from . import story_state

        st = story_state.load_state()
        story = story_state.current_story(st)
        current_id = (story or {}).get("story_id") or (story or {}).get("id")
    except Exception:  # noqa: BLE001 - no current story means nothing to purge
        return 0
    if not current_id or not READY.exists():
        # No current story: the last story may have just finished, and its
        # final part can still be waiting in the buffer. Purging it would
        # silently drop that part. Identity/target-date rules already stop
        # stale videos from publishing as today's job.
        return 0
    for d in list(READY.iterdir()):
        if not d.is_dir() or d.name == "long":
            continue
        meta_file = d / "meta.json"
        if not meta_file.exists():
            continue
        try:
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            continue
        if meta.get("pipeline_type") == "longform":
            continue
        sid = meta.get("story_id")
        if sid in (None, "", current_id):
            continue
        if _has_upload_progress(meta):
            # Partial upload (for example pending Instagram retry) must stay.
            continue
        slug = meta.get("slug") or d.name
        for folder in (d, VIDEOS_DIR / slug if slug else None):
            if folder and Path(folder).exists() and Path(folder).is_dir():
                shutil.rmtree(folder, ignore_errors=True)
                print(f"[purge] stale-story video hata di: {Path(folder).name}")
        removed += 1
    return removed


def _rebuild_legacy_voice_parts() -> int:
    """Rebuild pending buffer parts that still use the old edge voice.

    Keeps the same slug, story part and target date, so the pending sequence
    stays unchanged. A part that cannot be rebuilt is removed so an unused
    old-voice video can never upload.
    """
    try:
        from . import language_policy

        if language_policy.engine() != "kokoro":
            return 0
        expected_voice = language_policy.voice()
    except Exception:  # noqa: BLE001
        return 0
    rebuilt = 0
    for meta in pending_videos():
        if _has_upload_progress(meta):
            # Already uploaded somewhere (e.g. pending Instagram retry): do not rebuild it.
            continue
        # Rebuild also when an older buffer part lacks exact quotes on its
        # written scenes (pre-quote-rule renderer). This moves parts 3-5 of an
        # already-scheduled story to the new inkreel renderer without touching
        # uploaded parts.
        needs_quote_rebuild = False
        try:
            folder = Path(meta.get("_ready_dir") or meta.get("ready_dir") or (READY / (meta.get("slug") or "")))
            if (folder / "script.json").is_file():
                from . import dm_pipeline
                from .shorts import director as _sd
                _sc = json.loads((folder / "script.json").read_text(encoding="utf-8"))
                for sc in dm_pipeline._scenes(_sc):
                    sid = sc.get("scene") if isinstance(sc, dict) else None
                    if sid in _sd.WRITTEN_SCENES and not (sc.get("quote") if isinstance(sc, dict) else None):
                        needs_quote_rebuild = True
                        break
        except Exception:  # noqa: BLE001
            needs_quote_rebuild = False
        needs_scene_rebuild = meta.get("render_version") != "inkreel-20261219-1"
        if (meta.get("voice_engine") == "kokoro" and meta.get("voice") == expected_voice
                and not needs_quote_rebuild and not needs_scene_rebuild):
            continue
        slug = meta.get("slug") or ""
        folder = Path(meta.get("_ready_dir") or meta.get("ready_dir") or (READY / slug))
        print(f"[voice] old-voice buffer part rebuild with Kokoro: {slug or folder.name}")
        try:
            if not (folder / "script.json").is_file():
                raise FileNotFoundError("script.json missing")
            dm_pipeline.rebuild_ready_part(folder)
            rebuilt += 1
        except Exception as exc:  # noqa: BLE001 - never keep an unused edge part
            print(f"[voice] rebuild fail ({type(exc).__name__}: {exc}); "
                  f"old edge-voice part hata diya: {slug}")
            for path in (folder, VIDEOS_DIR / slug if slug else None):
                if path and Path(path).exists() and Path(path).is_dir():
                    shutil.rmtree(path, ignore_errors=True)
    if rebuilt:
        print(f"[voice] {rebuilt} pending part(s) rebuilt with Kokoro")
    return rebuilt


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
    """True only for a confirmed remote receipt, never for gave_up."""
    posted = meta.get("posted") or {}
    return bool(posted.get(platform))


def _required_destinations(meta: dict) -> tuple[str, ...]:
    raw = meta.get("destinations")
    if isinstance(raw, list) and raw:
        return tuple(str(p) for p in raw if p in PLATFORMS)
    try:
        from . import preflight
        return tuple(preflight.configured_destinations("shorts"))
    except Exception:
        return PLATFORMS


def _all_done(meta: dict) -> bool:
    """Done only when every required destination has a confirmed receipt."""
    dests = _required_destinations(meta)
    if not dests:
        return False
    posted = meta.get("posted") or {}
    if any(posted.get(f"{p}_status") in ("unknown", "rejected", "permanent_error")
           for p in dests if not posted.get(p)):
        return False
    return all(_platform_done(meta, p) for p in dests)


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
            old = dict(entry.get("posted") or {})
            for key, value in posted.items():
                if value or key not in old:
                    old[key] = value
            entry["posted"] = old
            entry["gave_up"] = [p for p in PLATFORMS if old.get(p + "_gave_up")]
            entry["scheduled_job_id"] = meta.get("scheduled_job_id") or entry.get("scheduled_job_id")
            entry["target_date"] = meta.get("target_date") or entry.get("target_date")
            entry["generation_id"] = meta.get("generation_id") or entry.get("generation_id")
            break
    else:
        log.append({
            "title": meta.get("title"),
            "slug": slug,
            "posted": posted,
            "gave_up": [p for p in PLATFORMS if posted.get(p + "_gave_up")],
            "uploaded_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "scheduled_job_id": meta.get("scheduled_job_id"),
            "target_date": meta.get("target_date"),
            "generation_id": meta.get("generation_id"),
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
    """Buffer entries (videos with a final mp4) oldest first.

    Duplicate title/slug/concept or the same scene sequence are skipped unless
    the entry is a partial upload that still needs its missing platform retry.
    """
    out = []
    if not READY.exists():
        return out
    log = _posted_log()
    log_posted = {e.get("slug"): (e.get("posted") or {}) for e in log if isinstance(e, dict)}
    logged_slugs = {str(e.get("slug") or "") for e in log if isinstance(e, dict)}
    seen_titles = {_key(e.get("title")) for e in log if isinstance(e, dict) and e.get("title")}
    seen_slugs = {_slug_base(e.get("slug")) for e in log if isinstance(e, dict) and e.get("slug")}
    seen_concepts: set[str] = set()
    seen_sequences: set[tuple] = set()
    protected = _protected_retry_slugs()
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
            for key, value in saved.items():
                if value or key not in merged:
                    merged[key] = value
            meta["posted"] = merged
        video = Path(meta.get("video") or "")
        # ready/ copies keep the mp4; meta["video"] still points at docmachine/videos/<slug>
        if not video.exists():
            candidates = sorted(d.glob("*.mp4"))
            if candidates:
                video = candidates[0]
                meta["video"] = str(video)
        if not (video.exists() and not _is_blacklisted(meta) and not _is_old_style(meta, d)):
            continue
        slug = str(meta.get("slug") or d.name)
        title = _key(meta.get("title") or slug)
        slug_base = _slug_base(slug)
        concept = _key(meta.get("concept"))
        seq = _meta_sequence(meta, d)
        progress = _has_upload_progress(meta) or slug in logged_slugs
        duplicate = (title in seen_titles or slug_base in seen_slugs
                     or (concept and concept in seen_concepts)
                     or (seq and seq in seen_sequences))
        blocked = _is_blocked_repeat_note(meta)
        keep_blocked = slug in protected
        if (blocked and not keep_blocked) or (duplicate and not progress and not keep_blocked):
            continue
        if title:
            seen_titles.add(title)
        if slug_base:
            seen_slugs.add(slug_base)
        if concept:
            seen_concepts.add(concept)
        if seq:
            seen_sequences.add(seq)
        meta["_ready_dir"] = str(d)
        out.append(meta)
    return out


def pending_videos() -> list[dict]:
    """Videos jinme kuch upload baaki hai (ek ya dono platform)."""
    return [m for m in ready_videos() if not _all_done(m)]


def _next_for(platform: str, skip: set[str] | None = None,
              now: datetime | None = None) -> dict | None:
    """Only a video whose job identity matches today's Shorts slot."""
    skip = skip or set()
    for meta in ready_videos():
        if meta.get("slug") in skip:
            continue
        if _platform_done(meta, platform):
            continue
        if platform not in _required_destinations(meta):
            continue
        ok, _errors = job_identity.is_eligible(
            meta, pipeline="shorts", now=now, platforms=[platform])
        if ok:
            return meta
    return None


def queue_report(now: datetime | None = None) -> dict:
    """Report eligible, expired, legacy and wrong-pipeline ready items.

    Expired/legacy items are listed in ready/_QUARANTINE.json and never
    deleted. None of them can be selected for today's publish job.
    """
    now = schedule_clock.now_ist(now)
    today = now.date().isoformat()
    eligible, expired, legacy, wrong, future = [], [], [], [], []
    for meta in ready_videos():
        if _all_done(meta):
            continue
        ptype = meta.get("pipeline_type")
        errors = job_identity.validate_identity(meta) if ptype else ["missing identity"]
        if ptype != "shorts":
            (wrong if ptype else legacy).append({"slug": meta.get("slug"), "title": meta.get("title")})
            continue
        if errors:
            legacy.append({"slug": meta.get("slug"), "title": meta.get("title"), "errors": errors})
            continue
        target = str(meta.get("target_date") or "")[:10]
        if target < today:
            expired.append({"slug": meta.get("slug"), "title": meta.get("title"),
                            "target_date": target})
        elif target == today:
            eligible.append({"slug": meta.get("slug"), "title": meta.get("title")})
        else:
            future.append({"slug": meta.get("slug"), "title": meta.get("title"),
                           "target_date": target})
    report = {"expected_date_ist": today, "eligible": eligible, "expired": expired,
              "legacy": legacy, "wrong_pipeline": wrong, "future": future,
              "quarantined_count": len(expired) + len(legacy) + len(wrong)}
    if report["quarantined_count"]:
        try:
            state_io.atomic_write_json(READY / "_QUARANTINE.json", {
                "expected_date_ist": today, "expired": expired,
                "legacy": legacy, "wrong_pipeline": wrong,
                "recovery": ("Use python -m autopost.quality_migration --check/--quarantine/"
                             "--revalidate. Old items are never published as today's video."),
            })
        except OSError:
            pass
        print(f"[queue] quarantined={report['quarantined_count']} "
              f"(expired={len(expired)} legacy={len(legacy)} wrong_pipeline={len(wrong)})")
    return report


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
    default = schedule_clock.SHORTS_SLOT_IST.hour
    try:
        return int(config.get("UPLOAD_HOUR", str(default)) or default) % 24
    except ValueError:
        return default


def upload_minute() -> int:
    default = schedule_clock.SHORTS_SLOT_IST.minute
    try:
        return int(config.get("UPLOAD_MINUTE", str(default)) or default) % 60
    except ValueError:
        return default


def next_slot(now: datetime | None = None) -> datetime:
    now = schedule_clock.ensure_ist(now) if now is not None else schedule_clock.now_ist()
    days = set(upload_days())
    h, m = upload_hour(), upload_minute()
    for offset in range(8):
        day = (now + timedelta(days=offset)).date()
        if day.weekday() not in days:
            continue
        slot = datetime(day.year, day.month, day.day, h, m, tzinfo=schedule_clock.IST)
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
            meta = dm_pipeline.resume_build(vdir)
            _finish_resumed_story(vdir, meta)
            n += 1
        except Exception as exc:  # noqa: BLE001 - fail ho to agli baar phir try
            print(f"[buffer] resume fail {vdir.name}: {exc}")
    return n


def _finish_resumed_story(vdir: Path, meta: dict) -> None:
    """Record story progress for a pending Short that was resumed.

    A voice failure returns before the story part is advanced, so the resumed
    video must carry its story fields and move the story on. Otherwise the
    next build repeats the same part/topic.
    """
    try:
        from . import story_state

        script = json.loads((Path(vdir) / "script.json").read_text(encoding="utf-8"))
        st = story_state.load_state()
        story = story_state.current_story(st)
        if not isinstance(story, dict):
            return
        part = story_state.part_info(story)
        topic = str(script.get("topic") or "").strip()
        part_topic = str(part.get("topic") or "").strip()
        if not topic or topic != part_topic:
            return
        sid = story.get("story_id") or story.get("id")
        meta.update({
            "story_id": sid,
            "story_title": story.get("title"),
            "story_part": part.get("part_number"),
            "story_total_parts": part.get("total_parts"),
        })
        if (meta.get("style") or "paper9x16") == "paper9x16":
            from .shorts import director as _sd

            seq = _sd.scene_sequence(script)
            if seq:
                story.setdefault("used_scene_sequences", [])
                if seq not in story["used_scene_sequences"]:
                    story["used_scene_sequences"].append(seq)
        for folder in (Path(meta.get("ready_dir") or (READY / (meta.get("slug") or ""))), Path(vdir)):
            if folder.is_dir():
                state_io.atomic_write_json(folder / "meta.json", meta, backup=True)
        story_state.advance_part(state=st)
    except Exception as exc:  # noqa: BLE001 - story metadata is best-effort
        print(f"[buffer] resumed story update failed ({vdir.name}): {exc}")


def top_up(target: int | None = None) -> int:
    """Build videos until the buffer holds `target` unposted videos."""
    target = target or buffer_target()
    made = 0
    tries = 0
    failures: list[str] = []
    purged = _purge_old_style()
    if purged:
        print(f"[purge] {purged} old-style (pre-inkreel) video(s) hata di")
    purged_dup = _purge_repeated_buffer()
    if purged_dup:
        print(f"[purge] {purged_dup} repeated duplicate buffer video(s) hata di")
    purged_stale = _purge_stale_story()
    if purged_stale:
        print(f"[purge] {purged_stale} stale-story video(s) hata di")
    _rebuild_legacy_voice_parts()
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
    now = now or schedule_clock.now_ist()
    now = schedule_clock.ensure_ist(now)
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
    today = schedule_clock.today_ist()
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


def _configured_platforms() -> tuple[str, ...]:
    try:
        from . import preflight
        return tuple(preflight.configured_destinations("shorts"))
    except Exception:
        return PLATFORMS


def _upload_day(state: dict, today_key: str, only: tuple[str, ...] | None = None, allow_build: bool = True) -> int:
    """Publish only today's eligible Shorts job; each platform is independent."""
    _purge_repeated_buffer()
    now = datetime.fromisoformat(today_key + "T12:00:00").replace(tzinfo=schedule_clock.IST)
    if not pending_videos():
        print("[upload] buffer empty, pehle video banao")
        try:
            top_up()
        except BuildFailure as exc:
            print(f"[buffer] top-up failed: {exc}")
    try:
        privacy = config.yt_privacy()
    except ValueError as exc:
        print(f"[upload] config error (stage=upload_prepare): {exc}")
        return 2
    print(f"[upload] youtube privacy: {privacy}")
    platforms = tuple(only or _configured_platforms())
    # Aaj owed hai par koi eligible video nahi (buffer khaali tha ya saari videos
    # future dates ke liye bani hui) — tab ek video aaj ke target se banao,
    # warna run green dikhta hai par upload silently miss ho jata hai.
    if allow_build and not any(_next_for(p, now=now) for p in platforms):
        print("[upload] aaj ke liye eligible video nahi — ek video aaj ke target se bana raha hoon")
        os.environ["SHORTS_TARGET_DATE"] = today_key
        try:
            dm_pipeline.build()
        except Exception as exc:  # noqa: BLE001 - build fail ho to upload 1 return karega
            print(f"[upload] aaj-wali build fail ({type(exc).__name__}: {exc})")
        finally:
            os.environ.pop("SHORTS_TARGET_DATE", None)
    try:
        with state_io.exclusive_lock(ROOT / ".publish.lock"):
            posted_any = False
            last_slug = ""
            failed: list[str] = []
            for platform in platforms:
                meta = _next_for(platform, now=now)
                if not meta:
                    continue
                print(f"[upload] {platform}: {meta.get('title')}")
                try:
                    result = dm_pipeline.post(
                        meta, privacy, platform == "youtube", platform == "instagram")
                except Exception as exc:  # noqa: BLE001
                    print(f"[upload] {platform} crash (slug={meta.get('slug')}): "
                          f"{type(exc).__name__}: {exc}")
                    failed.append(platform)
                    continue
                if _platform_done(result, platform):
                    _record_posted(result)
                    posted_any = True
                    last_slug = meta.get("slug", last_slug)
                    print(f"[upload] {platform} confirmed: {meta.get('title')}")
                    if _all_done(result):
                        print("[upload] all required platforms confirmed, cleaning folder")
                        _remove_posted_video(result)
                    else:
                        print(f"[upload] {platform} done, other required platform pending — kept")
                else:
                    failed.append(platform)
                    print(f"[upload] {platform} not confirmed (slug={meta.get('slug')}): "
                          f"{_post_error(result)}")
            if failed:
                state["fail_day"] = today_key
                state["fail_platforms"] = failed
            else:
                state["fail_day"] = ""
                state["fail_platforms"] = []
                state["retry_attempts"] = 0
            if not posted_any:
                _save_state(state)
                return 1
            state["last_upload_day"] = today_key
            state["last_upload_slug"] = last_slug
            _save_state(state)
            return 0
    except state_io.LockBusyError as exc:
        print(f"[upload] {exc}")
        return 1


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
        if not (missing and posted):
            continue
        target = str(entry.get("target_date") or "")[:10]
        if target and target < today_key:
            continue
        if state.get("fail_day") != today_key:
            state["retry_attempts"] = 0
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
    attempts = int(state.get("retry_attempts") or 0)
    if attempts >= 3:
        print(f"[catchup] retry cap (3) reached for today, next run nahi hoga")
        return
    print(f"[catchup] retry: {', '.join(platforms)} (attempt {attempts + 1}/3)")
    state["retry_day"] = today_key
    state["retry_attempts"] = attempts + 1
    _save_state(state)
    # Retry only a pending video; never build a new one for a failed platform.
    _upload_day(state, today_key, only=platforms, allow_build=False)


def upload_now(slug: str | None = None) -> int:
    """Upload one pending video immediately, ignoring its target date.

    Manual recovery helper: use when a scheduled upload missed its slot but the
    video is already in the buffer. Records the posted receipts and updates
    state so the same video is not uploaded twice.
    """
    state = _load_state()
    _purge_blacklisted()
    _purge_old_style()
    _purge_repeated_buffer()
    _purge_stale_story()
    _rebuild_legacy_voice_parts()
    today_key = schedule_clock.today_ist().isoformat()
    privacy = config.yt_privacy()
    platforms = _configured_platforms()
    candidates = [m for m in ready_videos() if not _all_done(m)]
    if state.get("last_upload_day") == today_key:
        # One upload day is already done. Only finish a partial upload; never
        # publish a fresh video on the same day.
        candidates = [m for m in candidates if _has_upload_progress(m)]
    if slug:
        candidates = [m for m in candidates
                      if m.get("slug") == slug or slug in str(m.get("slug") or "")]
    # Prefer videos from the current story.
    try:
        from . import story_state

        st = story_state.load_state()
        story = story_state.current_story(st)
        current_id = (story or {}).get("story_id") or (story or {}).get("id")
        if current_id:
            romantic = [m for m in candidates if m.get("story_id") == current_id]
            if romantic:
                candidates = romantic
    except Exception:  # noqa: BLE001
        pass
    if not candidates:
        print("[upload-now] koi pending video nahi mila")
        return 0
    meta = candidates[0]
    print(f"[upload-now] {meta.get('title')} ({meta.get('slug')})")
    try:
        with state_io.exclusive_lock(ROOT / ".publish.lock"):
            posted_any = False
            failed: list[str] = []
            last_slug = meta.get("slug", "")
            for platform in platforms:
                if _platform_done(meta, platform):
                    continue
                if platform not in _required_destinations(meta):
                    continue
                try:
                    result = dm_pipeline.post(
                        meta, privacy, platform == "youtube", platform == "instagram")
                except Exception as exc:  # noqa: BLE001
                    print(f"[upload-now] {platform} crash: {type(exc).__name__}: {exc}")
                    failed.append(platform)
                    continue
                if _platform_done(result, platform):
                    _record_posted(result)
                    posted_any = True
                    meta = result
                    last_slug = meta.get("slug", last_slug)
                    print(f"[upload-now] {platform} confirmed")
                    if _all_done(result):
                        _remove_posted_video(result)
                else:
                    failed.append(platform)
                    print(f"[upload-now] {platform} not confirmed: {_post_error(result)}")
            if failed:
                state["fail_day"] = today_key
                state["fail_platforms"] = failed
            else:
                state["fail_day"] = ""
                state["fail_platforms"] = []
                state["retry_attempts"] = 0
            if posted_any:
                state["last_upload_day"] = today_key
                state["last_upload_slug"] = last_slug
            _save_state(state)
            return 0 if not failed else 1
    except state_io.LockBusyError as exc:
        print(f"[upload-now] {exc}")
        return 1


def _weekly_analytics() -> None:
    """Hafton me ek baar views analysis (10+ din purani videos). Fail-safe."""
    try:
        from . import analytics, lessons as channel_lessons
        state = channel_lessons.load_state()
        last = str(state.get("last_analyzed_day") or "")
        from datetime import datetime
        try:
            gap = (schedule_clock.today_ist() - datetime.strptime(last[:10], "%Y-%m-%d").date()).days if last else 99
        except Exception:  # noqa: BLE001
            gap = 99
        if gap >= 7:
            analytics.analyze()
    except Exception as exc:  # noqa: BLE001 - analysis fail ho to catchup nahi rukta
        print(f"[analytics] skip ({exc})")


def _maybe_weekly_long() -> bool:
    """Once a week long video (Wednesday IST, LONG_DAYS env clamped).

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
    """Daily Shorts work: publish only today's eligible job, then top up buffer.

    Long-form is a separate workflow with its own timeout; this function never
    builds or uploads Long-form. Missed days are reported and quarantined, not
    published late as today's content.
    """
    state = _load_state()
    _purge_blacklisted()
    _purge_old_style()
    _purge_repeated_buffer()
    _purge_stale_story()
    _rebuild_legacy_voice_parts()
    _maybe_weekly_learn(state)
    now = schedule_clock.now_ist()
    today_key = now.date().isoformat()
    owed = _owed_upload_days(state, now)
    print(f"[catchup] owed upload days: {owed or 'none'} buffer={len(pending_videos())}/{buffer_target()}")
    _weekly_analytics()
    queue_report(now)
    missed = [d for d in owed if d != today_key]
    today_is_upload_day = now.date().weekday() in upload_days()
    already = state.get("last_upload_day", "") == today_key
    if missed:
        print(f"[catchup] missed upload day(s) {missed}: expired items are quarantined, "
              "not published as today's content")
    if not today_is_upload_day or already:
        print("[catchup] no upload owed today")
        _retry_failed_today(state, today_key)
        ok = _top_up_safe()
        return 0 if ok else 1
    code = _upload_day(state, today_key)
    ok = _top_up_safe()
    return code or (0 if ok else 1)


def tick(force: bool = False) -> int:
    """Publish today's eligible Shorts job when due (or --force); no stale item."""
    _purge_stale_story()
    state = _load_state()
    now = schedule_clock.now_ist()
    today_key = now.date().isoformat()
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
        now = schedule_clock.now_ist()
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
    print(f"owed uploads: {_owed_upload_days(_load_state(), schedule_clock.now_ist()) or 'none'}")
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

    p_upload_now = sub.add_parser("upload-now", help="upload one pending buffer video now (manual recovery)")
    p_upload_now.add_argument("--slug", default="", help="optional slug to upload")
    p_upload_now.set_defaults(func=lambda a: upload_now(a.slug or None))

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
