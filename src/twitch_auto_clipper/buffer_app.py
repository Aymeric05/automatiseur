"""TikTok through Buffer: each gaming Short published on YouTube is published on TikTok by Buffer.

TikTok refused this app's own access on 2026-12-17 (apps for personal use are not eligible), so the
video goes to Buffer, whose TikTok access is approved. BUFFER_API_KEY in .env, created in Buffer's
Settings > API with the posts, channels and assets scopes. Buffer keeps its own copy of the video.
API: https://developers.buffer.com (GraphQL; files go to uploads.buffer.com, 100 MB per request).
"""

from __future__ import annotations

import base64
import json
from pathlib import Path
import time
from typing import Any
import urllib.error
import urllib.request

API = "https://api.buffer.com"
UPLOADS = "https://uploads.buffer.com/uploads"
CAPTION_MAX_LENGTH = 2200  # TikTok, with a video attached (UTF-16 units)
MAX_UPLOAD_BYTES = 100 * 1000 * 1000
DAILY_POSTS = 4  # a gentle start on a new account (2026-12-28); Buffer's own limit is higher
CHECKS, CHECK_SECONDS = 20, 15  # TikTok usually takes a minute or two to accept a video

CREATE_POST = """mutation($input: CreatePostInput!) { createPost(input: $input) {
  ... on PostActionSuccess { post { id status } } ... on MutationError { message } } }"""


class BufferError(RuntimeError):
    """Raised when Buffer refuses a request or could not publish the post."""


def _send(url: str, key: str, data: bytes, headers: dict[str, str]) -> dict[str, Any]:
    request = urllib.request.Request(url, data=data, method="POST", headers={
        "Authorization": f"Bearer {key}", "User-Agent": "automatiseur/1.0", **headers})
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            return json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as error:
        raise BufferError(f"HTTP {error.code}: {error.read()[:300].decode(errors='replace')}") from None


def _query(key: str, query: str, variables: dict[str, Any] | None = None) -> dict[str, Any]:
    body = json.dumps({"query": query, "variables": variables or {}}).encode()
    answer = _send(API, key, body, {"Content-Type": "application/json"})
    if answer.get("errors"):
        raise BufferError("; ".join(str(error.get("message")) for error in answer["errors"])[:300])
    return answer["data"]


def tiktok_channel(key: str) -> tuple[str, str, str]:
    """The TikTok account connected to Buffer: organization id, channel id, name."""
    found = []
    for organization in _query(key, "{ account { organizations { id } } }")["account"]["organizations"]:
        channels = _query(key, "query($id: OrganizationId!) { channels(input: {organizationId: $id})"
                               " { id name service } }", {"id": organization["id"]})["channels"]
        found += [(organization["id"], c["id"], c["name"]) for c in channels if c["service"] == "tiktok"]
    if len(found) != 1:
        raise BufferError(f"{len(found)} comptes TikTok relies a Buffer (il en faut exactement un)")
    return found[0]


def _upload(path: Path, key: str, organization: str) -> str:
    video = path.read_bytes()
    if len(video) > MAX_UPLOAD_BYTES:
        raise BufferError(f"video de {len(video) // 1_000_000} Mo : plus que les 100 Mo d'un envoi")
    metadata = ",".join(f"{name} {base64.b64encode(value.encode()).decode()}"
                        for name, value in (("filename", path.name), ("organizationId", organization)))
    return _send(UPLOADS, key, video, {
        "Tus-Resumable": "1.0.0", "Content-Type": "application/offset+octet-stream",
        "Upload-Length": str(len(video)), "Upload-Metadata": metadata,
    })["id"]


def publish(path: Path, key: str, caption: str, sleep: Any = time.sleep) -> str:
    """Publish the video on TikTok now, publicly. Returns Buffer's post id.

    The status is read until TikTok has accepted or refused the video; still pending after
    ``CHECKS``, the post is left to Buffer, which finishes on its own.
    """
    organization, channel, _ = tiktok_channel(key)
    today = _query(key, "query($id: ChannelId!) { dailyPostingLimits(input: {channelIds: [$id]})"
                        " { isAtLimit sent scheduled } }", {"id": channel})["dailyPostingLimits"][0]
    if today["isAtLimit"] or today["sent"] + today["scheduled"] >= DAILY_POSTS:
        raise BufferError(f"limite de {DAILY_POSTS} videos TikTok par jour atteinte")
    caption = caption.encode("utf-16-le")[:CAPTION_MAX_LENGTH * 2].decode("utf-16-le", "ignore")
    result = _query(key, CREATE_POST, {"input": {
        "text": caption, "channelId": channel, "schedulingType": "automatic", "mode": "shareNow",
        "assets": [{"video": {"id": _upload(path, key, organization)}}],
    }})["createPost"]
    if not result.get("post"):
        raise BufferError(str(result.get("message") or "publication refusee"))
    post_id = result["post"]["id"]
    for _ in range(CHECKS):
        sleep(CHECK_SECONDS)
        try:
            post = _query(key, "query($id: PostId!) { post(input: {id: $id}) { status error { message } } }",
                          {"id": post_id})["post"]
        except (BufferError, OSError):
            continue  # created already: an unread status is not a failure
        if post["status"] == "sent":
            break
        if post["status"] == "error":
            raise BufferError(f"TikTok a refuse la video : {(post.get('error') or {}).get('message') or post_id}")
    return post_id
