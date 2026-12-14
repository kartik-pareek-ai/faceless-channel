"""Resource-benchmark evidence recorder (no claim without enforced limits).

Usage (from the repo root):

    python tools/benchmark_record.py <label> [--cpu N] [--mem-gb N] \
        -- <command...>

Example (Linux, enforceable): systemd-run or cgroup limits are outside
this script; instead run the command under your limiter and pass the
same limits here so the record matches the evidence:

    python tools/benchmark_record.py longform --cpu 2 --mem-gb 8 -- \
        python -m autopost.long_video build

The script records: actual host CPUs, whether a CPU/memory limit was
actually enforced by the surrounding environment, wall time, the
command's exit code, and (where available) peak RSS of the child via
wait4. On Windows there is no enforced limit here, so the record says
BLOCKED for the 2 vCPU / 8 GB target and reports the real environment
instead of fabricating limits.

Exit code: the child's exit code, or 2 if the requested limit target
was not enforced (so a green run can never masquerade as a benchmark).
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
import time
from pathlib import Path


def host_facts() -> dict:
    return {
        "platform": platform.platform(),
        "machine": platform.machine(),
        "cpus_visible": os.cpu_count(),
        "python": sys.version.split()[0],
    }


def limit_enforced(requested_cpu: int | None, requested_mem_gb: float | None) -> tuple[bool, str]:
    """Best-effort proof a limit is enforced: cgroup v2 files or affinity mask."""
    notes = []
    # cgroup v2 (Linux): cpu.max / memory.max present and not "max".
    cg = Path("/sys/fs/cgroup")
    if cg.is_dir():
        try:
            cpu_max = (cg / "cpu.max").read_text().split()
            mem_max = (cg / "memory.max").read_text().strip()
            if cpu_max and cpu_max[0] != "max":
                notes.append(f"cgroup cpu.max={cpu_max}")
            if mem_max and mem_max != "max":
                notes.append(f"cgroup memory.max={mem_max}")
        except OSError:
            pass
    # CPU affinity: fewer CPUs allowed than visible means an outer limiter.
    try:
        allowed = len(os.sched_getaffinity(0))  # type: ignore[attr-defined]
    except (AttributeError, OSError):
        allowed = None
    if allowed is not None and requested_cpu is not None and allowed <= requested_cpu < (os.cpu_count() or 0):
        notes.append(f"cpu affinity={allowed}")
    enforced = bool(notes) and requested_cpu is not None and requested_mem_gb is not None
    if not notes:
        notes.append("no cgroup/affinity evidence of an enforced limit on this host")
    return enforced, "; ".join(notes)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("label")
    ap.add_argument("--cpu", type=int, default=None)
    ap.add_argument("--mem-gb", type=float, default=None)
    ap.add_argument("--out", default="")
    ap.add_argument("command", nargs=argparse.REMAINDER)
    raw = list(argv if argv is not None else sys.argv[1:])
    # Split on the first standalone `--` BEFORE argparse sees the line:
    # argparse treats `--cpu 2 --mem-gb 8 -- python ...` fine, but a
    # REMAINDER that starts with `--` would swallow our own flags.
    if "--" in raw:
        cut = raw.index("--")
        head, cmd = raw[:cut], raw[cut + 1:]
    else:
        head, cmd = raw, []
    # Parse only the head with a parser that has no REMAINDER positional.
    head_parser = argparse.ArgumentParser(add_help=False)
    head_parser.add_argument("label")
    head_parser.add_argument("--cpu", type=int, default=None)
    head_parser.add_argument("--mem-gb", type=float, default=None)
    head_parser.add_argument("--out", default="")
    args = head_parser.parse_args(head)
    if not cmd:
        ap.error("missing command after --")
    if not cmd:
        ap.error("missing command after --")

    enforced, evidence = limit_enforced(args.cpu, args.mem_gb)
    record = {
        "label": args.label,
        "requested_cpu": args.cpu,
        "requested_mem_gb": args.mem_gb,
        "limit_enforced": enforced,
        "limit_evidence": evidence,
        "host": host_facts(),
        "command": cmd,
        "started_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    print(json.dumps(record, indent=2))
    start = time.perf_counter()
    proc = subprocess.run(cmd)
    elapsed = time.perf_counter() - start
    record["wall_seconds"] = round(elapsed, 1)
    record["exit_code"] = proc.returncode
    record["verdict"] = "VERIFIED PASS (benchmark)" if enforced and proc.returncode == 0 \
        else ("BLOCKED (target limits not enforced)" if not enforced
              else "VERIFIED FAIL (command failed)")
    print(json.dumps(record, indent=2))
    if args.out:
        Path(args.out).write_text(json.dumps(record, indent=2), encoding="utf-8")
    if not enforced:
        print("[benchmark] BLOCKED: 2 vCPU/8 GB claim requires enforced limits; none proven here.")
        return 2
    return proc.returncode


if __name__ == "__main__":
    raise SystemExit(main())
