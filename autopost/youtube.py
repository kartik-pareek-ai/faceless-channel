"""YouTube Shorts upload with the free Data API."""
from __future__ import annotations

import json
import re
import time
from datetime import date
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload

from . import config

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
]


class YouTubeError(RuntimeError):
    pass


class YouTubePublicationError(YouTubeError):
    """YouTube accepted the request but the video was rejected or failed."""

    def __init__(self, message: str, *, video_id: str | None = None, status: str = "rejected"):
        super().__init__(message)
        self.video_id = str(video_id) if video_id else None
        self.status = status


class UploadReceipt(str):
    """String video id that also carries the verified publication state."""

    def __new__(cls, video_id: str, *, status: str = "confirmed", url: str | None = None,
                error: str = ""):
        obj = super().__new__(cls, str(video_id))
        obj.video_id = str(video_id)
        obj.status = status
        obj.url = url or f"https://www.youtube.com/watch?v={video_id}"
        obj.error = error
        return obj


def _parse_iso_duration(value: str) -> float | None:
    m = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+(?:\.\d+)?)S)?", str(value or ""))
    if not m:
        return None
    hours, minutes, seconds = m.groups()
    return int(hours or 0) * 3600 + int(minutes or 0) * 60 + float(seconds or 0)


def verify_publication(video_id: str, *, expected_privacy: str | None = None,
                       timeout: float = 900, poll: float = 15,
                       sleep=time.sleep, service=None, max_polls: int | None = None) -> UploadReceipt:
    """Read-only check of YouTube upload/processing status.

    Returns status="confirmed" only after YouTube reports the upload as
    processed and not rejected. Returns status="processing" when the timeout
    expires, so the caller can save the id and verify again later without a
    second upload. A rejected/failed video raises YouTubePublicationError.
    """
    service = service or get_service(interactive=False)
    deadline = time.time() + max(0.0, float(timeout))
    polls = 0
    while True:
        resp = service.videos().list(part="status,processingDetails", id=video_id).execute()
        items = resp.get("items") or []
        if items:
            item = items[0]
            st = item.get("status") or {}
            pd = item.get("processingDetails") or {}
            upload_status = str(st.get("uploadStatus") or "").lower()
            proc_status = str(pd.get("processingStatus") or "").lower()
            privacy = st.get("privacyStatus")
            if upload_status in ("failed", "rejected", "deleted") or proc_status in ("failed", "terminated"):
                reason = pd.get("processingFailureReason") or st.get("rejectionReason") or upload_status or proc_status
                raise YouTubePublicationError(
                    f"YouTube publication failed: {reason}",
                    video_id=video_id, status="rejected")
            if expected_privacy and privacy and privacy != expected_privacy:
                raise YouTubePublicationError(
                    f"YouTube privacy is {privacy!r}, expected {expected_privacy!r}",
                    video_id=video_id, status="rejected")
            if upload_status == "processed" and proc_status in ("", "succeeded"):
                return UploadReceipt(video_id, status="confirmed")
        polls += 1
        if max_polls is not None and polls >= max_polls:
            return UploadReceipt(video_id, status="processing")
        if time.time() >= deadline:
            return UploadReceipt(video_id, status="processing")
        sleep(poll)


def find_uploaded_match(title: str, *, day: str = "", duration_seconds=None,
                        privacy: str | None = None, limit: int = 25,
                        service=None) -> str | None:
    """Strong read-only match: exact title + day window + duration (+ privacy).

    A title alone is never proof. Duration and upload day (plus privacy when
    known) must also match before an existing upload can be used as a receipt.
    """
    title = (title or "").strip()
    day = (day or "").strip()[:10]
    if not title or not day or duration_seconds is None:
        return None
    try:
        wanted = date.fromisoformat(day)
    except ValueError:
        return None
    try:
        recent = recent_uploads(limit)
    except Exception:  # noqa: BLE001
        return None
    candidates = []
    for item in recent:
        if str(item.get("title") or "").strip() != title:
            continue
        try:
            published = date.fromisoformat(str(item.get("published") or "")[:10])
        except ValueError:
            continue
        if abs((published - wanted).days) <= 1:
            candidates.append(str(item.get("video_id") or ""))
    candidates = [c for c in candidates if c]
    if not candidates:
        return None
    svc = service or get_service(interactive=False)
    resp = svc.videos().list(part="snippet,status,contentDetails",
                             id=",".join(candidates)).execute()
    for item in resp.get("items") or []:
        sn = item.get("snippet") or {}
        if str(sn.get("title") or "").strip() != title:
            continue
        st = item.get("status") or {}
        if privacy and st.get("privacyStatus") and st.get("privacyStatus") != privacy:
            continue
        duration = _parse_iso_duration((item.get("contentDetails") or {}).get("duration"))
        if duration is None:
            continue
        tol = max(1.5, float(duration_seconds) * 0.02)
        if abs(duration - float(duration_seconds)) <= tol:
            return str(item.get("id"))
    return None


def _client_config() -> dict:
    secret_file = config.get("YT_CLIENT_SECRET_FILE")
    path = Path(secret_file) if secret_file else config.YT_CLIENT_SECRET
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        if "installed" in data or "web" in data:
            return {"installed" if "installed" in data else "web": data.get("installed") or data["web"]}

    client_id = config.get("YT_CLIENT_ID")
    client_secret = config.get("YT_CLIENT_SECRET")
    if client_id and client_secret:
        return {
            "installed": {
                "client_id": client_id,
                "client_secret": client_secret,
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "redirect_uris": ["http://localhost"],
            }
        }
    raise YouTubeError(
        "YouTube client secrets missing. Put youtube_client_secret.json in the project "
        "folder, or set YT_CLIENT_ID and YT_CLIENT_SECRET in .env."
    )


