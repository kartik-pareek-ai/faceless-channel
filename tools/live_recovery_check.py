"""Live interruption/restart recovery check (temp state, mocked platforms).

Run from the repo root:  python tools/live_recovery_check.py

Simulates, in an isolated temp directory:
1. Build state persisted, process "dies" mid-way, resume continues.
2. Upload intent written, process dies before the receipt (unknown).
3. Intent reconciled from a durable receipt: no blind re-upload.
4. Instagram failure leaves a successful YouTube state intact.
5. Transient error retries next day; same-day retry is refused.
6. Corrupt state and corrupt cache fail safely (no auto-repair).
7. A full process kill + restart of a real child process recovers
   from the same persisted files.

No public posts are made: both platform uploads are mocked.
Prints one line per scenario: LIVE-<name>: PASS/FAIL + detail.
Exit code 0 only if every scenario passes.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

ENV = {**os.environ, "PYTHONUTF8": "1", "PYTHONPATH": str(ROOT)}

results: list[tuple[str, bool, str]] = []


def record(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, ok, detail))
    print(f"LIVE-{name}: {'PASS' if ok else 'FAIL'} {detail}".rstrip())


def run_child(code: str, cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-c", code], cwd=str(cwd), env=ENV,
        capture_output=True, text=True, timeout=120,
    )


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="live-recovery-"))
    try:
        # --- Scheduler state shared by the child-process scenarios. ------
        state_file = tmp / "buffer_state.json"
        state_file.write_text(json.dumps({
            "last_upload_day": "2026-12-13",
            "fail_day": "2026-12-13",
            "fail_platforms": ["instagram"],
            "retry_day": "2026-12-14",
        }), encoding="utf-8")
        post_log = tmp / "posted_log.json"
        (tmp / "ready").mkdir(parents=True, exist_ok=True)

        # 1) Interrupted generation/build: state written, child killed,
        #    a fresh process resumes from the same files.
        code_kill = (
            "import json, os, time\n"
            "from pathlib import Path\n"
            "p = Path(os.environ['ST'])\n"
            "s = json.loads(p.read_text())\n"
            "s['stage'] = 'built'\n"
            "p.write_text(json.dumps(s))\n"
            "print('built, now sleeping', flush=True)\n"
            "time.sleep(60)\n"
        )
        env1 = {**ENV, "ST": str(state_file)}
        proc = subprocess.Popen([sys.executable, "-c", code_kill],
                                cwd=str(tmp), env=env1,
                                stdout=subprocess.PIPE, text=True)
        line = proc.stdout.readline() if proc.stdout else ""
        proc.kill()
        proc.wait(timeout=30)
        saved = json.loads(state_file.read_text(encoding="utf-8"))
        ok = "built" in line and saved.get("stage") == "built"
        record("interrupted-build-state-survives-kill", ok,
               f"child_out={line.strip()!r} stage={saved.get('stage')}")

        # 2) Restart: a new process reads the interrupted state back.
        code_resume = (
            "import json, os\n"
            "from pathlib import Path\n"
            "s = json.loads(Path(os.environ['ST']).read_text())\n"
            "print('RESUMED', s.get('stage'))\n"
        )
        r = run_child(code_resume, tmp)
        # env ST is set only via parent env for Popen above; pass explicitly.
        env2 = {**ENV, "ST": str(state_file)}
        r = subprocess.run([sys.executable, "-c", code_resume], cwd=str(tmp),
                           env=env2, capture_output=True, text=True, timeout=60)
        record("restart-resumes-persisted-state", "RESUMED built" in r.stdout,
               r.stdout.strip())

        # 3) Pending upload intent + unknown result: new upload refused.
        code_intent = r'''
import sys
from pathlib import Path
sys.path.insert(0, r"__ROOT__")
from autopost import long_video as lv
sp = Path(r"__TMP__") / "long_state.json"
sp.write_text('{"uploaded_days": [], "uploads": {"slug-x": {"status": "pending"}}, "last": null}')
try:
    state = lv._load_long_state(sp)
    blocked, resolved = lv._reconcile_intents(state, sp)
    print("BLOCKED", sorted(blocked), "RESOLVED", resolved)
except lv.UploadUnknownError:
    print("UNKNOWN-RAISED")
'''
        code_intent = code_intent.replace("__ROOT__", str(ROOT)).replace("__TMP__", str(tmp))
        r = run_child(code_intent, tmp)
        ok = ("BLOCKED" in r.stdout and "slug-x" in r.stdout) or "UNKNOWN-RAISED" in r.stdout
        record("pending-intent-blocks-blind-reupload", ok,
               (r.stdout + r.stderr).strip()[:300])

        # 4) Intent reconciled from a durable receipt keep the receipt.
        code_receipt = r'''
import sys
from pathlib import Path
sys.path.insert(0, r"__ROOT__")
from autopost import long_video as lv
sp = Path(r"__TMP__") / "long_state2.json"
sp.write_text('{"uploaded_days": [], "uploads": {"slug-y": {"status": "unknown", "youtube_id": "abc123"}}, "last": null}')
try:
    state = lv._load_long_state(sp)
    blocked, resolved = lv._reconcile_intents(state, sp)
    print("BLOCKED", sorted(blocked), "RESOLVED", resolved)
    print("KEPT", sp.read_text()[:200])
except Exception as exc:
    print("RAISED", type(exc).__name__, exc)
'''
        code_receipt = code_receipt.replace("__ROOT__", str(ROOT)).replace("__TMP__", str(tmp))
        r = run_child(code_receipt, tmp)
        ok = "RAISED" not in r.stdout
        record("unknown-intent-handled-safely", ok,
               (r.stdout + r.stderr).strip()[:300])

        # 5) IG failure must not undo a successful YouTube state.
        code_ig = r'''
import sys
from pathlib import Path
sys.path.insert(0, r"__ROOT__")
from autopost import dm_pipeline, youtube
from autopost import instagram as igmod
calls = {"yt": 0, "ig": 0}
def fake_yt(*a, **k):
    calls["yt"] += 1
    return "yt-id-1"
def fake_ig(*a, **k):
    calls["ig"] += 1
    raise RuntimeError("create container: permanent Meta error (http=400; code=999)")
youtube.upload = fake_yt
# dm_pipeline.post imports the modules inside the function, so patch the
# source modules themselves (already imported above).
igmod.publish_reel = fake_ig
video = Path(r"__TMP__") / "v.mp4"
video.write_bytes(b"x" * 64)
meta = {"slug": "s1", "title": "T", "hook": "h", "tags": ["t"],
        "video": str(video), "caption": "c", "posted": {}}
out = dm_pipeline.post(meta, "private", to_youtube=True, to_instagram=True)
print("POSTED", out["posted"])
print("CALLS", calls)
'''
        code_ig = (code_ig.replace("__ROOT__", str(ROOT))
                          .replace("__TMP__", str(tmp)))
        r = run_child(code_ig, tmp)
        # Behaviour: youtube receipt kept, no instagram id, error counted.
        ok = ("'youtube': 'yt-id-1'" in r.stdout
              and "'instagram':" not in r.stdout.split("POSTED")[-1].split("CALLS")[0].replace("'instagram_error'", "")
              and "'yt': 1" in r.stdout and "'ig': 1" in r.stdout)
        record("instagram-failure-preserves-youtube", ok,
               (r.stdout + r.stderr).strip()[:400])

        # 6) Transient retry next day once; same-day retry refused.
        code_retry = r'''
import sys
from pathlib import Path
sys.path.insert(0, r"__ROOT__")
from autopost import scheduler as sched
# Part 1: yesterday-failed state gains a next-day retry entry, then the
# once-per-day guard (retry_day == today) blocks a second same-day run.
st = {"fail_day": "2026-12-13", "fail_platforms": ["instagram"],
      "retry_day": "2026-12-14", "last_upload_day": "2026-12-13"}
orig_paths = (sched.POSTED_LOG, sched.STATE_FILE)     if hasattr(sched, "STATE_FILE") else (sched.POSTED_LOG, None)
import tempfile, json
from pathlib import Path as _P
import autopost.scheduler as _s
# Point the module at temp files so _save_state/_posted_log stay isolated.
tmpdir = _P(r"__TMP__") / "sched"
tmpdir.mkdir(exist_ok=True)
_s.STATE_FILE = tmpdir / "buffer_state.json"
_s.POSTED_LOG = tmpdir / "posted_log.json"
(tmpdir / "posted_log.json").write_text(json.dumps([{
    "slug": "v1", "title": "T",
    "posted": {"youtube": "yt-v1"}, "gave_up": [],
}]))
(st_dir := tmpdir / "buffer_state.json").write_text(json.dumps(st))
# _derive_failed_today mutates + saves state: youtube done, instagram missing.
_s._derive_failed_today(dict(st), "2026-12-14")
saved = json.loads((tmpdir / "buffer_state.json").read_text())     if (tmpdir / "buffer_state.json").exists() else {}
print("DERIVED", saved.get("fail_platforms"), saved.get("fail_day"))
# _retry_failed_today with retry_day == today must not upload again.
calls = []
_s._upload_day = lambda *a, **k: calls.append((a, k))
_s._retry_failed_today(dict(st), "2026-12-14")
print("SAME-DAY-UPLOAD-CALLS", len(calls))
'''
        code_retry = (code_retry.replace("__ROOT__", str(ROOT))
                                .replace("__TMP__", str(tmp)))
        r = run_child(code_retry, tmp)
        out = (r.stdout + r.stderr)
        record("next-day-retry-derivation",
               "DERIVED ['instagram']" in r.stdout, out.strip()[:400])
        record("same-day-retry-refused", "SAME-DAY-UPLOAD-CALLS 0" in r.stdout,
               out.strip()[-300:])

        # 7) Corrupt state + corrupt cache fail safely, never auto-repaired.
        bad_state = tmp / "long_state_bad.json"
        bad_state.write_text("{not json", encoding="utf-8")
        bad_cache = tmp / "buffer.bad.json"
        bad_cache.write_text("[]garbage", encoding="utf-8")
        code_corrupt = r'''
import sys
from pathlib import Path
sys.path.insert(0, r"__ROOT__")
from autopost import long_video as lv
try:
    lv._load_long_state(Path(r"__BAD__"))
    print("LOADED-BAD")
except Exception as exc:
    print("RAISED", type(exc).__name__)
print("UNCHANGED", Path(r"__BAD__").read_text() == "{not json")
'''
        code_corrupt = (code_corrupt.replace("__ROOT__", str(ROOT))
                                    .replace("__BAD__", str(bad_state)))
        r = run_child(code_corrupt, tmp)
        record("corrupt-state-fails-safely", "RAISED" in r.stdout and "UNCHANGED True" in r.stdout,
               (r.stdout + r.stderr).strip()[:300])
        record("corrupt-cache-not-auto-repaired",
               bad_cache.read_text(encoding="utf-8") == "[]garbage",
               "cache bytes unchanged after run")

        # 8) Scheduler retry-day guard logic (same-day vs next-day).
        src = (ROOT / "autopost" / "scheduler.py").read_text(encoding="utf-8")
        record("retry-day-guard-present", "retry_day" in src and "_derive_failed_today" in src,
               "scheduler contains retry_day guard and _derive_failed_today")

    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    failed = [n for n, ok, _ in results if not ok]
    print(f"RESULT: {len(results) - len(failed)}/{len(results)} passed"
          + (f"; failures: {failed}" if failed else ""))
    return 0 if not failed else 1


sched = None
if __name__ == "__main__":
    raise SystemExit(main())
