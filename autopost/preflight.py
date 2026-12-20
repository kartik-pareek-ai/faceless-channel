"""Read-only credential and environment preflight before expensive generation.

No secret value is ever printed. Live checks are read-only API calls; they
never upload or publish anything. A token that cannot be tested without a live
call stays "pending" instead of pretending to pass.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from . import config, language_policy

BLOCKING_STATUSES = {"missing", "malformed", "expired", "insufficient"}
YOUTUBE_UPLOAD_SCOPE = "https://www.googleapis.com/auth/youtube.upload"
YOUTUBE_READ_SCOPE = "https://www.googleapis.com/auth/youtube.readonly"
LLM_KEYS = ("GROQ_API_KEY", "NVIDIA_API_KEY", "OPENROUTER_API_KEY", "GEMINI_API_KEY")


class PreflightError(RuntimeError):
    """A mandatory preflight check failed."""


@dataclass
class PreflightItem:
    name: str
    status: str
    detail: str
    blocking: bool = True

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class PreflightResult:
    pipeline: str
    destinations: list[str]
    live: bool
    items: list[PreflightItem] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not any(
            item.blocking and item.status in BLOCKING_STATUSES for item in self.items)

    def to_dict(self) -> dict:
        return {"ok": self.ok, "pipeline": self.pipeline,
                "destinations": self.destinations, "live": self.live,
                "items": [item.to_dict() for item in self.items]}

    def summary_markdown(self) -> str:
        lines = ["## Preflight", "",
                 f"- Pipeline: `{self.pipeline}`",
                 f"- Destinations: `{', '.join(self.destinations)}`",
                 f"- Live API check: `{self.live}`",
                 f"- Result: `{'OK' if self.ok else 'BLOCKED'}`", "",
                 "| Check | Status | Blocking | Detail |", "|---|---|---|---|"]
        for item in self.items:
            detail = str(item.detail).replace("|", "/")[:240]
            lines.append(f"| {item.name} | {item.status} | {item.blocking} | {detail} |")
        lines.append("")
        return "\n".join(lines)


def _get(env, name: str, default: str = "") -> str:
    if env is None:
        return config.get(name, default)
    return str(env.get(name, default) or default).strip()


def configured_destinations(pipeline: str, env=None) -> list[str]:
    pipeline = str(pipeline or "").strip().lower()
    if pipeline in ("longform", "long"):
        return ["youtube"]
    raw = _get(env, "SHORTS_DESTINATIONS", "youtube,instagram") or "youtube,instagram"
    out: list[str] = []
    for part in raw.split(","):
        p = part.strip().lower()
        if not p:
            continue
        if p not in ("youtube", "instagram"):
            raise PreflightError(f"SHORTS_DESTINATIONS has invalid value {p!r}")
        if p not in out:
            out.append(p)
    if not out:
        raise PreflightError("SHORTS_DESTINATIONS is empty")
    return out


def _root_root(root=None) -> Path:
    return Path(root) if root is not None else config.ROOT


def check_llm(env, result: PreflightResult) -> None:
    present = [name for name in LLM_KEYS if _get(env, name)]
    if present:
        result.items.append(PreflightItem(
            "llm.provider", "ok",
            f"configured provider key(s): {', '.join(present)}"))
    else:
        result.items.append(PreflightItem(
            "llm.provider", "missing",
            "no LLM API key found (need one of " + ", ".join(LLM_KEYS) + ")"))


def check_youtube(env, result: PreflightResult, *, root: Path, live: bool) -> None:
    token_file = Path(_get(env, "YT_TOKEN_FILE") or (root / "youtube_token.json"))
    if not token_file.is_file():
        result.items.append(PreflightItem(
            "youtube.token", "missing", f"token file not found: {token_file.name}"))
    else:
        try:
            data = json.loads(token_file.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                raise ValueError("not a JSON object")
        except Exception as exc:  # noqa: BLE001
            data = None
            result.items.append(PreflightItem(
                "youtube.token", "malformed", f"token file unreadable: {type(exc).__name__}"))
        if isinstance(data, dict):
            has_token = bool(data.get("token") or data.get("access_token"))
            has_refresh = bool(data.get("refresh_token"))
            if not has_token and not has_refresh:
                result.items.append(PreflightItem(
                    "youtube.token", "malformed", "token has no access or refresh token"))
            else:
                expired = False
                expiry = data.get("expiry") or data.get("expires_at")
                if expiry:
                    try:
                        dt = datetime.fromisoformat(str(expiry).replace("Z", "+00:00"))
                        if dt.tzinfo is None:
                            dt = dt.replace(tzinfo=timezone.utc)
                        expired = dt <= datetime.now(timezone.utc)
                    except ValueError:
                        pass
                if expired and not has_refresh:
                    result.items.append(PreflightItem(
                        "youtube.token", "expired",
                        "access token expired and no refresh_token is present"))
                elif expired:
                    result.items.append(PreflightItem(
                        "youtube.token", "expired",
                        "access token expired; refresh_token present, refresh will run",
                        blocking=False))
                else:
                    result.items.append(PreflightItem(
                        "youtube.token", "ok", "token JSON is present and parseable"))
            scopes = data.get("scopes") or data.get("scope") or []
            if isinstance(scopes, str):
                scopes = scopes.split()
            if isinstance(scopes, list) and scopes:
                if YOUTUBE_UPLOAD_SCOPE not in scopes:
                    result.items.append(PreflightItem(
                        "youtube.scopes", "insufficient", "upload scope is missing"))
                elif YOUTUBE_READ_SCOPE not in scopes:
                    result.items.append(PreflightItem(
                        "youtube.scopes", "insufficient", "readonly scope is missing"))
                else:
                    result.items.append(PreflightItem(
                        "youtube.scopes", "ok", "upload and readonly scopes present"))
            else:
                result.items.append(PreflightItem(
                    "youtube.scopes", "pending", "token has no scope list; live check needed",
                    blocking=False))

    secret_file = Path(_get(env, "YT_CLIENT_SECRET_FILE") or (root / "youtube_client_secret.json"))
    if secret_file.is_file():
        try:
            raw = json.loads(secret_file.read_text(encoding="utf-8"))
            ok = isinstance(raw, dict) and ("installed" in raw or "web" in raw)
        except Exception:  # noqa: BLE001
            ok = False
        result.items.append(PreflightItem(
            "youtube.client_secret", "ok" if ok else "malformed",
            "client secret file parsed" if ok else "client secret file is malformed"))
    elif _get(env, "YT_CLIENT_ID") and _get(env, "YT_CLIENT_SECRET"):
        result.items.append(PreflightItem(
            "youtube.client_secret", "ok", "YT_CLIENT_ID and YT_CLIENT_SECRET are set"))
    else:
        result.items.append(PreflightItem(
            "youtube.client_secret", "missing", "client secret file or env vars not found"))

    if not live:
        result.items.append(PreflightItem(
            "youtube.live_verification", "pending",
            "live read-only API check not requested", blocking=False))
        return
    if any(i.name in ("youtube.token", "youtube.client_secret")
           and i.status in ("missing", "malformed") for i in result.items):
        result.items.append(PreflightItem(
            "youtube.live_verification", "pending",
            "skipped because token is missing/malformed", blocking=False))
        return
    try:
        from . import youtube
        service = youtube.get_service(interactive=False)
        resp = service.channels().list(part="id", mine=True).execute()
        ok = bool(resp.get("items"))
        result.items.append(PreflightItem(
            "youtube.live_verification", "ok" if ok else "insufficient",
            "read-only channel lookup succeeded" if ok else "channel lookup returned no channel"))
    except Exception as exc:  # noqa: BLE001 - classified, never prints secrets
        text = str(exc).lower()
        if any(k in text for k in ("invalid_grant", "expired", "revoked", "invalid token")):
            result.items.append(PreflightItem(
                "youtube.live_verification", "expired",
                f"live token check failed: {type(exc).__name__}"))
        elif any(k in text for k in ("insufficient", "forbidden", "403", "scope")):
            result.items.append(PreflightItem(
                "youtube.live_verification", "insufficient",
                f"live token check failed: {type(exc).__name__}"))
        else:
            result.items.append(PreflightItem(
                "youtube.live_verification", "temporary",
                f"live check pending due to temporary error: {type(exc).__name__}",
                blocking=False))


def check_instagram(env, result: PreflightResult, *, live: bool) -> None:
    token = _get(env, "IG_ACCESS_TOKEN")
    user_id = _get(env, "IG_USER_ID")
    if not token:
        result.items.append(PreflightItem(
            "instagram.token", "missing",
            "IG_ACCESS_TOKEN is missing; Instagram will fail visibly and remain recoverable",
            blocking=False))
    elif len(token) < 20 or any(ch.isspace() for ch in token):
        result.items.append(PreflightItem(
            "instagram.token", "malformed",
            "IG_ACCESS_TOKEN is blank or malformed", blocking=False))
    else:
        result.items.append(PreflightItem(
            "instagram.token", "ok", "IG_ACCESS_TOKEN is present"))
    if not user_id:
        result.items.append(PreflightItem(
            "instagram.user_id", "missing", "IG_USER_ID is missing", blocking=False))
    elif not str(user_id).strip().isdigit():
        result.items.append(PreflightItem(
            "instagram.user_id", "malformed", "IG_USER_ID is not numeric", blocking=False))
    else:
        result.items.append(PreflightItem(
            "instagram.user_id", "ok", "IG_USER_ID is present"))
    if not live:
        result.items.append(PreflightItem(
            "instagram.live_verification", "pending",
            "live read-only API check not requested", blocking=False))
        return
    if not token or not user_id:
        result.items.append(PreflightItem(
            "instagram.live_verification", "pending",
            "skipped because Instagram credentials are missing", blocking=False))
        return
    try:
        import requests
        from . import instagram as ig
        resp = requests.get(
            f"{ig.GRAPH}/{ig._version()}/{user_id}",
            params={"fields": "username", "access_token": token}, timeout=30)
        data = resp.json() if resp.status_code else {}
        if resp.status_code < 400 and "error" not in data:
            result.items.append(PreflightItem(
                "instagram.live_verification", "ok", "read-only account lookup succeeded",
                blocking=False))
        else:
            err = data.get("error", data) if isinstance(data, dict) else {}
            kind = ig._error_kind(err)
            detail = ig._safe_error_detail(err, resp.status_code)
            status = {"blocked": "insufficient", "transient": "temporary"}.get(kind, "expired")
            result.items.append(PreflightItem(
                "instagram.live_verification", status,
                f"live check failed: {detail}", blocking=False))
    except Exception as exc:  # noqa: BLE001
        result.items.append(PreflightItem(
            "instagram.live_verification", "temporary",
            f"live check failed temporarily: {type(exc).__name__}", blocking=False))


def check_edge_tts(env, result: PreflightResult) -> None:
    try:
        from . import voice
        engine = voice.engine()
    except Exception as exc:  # noqa: BLE001
        engine = f"error:{type(exc).__name__}"
    if engine == "kokoro":
        result.items.append(PreflightItem("tts.engine", "ok", "Kokoro TTS engine is active"))
        if importlib.util.find_spec("kokoro") is None:
            result.items.append(PreflightItem(
                "tts.kokoro_package", "missing", "kokoro package is not installed"))
        else:
            result.items.append(PreflightItem(
                "tts.kokoro_package", "ok", "kokoro package is available"))
    elif engine == "edge":
        result.items.append(PreflightItem("tts.engine", "ok", "Edge TTS fallback engine is active"))
        if importlib.util.find_spec("edge_tts") is None:
            result.items.append(PreflightItem(
                "tts.edge_tts_package", "missing", "edge_tts package is not installed"))
        else:
            result.items.append(PreflightItem(
                "tts.edge_tts_package", "ok", "edge_tts package is available"))
    else:
        result.items.append(PreflightItem(
            "tts.engine", "insufficient", f"unknown voice engine (engine={engine})"))
    if language_policy.voice() == "af_heart" and language_policy.engine() == "kokoro":
        result.items.append(PreflightItem(
            "tts.voice", "ok", "production voice is af_heart via Kokoro"))
    elif language_policy.voice() == "en-IN-PrabhatNeural" and language_policy.engine() == "edge":
        result.items.append(PreflightItem(
            "tts.voice", "ok", "emergency fallback voice is en-IN-PrabhatNeural via edge"))
    else:
        result.items.append(PreflightItem(
            "tts.voice", "insufficient", "production voice/engine is not the fixed English voice"))


def check_storage(env, result: PreflightResult, *, root: Path) -> None:
    if root.is_dir() and os.access(root, os.W_OK):
        result.items.append(PreflightItem("storage.root", "ok", "project root is writable"))
    else:
        result.items.append(PreflightItem(
            "storage.root", "insufficient", "project root is missing or not writable"))
    for name in ("ready", "docmachine/videos"):
        path = root / name
        probe = path if path.exists() else path.parent
        if probe.exists() and os.access(probe, os.W_OK):
            result.items.append(PreflightItem(f"storage.{name}", "ok", "writable"))
        else:
            result.items.append(PreflightItem(
                f"storage.{name}", "insufficient", f"{name} is not writable"))


def run_preflight(pipeline: str = "shorts", destinations=None, *, env=None,
                  root=None, live: bool = False,
                  skip_generation_checks: bool = False,
                  skip_tts: bool = False,
                  skip_generation: bool = False,
                  generation_checks: bool = True,
                  tts_check: bool = True) -> PreflightResult:
    pipeline = str(pipeline or "shorts").strip().lower()
    if pipeline in ("short", "shorts"):
        pipeline = "shorts"
    elif pipeline in ("long", "longform"):
        pipeline = "longform"
    else:
        raise PreflightError(f"unknown pipeline {pipeline!r}")
    if destinations is None:
        dests = configured_destinations(pipeline, env=env)
    else:
        dests = [str(d).strip().lower() for d in destinations if str(d).strip()]
        bad = [d for d in dests if d not in ("youtube", "instagram")]
        if bad:
            raise PreflightError(f"invalid destinations: {bad}")
        if pipeline == "longform" and dests != ["youtube"]:
            raise PreflightError("long-form publishes to YouTube only")
    result = PreflightResult(pipeline=pipeline, destinations=dests, live=bool(live))
    root_p = _root_root(root)
    skip_gen = bool(skip_generation_checks or skip_tts or skip_generation
                   or not generation_checks or not tts_check)
    if not skip_gen:
        check_llm(env, result)
    if "youtube" in dests:
        check_youtube(env, result, root=root_p, live=live)
    if "instagram" in dests:
        check_instagram(env, result, live=live)
    if not skip_gen:
        check_edge_tts(env, result)
    check_storage(env, result, root=root_p)
    return result


def require_preflight(pipeline: str = "shorts", destinations=None, *, env=None,
                      root=None, live: bool = False,
                      skip_generation_checks: bool = False,
                      skip_tts: bool = False,
                      skip_generation: bool = False,
                      generation_checks: bool = True,
                      tts_check: bool = True) -> PreflightResult:
    result = run_preflight(pipeline, destinations, env=env, root=root, live=live,
                           skip_generation_checks=skip_generation_checks,
                           skip_tts=skip_tts,
                           skip_generation=skip_generation,
                           generation_checks=generation_checks,
                           tts_check=tts_check)
    if not result.ok:
        bad = [f"{i.name}={i.status}" for i in result.items
               if i.blocking and i.status in BLOCKING_STATUSES]
        raise PreflightError("preflight blocked: " + ", ".join(bad))
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read-only production preflight")
    parser.add_argument("--pipeline", default="shorts", choices=["shorts", "longform"])
    parser.add_argument("--destinations", default="", help="comma list; empty = config")
    parser.add_argument("--live", action="store_true", help="run read-only API checks")
    parser.add_argument("--root", default="")
    parser.add_argument("--summary", default=os.environ.get("GITHUB_STEP_SUMMARY", ""))
    parser.add_argument("--skip-generation-checks", action="store_true",
                        help="skip generation/TTS preflight checks (Instagram-only retry)")
    parser.add_argument("--skip-tts", action="store_true", dest="skip_tts",
                        help="skip TTS preflight checks")
    parser.add_argument("--skip-generation", action="store_true", dest="skip_generation",
                        help="skip generation preflight checks")
    args = parser.parse_args(argv)
    dests = [p for p in args.destinations.split(",") if p.strip()] or None
    try:
        result = run_preflight(args.pipeline, dests, root=args.root or None, live=args.live,
                               skip_generation_checks=args.skip_generation_checks,
                               skip_tts=args.skip_tts,
                               skip_generation=args.skip_generation)
    except PreflightError as exc:
        print(f"::error title=Preflight::{exc}")
        return 2
    print(json.dumps(result.to_dict(), indent=2, ensure_ascii=False))
    if args.summary:
        try:
            with open(args.summary, "a", encoding="utf-8") as fh:
                fh.write(result.summary_markdown() + "\n")
        except OSError:
            pass
    if not result.ok:
        bad = [f"{i.name}={i.status}" for i in result.items
               if i.blocking and i.status in BLOCKING_STATUSES]
        print("::error title=Preflight failed::" + ", ".join(bad))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
