"""Instagram Reels publish with the free Graph API (resumable upload)."""
from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

from . import config

GRAPH = "https://graph.facebook.com"
RUPLOAD = "https://rupload.facebook.com"


class InstagramError(RuntimeError):
    pass


class InstagramUnknownError(InstagramError):
    """Publish was sent but the outcome is unknown; reconcile before retry."""


class InstagramUploadProcessingError(InstagramError):
    """rupload returned HTTP 400 ProcessingFailedError; bytes may still be processed."""


def _version() -> str:
    return config.get("IG_API_VERSION", "v26.0")


def _token() -> str:
    token = config.get("IG_ACCESS_TOKEN")
    if not token:
        raise InstagramError("IG_ACCESS_TOKEN is missing in .env")
    return token


def _user_id() -> str:
    user_id = config.get("IG_USER_ID")
    if not user_id:
        raise InstagramError("IG_USER_ID is missing in .env")
    return user_id


BLOCK_HINT = (
    "Meta ne is app ka API access band kar diya hai (code 200, subcode 5258005). "
    "Ye token ya code ki galti nahi hai. developers.facebook.com kholo, My Apps -> "
    "account verification complete karo (suspicious activity wala notice). "
    "Uske baad token dobara banao aur IG_ACCESS_TOKEN update karo."
)


def _is_block(error: object) -> bool:
    text = str(error).lower()
    return "access blocked" in text or "5258005" in text


def _is_unknown(error: object) -> bool:
    """code 1 = Meta-side temporary error. Naya container bana kar retry karo."""
    text = str(error).lower()
    return "unknown error" in text


def _safe_error_detail(error: object, status_code: object = None) -> str:
    """Short, secret-safe Meta error summary (message/code/subcode/trace).

    The token is never part of the Graph error body, so these fields are
    safe to log. Anything unexpected falls back to a short repr.
    """
    if isinstance(error, dict):
        parts = []
        message = error.get("message")
        if isinstance(message, str) and message.strip():
            parts.append(message.strip()[:160])
        kind = error.get("type")
        if isinstance(kind, str) and kind.strip():
            parts.append(f"type={kind.strip()[:80]}")
        if error.get("retriable") is not None:
            parts.append(f"retriable={error.get('retriable')}")
        for key in ("code", "error_subcode"):
            value = error.get(key)
            if value is not None and str(value).strip():
                parts.append(f"{key}={value}")
        trace = error.get("fbtrace_id")
        if isinstance(trace, str) and trace.strip():
            parts.append(f"fbtrace_id={trace.strip()[:80]}")
        detail = "; ".join(parts)
        if status_code is not None:
            detail = f"http={status_code}; {detail}" if detail else f"http={status_code}"
        return detail or repr(error)[:200]
    text = str(error).strip()
    return (f"http={status_code}; {text[:160]}" if status_code is not None else text[:200])


def _unwrap_debug_info(error: object) -> dict:
    """rupload.facebook.com errors standard Graph error nahi dete — wo
    debug_info envelope me aate hain, jiska 'message' andar ek JSON string
    hota hai aur 'retriable' flag batata hai ki retry ka fayda hai ya nahi."""
    if not isinstance(error, dict):
        return {"message": str(error)[:200]}
    info = error.get("debug_info")
    if not isinstance(info, dict):
        return error
    out = {"retriable": info.get("retriable")}
    info_type = info.get("type")
    if isinstance(info_type, str) and info_type.strip():
        out["type"] = info_type.strip()[:120]
    msg = info.get("message")
    real = None
    if isinstance(msg, str):
        try:
            real = json.loads(msg).get("error")
        except (ValueError, AttributeError):
            real = None
    if isinstance(real, dict):
        out.update(real)
    else:
        out["message"] = msg if isinstance(msg, str) else repr(error)[:200]
    return out


def _is_processing_failed(error: object) -> bool:
    """True for rupload's HTTP 400 ProcessingFailedError / 'Request processing failed'."""
    if isinstance(error, dict):
        parts = [error.get("type"), error.get("message")]
        info = error.get("debug_info")
        if isinstance(info, dict):
            parts.extend([info.get("type"), info.get("message")])
        text = " ".join(str(p) for p in parts if p).lower()
    else:
        text = str(error).lower()
    return "processingfailederror" in text or "request processing failed" in text


def _error_kind(error: object) -> str:
    """Classify a Meta error dict: blocked / transient / permanent."""
    if _is_block(error):
        return "blocked"
    if isinstance(error, dict) and error.get("retriable") in (True, "true", "True"):
        return "transient"
    if isinstance(error, dict):
        code = error.get("code")
        if code == 1 or (isinstance(code, str) and code.strip() == "1"):
            return "transient"
        if code in (2, 4, 17, 32, 613):
            return "transient"
    if _is_unknown(error):
        return "transient"
    return "permanent"


def _is_transient_error(error: object) -> bool:
    return _error_kind(error) == "transient"


def _check(resp: requests.Response, what: str) -> dict:
    try:
        data = resp.json()
    except ValueError:
        raise InstagramError(f"{what}: unexpected reply (http={resp.status_code})") from None
    if resp.status_code >= 400 or "error" in data:
        error = _unwrap_debug_info(data.get("error", data))
        detail = _safe_error_detail(error, resp.status_code)
        if _is_block(error):
            raise InstagramError(f"{what}: API access blocked ({detail}) -> {BLOCK_HINT}")
        if what == "upload video" and resp.status_code == 400 and _is_processing_failed(error):
            raise InstagramUploadProcessingError(
                f"{what}: HTTP 400 processing failed, checking container ({detail})")
        kind = _error_kind(error)
        if kind == "transient":
            raise InstagramError(f"{what}: transient Meta error ({detail})")
        raise InstagramError(f"{what}: permanent Meta error ({detail})")
    return data


