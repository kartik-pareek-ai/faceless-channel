"""Long YouTube video: weekly build, upload, and the long-video state machine.

The long video system is its own production line: ``autopost.longform`` owns the
chapter plan, the chapter prompts, the long-form visual director, long pacing
and the landscape render spec. This module owns the build sequence, the upload
receipts and ``long_state.json``, so a lost result can never cause a second
upload of the same video.

Commands:
  python -m autopost.long_video demo     # short demo build (no upload)
  python -m autopost.long_video build    # full weekly build, no upload
  python -m autopost.long_video daily    # build + upload when the day is due
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import time
from datetime import datetime
from pathlib import Path

from . import config, research, schedule_clock, state_io, telemetry, voice
from .longform import director as long_director
from .longform import render as long_render

ROOT = config.ROOT

STUDIO = ROOT / "docmachine" / "studio"

VIDEOS = ROOT / "docmachine" / "videos"

READY = ROOT / "ready"

_win_py = ROOT / ".venv" / "Scripts" / "python.exe"

_posix_py = ROOT / ".venv" / "bin" / "python"

VENV_PY = _win_py if _win_py.exists() else (_posix_py if _posix_py.exists() else Path(sys.executable))
# Landscape size: YouTube long video standard.
LW, LH = 1920, 1080

FPS = 30

class LongStateError(RuntimeError):
    """long_state.json is corrupt, unreadable or could not be written."""

class UploadUnknownError(RuntimeError):
    """An upload intent exists and its result is not known for sure.

    This always stops a new upload of the same video. Someone must check the
    channel and reconcile the state by hand (or confirm the receipt).
    """

class LongVideoError(RuntimeError):
    """A ready long video is missing its file or has bad metadata."""


# Upload record states for state["uploads"][slug].

INTENT_PENDING = "pending"    # intent written, no receipt yet

INTENT_UPLOADED = "uploaded"  # YouTube id (receipt) is stored

INTENT_UNKNOWN = "unknown"    # upload was sent, result never stored

INTENT_PROCESSING = "processing"  # YouTube id known, processing not confirmed

INTENT_REJECTED = "rejected"      # YouTube rejected/failed after upload

_STATES = (INTENT_PENDING, INTENT_UPLOADED, INTENT_UNKNOWN,
           INTENT_PROCESSING, INTENT_REJECTED)

def _now_str() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

def _backup_path(path: Path) -> Path:
    return Path(path).with_name(Path(path).name + ".bak")

def _corrupt_hint(path: Path) -> str:
    """Say how to recover. Never restore anything automatically."""
    bak = _backup_path(path)
    if bak.exists():
        return (f" A backup exists at {bak.name}."
                " Check it, then copy it over"
                f" {Path(path).name} yourself; this run never overwrites either file.")
    return f" Restore {Path(path).name} by hand; this run will not overwrite it."

def _validate_long_state(state: object, path: Path) -> dict:
    """Check the whole state shape. A bad shape must never look like {}."""
    def bad(why: str) -> LongStateError:
        return LongStateError(
            f"long state is invalid (stage=load, file={Path(path).name}): {why}."
            + _corrupt_hint(path))

    if not isinstance(state, dict):
        raise bad("top level is not a JSON object")
    days = state.get("uploaded_days", [])
    if not isinstance(days, list) or any(not isinstance(d, str) for d in days):
        raise bad("uploaded_days must be a list of date strings")
    for day in days:
        try:
            datetime.strptime(str(day)[:10], "%Y-%m-%d")
        except ValueError as exc:
            raise bad(f"uploaded_days has a bad date {day!r}") from exc
    uploads = state.get("uploads", {})
    if not isinstance(uploads, dict):
        raise bad("uploads must be a JSON object")
    for slug, rec in uploads.items():
        if not isinstance(rec, dict):
            raise bad(f"uploads[{slug!r}] is not a JSON object")
        status = rec.get("status")
        if status not in _STATES:
            raise bad(f"uploads[{slug!r}].status={status!r} is not one of {_STATES}")
        if status in (INTENT_UPLOADED, INTENT_PROCESSING, INTENT_REJECTED)                 and not rec.get("youtube_id"):
            raise bad(f"uploads[{slug!r}] is {status} but has no youtube_id")
    last = state.get("last")
    if last is not None and not isinstance(last, dict):
        raise bad("last must be a JSON object")
    out = dict(state)
    out["uploaded_days"] = sorted({str(d)[:10] for d in days})
    out["uploads"] = uploads
    return out

def _load_long_state(path: Path) -> dict:
    """Read long_state.json, or return a fresh state when the file is absent.

    A missing file is normal (first ever long video). A file that exists but
    cannot be read or parsed raises LongStateError: silently using {} would
    forget upload history and could upload the same video again.
    """
    path = Path(path)
    if not path.exists():
        return {"uploaded_days": [], "uploads": {}}
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise LongStateError(
            f"long state read failed (stage=load, file={path.name}): {exc}") from exc
    if not raw.strip():
        raise LongStateError(
            f"long state is empty (stage=load, file={path.name})." + _corrupt_hint(path))
    try:
        state = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise LongStateError(
            f"long state is not valid JSON (stage=load, file={path.name}): {exc}."
            + _corrupt_hint(path)) from exc
    return _validate_long_state(state, path)

def _atomic_write_json(path: Path, data: dict) -> None:
    """Write JSON so a crash never leaves a half-written file.

    Temp file in the same folder -> flush + fsync -> keep a .bak copy of the
    old file -> atomic replace. On any failure the temp file is removed and
    the old file stays as it was.
    """
    path = Path(path)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(tmp, "w", encoding="utf-8") as fh:
            fh.write(json.dumps(data, indent=2, ensure_ascii=False))
            fh.flush()
            os.fsync(fh.fileno())
        if path.is_file():
            try:
                shutil.copy2(path, _backup_path(path))
            except OSError:
                pass  # backup is a bonus, never a reason to fail
        os.replace(tmp, path)
    except OSError as exc:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass
        raise LongStateError(
            f"long state write failed (stage=save, file={path.name}): {exc}") from exc

def _save_long_state(path: Path, state: dict) -> None:
    """Validate and atomically write long_state.json.

    Fail ho to run ko fail dikhao: state na likhne par agle hafte wahi long
    video dobara upload ho sakti hai (duplicate).
    """
    _atomic_write_json(Path(path), _validate_long_state(state, Path(path)))

def build_demo(upload: bool = False) -> dict:
    """Chhota demo: 4 scenes, voice + video, (upload=False to sirf file)."""
    script = {**DEMO_SCRIPT, **_voice_meta()}
    slug = "demo-long-" + time.strftime("%Y%m%d-%H%M%S")
    vdir = VIDEOS / slug
    vdir.mkdir(parents=True, exist_ok=True)
    (vdir / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
    voice_long(vdir)
    out = build_mp4(vdir, out_name="demo-long.mp4")
    result = {"slug": slug, "video": str(out), "title": script["title"]}
    if upload:
        from . import youtube
        vid = youtube.upload(out, script["title"],
                             script["hook"] + "\n\nMade with free tools.",
                             script["tags"], privacy=config.yt_privacy())
        result["youtube_id"] = vid
        print(f"[long] demo uploaded: {vid}")
    return result

def _record(timings, stage: str, status: str, seconds: float,
            error: object | None = None) -> None:
    """Record a stage. Timing must never hide a real build or upload failure."""
    try:
        timings.record(stage, status, seconds, error=error)
    except Exception as exc:  # noqa: BLE001
        print(f"[timing] could not record {stage}: {type(exc).__name__}")

def _write_timings(path: Path, timings) -> None:
    """Best-effort timing file, so a failed run still shows which stage died."""
    try:
        data = timings.as_dict()
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps(data, indent=2), encoding="utf-8")
    except Exception as exc:  # noqa: BLE001
        print(f"[timing] could not write {Path(path).name}: {type(exc).__name__}")

def build_weekly_long() -> dict | None:
    """Asli weekly long: topic -> script -> voice -> 16:9 mp4 -> ready/long/.

    Upload nahi karta. Return meta with a ``timings`` dict for every stage.
    """
    timings = telemetry.PipelineTimings()
    try:
        with timings.stage("long_topic_selection"):
            topic = research.pick_long_topic()
        print(f"[long] topic (long pool): {topic}")
        # Research runs before the script. A failure is recorded; in strict
        # mode (RESEARCH_STRICT=1) it stops the build instead of fabricating.
        started = time.perf_counter()
        notes = ""
        brief = None
        try:
            from .research_engine import ResearchError, gather_research
            from .research_engine.brief import brief_text as _brief_text

            brief = gather_research(topic, "long")
            if brief.status == "failed":
                raise ResearchError("research gave no usable evidence", brief)
            _record(timings, "long_research", "ok", time.perf_counter() - started)
            notes = _brief_text(brief)
        except Exception as exc:  # noqa: BLE001
            from .research_engine.config import load as _load_research

            _record(timings, "long_research", "failed",
                    time.perf_counter() - started, error=exc)
            if _load_research().strict:
                raise
            print(f"[long] research fail ({type(exc).__name__}), aage badh rahe hain")
        _ckpt = VIDEOS / "long-checkpoint" / "current.json"
        _ckpt.parent.mkdir(parents=True, exist_ok=True)
        with timings.stage("long_script_generation"):
            script = build_long_script(topic, notes=notes, checkpoint_path=_ckpt)
        if brief is not None:
            script["research"] = brief.to_dict()
        with timings.stage("long_visual_director"):
            script = _direct_long_visuals(script, topic)
            script = _ensure_long_draw_scenes(script, topic)
            # Final guard before script.json: no visual stage may change a
            # chapter's opening or closing card.
            script["chapters"] = long_director.apply_chapter_boundaries(
                script.get("chapters") or [], topic)
        slug = _slug(script["title"]) + "-" + time.strftime("%Y%m%d-%H%M%S")
        vdir = VIDEOS / slug
        vdir.mkdir(parents=True, exist_ok=True)
        (vdir / "script.json").write_text(
            json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
        with timings.stage("long_voice_generation"):
            voice_long(vdir)
        with timings.stage("long_render"):
            out = build_mp4(vdir, out_name=f"{slug}.mp4")
        with timings.stage("long_packaging"):
            from .language_policy import violations_in as _lp_violations
            _lp_bad = _lp_violations(script)
            if _lp_bad:
                raise ValueError(f"generated content is not English-only: {_lp_bad[0][0]}: {_lp_bad[0][1]!r}")
        # Quality evaluation failure is an explicit failed build, not a warning.
        try:
            from .quality_engine import evaluate_video as _q_eval
            from .quality_engine.evaluator import begin_quality_build as _q_begin, record_quality_failure
            _q_begin(vdir)  # fresh generation token; stale report removed
            _q_eval(vdir, fmt="longform", video=out)
        except Exception as _qexc:  # noqa: BLE001
            try:
                record_quality_failure(vdir, _qexc, "longform")
            except Exception:
                pass
            print(f"[quality] report failed ({type(_qexc).__name__}): {_qexc}")
            raise RuntimeError(
                f"quality evaluation failed; long build is not publishable: "
                f"{type(_qexc).__name__}: {_qexc}") from _qexc
        with timings.stage("long_ready_copy"):
            dest = READY / "long" / slug
            dest.mkdir(parents=True, exist_ok=True)
            shutil.copy(out, dest / out.name)
            _qrep = vdir / "quality_report.json"
            _qidentity = vdir / "quality_identity.json"
            _qgen = vdir / ".quality_generation"
            if _qrep.is_file():
                shutil.copy(_qrep, dest / "quality_report.json")
            if _qidentity.is_file():
                shutil.copy(_qidentity, dest / "quality_identity.json")
            if _qgen.is_file():
                shutil.copy(_qgen, dest / ".quality_generation")
        # Checkpoint served its purpose; a finished build leaves nothing
        # behind that a later, different-topic run could resume from.
        try:
            _ckpt.unlink(missing_ok=True)
        except OSError:
            pass
        # Timings go in after the copy stage closes, so they include it.
        meta = {
            "topic": topic, "slug": slug, "title": script["title"],
            "hook": script["hook"], "tags": script["tags"],
            "video": str(out), "style": "paper16x9",
            "created": time.strftime("%Y-%m-%d %H:%M:%S"),
            "posted": {},
            "ready_dir": str(dest),
            "timings": timings.as_dict(),
        }
        from . import job_identity
        target = schedule_clock.next_long_target_date()
        job_identity.apply_identity(meta, pipeline="longform", target_date=target,
                                    destinations=["youtube"], video=out, vdir=vdir)
        state_io.atomic_write_json(dest / "meta.json", meta, backup=True)
    except BaseException:
        _write_timings(VIDEOS / "long-build-timings.json", timings)
        raise
    print(f"[long] ready -> {dest}")
    return meta

def _ready_base(meta: dict, ready_dir=None) -> Path:
    """The ready folder for this video. Saved absolute paths may be stale."""
    base = Path(ready_dir) if ready_dir else None
    if base is None or not base.exists():
        base = Path(meta.get("ready_dir") or ".")
    if not base.exists():
        base = Path(meta.get("video") or ".").parent
    return base

def _ready_video(meta: dict, base: Path, slug: str) -> Path:
    """Find the mp4 inside the ready folder. No file means no upload."""
    video = base / f"{slug}.mp4"
    if video.is_file():
        return video
    cand = sorted(base.glob("*.mp4")) if base.exists() else []
    if len(cand) == 1:
        return cand[0]
    why = "no .mp4 in the folder" if not cand else f"{len(cand)} .mp4 files, cannot tell which one"
    raise LongVideoError(
        f"long video file missing (stage=upload_preparation, slug={slug}, "
        f"folder={base.name}): {why}. Nothing was uploaded and the folder was kept.")

def _write_receipt(base: Path, receipt: dict) -> None:
    """Write the YouTube id receipt; never overwrite a different receipt."""
    target = Path(base) / "upload_receipt.json"
    existing = None
    try:
        existing = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        existing = None
    if isinstance(existing, dict) and existing.get("youtube_id")             and str(existing.get("youtube_id")) != str(receipt.get("youtube_id")):
        raise LongStateError(
            "refusing to overwrite a different upload receipt in "
            f"{Path(base).name}: existing={existing.get('youtube_id')} new={receipt.get('youtube_id')}")
    try:
        state_io.atomic_write_json(target, receipt, backup=True)
    except OSError as exc:
        raise LongStateError(f"could not write upload receipt: {exc}") from exc

def _read_receipt(ready_dir) -> dict | None:
    if not ready_dir:
        return None
    path = Path(ready_dir) / "upload_receipt.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if isinstance(data, dict) and data.get("youtube_id"):
        return data
    return None

def _video_duration_for(video) -> float | None:
    if not video:
        return None
    try:
        from . import render_engine
        info = render_engine.probe_media(Path(video))
        if info and float(info.get("duration") or 0) > 0:
            return float(info["duration"])
    except Exception:
        return None
    return None


def _lookup_strong_upload(title: str, day: str = "", video=None,
                          privacy: str | None = None) -> str | None:
    """Strong metadata match: exact title + day + duration (+ privacy)."""
    from . import youtube
    if not title or not day:
        return None
    duration = _video_duration_for(video)
    if duration is None:
        return None
    try:
        return youtube.find_uploaded_match(
            title, day=day, duration_seconds=duration, privacy=privacy)
    except Exception:
        return None


def _lookup_recent_upload(title: str, day: str = "") -> str | None:
    """Read-only hint: an upload with this exact title and this day.

    A title without a day is not enough, and a title match alone is never
    treated as proof; callers record it for manual review.
    """
    from . import youtube
    if not title or not day:
        return None
    return youtube.find_recent_upload(title, day=day)


def _apply_upload(state: dict, rec: dict, timings=None) -> None:
    """Mark one upload in the state: day, last id and (if known) timings."""
    day = str(rec.get("day") or datetime.now().date().isoformat())[:10]
    days = sorted({str(d)[:10] for d in (state.get("uploaded_days") or [])} | {day})
    state["uploaded_days"] = days
    last = {"day": day, "youtube_id": rec.get("youtube_id"), "title": rec.get("title")}
    if timings is not None:
        try:
            last["timings"] = timings.as_dict()
        except Exception as exc:  # noqa: BLE001 - timing must not hide the upload
            print(f"[timing] could not build timings dict: {type(exc).__name__}")
    state["last"] = last

def _clean_ready(base: Path, slug: str) -> None:
    """Remove the ready copy and the source folder. Only after the receipt is saved."""
    try:
        shutil.rmtree(base, ignore_errors=True)
    except Exception:  # noqa: BLE001
        pass
    # source vdir (voice wavs + script + frames) bhi hatao - warna
    # docmachine/videos cache har hafte GB jama karta jaata
    try:
        shutil.rmtree(VIDEOS / slug, ignore_errors=True)
    except Exception:  # noqa: BLE001
        pass

def _write_meta_timings(base: Path, timings) -> None:
    """Best-effort: put the final timings into the ready meta.json."""
    path = Path(base) / "meta.json"
    try:
        meta = json.loads(path.read_text(encoding="utf-8"))
        meta["timings"] = timings.as_dict()
        _atomic_write_json(path, meta)
    except Exception as exc:  # noqa: BLE001
        print(f"[timing] could not save timings to meta.json: {type(exc).__name__}")

def _reconcile_intents(state: dict, state_file: Path) -> tuple[set[str], list[dict]]:
    """Resolve old upload intents. Return (blocked slugs, reconciled results).

    A receipt (in the state or in the ready folder) proves the upload. A
    read-only lookup of our own recent uploads can also prove it. Nothing
    found means "unknown": never upload that video again automatically.
    """
    blocked: set[str] = set()
    resolved: list[dict] = []
    pending_clean: list[tuple[Path, str]] = []
    records = state.get("uploads") or {}
    changed = False
    for slug, rec in list(records.items()):
        if not isinstance(rec, dict):
            blocked.add(str(slug))
            continue
        status = rec.get("status")
        if status == INTENT_UPLOADED and rec.get("youtube_id"):
            _apply_upload(state, rec)
            changed = True
            continue
        if status == INTENT_PROCESSING and rec.get("youtube_id"):
            from . import youtube
            vid_p = str(rec["youtube_id"])
            try:
                vr = youtube.verify_publication(vid_p, expected_privacy=config.yt_privacy())
            except youtube.YouTubePublicationError as exc:
                rec.update({"status": INTENT_REJECTED, "error": str(exc)[:300]})
                blocked.add(str(slug))
                changed = True
                continue
            except Exception as exc:  # noqa: BLE001
                print(f"[long] verify failed for {slug} ({type(exc).__name__}); still processing")
                blocked.add(str(slug))
                continue
            if str(getattr(vr, "status", "confirmed")) == "confirmed":
                rec.update({"status": INTENT_UPLOADED, "youtube_id": vid_p,
                            "receipt_at": rec.get("receipt_at") or _now_str()})
                rec.pop("error", None)
                _apply_upload(state, rec)
                changed = True
                resolved.append({"youtube_id": vid_p, "title": rec.get("title"),
                                 "reconciled": True})
                if rec.get("ready_dir"):
                    pending_clean.append((Path(rec["ready_dir"]), str(slug)))
            else:
                blocked.add(str(slug))
            continue
        if status == INTENT_REJECTED:
            blocked.add(str(slug))
            continue
        if status not in (INTENT_PENDING, INTENT_UNKNOWN):
            continue
        receipt = _read_receipt(rec.get("ready_dir")) or {}
        vid = str(receipt.get("youtube_id") or "")
        if vid:
            # A local receipt is proof: our own run wrote it after YouTube
            # accepted the video. It is safe to clean up after the state save.
            rec.update({"status": INTENT_UPLOADED, "youtube_id": vid,
                        "receipt_at": receipt.get("receipt_at") or _now_str(),
                        "reconciled": True, "reconciled_by": "receipt"})
            if not rec.get("day") and receipt.get("day"):
                rec["day"] = str(receipt["day"])[:10]
            rec.pop("error", None)
            _apply_upload(state, rec)
            changed = True
            print(f"[long] reconciled {slug} with {vid} (receipt, no new upload)")
            resolved.append({"youtube_id": vid, "title": rec.get("title"),
                             "reconciled": True})
            if rec.get("ready_dir"):
                pending_clean.append((Path(rec["ready_dir"]), str(slug)))
            continue
        # A matching title is not proof: the same title can exist from an
        # older run. Record the candidate for a person and keep every file.
        try:
            match = _lookup_recent_upload(str(rec.get("title") or ""),
                                          str(rec.get("day") or ""))
        except Exception as exc:  # noqa: BLE001
            print(f"[long] upload lookup failed for {slug} "
                  f"({type(exc).__name__}); manual reconciliation needed")
            match = None
        strong = None
        try:
            base_dir = Path(rec["ready_dir"]) if rec.get("ready_dir") else None
            video = _ready_video_or_none(base_dir, str(slug)) if base_dir else None
            strong = _lookup_strong_upload(
                str(rec.get("title") or ""), str(rec.get("day") or ""), video=video)
        except Exception:  # noqa: BLE001
            strong = None
        if strong:
            rec.update({"status": INTENT_UPLOADED, "youtube_id": str(strong),
                        "reconciled": True, "reconciled_by": "metadata_match"})
            rec.pop("error", None)
            rec.pop("title_match", None)
            _apply_upload(state, rec)
            changed = True
            resolved.append({"youtube_id": str(strong), "title": rec.get("title"),
                             "reconciled": True})
            if rec.get("ready_dir"):
                pending_clean.append((Path(rec["ready_dir"]), str(slug)))
            print(f"[long] reconciled {slug} with {strong} (title+day+duration match)")
            continue
        rec["status"] = INTENT_UNKNOWN
        blocked.add(str(slug))
        changed = True
        if match:
            rec["title_match"] = str(match)
            print(f"[long] {slug} has a same-day upload with this title ({match}); "
                  "a title match is not proof, so the ready files are kept and "
                  "a person must set the state")
        else:
            print(f"[long] {slug} upload result unknown; it needs manual reconciliation")
    # Save first, delete second: if the save fails, every receipt and mp4 stays.
    if changed:
        _save_long_state(state_file, state)
    for base, slug in pending_clean:
        _clean_ready(base, slug)
    return blocked, resolved

def _assert_quality_gate(base, slug) -> None:
    """Run the Phase 7 publishing gate against the ready folder.

    The gate is fail-closed and on by default: an unset or empty
    QUALITY_GATE keeps it on, and only explicit 0/false/no/off turns it
    off. An invalid value raises QualityGateError. When the gate is on,
    the ready-folder report must be structurally valid and bound to this
    profile, slug and exact file fingerprint; anything else blocks before
    any intent is written. Report files are read as-is; nothing is
    rewritten.
    """
    from .quality_engine.evaluator import artifact_fingerprint, read_generation
    from .quality_engine.gate import QualityGateError, check_report_file
    from .quality_engine.profiles import gate_enabled

    video = _ready_video_or_none(base, slug)
    if video is None:
        if gate_enabled():
            raise QualityGateError(
                "quality gate is on but the ready video file was not found")
        return
    try:
        fp = artifact_fingerprint(video)
    except OSError as exc:
        if gate_enabled():
            raise QualityGateError(
                f"could not fingerprint the file being published: {exc}") from exc
        return
    _gen = read_generation(Path(base))
    check_report_file(Path(base) / "quality_report.json",
                      expected_profile="longform",
                      expected_video_id=str(slug),
                      expected_fingerprint=fp,
                      expected_generation=_gen if _gen is not None else "<missing>")


def _ready_video_or_none(base, slug):
    """The ready mp4 for ``slug`` if it exists, else None (gate identity)."""
    base = Path(base)
    cand = base / f"{slug}.mp4"
    if cand.is_file():
        return cand
    found = sorted(base.glob("*.mp4")) if base.exists() else []
    return found[0] if len(found) == 1 else None


def _verify_long_id(video_id: str, privacy: str) -> tuple[str, str]:
    from . import youtube
    try:
        vr = youtube.verify_publication(str(video_id), expected_privacy=privacy)
    except youtube.YouTubePublicationError as exc:
        return "rejected", str(exc)
    except Exception as exc:  # noqa: BLE001
        return "processing", f"verification pending: {type(exc).__name__}: {exc}"[:200]
    return str(getattr(vr, "status", "confirmed")), ""


def _upload_long_meta(meta: dict, state_file=None, ready_dir: Path | None = None,
                      state: dict | None = None, timings=None) -> dict:
    """Upload one ready long video at most once, and only after confirmation.

    Order: validate gate/files -> write intent -> upload -> save id/receipt ->
    verify processing/publication -> mark uploaded -> clean files. A rejected
    or unknown outcome keeps every file and never allows a blind second upload.
    """
    from . import youtube
    state_file = state_path_resolved(state_file)
    base = _ready_base(meta, ready_dir)
    slug = str(meta.get("slug") or base.name).strip()
    title = str(meta.get("title") or "").strip()
    if not slug:
        raise LongVideoError(
            f"long meta has no slug (stage=upload_preparation, file={base / 'meta.json'})")
    if not title:
        raise LongVideoError(
            f"long meta has no title (stage=upload_preparation, slug={slug})")
    timings = timings or telemetry.PipelineTimings()
    build_timings = meta.get("timings")
    if isinstance(build_timings, dict):
        timings.stages.update({k: dict(v) for k, v in build_timings.items()
                               if k != "total" and isinstance(v, dict)})
    if state is None:
        state = _load_long_state(state_file)
    rec = (state.get("uploads") or {}).get(slug)
    privacy = config.yt_privacy()

    if rec and rec.get("status") == INTENT_UPLOADED and rec.get("youtube_id"):
        _apply_upload(state, rec, timings)
        _save_long_state(state_file, state)
        _write_meta_timings(base, timings)
        print(f"[long] already uploaded: {rec['youtube_id']} (no second upload)")
        _clean_ready(base, slug)
        return {"youtube_id": rec["youtube_id"], "title": title, "reconciled": True}

    receipt = _read_receipt(base)
    if receipt and receipt.get("youtube_id"):
        vid = str(receipt["youtube_id"])
        if str(receipt.get("status") or "confirmed") == "processing":
            vstatus, why = _verify_long_id(vid, privacy)
            if vstatus == "rejected":
                record = dict(rec) if isinstance(rec, dict) else {}
                record.update({"slug": slug, "title": title, "youtube_id": vid,
                               "status": INTENT_REJECTED, "error": why[:300]})
                state.setdefault("uploads", {})[slug] = record
                _save_long_state(state_file, state)
                raise LongVideoError(f"long video {slug} was rejected by YouTube: {why}")
            if vstatus != "confirmed":
                raise UploadUnknownError(
                    f"long video {slug} is still processing on YouTube ({why}); try again later")
        record = dict(rec) if isinstance(rec, dict) else {}
        record.update({"slug": slug, "title": title, "status": INTENT_UPLOADED,
                       "youtube_id": vid,
                       "receipt_at": receipt.get("receipt_at") or _now_str(),
                       "reconciled": True, "reconciled_by": "receipt"})
        if not record.get("day") and receipt.get("day"):
            record["day"] = str(receipt["day"])[:10]
        record.pop("error", None)
        record.setdefault("ready_dir", str(base))
        state.setdefault("uploads", {})[slug] = record
        _apply_upload(state, record, timings)
        _save_long_state(state_file, state)
        _write_meta_timings(base, timings)
        print(f"[long] receipt found for {slug}: {vid} (no new upload)")
        _clean_ready(base, slug)
        return {"youtube_id": vid, "title": title, "reconciled": True}

    if rec and rec.get("status") == INTENT_PROCESSING and rec.get("youtube_id"):
        vid = str(rec["youtube_id"])
        vstatus, why = _verify_long_id(vid, privacy)
        if vstatus == "confirmed":
            rec.update({"status": INTENT_UPLOADED, "receipt_at": rec.get("receipt_at") or _now_str()})
            rec.pop("error", None)
            state["uploads"][slug] = rec
            _apply_upload(state, rec, timings)
            _save_long_state(state_file, state)
            _write_receipt(base, {"slug": slug, "youtube_id": vid, "title": title,
                                  "day": rec.get("day"), "receipt_at": rec["receipt_at"],
                                  "status": "confirmed"})
            _clean_ready(base, slug)
            return {"youtube_id": vid, "title": title, "reconciled": True}
        if vstatus == "rejected":
            rec.update({"status": INTENT_REJECTED, "error": why[:300]})
            state["uploads"][slug] = rec
            _save_long_state(state_file, state)
            raise LongVideoError(f"long video {slug} was rejected by YouTube: {why}")
        raise UploadUnknownError(
            f"long video {slug} publication is still processing on YouTube ({why})")

    if rec and rec.get("status") == INTENT_REJECTED:
        raise LongVideoError(
            f"long video {slug} was rejected by YouTube and needs manual action; "
            "no new upload will be sent")

    if rec and rec.get("status") in (INTENT_PENDING, INTENT_UNKNOWN):
        if rec.get("youtube_id"):
            rec_pending_id = str(rec["youtube_id"])
            vstatus, why = _verify_long_id(rec_pending_id, privacy)
            if vstatus == "confirmed":
                rec.update({"status": INTENT_UPLOADED, "youtube_id": rec_pending_id})
                state["uploads"][slug] = rec
                _apply_upload(state, rec, timings)
                _save_long_state(state_file, state)
                _write_receipt(base, {"slug": slug, "youtube_id": rec_pending_id,
                                      "title": title, "day": rec.get("day"),
                                      "receipt_at": _now_str(), "status": "confirmed"})
                _clean_ready(base, slug)
                return {"youtube_id": rec_pending_id, "title": title, "reconciled": True}
            raise UploadUnknownError(
                f"long video {slug} has an unresolved upload intent "
                f"(status={rec.get('status')}); verification: {why}")
        video_path = None
        try:
            video_path = _ready_video_or_none(base, slug)
        except Exception:
            video_path = None
        match = None
        try:
            match = _lookup_strong_upload(
                title, str(rec.get("day") or ""), video=video_path, privacy=privacy)
        except Exception as exc:  # noqa: BLE001
            print(f"[long] upload lookup failed for {slug} ({type(exc).__name__}); "
                  "manual reconciliation needed")
        if match:
            rec.update({"status": INTENT_UPLOADED, "youtube_id": str(match),
                        "reconciled": True, "reconciled_by": "metadata_match"})
            rec.pop("error", None)
            state["uploads"][slug] = rec
            _apply_upload(state, rec, timings)
            _save_long_state(state_file, state)
            _write_receipt(base, {"slug": slug, "youtube_id": str(match),
                                  "title": title, "day": rec.get("day"),
                                  "receipt_at": _now_str(), "status": "confirmed"})
            _clean_ready(base, slug)
            return {"youtube_id": str(match), "title": title, "reconciled": True}
        raise UploadUnknownError(
            f"long video {slug} has an unresolved upload intent "
            f"(status={rec.get('status')}). No new upload. Check the channel and the "
            f"receipt, then set uploads[{slug}].status to uploaded in {state_file.name}.")

    _assert_quality_gate(base, slug)
    video = _ready_video(meta, base, slug)
    now = datetime.now()
    _assert_quality_gate(base, slug)
    video = _ready_video(meta, base, slug)
    now = datetime.now()
    target_day = str(meta.get("target_date") or now.date().isoformat())[:10]
    intent = {"slug": slug, "title": title, "video": str(video),
              "ready_dir": str(base), "status": INTENT_PENDING,
              "day": target_day, "intent_at": _now_str(),
              "video_id": meta.get("video_id") or slug,
              "generation_id": meta.get("generation_id"),
              "scheduled_job_id": meta.get("scheduled_job_id"),
              "youtube_id": None}
    state.setdefault("uploads", {})[slug] = intent
    _save_long_state(state_file, state)

    started = time.perf_counter()
    try:
        result = youtube.upload(
            video, title, (meta.get("hook") or "") + "\n\nMade with free tools.",
            meta.get("tags") or [], privacy=privacy)
    except youtube.YouTubePublicationError as exc:
        _record(timings, "long_upload", "failed", time.perf_counter() - started, error=exc)
        got = getattr(exc, "video_id", None)
        intent.update({"status": INTENT_REJECTED if got else INTENT_UNKNOWN,
                       "youtube_id": str(got) if got else None,
                       "error": f"{type(exc).__name__}: {exc}"[:300]})
        state["uploads"][slug] = intent
        if got:
            try:
                _write_receipt(base, {"slug": slug, "youtube_id": str(got), "title": title,
                                      "day": target_day, "receipt_at": _now_str(),
                                      "status": "rejected"})
            except LongStateError as rec_exc:
                print(f"[long] could not write rejected receipt: {rec_exc}")
        try:
            _save_long_state(state_file, state)
        except LongStateError as save_exc:
            print(f"[long] could not store rejected upload: {save_exc}")
        raise
    except BaseException as exc:
        _record(timings, "long_upload", "failed", time.perf_counter() - started, error=exc)
        intent.update({"status": INTENT_UNKNOWN,
                       "error": f"{type(exc).__name__}: {exc}"[:300]})
        state["uploads"][slug] = intent
        try:
            _save_long_state(state_file, state)
        except LongStateError as save_exc:
            print(f"[long] could not store the unknown upload: {save_exc}")
        print(f"[long] upload result unknown for {slug} ({type(exc).__name__}); "
              "next run will not re-upload it without a receipt")
        raise
    vid = str(getattr(result, "video_id", result))
    rstatus = str(getattr(result, "status", "confirmed"))
    receipt_status = "confirmed" if rstatus == "confirmed" else "processing"
    receipt = {"slug": slug, "youtube_id": vid, "title": title,
               "day": target_day, "receipt_at": _now_str(), "status": receipt_status}
    if rstatus != "confirmed":
        _record(timings, "long_upload", "pending", time.perf_counter() - started)
        intent.update({"status": INTENT_PROCESSING, "youtube_id": vid,
                       "receipt_at": receipt["receipt_at"]})
        intent.pop("error", None)
        state["uploads"][slug] = intent
        try:
            _save_long_state(state_file, state)
            _write_receipt(base, receipt)
        except LongStateError as save_exc:
            print(f"[long] could not store processing state: {save_exc}")
        print(f"[long] upload accepted; processing pending for {vid} (files kept)")
        return {"youtube_id": vid, "title": title, "status": "processing"}
    _record(timings, "long_upload", "ok", time.perf_counter() - started)
    intent.update({"status": INTENT_UPLOADED, "youtube_id": vid,
                   "receipt_at": receipt["receipt_at"]})
    intent.pop("error", None)
    state["uploads"][slug] = intent
    _apply_upload(state, intent, timings)
    try:
        _save_long_state(state_file, state)
    except LongStateError:
        _write_receipt(base, receipt)
        _write_meta_timings(base, timings)
        print("[long] uploaded, but the state write failed; receipt kept in the ready folder")
        raise
    _write_receipt(base, receipt)
    _write_meta_timings(base, timings)
    print(f"[long] uploaded and confirmed: {vid}")
    _clean_ready(base, slug)
    return {"youtube_id": vid, "title": title}


def state_path_resolved(state_file=None):
    return Path(state_file) if state_file else (ROOT / "long_state.json")

def _pending_ready_longs() -> list[Path]:
    """ready/long/ me bane par abhi tak upload na hue long videos."""
    base = READY / "long"
    if not base.exists():
        return []
    return sorted(base.glob("*/meta.json"))

def _now_ist():
    return schedule_clock.now_ist()


def _log_skipped_long(entries: list[dict]) -> None:
    """Write a visible, non-destructive skip report for uneligible ready longs."""
    if not entries:
        return
    base = READY / "long"
    try:
        state_io.atomic_write_json(base / "_SKIPPED.json",
                                   {"checked_at": _now_str(), "skipped": entries},
                                   backup=True)
    except OSError as exc:
        print(f"[long] could not write skip report: {exc}")


def publish_ready_long(state_path: Path | None = None) -> dict | None:
    """Publish only eligible ready long-form videos for today's IST slot.

    Runs on Wednesday 17:00 IST only. Never builds a video. Every video must
    carry a valid identity whose target_date is today and whose job id is
    long-YYYY-MM-DD. Any other ready folder stays on disk and is reported.
    """
    from . import job_identity
    state_file = state_path_resolved(state_path)
    state = _load_long_state(state_file)
    blocked, resolved = _reconcile_intents(state, state_file)
    now = _now_ist()
    today = schedule_clock.today_ist(now)
    skipped: list[dict] = []
    if schedule_clock.cron_matches_ist(today, schedule_clock.LONG_WEEKDAY) is False:
        for meta_path in _pending_ready_longs():
            skipped.append({"slug": meta_path.parent.name,
                            "reason": f"today is {today.isoformat()}, not Wednesday"})
        _log_skipped_long(skipped)
        if resolved:
            return resolved[-1]
        print("[long] not Wednesday IST; no long publish")
        return None
    published = None
    for meta_path in _pending_ready_longs():
        slug = meta_path.parent.name
        if slug in blocked:
            print(f"[long] {slug} has an unresolved upload intent; manual reconciliation needed")
            skipped.append({"slug": slug, "reason": "unresolved upload intent"})
            continue
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            print(f"[long] ready meta unreadable ({slug}): {type(exc).__name__}; kept for review")
            skipped.append({"slug": slug, "reason": "ready meta unreadable"})
            continue
        ok, errors = job_identity.is_eligible(
            meta, pipeline="longform", now=now, platforms=["youtube"])
        if not ok:
            reason = "; ".join(errors)
            print(f"[long] {slug} not eligible for {today.isoformat()}: {reason}; files kept")
            skipped.append({"slug": slug, "reason": reason})
            continue
        try:
            res = _upload_long_meta(meta, state_file, ready_dir=meta_path.parent, state=state)
            print(f"[long] published ready video: {res.get('youtube_id')} ({slug})")
            published = res
            break
        except UploadUnknownError as exc:
            print(f"[long] {exc}")
            blocked.add(slug)
            skipped.append({"slug": slug, "reason": str(exc)[:200]})
        except LongVideoError as exc:
            print(f"[long] pending {slug} blocked: {exc}")
            skipped.append({"slug": slug, "reason": str(exc)[:200]})
        except Exception as exc:  # noqa: BLE001
            print(f"[long] pending ready upload fail ({slug}): {exc}")
            skipped.append({"slug": slug, "reason": f"{type(exc).__name__}: {exc}"[:200]})
    _log_skipped_long(skipped)
    if published is not None:
        return published
    if resolved:
        return resolved[-1]
    return None


def build_ready_long(state_path: Path | None = None) -> dict | None:
    """Build one long-form video for the next Wednesday; never upload it.

    Allowed on Tuesday IST only. The build is expensive, so an existing
    ready long-form or an existing upload for this week blocks a new build.
    """
    state_file = state_path_resolved(state_path)
    state = _load_long_state(state_file)
    _reconcile_intents(state, state_file)
    now = _now_ist()
    today = schedule_clock.today_ist(now)
    if today.weekday() != 1:
        print(f"[long] build skipped: today {today.isoformat()} is not Tuesday IST")
        return None
    if _pending_ready_longs():
        print("[long] build skipped: a ready long-form video already exists")
        return None
    monday = today - __import__("datetime").timedelta(days=today.weekday())
    hist = []
    for raw in (state.get("uploaded_days") or []):
        try:
            hist.append(datetime.strptime(str(raw)[:10], "%Y-%m-%d").date())
        except ValueError:
            continue
    if any(monday <= d <= today + __import__("datetime").timedelta(days=2) for d in hist):
        print("[long] build skipped: this week already has a long-form upload")
        return None
    print("[long] Tuesday IST: building long-form for Wednesday...")
    meta = build_weekly_long()
    if not meta or meta.get("pending"):
        return None
    return meta


def maybe_long(state_path: Path | None = None,
               build: bool = False) -> dict | None:
    """Compatibility entry point: publish today's long-form, never build by default.

    Kept because older callers and tests use maybe_long(). New workflows use
    publish_ready_long() on Wednesday and build_ready_long() on Tuesday.
    """
    if build:
        return build_ready_long(state_path)
    return publish_ready_long(state_path)


# ------------------------------------------------------------------ wrappers
# Kept as module names: the scheduler, older scripts and the tests call them.
# All of these stay above main()/__main__: when this file runs as a script,
# __main__ executes main() and the names below it are never defined.
build_long_script = long_director.build_script
_direct_long_visuals = long_director.direct_visuals
_ensure_long_draw_scenes = long_director.ensure_draw_scenes
_voice_meta = long_director.voice_meta
_long_days = long_director.long_days
_slug = long_director.slug
_hindi_mode = config.hindi_mode
DEMO_SCRIPT = long_director.DEMO_SCRIPT


def voice_long(vdir: Path) -> None:
    """Long videos use the same shared scene voiceover as the Shorts."""
    voice.speak_scenes(Path(vdir))


def build_mp4(vdir: Path, out_name: str | None = None,
              max_scenes: int | None = None) -> Path:
    """Landscape 1920x1080 render with no burned-in captions."""
    return long_render.render_long(vdir, out_name=out_name, max_scenes=max_scenes)


def main(argv=None) -> int:
    argv = list(argv if argv is not None else sys.argv[1:])
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    cmd = argv[0]
    if cmd == "demo":
        res = build_demo(upload="--upload" in argv)
        print("DEMO RESULT:", json.dumps(res, ensure_ascii=False))
        return 0
    if cmd == "build":
        meta = build_weekly_long()
        print("LONG RESULT:", json.dumps(meta or {"pending": True}, ensure_ascii=False))

        return 0
    if cmd == "build-ready":
        res = build_ready_long()
        print("LONG BUILD:", json.dumps(res, ensure_ascii=False) if res else "no build")
        return 0
    if cmd == "publish-ready":
        res = publish_ready_long()
        print("LONG PUBLISH:", json.dumps(res, ensure_ascii=False) if res else "no publish")
        return 0
    if cmd == "daily":
        res = maybe_long()
        print("LONG DAILY:", json.dumps(res, ensure_ascii=False) if res else "aaj long nahi")
        return 0
    print(f"unknown command: {cmd}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
