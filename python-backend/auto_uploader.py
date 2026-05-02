"""YouTube OAuth2 authentication and video upload via YouTube Data API v3."""
import os
import time
import json
import urllib.parse
from pathlib import Path
from typing import Optional

import httpx

from auto_db import (
    get_tokens, save_tokens, update_access_token, clear_tokens,
)

GOOGLE_AUTH_URL  = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
YOUTUBE_UPLOAD   = "https://www.googleapis.com/upload/youtube/v3/videos"
YOUTUBE_CHANNELS = "https://www.googleapis.com/youtube/v3/channels"
YT_SCOPE = (
    "https://www.googleapis.com/auth/youtube.upload "
    "https://www.googleapis.com/auth/youtube.readonly"
)


def _creds() -> tuple[str, str]:
    client_id     = os.environ.get("GOOGLE_CLIENT_ID", "")
    client_secret = os.environ.get("GOOGLE_CLIENT_SECRET", "")
    return client_id, client_secret


def _redirect_uri() -> str:
    domain = os.environ.get("REPLIT_DOMAINS", "localhost:80").split(",")[0].strip()
    if "localhost" in domain:
        return f"http://localhost:80/proc/api/automation/auth/callback"
    return f"https://{domain}/proc/api/automation/auth/callback"


def build_auth_url(state: str = "clipforge") -> str:
    client_id, _ = _creds()
    params = {
        "client_id":     client_id,
        "redirect_uri":  _redirect_uri(),
        "response_type": "code",
        "scope":         YT_SCOPE,
        "access_type":   "offline",
        "prompt":        "consent",
        "state":         state,
    }
    return GOOGLE_AUTH_URL + "?" + urllib.parse.urlencode(params)


def exchange_code(code: str) -> dict:
    client_id, client_secret = _creds()
    r = httpx.post(GOOGLE_TOKEN_URL, data={
        "code":          code,
        "client_id":     client_id,
        "client_secret": client_secret,
        "redirect_uri":  _redirect_uri(),
        "grant_type":    "authorization_code",
    }, timeout=15)
    data = r.json()
    if "access_token" not in data:
        return {"error": data.get("error_description", str(data))}

    # Fetch channel info
    channel_name, channel_id = _fetch_channel_info(data["access_token"])
    save_tokens(
        access_token=data["access_token"],
        refresh_token=data.get("refresh_token", ""),
        expires_in=int(data.get("expires_in", 3500)),
        channel_name=channel_name,
        channel_id=channel_id,
    )
    return {"ok": True, "channel_name": channel_name, "channel_id": channel_id}


def _fetch_channel_info(access_token: str) -> tuple[str, str]:
    try:
        r = httpx.get(
            YOUTUBE_CHANNELS,
            params={"part": "snippet", "mine": "true"},
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=10,
        )
        items = r.json().get("items", [])
        if items:
            return items[0]["snippet"]["title"], items[0]["id"]
    except Exception:
        pass
    return "", ""


def get_valid_access_token() -> Optional[str]:
    tokens = get_tokens()
    if not tokens:
        return None
    if tokens["expires_at"] > int(time.time()):
        return tokens["access_token"]
    # Need to refresh
    client_id, client_secret = _creds()
    r = httpx.post(GOOGLE_TOKEN_URL, data={
        "refresh_token": tokens["refresh_token"],
        "client_id":     client_id,
        "client_secret": client_secret,
        "grant_type":    "refresh_token",
    }, timeout=15)
    data = r.json()
    access_token = data.get("access_token")
    if not access_token:
        return None
    update_access_token(access_token, int(data.get("expires_in", 3500)))
    return access_token


def upload_short(
    video_path: Path,
    title: str,
    description: str = "",
    tags: list | None = None,
    category_id: str = "22",
) -> dict:
    """Upload a Short to YouTube. Returns {ok, video_id, url} or {error}."""
    access_token = get_valid_access_token()
    if not access_token:
        return {"error": "Not authenticated with YouTube."}

    tags = tags or ["shorts", "viral", "fyp"]
    metadata = {
        "snippet": {
            "title":       title[:100],
            "description": description[:4900] + "\n\n#Shorts",
            "tags":        tags[:500],
            "categoryId":  category_id,
        },
        "status": {
            "privacyStatus":           "public",
            "selfDeclaredMadeForKids": False,
        },
    }

    file_size = video_path.stat().st_size

    # Step 1 — initiate resumable upload session
    try:
        r = httpx.post(
            f"{YOUTUBE_UPLOAD}?uploadType=resumable&part=snippet,status",
            headers={
                "Authorization":          f"Bearer {access_token}",
                "Content-Type":           "application/json; charset=UTF-8",
                "X-Upload-Content-Type":  "video/mp4",
                "X-Upload-Content-Length": str(file_size),
            },
            content=json.dumps(metadata).encode(),
            timeout=30,
        )
    except Exception as e:
        return {"error": f"Upload initiation failed: {e}"}

    upload_url = r.headers.get("Location", "")
    if not upload_url:
        return {"error": f"No upload URL returned: {r.text[:300]}"}

    # Step 2 — stream the video bytes
    try:
        with open(video_path, "rb") as fh:
            r2 = httpx.put(
                upload_url,
                content=fh.read(),
                headers={"Content-Type": "video/mp4"},
                timeout=600,
            )
    except Exception as e:
        return {"error": f"Upload transfer failed: {e}"}

    if r2.status_code in (200, 201):
        data = r2.json()
        vid_id = data.get("id", "")
        return {"ok": True, "video_id": vid_id, "url": f"https://youtube.com/shorts/{vid_id}"}

    return {"error": f"Upload failed ({r2.status_code}): {r2.text[:300]}"}


def revoke() -> None:
    tokens = get_tokens()
    if tokens and tokens.get("access_token"):
        try:
            httpx.post(
                "https://oauth2.googleapis.com/revoke",
                params={"token": tokens["access_token"]},
                timeout=10,
            )
        except Exception:
            pass
    clear_tokens()
