"""The LiveActions! Facebook Page: each gaming Short published on YouTube is published there too, as a Reel.

Same Meta app and system user as Instagram (see instagram.py). The Page token comes from the system
user token (FACEBOOK_PAGE_ID in .env; the system user needs pages_manage_posts on the Page).
Reels API: start an upload, send the bytes from this computer, finish with the caption.
"""

from __future__ import annotations

from pathlib import Path
import urllib.parse

from .instagram import GRAPH, InstagramError, _request

UPLOAD = "https://rupload.facebook.com/video-upload/v23.0"


def page_token(user_token: str, page_id: str) -> str:
    return _request(f"{GRAPH}/{page_id}?fields=access_token", user_token)["access_token"]


def publish_reel(path: Path, user_token: str, page_id: str, caption: str) -> str:
    """Publish the video as a Reel of the Page. Returns the video id."""
    token = page_token(user_token, page_id)
    video_id = _request(f"{GRAPH}/{page_id}/video_reels?upload_phase=start", token, method="POST")["video_id"]
    video = path.read_bytes()
    _request(f"{UPLOAD}/{video_id}", token, data=video, method="POST",
             headers={"offset": "0", "file_size": str(len(video))})
    query = urllib.parse.urlencode({"upload_phase": "finish", "video_id": video_id,
                                    "video_state": "PUBLISHED", "description": caption})
    if not _request(f"{GRAPH}/{page_id}/video_reels?{query}", token, method="POST").get("success"):
        raise InstagramError("Facebook refused to publish the Reel")
    return video_id
