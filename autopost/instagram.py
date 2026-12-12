"""Instagram Reels publish with the free Graph API (resumable upload)."""
from __future__ import annotations

import time
from pathlib import Path

import requests

from . import config

GRAPH = "https://graph.facebook.com"
RUPLOAD = "https://rupload.facebook.com"


class InstagramError(RuntimeError):
    pass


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


def _check(resp: requests.Response, what: str) -> dict:
    try:
        data = resp.json()
    except ValueError:
        raise InstagramError(f"{what}: unexpected reply ({resp.status_code})") from None
    if resp.status_code >= 400 or "error" in data:
        error = data.get("error", data)
        raise InstagramError(f"{what}: {error}")
    return data


def publish_reel(video: Path, caption: str, share_to_feed: bool = True) -> str:
    version = _version()
    token = _token()
    user_id = _user_id()
    size = video.stat().st_size

    created = _check(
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
    )
    container_id = created["id"]
    upload_uri = created.get("uri") or f"{RUPLOAD}/ig-api-upload/{version}/{container_id}"
    print(f"[instagram] container {container_id}")

    with open(video, "rb") as handle:
        payload = handle.read()
    _check(
        requests.post(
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
    )
    print("[instagram] video sent, waiting for processing")

    for _ in range(30):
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

    published = _check(
        requests.post(
            f"{GRAPH}/{version}/{user_id}/media_publish",
            data={"creation_id": container_id, "access_token": token},
            timeout=120,
        ),
        "publish",
    )
    media_id = published["id"]
    print(f"[instagram] published media id {media_id}")
    return media_id
