"""The LiveActions! Instagram account (@liveactionss): each gaming Short published on YouTube is
published there too, as a Reel.

Instagram API with Facebook (unified) login, app "LiveActions Publisher". The token is a system
user token that never expires, kept in .env (INSTAGRAM_ACCESS_TOKEN, with INSTAGRAM_USER_ID).
The video is sent from this computer (resumable upload), so no public URL is needed:
create a container, upload the bytes, wait for Instagram to process them, publish.
"""

from __future__ import annotations

import json
from pathlib import Path
import time
from typing import Any
import urllib.error
import urllib.parse
import urllib.request

GRAPH = "https://graph.facebook.com/v23.0"
CAPTION_MAX_LENGTH = 2200
PROCESSING_TIMEOUT_SECONDS = 600


class InstagramError(RuntimeError):
    """Raised when Instagram refuses a request or fails to process the video."""


def _request(url: str, token: str, data: bytes | None = None, headers: dict[str, str] | None = None,
             method: str = "GET") -> dict[str, Any]:
    request = urllib.request.Request(url, data=data, method=method,
                                     headers={"Authorization": f"OAuth {token}", **(headers or {})})
    try:
        with urllib.request.urlopen(request, timeout=300) as response:
            return json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as error:
        raise InstagramError(f"HTTP {error.code}: {error.read()[:300].decode(errors='replace')}") from None


def publish_reel(path: Path, token: str, user_id: str, caption: str,
                 sleep: Any = time.sleep, timeout: float = PROCESSING_TIMEOUT_SECONDS) -> str:
    """Publish the video as a Reel (also shown in the profile grid). Returns the media id."""
    query = urllib.parse.urlencode({"media_type": "REELS", "upload_type": "resumable",
                                    "caption": caption[:CAPTION_MAX_LENGTH]})
    # Instagram gives up on an upload it has not processed within about 33 s ("ProcessingFailedError"):
    # 7 of 10 original Shorts (tested 2026-12-21). The owner prefers a Reel not sent to a lower quality
    # one: always the original file, tried once more in a fresh container.
    video = path.read_bytes()
    for attempt in (1, 2):
        container = _request(f"{GRAPH}/{user_id}/media?{query}", token, method="POST")
        try:
            _request(container["uri"], token, data=video, method="POST",
                     headers={"offset": "0", "file_size": str(len(video))})
            break
        except InstagramError:
            if attempt == 2:
                raise
    waited = 0.0
    while True:
        status = _request(f"{GRAPH}/{container['id']}?fields=status_code,status", token)
        if status.get("status_code") == "FINISHED":
            break
        if status.get("status_code") in ("ERROR", "EXPIRED") or waited >= timeout:
            raise InstagramError(f"Video not processed: {status.get('status') or status.get('status_code')}")
        sleep(10)
        waited += 10
    published = _request(f"{GRAPH}/{user_id}/media_publish?creation_id={container['id']}", token, method="POST")
    return published["id"]