def get_service(interactive: bool = True):
    creds = None
    if config.YT_TOKEN.exists():
        creds = Credentials.from_authorized_user_file(str(config.YT_TOKEN), SCOPES)
    # Purana token sirf upload scope ka ho sakta hai. Views padhne ke liye
    # readonly bhi chahiye. Scope kam ho to token naya authorize maangega.
    scopes_have = set(getattr(creds, "scopes", None) or []) if creds else set()
    scopes_ok = set(SCOPES) <= scopes_have if scopes_have else True
    if creds and creds.expired and creds.refresh_token and scopes_ok:
        try:
            creds.refresh(Request())
            try:
                config.YT_TOKEN.write_text(creds.to_json(), encoding="utf-8")
            except Exception:  # noqa: BLE001 - save fail ho to bhi ye run chalega
                pass
        except Exception as exc:  # purana token toota hai to re-auth maango
            if not interactive:
                raise YouTubeError(
                    "पुराना token काम नहीं कर रहा। PC पर एक बार "
                    "python -m autopost.main auth चलाओ।"
                ) from exc
            raise
    if not creds or not creds.valid or not scopes_ok:
        if not interactive:
            raise YouTubeError(
                "token scope kam hai (readonly nahi mila). Local PC par ek baar "
                "python -m autopost.main auth chalao, token browser se naya banega."
            )
        flow = InstalledAppFlow.from_client_config(_client_config(), SCOPES)
        creds = flow.run_local_server(port=0)
        config.YT_TOKEN.write_text(creds.to_json(), encoding="utf-8")
        print(f"[youtube] saved login to {config.YT_TOKEN.name}")
    return build("youtube", "v3", credentials=creds)


def recent_uploads(limit: int = 25) -> list[dict]:
    """Read-only list of our own last ``limit`` uploads.

    Uses the channel's own uploads playlist (1 quota unit, no search call).
    Each item has ``title``, ``video_id`` and ``published`` (YYYY-MM-DD, UTC).
    This only reads: it never uploads, edits or deletes anything.
    """
    if limit <= 0:
        return []
    limit = min(int(limit), 50)
    service = get_service(interactive=False)
    channels = service.channels().list(part="contentDetails", mine=True).execute()
    items = channels.get("items") or []
    if not items:
        raise YouTubeError("channel lookup returned no channel")
    playlists = (items[0].get("contentDetails") or {}).get("relatedPlaylists") or {}
    uploads = playlists.get("uploads")
    if not uploads:
        raise YouTubeError("channel has no uploads playlist")
    resp = service.playlistItems().list(
        playlistId=uploads, part="snippet", maxResults=limit).execute()
    out: list[dict] = []
    for item in resp.get("items") or []:
        snip = item.get("snippet") or {}
        title = str(snip.get("title") or "")
        vid = str((snip.get("resourceId") or {}).get("videoId") or "")
        if title and vid:
            out.append({"title": title, "video_id": vid,
                        "published": str(snip.get("publishedAt") or "")[:10]})
    return out


def recent_upload_ids(limit: int = 25) -> dict[str, str]:
    """Read-only map of title -> video id for our own last ``limit`` uploads."""
    out: dict[str, str] = {}
    for item in recent_uploads(limit):
        out.setdefault(item["title"], item["video_id"])
    return out


def find_recent_upload(title: str, limit: int = 25, day: str = "") -> str | None:
    """Read-only: same title AND about the same upload day. Never uploads.

    A title alone is not proof: the same title can exist from an older run.
    So a match needs the intent day too (one day of slack for UTC vs IST).
    """
    title = (title or "").strip()
    day = (day or "").strip()[:10]
    if not title or not day:
        return None
    try:
        wanted = date.fromisoformat(day)
    except ValueError:
        return None
    for item in recent_uploads(limit):
        if item["title"].strip() != title:
            continue
        try:
            published = date.fromisoformat(item["published"])
        except ValueError:
            continue
        if abs((published - wanted).days) <= 1:
            return item["video_id"]
    return None


def upload(video: Path, title: str, description: str, tags: list[str],
           privacy: str | None = None) -> str:
    """Upload one video. ``privacy=None`` means "use YT_PRIVACY" (default private)."""
    privacy = privacy or config.yt_privacy()
    if privacy not in config.YT_PRIVACY_VALUES:
        raise ValueError(
            f"privacy={privacy!r} is invalid. Use one of: {', '.join(config.YT_PRIVACY_VALUES)}."
        )
    service = get_service()
    body = {
        "snippet": {
            "title": title[:100],
            "description": description[:4900],
            "tags": tags[:30],
            "categoryId": "28",
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": False,
        },
    }
    media = MediaFileUpload(str(video), chunksize=8 * 1024 * 1024, resumable=True, mimetype="video/mp4")
    request = service.videos().insert(part="snippet,status", body=body, media_body=media)

    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            print(f"[youtube] uploaded {int(status.progress() * 100)}%")
    video_id = str(response["id"])
    receipt = verify_publication(video_id, expected_privacy=privacy, service=service)
    if receipt.status == "confirmed":
        print(f"[youtube] confirmed processed: https://youtube.com/shorts/{video_id}")
    else:
        print(f"[youtube] upload accepted; processing still pending for {video_id}")
    return receipt
