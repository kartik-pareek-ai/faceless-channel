"""Command line entry point.

Examples:
  python -m autopost.main auth
  python -m autopost.main make --topic "5 free AI tools for students"
  python -m autopost.main run
  python -m autopost.main post --dir output/<slug>
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import config, dm_pipeline, hf_pipeline, learn, pipeline, research

# Default video style: atlas9x16 (Internet-history wala style jo user ko sabse zyada pasand aaya).
DEFAULT_STYLE = "paper9x16"


def _cmd_auth(_args: argparse.Namespace) -> int:
    from . import youtube

    youtube.get_service(interactive=True)
    print("[auth] YouTube is connected")
    return 0


def _cmd_make(args: argparse.Namespace) -> int:
    builder = hf_pipeline.build if not args.legacy else pipeline.build
    meta = builder(args.topic, args.seconds, args.keep_source)
    print(json.dumps({k: meta[k] for k in ("slug", "title", "video", "duration")}, indent=2, ensure_ascii=False))
    return 0


def _cmd_post(args: argparse.Namespace) -> int:
    meta_path = Path(args.dir) / "meta.json"
    if not meta_path.exists():
        print(f"meta.json not found in {args.dir}")
        return 1
    pipeline.post(str(meta_path), args.privacy, not args.no_youtube, not args.no_instagram)
    print("[post] done, see meta.json for ids")
    return 0


def _cmd_run(args: argparse.Namespace) -> int:
    for index in range(args.count):
        topic = args.topic if (args.topic and index == 0) else pipeline.next_topic()
        print(f"\n=== {index + 1}/{args.count}: {topic} ===")
        meta = (hf_pipeline.build if not args.legacy else pipeline.build)(topic, args.seconds, args.keep_source)
        if args.build_only:
            print(f"[run] skipped posting, video at {meta['video']}")
        else:
            pipeline.post(meta, args.privacy, not args.no_youtube, not args.no_instagram)
        if not args.topic:
            pipeline.mark_used(topic)
    return 0


def _cmd_make_dm(args: argparse.Namespace) -> int:
    meta = dm_pipeline.build(args.topic or None, style=args.style)
    print(json.dumps({k: meta.get(k) for k in ("slug", "title", "video", "ready_dir")}, indent=2, ensure_ascii=False))
    return 0


def _cmd_auto(args: argparse.Namespace) -> int:
    meta = dm_pipeline.build(args.topic or None, style=args.style)
    if not args.build_only:
        dm_pipeline.post(meta, args.privacy, not args.no_youtube, not args.no_instagram)
    else:
        print(f"[auto] build-only, video at {meta['video']}")
    return 0


def _cmd_pick(_args: argparse.Namespace) -> int:
    print(research.pick_topic())
    return 0


def _cmd_learn(_args: argparse.Namespace) -> int:
    result = learn.run_trial_once()
    print(f"[learn] winner={result.get('last_trial', {}).get('winner')} scores={ {k: v.get('score') for k, v in result.get('last_trial', {}).get('results', {}).items()} }")
    return 0


def _cmd_topics(_args: argparse.Namespace) -> int:
    if not config.TOPICS_FILE.exists():
        print("topics.txt not found")
        return 1
    used = set()
    if config.USED_TOPICS_FILE.exists():
        used = {line.strip().lower() for line in config.USED_TOPICS_FILE.read_text(encoding="utf-8").splitlines()}
    pending = [line.strip() for line in config.TOPICS_FILE.read_text(encoding="utf-8").splitlines() if line.strip() and not line.startswith("#")]
    print(f"{len(pending)} topics, {len(used)} already used")
    for topic in pending:
        print(("[x] " if topic.lower() in used else "[ ] ") + topic)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="autopost", description="Free YouTube Shorts + Instagram Reels pipeline")
    sub = parser.add_subparsers(dest="command", required=True)

    auth = sub.add_parser("auth", help="connect YouTube once")
    auth.set_defaults(func=_cmd_auth)

    make = sub.add_parser("make", help="build one video, do not post")
    make.add_argument("--topic", required=True)
    make.add_argument("--seconds", type=int, default=30)
    make.add_argument("--keep-source", action="store_true", help="keep downloaded clips")
    make.add_argument("--legacy", action="store_true", help="old Pillow/ffmpeg renderer")
    make.set_defaults(func=_cmd_make)

    post = sub.add_parser("post", help="post an already built video")
    post.add_argument("--dir", required=True)
    post.add_argument("--privacy", default=None, choices=["public", "unlisted", "private"],
                      help="default: YT_PRIVACY from .env (private if unset)")
    post.add_argument("--no-youtube", action="store_true")
    post.add_argument("--no-instagram", action="store_true")
    post.set_defaults(func=_cmd_post)

    run = sub.add_parser("run", help="build and post from topics.txt")
    run.add_argument("--count", type=int, default=1)
    run.add_argument("--topic", default="", help="use this topic instead of the queue")
    run.add_argument("--seconds", type=int, default=30)
    run.add_argument("--privacy", default=None, choices=["public", "unlisted", "private"],
                     help="default: YT_PRIVACY from .env (private if unset)")
    run.add_argument("--build-only", action="store_true", help="no posting at all")
    run.add_argument("--keep-source", action="store_true")
    run.add_argument("--legacy", action="store_true", help="old Pillow/ffmpeg renderer")
    run.add_argument("--no-youtube", action="store_true")
    run.add_argument("--no-instagram", action="store_true")
    run.set_defaults(func=_cmd_run)

    make_dm = sub.add_parser("make-dm", help="build one Documentary Machine video (atlas main, cartoon backup), do not post")
    make_dm.add_argument("--topic", default="", help="empty = auto-pick topic")
    make_dm.add_argument("--style", default=DEFAULT_STYLE, choices=["atlas9x16", "cartoon9x16", "paper9x16"])
    make_dm.set_defaults(func=_cmd_make_dm)

    auto = sub.add_parser("auto", help="full auto: topic -> research -> script -> voice -> atlas video -> upload")
    auto.add_argument("--topic", default="", help="empty = auto topic research (history/news/science/tech sab chalega)")
    auto.add_argument("--style", default=DEFAULT_STYLE, choices=["atlas9x16", "cartoon9x16", "paper9x16"])
    auto.add_argument("--privacy", default=None, choices=["public", "unlisted", "private"],
                      help="default: YT_PRIVACY from .env (private if unset)")
    auto.add_argument("--build-only", action="store_true", help="no posting")
    auto.add_argument("--no-youtube", action="store_true")
    auto.add_argument("--no-instagram", action="store_true")
    auto.set_defaults(func=_cmd_auto)

    pick = sub.add_parser("pick", help="print one auto-picked topic (research)")
    pick.set_defaults(func=_cmd_pick)

    learn_cmd = sub.add_parser("learn", help="run a style trial (atlas vs cartoon) and update learnings.json")
    learn_cmd.set_defaults(func=_cmd_learn)

    topics = sub.add_parser("topics", help="show the topic queue")
    topics.set_defaults(func=_cmd_topics)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
