"""Where the important part of a screen-sharing stream is, to center its Shorts on it.

A Short keeps only a vertical strip of about a third of the stream's width.
When the streamer shows their screen, what matters (the video, the chart, the
game) is often off-center, pushed aside by the chat, a facecam or other
windows; Gemini looks at low-res frames spread over each Short and says where it is.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
import subprocess
from typing import Any

from .gemini_evaluation import LIGHT_MODEL, _generate_json
from .twitch import resolve_twitch_video_url, seek_input, vod_url

FOCUS_MODEL = LIGHT_MODEL  # spares the main models' quota for the selections and the trimming
FRAME_HEIGHT = 360  # low-res rendition: a few MB for all the frames of a VOD
FRAME_SIZE = "480:270"
MAX_FACECAM_WIDTH = 0.45  # wider than this share of the stream, it is no webcam overlay
# Twitch categories filmed with a camera: their Shorts stay centered.
IRL_CATEGORIES = frozenset({
    "irl", "travel & outdoors", "food & drink", "fitness & health", "pools, hot tubs, and beaches",
})
# The two YouTube channels: video games (LiveActions!), and everything else (IRL, Just
# Chatting, podcasts, roleplay and sketches outside games...).
GAMING_CHANNEL = "gaming"
IRL_CHANNEL = "irl"
# Twitch categories that are not a video game, when no frame tells the moment's content.
NON_GAMING_CATEGORIES = IRL_CATEGORIES | frozenset({
    "just chatting", "talk shows & podcasts", "music", "sports", "special events", "art", "asmr",
    "makers & crafting", "science & technology", "animals, aquariums, and zoos", "beauty & body art",
    "politics", "software and game development",
})
FOCUS_SCHEMA = {
    "type": "object",
    "properties": {
        "frames": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "index": {"type": "integer"},
                    "scene": {"type": "string", "enum": ["screen", "camera"]},
                    "box_2d": {"type": "array", "items": {"type": "number"}},
                    "gaming": {"type": "boolean"},
                    "facecam_box": {"type": "array", "items": {"type": "number"}},
                },
                "required": ["index", "scene", "box_2d", "gaming"],
            },
        }
    },
    "required": ["frames"],
}
PROMPT = (
    "Chaque image vient d'un live Twitch. Le Short sera un recadrage vertical 9:16 qui ne garde "
    "qu'une bande verticale d'environ un tiers de la largeur de l'image, sur toute sa hauteur : "
    "il faut choisir ou la placer. Pour chaque image, donne la boite box_2d [ymin, xmin, ymax, xmax] "
    "(normalisee de 0 a 1000), la plus serree possible, de l'element que le spectateur doit voir : "
    "ce que le streamer montre et commente (la personne qui parle dans la video, le graphique, la "
    "question, le produit, le personnage du joueur ou l'action du jeu), pas toute la fenetre ni "
    "toute la page. Ce n'est jamais le chat, les notifications, la barre du navigateur ou des "
    "taches, les marges vides, ni la webcam du streamer placee dans un coin ou a cote de ce qu'il "
    'montre. scene vaut "screen" quand le streamer montre son ecran (jeu, navigateur, video), '
    '"camera" quand l\'image est la webcam du streamer en plein cadre ou une scene filmee en IRL '
    "(la boite couvre alors la personne ou l'action filmee). gaming vaut true quand ce qu'on "
    "voit est un jeu video : une partie jouee par le streamer (GTA RP compris), un menu de jeu, "
    "ou une partie ou une competition de jeu video regardee ; false pour tout le reste : webcam, "
    "scene IRL, sketch ou roleplay hors jeu, podcast, discussion, site web, et toute video qui "
    "n'est pas un jeu, en particulier un vrai match de sport, une emission de tele ou un film "
    "(des joueurs filmes par une camera, meme a un evenement e-sport). Quand scene vaut "
    '"screen" et que la webcam du streamer est incrustee par-dessus (un cadre ou l\'on voit son '
    "visage), facecam_box est la boite [ymin, xmin, ymax, xmax] (0 a 1000) de ce cadre webcam ; "
    "liste vide sinon. Retourne un JSON "
    '{"frames":[{"index":1,"scene":"screen","box_2d":[0,0,1000,1000],"gaming":true,"facecam_box":[]}]}.'
)


def short_channel(gaming: bool | None, game_name: str) -> str:
    """The channel of a Short: what its frame shows, else its stream's Twitch category."""
    if isinstance(gaming, bool):
        return GAMING_CHANNEL if gaming else IRL_CHANNEL
    return IRL_CHANNEL if game_name.strip().lower() in NON_GAMING_CATEGORIES else GAMING_CHANNEL


def find_focus(
    vod_id: str,
    times: list[float],
    model: str = FOCUS_MODEL,
    quota_dir: Path | None = None,
    daily_limit: int = 20,
    fallback_models: tuple[str, ...] = (),  # the light model only (see gemini_evaluation.LIGHT_MODEL)
) -> list[dict[str, Any]]:
    """What each time of the VOD shows, in one request (see ``parse_focus``)."""
    from google.genai import types

    url = resolve_twitch_video_url(vod_url(vod_id), max_height=FRAME_HEIGHT)
    contents: list[Any] = [PROMPT]
    for index, seconds in enumerate(times, start=1):
        seek, source = seek_input(url, seconds)
        frame = subprocess.run(
            ["ffmpeg", "-v", "error", *seek, "-i", source, "-frames:v", "1",
             "-vf", f"scale={FRAME_SIZE}", "-f", "mjpeg", "-"],
            stdin=subprocess.DEVNULL, capture_output=True, check=True, timeout=120,
        ).stdout
        contents += [f"Image {index} :", types.Part.from_bytes(data=frame, mime_type="image/jpeg")]
    text, _ = _generate_json(contents, FOCUS_SCHEMA, model, quota_dir, daily_limit, fallback_models)
    return parse_focus(text, len(times))


