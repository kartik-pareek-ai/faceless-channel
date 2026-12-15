"""Atomic state helpers shared by the scheduler, pipelines and receipts.

Every JSON file that decides whether a video was already published must be
written in one replace, with a flush, so a crash can never leave half a file
or erase a valid receipt. A small lock file stops two workers from updating
the same publishing state at the same time.
"""
from __future__ import annotations

import contextlib
import json
import os
import time
import uuid
from pathlib import Path


class LockBusyError(RuntimeError):
    """Another worker holds the publishing lock."""


def _sync_dir(folder: Path) -> None:
    try:
        fd = os.open(str(folder), os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def atomic_write_text(path, text: str, *, backup: bool = False, fsync: bool = True) -> Path:
    """Write text via a temp file in the same folder and os.replace."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.tmp-{os.getpid()}-{uuid.uuid4().hex[:8]}")
    try:
        with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
            fh.flush()
            if fsync:
                os.fsync(fh.fileno())
        if backup and path.is_file():
            bak = path.with_name(path.name + ".bak")
            try:
                bak.write_bytes(path.read_bytes())
            except OSError:
                pass
        os.replace(tmp, path)
        if fsync:
            _sync_dir(path.parent)
    except BaseException:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise
    return path


def atomic_write_json(path, data, *, backup: bool = False) -> Path:
    """Serialize, validate and atomically write JSON."""
    text = json.dumps(data, indent=2, ensure_ascii=False)
    json.loads(text)
    return atomic_write_text(path, text, backup=backup)


def read_json(path, default=None):
    path = Path(path)
    if not path.is_file():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


@contextlib.contextmanager
def exclusive_lock(path, *, timeout: float = 0.0, stale_seconds: float = 6 * 3600,
                   poll: float = 0.5):
    """Create an exclusive lock file; remove it on normal exit.

    An existing lock is stale only when its recorded time is older than
    ``stale_seconds``. Without a stale lock and with no timeout left, this
    raises LockBusyError instead of running two publish workers together.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.time() + max(0.0, timeout)
    while True:
        try:
            fd = os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            try:
                os.write(fd, f"{os.getpid()} {time.time():.3f}".encode("utf-8"))
            finally:
                os.close(fd)
            break
        except FileExistsError:
            try:
                parts = path.read_text(encoding="utf-8").strip().split()
                stamp = float(parts[1]) if len(parts) > 1 else 0.0
            except (OSError, ValueError):
                stamp = 0.0
            if stale_seconds and stamp and time.time() - stamp > stale_seconds:
                try:
                    path.unlink()
                except OSError:
                    pass
                continue
            if time.time() >= deadline:
                raise LockBusyError(
                    f"publishing lock is busy ({path.name}); another worker is running")
            time.sleep(poll)
    try:
        yield path
    finally:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            pass
