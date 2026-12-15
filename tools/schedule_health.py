"""Watchdog: fail loudly when today's scheduled Daily video run did not happen.

GitHub cron can be late or can silently drop a run. This read-only check
looks at the workflow's run history through the GitHub API and exits non-zero
when there is no event=schedule run for today's IST date. A failed workflow
is visible to the owner; it never starts a publish by itself.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from autopost import schedule_clock  # noqa: E402


def fetch_runs(repo: str, workflow: str, token: str, *, limit: int = 100) -> list[dict]:
    workflow_ref = urllib.parse.quote(workflow, safe="")
    url = (f"https://api.github.com/repos/{repo}/actions/workflows/"
           f"{workflow_ref}/runs?per_page={min(max(limit, 1), 100)}")
    req = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "faceless-schedule-health",
    })
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    runs = data.get("workflow_runs")
    return runs if isinstance(runs, list) else []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check today's scheduled run")
    parser.add_argument("--repo", default=os.environ.get("GITHUB_REPOSITORY", ""))
    parser.add_argument("--workflow", default="daily-video.yml")
    parser.add_argument("--now", default="", help="ISO time for tests")
    parser.add_argument("--runs-json", default="", help="Read a local runs JSON file instead of the API")
    parser.add_argument("--summary", default=os.environ.get("GITHUB_STEP_SUMMARY", ""))
    args = parser.parse_args(argv)

    now = datetime.fromisoformat(args.now) if args.now else None
    try:
        if args.runs_json:
            data = json.loads(Path(args.runs_json).read_text(encoding="utf-8"))
            runs = data.get("workflow_runs", data) if isinstance(data, dict) else data
        else:
            token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN") or ""
            if not args.repo or not token:
                print("::error title=Schedule watchdog::GITHUB_REPOSITORY or token is missing")
                return 2
            runs = fetch_runs(args.repo, args.workflow, token)
    except (OSError, ValueError, urllib.error.URLError, urllib.error.HTTPError) as exc:
        print(f"::error title=Schedule watchdog::could not read workflow runs: {exc}")
        return 2

    result = schedule_clock.check_schedule_runs(runs, now=now)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if args.summary:
        lines = [
            "## Scheduled run check",
            "",
            f"- Expected date (IST): {result['expected_date_ist']}",
            f"- Result: {'OK - scheduled run found' if result['ok'] else 'MISSING scheduled run'}",
            f"- Latest run event: {(result.get('latest_run') or {}).get('event', 'none')}",
            "",
            result["message"],
            "",
        ]
        try:
            with open(args.summary, "a", encoding="utf-8") as fh:
                fh.write("\n".join(lines))
        except OSError:
            pass
    if not result["ok"]:
        print(f"::error title=Missed scheduled run::{result['message']}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