def parse_focus(text: str, count: int) -> list[dict[str, Any]]:
    """Per frame of Gemini's answer: ``focus_x``, the center (0 to 1) of what matters on a
    screen (none for a camera shot: that Short stays centered), and ``gaming``, whether
    it shows a video game. A missing or invalid value is left out."""
    found: list[dict[str, Any]] = [{} for _ in range(count)]
    try:
        frames = json.loads(text).get("frames")
    except (json.JSONDecodeError, AttributeError):
        return found
    for item in frames if isinstance(frames, list) else []:
        index = item.get("index") if isinstance(item, dict) else None
        if not isinstance(index, int) or not 1 <= index <= count:
            continue
        if isinstance(item.get("gaming"), bool):
            found[index - 1]["gaming"] = item["gaming"]
        box = item.get("box_2d")
        if (
            item.get("scene") == "screen"
            and isinstance(box, list) and len(box) == 4
            and all(isinstance(value, (int, float)) for value in box)
            and 0 <= box[1] < box[3] <= 1000
        ):
            found[index - 1]["focus_x"] = round((box[1] + box[3]) / 2000, 3)
            cam = item.get("facecam_box")
            if (
                isinstance(cam, list) and len(cam) == 4
                and all(isinstance(value, (int, float)) for value in cam)
                and 0 <= cam[0] < cam[2] <= 1000 and 0 <= cam[1] < cam[3] <= 1000
                and cam[3] - cam[1] <= MAX_FACECAM_WIDTH * 1000  # an overlay, not a full camera shot
            ):
                # [left, top, right, bottom], 0 to 1 of the stream.
                found[index - 1]["facecam"] = [cam[1] / 1000, cam[0] / 1000, cam[3] / 1000, cam[2] / 1000]
    return found


STILL_SIZE = (72, 128)  # the strip measured, in pixels (grey)
STILL_LEVEL = 10  # a pixel changed between two frames a quarter second apart (0-255 grey levels)
MOVING_SHARE = 0.004  # a frame moves when this share of its pixels changed (about 37 of 9216)
CROP_SHARE = 0.357  # width of the stream a Short shows (see vod_shorts: 1220 of 3413 pixels)


def still_share(vod_id: str, start: float, end: float, focus_x: float | None = None,
                facecam: list[float] | None = None) -> float:
    """Share of the Short's frames where the game screen does not move at all (0: always moving).

    Only the strip the Short shows is measured, its webcam overlay (``facecam``: left, top,
    right, bottom, 0 to 1) masked out: the screen is what must move, not the streamer's face.
    A frame counts as moving as soon as a small part of the screen changes (a case opening
    scrolling, a cursor, a counter): a frozen menu or a still picture comes close to 1.
    """
    import numpy as np

    url = resolve_twitch_video_url(vod_url(vod_id), max_height=FRAME_HEIGHT)
    center = 0.5 if focus_x is None else min(max(focus_x, CROP_SHARE / 2), 1 - CROP_SHARE / 2)
    mask = ""
    if facecam:
        left, top, right, bottom = facecam
        mask = f"drawbox=x=iw*{left:.3f}:y=ih*{top:.3f}:w=iw*{right - left:.3f}:h=ih*{bottom - top:.3f}:color=black:t=fill,"
    seek, source = seek_input(url, start)
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", *seek, "-t", str(end - start), "-i", source,
         "-vf", f"{mask}crop=iw*{CROP_SHARE}:ih:iw*{center - CROP_SHARE / 2:.3f}:0,"
                f"scale={STILL_SIZE[0]}:{STILL_SIZE[1]},fps=4,format=gray",
         "-f", "rawvideo", "-"],
        stdin=subprocess.DEVNULL, capture_output=True, check=True, timeout=300,
    ).stdout
    width, height = STILL_SIZE
    frames = np.frombuffer(raw, np.uint8)[: len(raw) // (width * height) * width * height].reshape(-1, height, width).astype(float)
    if len(frames) < 2:
        return 0.0
    moving = (np.abs(np.diff(frames, axis=0)) > STILL_LEVEL).mean(axis=(1, 2))  # share of the screen that changed
    return float((moving < MOVING_SHARE).mean())


SCENE_THRESHOLD = 0.3  # FFmpeg scene score (0 to 1) from which the picture changes shot
MIN_SCENE_SECONDS = 1.5  # shorter shots are framed with their neighbour


def scene_cuts(vod_id: str, start: float, end: float) -> list[float]:
    """The times (live seconds) where the picture changes shot between ``start`` and ``end``
    (webcam full screen, then a shared screen...), so each shot gets its own framing."""
    url = resolve_twitch_video_url(vod_url(vod_id), max_height=FRAME_HEIGHT)
    seek, source = seek_input(url, start)
    log = subprocess.run(
        ["ffmpeg", "-v", "info", *seek, "-t", str(end - start), "-i", source, "-an",
         "-vf", f"scale=160:90,select='gt(scene,{SCENE_THRESHOLD})',showinfo", "-f", "null", "-"],
        stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace", timeout=300,
    ).stderr
    cuts: list[float] = []
    for offset in re.findall(r"pts_time:([\d.]+)", log):
        moment = start + float(offset)
        if moment - (cuts[-1] if cuts else start) >= MIN_SCENE_SECONDS and end - moment >= MIN_SCENE_SECONDS:
            cuts.append(round(moment, 2))
    return cuts