def _with_retry(step, what: str, tries: int = 5, delay: float = 20.0):
    """Transient Meta errors par thoda ruk kar phir try karo.

    Permanent errors turant fail hote hain (5 retries waste nahi hote).
    Blocked access bhi retry nahi hota: wo Meta account verification ke
    bina theek nahi hota.
    """
    for attempt in range(1, tries + 1):
        try:
            return step()
        except InstagramError as exc:
            text = str(exc)
            if attempt == tries:
                raise
            if "API access blocked" in text:
                raise
            if "transient Meta error" not in text:
                raise
            print(f"[instagram] {what} transient error (try {attempt}/{tries}): {text}, {int(delay)}s baad phir...")
            time.sleep(delay)
            delay = min(delay * 2, 120.0)
    raise InstagramError(f"{what}: unknown failure")


def access_ok() -> bool:
    """Meta ne API band kiya hai ya nahi, ye pehle hi check karo."""
    try:
        _check(
            requests.get(
                f"{GRAPH}/{_version()}/{_user_id()}",
                params={"fields": "username", "access_token": _token()},
                timeout=30,
            ),
            "access check",
        )
        return True
    except InstagramError as exc:
        print(f"[instagram] {exc}")
        return False


def _http_post(url, **kwargs):
    try:
        return requests.post(url, **kwargs)
    except requests.RequestException as exc:
        raise InstagramError(
            f"transient Meta error (network: {type(exc).__name__})") from exc


def _parse_time(value) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def reconcile_published(caption: str, started_at: str = "", *,
                        limit: int = 25, window_minutes: int = 180) -> str | None:
    """Read-only remote check for a possibly-published Reel.

    Needs exact caption, a recent timestamp window around the intent, and a
    video/reel media type. A caption alone (or no intent time) never matches.
    """
    want = (caption or "").strip()[:2200]
    start = _parse_time(started_at)
    if not want or start is None:
        return None
    token, user_id, version = _token(), _user_id(), _version()
    try:
        resp = requests.get(
            f"{GRAPH}/{version}/{user_id}/media",
            params={"fields": "id,caption,media_type,permalink,timestamp",
                    "limit": max(1, min(int(limit), 100)), "access_token": token},
            timeout=60,
        )
        data = _check(resp, "reconcile media")
    except Exception:  # noqa: BLE001 - reconciliation failure is "not proven"
        return None
    lo = start - timedelta(minutes=5)
    hi = start + timedelta(minutes=window_minutes)
    for item in data.get("data") or []:
        if not isinstance(item, dict):
            continue
        if str(item.get("caption") or "").strip()[:2200] != want:
            continue
        if str(item.get("media_type") or "").upper() not in ("VIDEO", "REELS"):
            continue
        ts = _parse_time(item.get("timestamp"))
        if ts is None or not (lo <= ts <= hi):
            continue
        return str(item.get("id") or "") or None
    return None


def publish_reel(video: Path, caption: str, share_to_feed: bool = True) -> str:
    version = _version()
    token = _token()
    user_id = _user_id()
    size = video.stat().st_size

    created = _with_retry(
        lambda: _check(
            requests.post(
                f"{GRAPH}/{version}/{user_id}/media",
                data={
                    "media_type": "REELS",
                    "upload_type": "resumable",
                    "caption": caption[:2200],
                    "share_to_feed": "true" if share_to_feed else "false",
                    "access_token": token,
                },
                timeout=60,
            ),
            "create container",
        ),
        "create container",
        tries=5,
    )
    container_id = created["id"]
    upload_uri = created.get("uri") or f"{RUPLOAD}/ig-api-upload/{version}/{container_id}"
    print(f"[instagram] container {container_id}")

    with open(video, "rb") as handle:
        payload = handle.read()
    upload_processing_error = False
    try:
        _with_retry(
            lambda: _check(
                _http_post(
                    upload_uri,
                    headers={
                        "Authorization": f"OAuth {token}",
                        "offset": "0",
                        "file_size": str(size),
                        "Content-Type": "application/octet-stream",
                    },
                    data=payload,
                    timeout=600,
                ),
                "upload video",
            ),
            "upload video",
            tries=4,
            delay=10.0,
        )
    except InstagramUploadProcessingError as exc:
        upload_processing_error = True
        print(f"[instagram] {exc}; not re-uploading, polling container {container_id} up to ~20 min")
    else:
        print("[instagram] video sent, waiting for processing")

    poll_attempts = 120 if upload_processing_error else 30
    for _ in range(poll_attempts):
        state = _check(
            requests.get(
                f"{GRAPH}/{version}/{container_id}",
                params={"fields": "status_code,status", "access_token": token},
                timeout=60,
            ),
            "container status",
        )
        code = state.get("status_code")
        if code == "FINISHED":
            break
        if code in {"ERROR", "EXPIRED"}:
            raise InstagramError(f"container failed: {state.get('status')}")
        time.sleep(10)
    else:
        raise InstagramError("container did not finish in time")

    try:
        published = _check(
            requests.post(
                f"{GRAPH}/{version}/{user_id}/media_publish",
                data={"creation_id": container_id, "access_token": token},
                timeout=120,
            ),
            "publish",
        )
    except InstagramError as exc:
        text = str(exc)
        retryable = "transient Meta error" in text
        if retryable:
            raise InstagramUnknownError(
                f"publish outcome unknown (may have succeeded remotely): {text[:240]}"
            ) from exc
        raise
    except requests.RequestException as exc:
        raise InstagramUnknownError(
            f"publish outcome unknown (network: {type(exc).__name__}); "
            "reconcile before any retry") from exc
    media_id = str(published["id"])
    print(f"[instagram] published media id {media_id}")
    return media_id
