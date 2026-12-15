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

from . import config, research, telemetry, voice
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

_STATES = (INTENT_PENDING, INTENT_UPLOADED, INTENT_UNKNOWN)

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
        if status == INTENT_UPLOADED and not rec.get("youtube_id"):
            raise bad(f"uploads[{slug!r}] is uploaded but has no youtube_id")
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
        # Quality report (Phase 7): read-only; failure never fails the build.
        try:
            from .quality_engine import evaluate_video as _q_eval
            from .quality_engine.evaluator import begin_quality_build as _q_begin
            _q_begin(vdir)  # fresh generation token; stale report removed
            _q_eval(vdir, fmt="longform", video=out)
        except Exception as _qexc:  # noqa: BLE001
            print(f"[quality] report failed ({type(_qexc).__name__}): {_qexc}")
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
        (dest / "meta.json").write_text(
            json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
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
    """Copy of the YouTube id next to the video, in case the state write fails."""
    try:
        _atomic_write_json(Path(base) / "upload_receipt.json", receipt)
    except LongStateError as exc:
        print(f"[long] could not write upload receipt: {exc}")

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

def _lookup_recent_upload(title: str, day: str = "") -> str | None:
    """Read-only: an upload with this exact title and this day on our channel.

    This only lists recent uploads of the authenticated channel. It never
    uploads, edits or deletes anything. A title without a day is not enough,
    so nothing is returned for it.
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

    The gate is off by default, so this is a no-op in normal runs. When
    QUALITY_GATE is on, the ready-folder report must be structurally
    valid and bound to this profile, slug and exact file fingerprint;
    anything else blocks before any intent is written. Report files are
    read as-is; nothing is rewritten.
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


def _upload_long_meta(meta: dict, state_file=None, ready_dir: Path | None = None,
                      state: dict | None = None, timings=None) -> dict:
    """Upload one ready long video at most once.

    Order: validate files -> write intent -> upload -> write receipt -> update
    state -> delete files. A failure in any step keeps the files and never
    allows a blind second upload.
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

    if rec and rec.get("status") == INTENT_UPLOADED and rec.get("youtube_id"):
        # Already uploaded. Reconcile only, never a second upload.
        _apply_upload(state, rec, timings)
        _save_long_state(state_file, state)
        _write_meta_timings(base, timings)
        print(f"[long] already uploaded: {rec['youtube_id']} (no second upload)")
        _clean_ready(base, slug)
        return {"youtube_id": rec["youtube_id"], "title": title, "reconciled": True}
    # A receipt from an earlier run is proof that this folder was uploaded.
    # Reconcile it instead of sending the video a second time, even when the
    # state file lost the record.
    receipt = _read_receipt(base)
    if receipt and receipt.get("youtube_id"):
        vid = str(receipt["youtube_id"])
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
        # State first: a failed write must leave the mp4 and receipt in place.
        _save_long_state(state_file, state)
        _write_meta_timings(base, timings)
        print(f"[long] receipt found for {slug}: {vid} (no new upload)")
        _clean_ready(base, slug)
        return {"youtube_id": vid, "title": title, "reconciled": True}
    if rec and rec.get("status") in (INTENT_PENDING, INTENT_UNKNOWN):
        raise UploadUnknownError(
            f"long video {slug} has an unresolved upload intent "
            f"(status={rec.get('status')}). No new upload. Check the channel and the "
            f"receipt, then set uploads[{slug}].status to uploaded in {state_file.name}.")

    _assert_quality_gate(base, slug)  # Quality gate: blocks before intent/upload when on
    video = _ready_video(meta, base, slug)
    now = datetime.now()
    intent = {"slug": slug, "title": title, "video": str(video),
              "ready_dir": str(base), "status": INTENT_PENDING,
              "day": now.date().isoformat(), "intent_at": _now_str(),
              "youtube_id": None}
    state.setdefault("uploads", {})[slug] = intent
    # Intent first: if this write fails, nothing is uploaded.
    _save_long_state(state_file, state)

    started = time.perf_counter()
    try:
        vid = youtube.upload(
            video, title, (meta.get("hook") or "") + "\n\nMade with free tools.",
            meta.get("tags") or [], privacy=config.yt_privacy())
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
    _record(timings, "long_upload", "ok", time.perf_counter() - started)

    receipt = {"slug": slug, "youtube_id": str(vid), "title": title,
               "day": now.date().isoformat(), "receipt_at": _now_str()}
    intent.update({"status": INTENT_UPLOADED, "youtube_id": str(vid),
                   "receipt_at": receipt["receipt_at"]})
    intent.pop("error", None)
    state["uploads"][slug] = intent
    _apply_upload(state, intent, timings)
    try:
        _save_long_state(state_file, state)
    except LongStateError:
        # YouTube has the video, the state does not. Keep a receipt next to the
        # file so the next run can reconcile without uploading again.
        _write_receipt(base, receipt)
        _write_meta_timings(base, timings)
        print("[long] uploaded, but the state write failed; receipt kept in the ready folder")
        raise
    _write_receipt(base, receipt)
    _write_meta_timings(base, timings)
    print(f"[long] uploaded: {vid}")
    _clean_ready(base, slug)
    return {"youtube_id": str(vid), "title": title}

def state_path_resolved(state_file=None):
    return Path(state_file) if state_file else (ROOT / "long_state.json")

def _pending_ready_longs() -> list[Path]:
    """ready/long/ me bane par abhi tak upload na hue long videos."""
    base = READY / "long"
    if not base.exists():
        return []
    return sorted(base.glob("*/meta.json"))

def maybe_long(state_path: Path | None = None) -> dict | None:
    """Scheduler catchup se: aaj Wednesday hai aur is hafte ek bhi long nahi hua to ek long upload karo."""
    state_file = state_path_resolved(state_path)
    # Corrupt state stops here, before any build or upload.
    state = _load_long_state(state_file)
    blocked, resolved = _reconcile_intents(state, state_file)
    # Pehle pichle pending ready longs upload karo - build ho chuka tha,
    # bas upload fail hua tha. Naya build tabhi jab koi pending na ho.
    pendings = _pending_ready_longs()
    for meta_path in pendings:
        slug = meta_path.parent.name
        if slug in blocked:
            print(f"[long] {slug} has an unresolved upload intent; manual reconciliation needed")
            continue
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            print(f"[long] ready meta unreadable ({slug}): {type(exc).__name__}; kept for review")
            continue
        try:
            res = _upload_long_meta(meta, state_file, ready_dir=meta_path.parent, state=state)
            print(f"[long] pending ready upload ho gaya: {res.get('youtube_id')}")
            return res
        except UploadUnknownError as exc:
            print(f"[long] {exc}")
            blocked.add(slug)
        except LongVideoError as exc:
            print(f"[long] pending {slug} blocked: {exc}")
        except Exception as exc:  # noqa: BLE001
            print(f"[long] pending ready upload fail ({slug}): {exc}")
    if pendings:
        # Upload fail ho raha hai - naya ghanton ka build mat karo, agle run retry
        return None
    if resolved:
        # An older upload was proven from its receipt; nothing new was sent.
        return resolved[-1]
    today = datetime.now().date()
    if today.weekday() not in _long_days():
        return None
    # is hafte kitne long hue (Mon-Sun)
    monday = today - __import__("datetime").timedelta(days=today.weekday())
    hist = [datetime.strptime(d[:10], "%Y-%m-%d").date()
            for d in (state.get("uploaded_days") or [])]
    this_week = [d for d in hist if monday <= d <= today]
    if len(this_week) >= 1 or today.isoformat() in state.get("uploaded_days", []):
        return None
    print("[long] aaj long video ka din hai, ban raha hai...")
    meta = build_weekly_long()
    if not meta or meta.get("pending"):
        return None
    return _upload_long_meta(meta, state_file, state=state)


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
    if cmd == "daily":
        res = maybe_long()
        print("LONG DAILY:", json.dumps(res, ensure_ascii=False) if res else "aaj long nahi")
        return 0
    print(f"unknown command: {cmd}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
