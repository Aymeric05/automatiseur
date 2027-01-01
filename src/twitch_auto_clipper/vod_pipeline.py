"""End-to-end automation for one acquired Twitch VOD.

Order: transcription + chat -> heuristic candidates -> Gemini selection within
the clip budget -> Shorts generation -> metadata. Each stage is delegated to its
existing module and is resumable on its own (existing transcript/chat/selection/
Shorts are reused), so running the pipeline again only redoes the work that is
missing. Publication is separate: ``VODShortsUploader.publish_next`` uploads the
best Shorts of all completed VODs.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
import json
import re
import statistics
from pathlib import Path
import shutil
import time
from typing import Any, Callable

from . import experiments
from .competitors import format_guide
from .focus import IRL_CATEGORIES, short_channel
from .highlights import EXCITEMENT_DB, _overlap_ratio, expand_moment, split_sentences
from .trimming import MAX_SECONDS, snap_ends
from .profanity import MAX_SWEARS, has_slur, swear_count
from .video import audio_levels
from .shorts_upload import RESERVE_MAX_AGE
from .shorts_metadata import ShortMetadata, ShortMetadataError, build_short_metadata, clip_transcript_text
from .vod_acquisition import (
    MAX_ATTEMPTS,
    TwitchVODAcquisitionManager,
    VODAcquisitionResult,
    format_vod_acquisition_result,
)
from .vod_highlights import (
    VODHighlightSelectionResult,
    VODHighlightSelector,
    format_vod_highlight_selection,
)
from .vod_processing import (
    VODProcessingPipeline,
    VODProcessingResult,
    format_vod_processing_result,
)
from .vod_shorts import (
    COLD_OPEN_MIN_START,
    ShortsGenerationError,
    clip_id,
    VODShortsGenerationResult,
    VODShortsGenerator,
    format_vod_shorts_result,
)

READY_ACQUISITION_STATUSES = frozenset({"downloaded", "already_downloaded", "already_processed"})
# Gemini answers 429 when the project's quota is used up (the free tier allows
# 20 requests a day) and 503 when the model is overloaded: the VOD then waits,
# without counting a failed attempt, instead of being abandoned.
GEMINI_WAIT = timedelta(minutes=30)
# Asked for many moments, Gemini calls almost everything "interesting": below
# this score (0-100) a moment is neither rendered nor published.
MIN_GEMINI_SCORE = 60
# A Short whose picture is still in more than this share of its frames is never rendered.
MAX_STILL_SHARE = 0.5
# The score a VOD's best moment is assumed to reach before Gemini sees it: if even that could not
# enter the reserve, the VOD costs no transcription and no Gemini request.
BEST_POSSIBLE_SCORE = 95
# One length per band the ranking gives points to (performance.features): trimming may end in any of them.
LENGTHS_TRIED = (20.0, 32.0, 50.0)
# Music in a moment (shares of its frames, see music.py): beyond these, a non-game moment has
# music (a song sung shows only in the whole sound, an instrumental best once the voices are
# removed); a game's own soundtrack reaches 0.4-0.5 once voices are removed, hence its own bar.
MAX_MUSIC_WHOLE = 0.15
MAX_MUSIC_REST = 0.3
GAME_MAX_MUSIC = 0.45
# Games whose music is mostly licensed songs (GTA's car radios): judged like a stream's music, not
# like a soundtrack. An xQc GTA 6 Short (34 % music, loud -8 dB) got a music warning (2026-11-19).
LICENSED_MUSIC_GAMES = re.compile(r"\b(grand theft auto|gta)\b", re.IGNORECASE)
# Very loud instrumental music under a moment Gemini scores this high or more: removed, the Short
# kept. Measured on real videos (2026-11-06): with the music's part above -13 dB, Demucs removed
# 13 to 24 dB of it every time; below, sometimes only 4 to 9 dB. Quieter music or a song: dropped.
LOUD_MUSIC_REST = 0.5
LOUD_MUSIC_DB = -13.0
KEEP_SCORE = 85
# Where in each Short (share of its length) Gemini looks to frame it.
FOCUS_SAMPLES = (0.2, 0.5, 0.8)
LEAD_IN_ANALYSIS_SECONDS = 20  # audio examined before a moment to find what triggers it
MAX_SHORT_OVERLAP = 0.3  # widened moments sharing more of the shorter one are near-duplicates
# A temporary file untouched this long belongs to a run cut short (closed window, sleep,
# crash): a live download, render or transcription rewrites its files every few minutes.
STALE_TEMP_SECONDS = 6 * 3600
MANIFEST_MAX_AGE = timedelta(days=30)  # longer than any Short of the same live stays in the reserve
FILE_ID = re.compile(r"\d+(p\d+)?")  # a VOD id, or "<vod id>p<n>" for a part of a live
# ".temp.": the audio conversion yt-dlp leaves behind when the app is closed during it.
TEMP_MARKERS = (".tmp", ".temp.", ".part", ".ytdl", "_hook.png", ".ass")
GEMINI_UNAVAILABLE_MARKERS = ("429", "resource_exhausted", "exceeded", "quota", "503", "unavailable", "high demand")


def _gemini_retry_at(message: str | None) -> datetime | None:
    """When to try Gemini again, or None if the error is not about its availability."""
    text = (message or "").lower()
    if not any(marker in text for marker in GEMINI_UNAVAILABLE_MARKERS):
        return None
    delay = re.search(r"retrydelay['\"]?\s*:\s*['\"]?(\d+)s", text)  # given by Google with a 429
    wait = timedelta(seconds=int(delay.group(1)) + 60) if delay else GEMINI_WAIT
    return datetime.now(timezone.utc) + wait


@dataclass(frozen=True)
class VODAutomationResult:
    vod_id: str | None
    status: str  # "completed" | "waiting_gemini" | "partial" | "skipped" | "error"
    processing: VODProcessingResult | None = None
    selection: VODHighlightSelectionResult | None = None
    shorts: VODShortsGenerationResult | None = None
    metadata: tuple[tuple[str, ShortMetadata], ...] = ()
    message: str | None = None
    retry_at: datetime | None = None  # waiting_gemini: when Gemini should be back
    timings: tuple[tuple[str, float], ...] = ()  # seconds spent in each stage (where the time goes)


class VODAutomationPipeline:
    """Chain the existing VOD stages and stop as soon as a required one fails.

    ``acquisition.downloaded_path`` is what gets transcribed (the VOD audio or a
    full video). ``video_source`` gives the video the Shorts are cut from (by
    default that same file); it is only called when a Short must be rendered.
    With ``delete_sources_on_success``, the downloaded audio and the chat files
    are deleted once the VOD is completed; transcript, selection, manifest and
    Shorts are kept (Shorts until they are published or too old).
    With ``delete_sources_on_success``, the transcript and selections go too:
    only the Shorts and the manifest stay.
    """

    def __init__(
        self,
        processing_pipeline: VODProcessingPipeline | None = None,
        highlight_selector: VODHighlightSelector | None = None,
        shorts_generator: VODShortsGenerator | None = None,
        output_dir: Path = Path("data/output"),
        video_source: Callable[[VODAcquisitionResult], Path | str] | None = None,
        delete_sources_on_success: bool = False,
        focus_finder: Callable[[str, list[float]], list[dict[str, Any]]] | None = None,
        scene_finder: Callable[[str, float, float], list[float]] | None = None,
        moment_trimmer: Callable[..., list[dict[str, Any] | None]] | None = None,
        reserve_gate: Callable[..., bool] | None = None,  # (moment, login, vod_id, budget, ahead=0)
        skip_gaming_emotion: bool = False,
        still_checker: Callable[..., float] | None = None,
        speaker_finder: Callable[[Path, list[dict[str, Any]], list[dict[str, Any]]], list[list[list[float]]]] | None = None,
        music_checker: Callable[[Path, float, float], dict[str, float]] | None = None,
    ) -> None:
        self.output_dir = output_dir
        self.processing_pipeline = processing_pipeline or VODProcessingPipeline(output_dir)
        self.highlight_selector = highlight_selector or VODHighlightSelector(output_dir)
        self.shorts_generator = shorts_generator or VODShortsGenerator(output_dir)
        self.video_source = video_source
        self.delete_sources_on_success = delete_sources_on_success
        # Where to center each Short of a screen-sharing stream (see focus.find_focus).
        self.focus_finder = focus_finder
        # Where the picture changes shot within a Short (see focus.scene_cuts); None: one framing.
        self.scene_finder = scene_finder
        # Gemini's start and end of each Short (see trimming.trim_moments); None: heuristic bounds.
        self.moment_trimmer = moment_trimmer
        # Whether a moment can enter its channel's reserve (item, login, vod_id, budget):
        # one that would be deleted right away is never rendered.
        self.reserve_gate = reserve_gate
        # Moments found by voice emotion alone: median 628 views and no hit on LiveActions! (11-02 to
        # 12-03): the app skips them on that channel (owner, 2026-12-11).
        self.skip_gaming_emotion = skip_gaming_emotion
        # Share of a Short's frames that do not move (see focus.still_share); None: not checked.
        self.still_checker = still_checker
        # Per moment, the spans said by a watched video or game: left out of the subtitles
        # (see speakers.media_speech); None: every word is subtitled.
        self.speaker_finder = speaker_finder
        # A moment's music (see music.music_profile); None: not checked.
        self.music_checker = music_checker

    def run(self, acquisition: VODAcquisitionResult) -> VODAutomationResult:
        timings: dict[str, float] = {}
        result = self._run(acquisition, timings)
        if timings:
            result = replace(result, timings=tuple(timings.items()))
        if result.processing is not None and result.vod_id:
            update: dict[str, Any] = {"automation_status": result.status}
            if result.status == "completed" and self.delete_sources_on_success:
                update["deleted_sources"] = self._delete_sources(acquisition.downloaded_path, result.processing)
            self._update_manifest(result.vod_id, update)
        return result

    def could_enter_reserve(self, login: str, vod_id: str, clip_budget: int, game_name: str) -> bool:
        """False when even the VOD's best possible moment would be pushed out of its channel's reserve.

        Needs only the stream's metadata: the acquisition asks it before downloading anything.
        """
        if self.reserve_gate is None:
            return True
        best = {"gemini_score": BEST_POSSIBLE_SCORE, "start": 0.0, "end": 30.0,
                "channel": short_channel(None, game_name)}
        return self.reserve_gate(best, login, vod_id, clip_budget)

    def _any_could_enter_reserve(
        self, moments: tuple[dict[str, Any], ...], login: str, vod_id: str, clip_budget: int, game_name: str,
    ) -> bool:
        """Whether one of these untrimmed moments could enter a reserve, whatever its final length and,
        on a game stream, whatever channel its picture sends it to."""
        if self.reserve_gate is None:
            return True
        for moment in sorted(moments, key=lambda m: -float(m.get("gemini_score") or 0)):
            channels = {short_channel(None, game_name)}
            if moment.get("gemini_video_game") is True:
                channels = {"gaming"}
            elif self.focus_finder is not None and game_name.lower() not in IRL_CATEGORIES:
                channels = {"gaming", "irl"}
            start = float(moment["start"])
            if any(
                self.reserve_gate({**moment, "channel": channel, "end": start + seconds}, login, vod_id, clip_budget)
                for channel in sorted(channels) for seconds in LENGTHS_TRIED
            ):
                return True
        return False

    def _run(self, acquisition: VODAcquisitionResult, timings: dict[str, float]) -> VODAutomationResult:
        vod_id = acquisition.vod_id
        started = [time.monotonic()]

        def mark(stage: str) -> None:  # time since the previous stage ended
            now = time.monotonic()
            timings[stage] = now - started[0]
            started[0] = now
        source_path = acquisition.downloaded_path
        if (
            acquisition.status not in READY_ACQUISITION_STATUSES
            or vod_id is None
            or source_path is None
            or not self._is_valid_file(source_path)
        ):
            return VODAutomationResult(vod_id, "skipped", message="VOD absente ou invalide.")
        if acquisition.clip_budget <= 0:
            return VODAutomationResult(vod_id, "skipped", message="Budget de clips nul.")

        # Even its best moment could not enter its channel's reserve (the reserve already holds
        # better Shorts of better streamers): no transcription, no Gemini request for this VOD.
        if not self.could_enter_reserve(acquisition.broadcaster_login or "", vod_id, acquisition.clip_budget,
                                        acquisition.game_name or ""):
            return VODAutomationResult(vod_id, "completed", message="Aucune chance d'entrer dans la reserve : VOD ignoree.")

        # 1. Transcription and chat.
        try:
            processing = self.processing_pipeline.process(acquisition)
            mark("transcription et chat")
        except (OSError, ValueError) as error:
            return VODAutomationResult(vod_id, "error", message=f"traitement VOD : {error}")
        if processing.transcription_status == "error":
            return VODAutomationResult(
                vod_id, "error", processing,
                message="Transcription indisponible : selection et Shorts ignores.",
            )

        # 2-3. Candidates and Gemini selection (budget handled by the selector).
        try:
            selection = self.highlight_selector.select(processing)
            mark("selection Gemini")
        except Exception as error:
            return VODAutomationResult(vod_id, "error", processing, message=f"selection : {error}")
        if selection.status == "error":
            retry_at = selection.retry_at or _gemini_retry_at(selection.error)
            if retry_at is not None:
                return VODAutomationResult(
                    vod_id, "waiting_gemini", processing, selection,
                    message=f"Gemini indisponible (quota ou surcharge) : {selection.error}",
                    retry_at=retry_at,
                )
            return VODAutomationResult(
                vod_id, "error", processing, selection,
                message=f"selection Gemini : {selection.error}",
            )
        if acquisition.keep_from is not None or acquisition.keep_until is not None:
            # A live part: only the moments starting in its own stretch (the next part makes the others).
            low, high = acquisition.keep_from, acquisition.keep_until
            selection = replace(selection, selected=tuple(
                moment for moment in selection.selected
                if (low is None or float(moment["start"]) >= low) and (high is None or float(moment["start"]) < high)
            ))
        # Only the moments Gemini found worth a Short are rendered and published;
        # a moment with a slur, or with more than MAX_SWEARS swear words, is dropped (a few are muted).
        segments = self._load_segments(processing.transcript_path)

        def has_slurs(item: dict[str, Any]) -> bool:
            start, end = float(item.get("start", 0)), float(item.get("end", 0))
            spoken = clip_transcript_text(segments, start - 1.0, end + 2.0)  # with the render margins
            return (has_slur(spoken) or has_slur(str(item.get("gemini_hook") or ""))
                    or swear_count(spoken) > MAX_SWEARS)

        sentences = split_sentences(segments)

        def with_context(item: dict[str, Any]) -> dict[str, Any]:
            """The moment with what triggers it before and the full reaction after."""
            start, end = float(item.get("start", 0)), float(item.get("end", 0))
            window = int(min(LEAD_IN_ANALYSIS_SECONDS, start))
            try:
                levels = audio_levels(source_path, start - window, window) if window >= 1 else []
            except Exception:  # unreadable audio: a fixed lead-in is used
                levels = []
            new_start, new_end = expand_moment(start, end, sentences, levels)
            # The highlighted sentence (title quote) stays the original moment.
            return {
                **item, "start": new_start, "end": new_end,
                "highlight_start": item.get("highlight_start", start),
                "highlight_end": item.get("highlight_end", end),
                "peak": reaction_peak(item, source_path, new_start, new_end),
            }

        widened = [
            with_context(item) for item in selection.selected
            if item.get("gemini_interesting", True) is not False
            and float(item.get("gemini_score", MIN_GEMINI_SCORE)) >= MIN_GEMINI_SCORE
        ]
        selection = replace(selection, selected=tuple(
            without_near_duplicates([moment for moment in widened if not has_slurs(moment)])
        ))
        if not selection.selected:
            return VODAutomationResult(
                vod_id, "completed", processing, selection,
                message="Aucun moment assez interessant pour un Short.",
            )

        # Trimming and framing cost Gemini requests: none for a VOD whose moments would all be refused after them.
        if not self._any_could_enter_reserve(selection.selected, processing.broadcaster_login, vod_id,
                                             processing.clip_budget, processing.game_name):
            return VODAutomationResult(
                vod_id, "completed", processing, selection,
                message="Aucun moment assez bon pour une reserve, avant le trim.",
            )

        # How many moments each step keeps, logged for the daily optimization loop.
        funnel = [f"{len(selection.selected)} retenus"]
        # A/B tests running on this VOD's likely channel (see experiments.py).
        test_variants, test_settings = experiments.for_vod(vod_id, short_channel(None, processing.game_name))
        if self.moment_trimmer is not None:
            guide = dict(format_guide(self.output_dir, short_channel(None, processing.game_name)))
            guide["rules"] = list(guide.get("rules", [])) + list(test_settings.get("trim_rules", []))
            if test_settings.get("ideal_seconds"):
                guide["ideal_seconds"] = test_settings["ideal_seconds"]
            selection = replace(selection, selected=self._trimmed(
                selection.selected, sentences, source_path, processing.broadcaster_name, guide,
            ))
            funnel.append(f"{len(selection.selected)} complets")
            if not selection.selected:
                return VODAutomationResult(
                    vod_id, "completed", processing, selection,
                    message="Aucun moment comprehensible seul pour un Short.",
                )

        if self.focus_finder is not None and processing.game_name.lower() not in IRL_CATEGORIES:
            selection = replace(selection, selected=self._with_focus(vod_id, selection.selected))
        # Video games go to one YouTube channel, everything else to the other.
        selection = replace(selection, selected=tuple(
            {
                # A moment about a video game goes to the gaming channel, even shown mostly on the webcam.
                **moment, "channel": short_channel(
                    True if moment.get("gemini_video_game") is True else moment.get("gaming"), processing.game_name,
                ),
                "experiments": test_variants, "cold_open_off": test_settings.get("cold_open") is False,
            }
            for moment in selection.selected
        ))
        if self.reserve_gate is not None:
            # Best moments first: each one admitted takes a place the next ones of this VOD cannot have.
            admitted: list[dict[str, Any]] = []
            for moment in sorted(selection.selected, key=lambda m: -float(m.get("gemini_score") or 0)):
                ahead = sum(other["channel"] == moment["channel"] for other in admitted)
                if self.reserve_gate(moment, processing.broadcaster_login, vod_id, processing.clip_budget, ahead):
                    admitted.append(moment)
            selection = replace(selection, selected=tuple(m for m in selection.selected if m in admitted))
            funnel.append(f"{len(selection.selected)} admis en reserve")
            if not selection.selected:
                return VODAutomationResult(
                    vod_id, "completed", processing, selection,
                    message="Aucun moment assez bon pour entrer dans une reserve.",
                )
        if any(moment.get("source") == "emotion" for moment in selection.selected):
            selection = replace(selection, selected=tuple(
                moment for moment in selection.selected if not self._skipped_source(moment, test_settings)
            ))
            if not selection.selected:
                return VODAutomationResult(vod_id, "completed", processing, selection,
                                           message="Que des moments reperes par l'emotion.")
        if self.still_checker is not None:
            selection = replace(selection, selected=tuple(
                moment for moment in selection.selected if not self._frozen(vod_id, moment)
            ))
            funnel.append(f"{len(selection.selected)} avec du mouvement")
            if not selection.selected:
                return VODAutomationResult(
                    vod_id, "completed", processing, selection, message="Aucun moment avec du mouvement a l'image.",
                )
        if self.music_checker is not None:
            verdicts = [(moment, self._music_verdict(source_path, moment, processing.game_name))
                        for moment in selection.selected]
            selection = replace(selection, selected=tuple(
                {**moment, "clean_voices": True} if verdict == "clean" else moment
                for moment, verdict in verdicts if verdict != "drop"
            ))
            funnel.append(f"{len(selection.selected)} sans musique ({sum(v == 'clean' for _, v in verdicts)} musique retiree)")
            if not selection.selected:
                return VODAutomationResult(vod_id, "completed", processing, selection, message="Que des moments avec musique.")
        # Only when a watched video speaks in one of the moments: a Gemini request saved otherwise.
        if self.speaker_finder is not None and any(m.get("gemini_watched_media") is not False for m in selection.selected):
            try:
                spans = self.speaker_finder(source_path, list(selection.selected), sentences)
            except Exception:  # Gemini unavailable: every word is subtitled, as before
                spans = None
            if spans:
                selection = replace(selection, selected=tuple(
                    {**moment, "media_speech": media} for moment, media in zip(selection.selected, spans)
                ))

        mark("analyse (trim, cadrage, musique)")
        # 4. Shorts generation.
        video_source = self.video_source
        source: Any = (lambda: video_source(acquisition)) if video_source else source_path
        try:
            shorts = self.shorts_generator.generate(
                selection, source, processing.transcript_path
            )
            mark("rendu")
        except (ShortsGenerationError, OSError) as error:
            return VODAutomationResult(
                vod_id, "error", processing, selection, message=f"Shorts : {error}"
            )

        # 5. Metadata from the clips' real transcript (titles written by Gemini).
        titles = {clip_id(item): item.get("gemini_title") for item in selection.selected}
        metadata: list[tuple[str, ShortMetadata]] = []
        metadata_errors: list[str] = []
        for short in shorts.shorts:
            if short.status not in {"generated", "already_exists"}:
                continue
            try:
                metadata.append((
                    short.key,
                    build_short_metadata(
                        broadcaster_name=processing.broadcaster_name,
                        broadcaster_login=processing.broadcaster_login,
                        vod_id=vod_id,
                        segments=segments,
                        clip_start=short.start,
                        clip_end=short.end,
                        candidate_start=short.candidate_start,
                        candidate_end=short.candidate_end,
                        game_name=processing.game_name,
                        teaser=short.description,
                        title=titles.get(short.key),
                    ),
                ))
            except ShortMetadataError as error:
                metadata_errors.append(f"{short.key} : {error}")
        self._record_metadata(vod_id, metadata)

        failed = shorts.status != "completed" or bool(metadata_errors)
        return VODAutomationResult(
            vod_id,
            "partial" if failed else "completed",  # completed: the Shorts can be published
            processing,
            selection,
            shorts,
            tuple(metadata),
            message="; ".join(["entonnoir : " + ", ".join(funnel)] + [f"metadonnees {error}" for error in metadata_errors]),
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _trimmed(
        self, moments: tuple[dict[str, Any], ...], sentences: list[dict[str, Any]], source_path: Path, streamer: str,
        guide: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any], ...]:
        """The moments with Gemini's bounds; one it finds incomplete is dropped (never rendered),
        and so is one still longer than a Short may be (Gemini's trim refused or unreachable: its
        raw bounds ran to 126-180 s, and cutting it would lose its conclusion)."""
        max_seconds = max(MAX_SECONDS, float(((guide or {}).get("ideal_seconds") or (0, 0))[1]))

        def short_enough(kept: list[dict[str, Any]]) -> tuple[dict[str, Any], ...]:
            return tuple(m for m in kept if float(m["end"]) - float(m["start"]) <= max_seconds + 1.0)

        try:
            trims = self.moment_trimmer(list(moments), sentences, streamer, guide)
        except Exception:  # Gemini unavailable: still snap ends to a sentence boundary
            return short_enough(snap_ends(list(moments), sentences, max_seconds))
        kept = []
        for moment, trim in zip(moments, trims):
            if trim is None:
                continue
            if trim:
                moment = {**moment, **trim, "trimmed": True}
                # trim may only carry a snapped "end" (fallback): use the merged moment's
                # own bounds, never trim's, which can lack "start" and crash the VOD.
                moment["peak"] = reaction_peak(moment, source_path, moment["start"], moment["end"])
            kept.append(moment)
        return tuple(without_near_duplicates(list(short_enough(kept))))

    def _music_verdict(self, audio_path: Path, moment: dict[str, Any], game_name: str = "") -> str:
        """"ok", "clean" (loud instrumental music under a good moment: removed, the voices kept)
        or "drop" (music Content ID would block, see music.py for the measures)."""
        try:
            profile = self.music_checker(audio_path, float(moment["start"]), float(moment["end"]))
        except Exception:  # unreadable audio: kept, as before
            return "ok"
        if moment.get("channel") != "irl" and not LICENSED_MUSIC_GAMES.search(game_name or ""):
            # a game's own soundtrack: only a song-like level of music
            return "drop" if profile["whole"] > GAME_MAX_MUSIC else "ok"
        if profile["whole"] <= MAX_MUSIC_WHOLE and profile["rest"] <= MAX_MUSIC_REST:
            return "ok"
        loud = profile["rest"] > LOUD_MUSIC_REST and profile["rest_level"] > LOUD_MUSIC_DB
        return "clean" if loud and float(moment.get("gemini_score") or 0) >= KEEP_SCORE else "drop"

    def _skipped_source(self, moment: dict[str, Any], test_settings: dict[str, Any]) -> bool:
        """A moment not rendered because of what found it. Voice emotion alone: always on
        LiveActions! (owner, 2026-12-11), on PeakMoments only in an A/B test's "skip_emotion"
        variant. The chat alone: on PeakMoments only, in an A/B test's "skip_chat" variant."""
        source = moment.get("source")
        if moment.get("channel") == "irl":
            return source in ("emotion", "chat") and bool(test_settings.get(f"skip_{source}"))
        return source == "emotion" and self.skip_gaming_emotion

    def _frozen(self, vod_id: str, moment: dict[str, Any]) -> bool:
        """Whether a game Short's screen does not move (a menu, a still picture): never rendered.

        Only game moments: a streamer on camera is never frozen. The webcam overlay is left out:
        the game screen is what must move."""
        if moment.get("channel") == "irl":
            return False
        try:
            share = self.still_checker(vod_id, float(moment["start"]), float(moment["end"]), moment.get("focus_x"),
                                       moment.get("facecam"))
        except Exception:  # Twitch unavailable: the moment is kept, as before
            return False
        return share > MAX_STILL_SHARE

    def _with_focus(self, vod_id: str, moments: tuple[dict[str, Any], ...]) -> tuple[dict[str, Any], ...]:
        """The moments with where to center their Short (``focus_x``, ``facecam``) and whether
        they show a video game (``gaming``); unchanged when unknown.

        When the picture changes shot within a Short (``scene_finder``: webcam full screen,
        then a shared screen...), Gemini sees one frame per shot and each shot gets its own
        framing (``framing``: one entry per shot, from its start). Otherwise it sees
        FOCUS_SAMPLES frames over the Short, which follows what most of them show.
        """
        shots = []
        for moment in moments:
            start, end = float(moment["start"]), float(moment["end"])
            try:
                cuts = self.scene_finder(vod_id, start, end) if self.scene_finder is not None else []
            except Exception:  # Twitch unavailable: one framing for the whole Short
                cuts = []
            bounds = [start, *cuts, end]
            shots.append(list(zip(bounds, bounds[1:])))
        times = [
            [(a + b) / 2 for a, b in moment_shots] if len(moment_shots) > 1
            else [moment_shots[0][0] + share * (moment_shots[0][1] - moment_shots[0][0]) for share in FOCUS_SAMPLES]
            for moment_shots in shots
        ]
        try:
            found = self.focus_finder(vod_id, [t for moment_times in times for t in moment_times])
        except Exception:  # Twitch or Gemini unavailable: centered Shorts, as before
            return moments
        focused, position = [], 0
        for moment, moment_shots, moment_times in zip(moments, shots, times):
            frames = found[position:position + len(moment_times)]
            position += len(moment_times)
            info: dict[str, Any] = {}
            if len(moment_shots) > 1:
                info["framing"] = [
                    {"from": round(a, 2), "focus_x": frame.get("focus_x"),
                     "facecam": frame.get("facecam") if frame.get("focus_x") is not None else None}
                    for (a, _), frame in zip(moment_shots, frames)
                ]
                longest = max(range(len(moment_shots)), key=lambda i: moment_shots[i][1] - moment_shots[i][0])
                info.update({k: v for k, v in info["framing"][longest].items() if k != "from" and v is not None})
                weights = [b - a for a, b in moment_shots]
                gaming = sum(w for w, frame in zip(weights, frames) if frame.get("gaming") is True)
                if any("gaming" in frame for frame in frames):
                    info["gaming"] = gaming * 2 > sum(weights)
            else:
                centers = [frame["focus_x"] for frame in frames if "focus_x" in frame]
                if len(centers) * 2 > len(frames):  # mostly a shared screen
                    info["focus_x"] = round(statistics.median(centers), 3)
                cams = [frame["facecam"] for frame in frames if "facecam" in frame]
                if "focus_x" in info and len(cams) * 2 > len(frames):  # the webcam over a shared screen
                    info["facecam"] = [round(statistics.median(cam[i] for cam in cams), 3) for i in range(4)]
                votes = [frame["gaming"] for frame in frames if "gaming" in frame]
                if votes:
                    info["gaming"] = votes.count(True) * 2 > len(votes)
            focused.append({**moment, **info})
        return tuple(focused)

    def _delete_sources(self, source_path: Path, processing: VODProcessingResult) -> list[str]:
        """Delete everything a completed VOD no longer needs.

        Only its Shorts and its manifest (which holds their titles and
        descriptions) stay, until the Shorts are published or discarded.
        """
        vod_id = processing.vod_id
        candidates = [
            processing.chat_path,
            processing.timestamped_chat_path,
            processing.transcript_path,
            *self.output_dir.glob(f"{vod_id}_highlights.json"),
            *self.output_dir.glob(f"{vod_id}_emotions.json"),
            *self.output_dir.glob(f"{vod_id}_gemini_selection_*.json"),
        ]
        if "_audio." in source_path.name:  # never a full video the user put there
            # The audio and any leftover of an interrupted download.
            candidates += source_path.parent.glob(f"{vod_id}_audio*")
        deleted = []
        for path in candidates:
            try:
                if path.is_file():
                    path.unlink()
                    deleted.append(path.name)
            except OSError:
                pass  # e.g. opened elsewhere on Windows: kept, nothing else depends on it
        return deleted

    @staticmethod
    def _is_valid_file(path: Path) -> bool:
        try:
            return path.is_file() and path.stat().st_size > 0
        except OSError:
            return False

    @staticmethod
    def _load_segments(path: Path) -> list[dict[str, Any]]:
        try:
            segments = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        return segments if isinstance(segments, list) else []

    def _record_metadata(
        self, vod_id: str, metadata: list[tuple[str, ShortMetadata]]
    ) -> None:
        if not metadata:
            return

        def merge(manifest: dict[str, Any]) -> None:
            stored = manifest.get("shorts_metadata")
            if not isinstance(stored, dict):
                stored = {}
            for key, item in metadata:
                stored[key] = {"title": item.title, "description": item.description}
            manifest["shorts_metadata"] = stored

        self._update_manifest(vod_id, merge)

    def _update_manifest(self, vod_id: str, change: Any) -> None:
        manifest_path = self.output_dir / f"{vod_id}_processing.json"
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        if not isinstance(manifest, dict):
            return
        if callable(change):
            change(manifest)
        else:
            manifest.update(change)
        temporary_path = manifest_path.with_name(f"{manifest_path.name}.tmp")
        try:
            temporary_path.write_text(
                json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
            )
            temporary_path.replace(manifest_path)
        except OSError:
            pass


def reaction_peak(item: dict[str, Any], source_path: Path, start: float, end: float) -> float | None:
    """When the strongest reaction is heard (the Short's cold open), None when nothing stands out.

    The laugh or scream found in the audio, else the loudest second, at
    least ``EXCITEMENT_DB`` above the clip's usual level.
    """
    onset = item.get("onset")
    if isinstance(onset, (int, float)) and start + COLD_OPEN_MIN_START <= onset < end:
        return float(onset)
    try:
        levels = audio_levels(source_path, start, int(end - start))
    except Exception:
        return None
    later = levels[int(COLD_OPEN_MIN_START):]
    if not later or max(later) < sorted(levels)[len(levels) // 2] + EXCITEMENT_DB:
        return None
    return round(start + COLD_OPEN_MIN_START + later.index(max(later)), 2)


def without_near_duplicates(moments: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Best moments first; one sharing more than MAX_SHORT_OVERLAP with a better one is dropped.

    Widened moments (set-up before, full reaction after) of the same live can
    cover the same scene: only the best Short of it is kept.
    """
    kept: list[dict[str, Any]] = []
    for moment in sorted(moments, key=lambda item: -float(item.get("gemini_score") or 0)):
        if all(_overlap_ratio(moment, other) <= MAX_SHORT_OVERLAP for other in kept):
            kept.append(moment)
    return kept


def cleanup_finished_vods(input_dir: Path, output_dir: Path, active_vod_ids: set[str]) -> list[str]:
    """Delete what the finished VODs and live parts no longer need; returns the ids that lost files.

    Temporary files (partial downloads, cut renders, transcription chunks,
    chat cache) untouched for ``STALE_TEMP_SECONDS`` are deleted whatever their VOD.

    A VOD (or live part, "<vod id>p<n>") is finished when no job is left for it
    and none of its files changed for ``STALE_TEMP_SECONDS``. Only these stay:

    - its Shorts in the reserve: VOD completed, Short listed in the manifest, not
      published, younger than ``RESERVE_MAX_AGE``;
    - its manifest, ``MANIFEST_MAX_AGE`` after its last change: the publisher reads
      there what was published, not to publish it again from another part of the live.

    The Twitch VOD state still records the VOD, so it is never processed again.
    Only files named after a VOD id are touched.
    """
    now = time.time()
    stale_before = now - STALE_TEMP_SECONDS
    files: dict[str, list[Path]] = {}  # the app's own files only, never the user's
    for directory in (input_dir, output_dir):
        for path in directory.glob("*_*"):
            vod_id = path.name.split("_", 1)[0]
            if FILE_ID.fullmatch(vod_id):
                files.setdefault(vod_id, []).append(path)

    leftovers = [
        path for paths in files.values() for path in paths
        if any(marker in path.name for marker in TEMP_MARKERS)
    ]
    leftovers += list((output_dir / "tmp").glob("*"))  # transcription chunks, chat download cache
    for path in leftovers:
        try:
            if path.stat().st_mtime < stale_before:
                shutil.rmtree(path) if path.is_dir() else path.unlink()
        except OSError:
            pass  # in use or already gone: tried again next time

    done = []
    for vod_id, paths in files.items():
        if vod_id in active_vod_ids:
            continue
        changed = {}
        for path in paths:
            try:
                if path.is_file():
                    changed[path] = path.stat().st_mtime
            except OSError:
                pass  # already gone
        if not changed or max(changed.values()) > stale_before:
            continue  # maybe a job queued since ``active_vod_ids`` was read
        manifest_path = output_dir / f"{vod_id}_processing.json"
        reserve = _unpublished_shorts(manifest_path)
        if reserve is None:
            continue  # unreadable for now: nothing is deleted on a guess
        deleted = False
        for path, moment in changed.items():
            if path.name in reserve and moment > now - RESERVE_MAX_AGE.total_seconds():
                continue
            if path == manifest_path and (
                moment > now - MANIFEST_MAX_AGE.total_seconds()
                or any(changed.get(output_dir / name, 0) > now - RESERVE_MAX_AGE.total_seconds() for name in reserve)
            ):
                continue
            try:
                path.unlink()
                deleted = True
            except OSError:
                pass  # e.g. opened elsewhere on Windows: tried again next time
        if deleted:
            done.append(vod_id)
    return done


def _unpublished_shorts(manifest_path: Path) -> set[str] | None:
    """File names of the Shorts a completed VOD still has to publish; None when its manifest cannot be read."""
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return set()
    except json.JSONDecodeError:
        return set()  # broken for good (it is written in one go): the publisher ignores it too
    except (OSError, UnicodeDecodeError):
        return None
    if not isinstance(manifest, dict) or manifest.get("automation_status") != "completed":
        return set()
    generated, uploads = manifest.get("generated_shorts"), manifest.get("youtube_uploads") or {}
    if not isinstance(generated, dict):
        return set()
    return {
        str(record.get("file", "")) for key, record in generated.items()
        if isinstance(record, dict) and key not in uploads
    }


def process_due_vods(
    manager: TwitchVODAcquisitionManager,
    automation: VODAutomationPipeline,
    report: Callable[[str, bool], None],
    download: bool = True,
    others_only: bool = False,
) -> int:
    """Acquire and process every due VOD job once; returns how many were due.

    With ``download=False``, only the VODs already downloaded (by the prefetch
    thread) are processed.

    Runs on the worker side, never in the monitoring loop. ``report`` receives
    each line and whether it is an error. The files of finished VODs are
    deleted before and after each job.
    """

    def cleanup() -> None:
        done = cleanup_finished_vods(manager.input_dir, automation.output_dir, manager.active_vod_ids())
        if done:
            report(f"Fichiers supprimes (VOD terminees) : {', '.join(sorted(done))}", False)

    cleanup()
    count = 0
    for acquisition in manager.acquire_due(download, others_only):
        count += 1
        report(format_vod_acquisition_result(acquisition), acquisition.status in {"error", "abandoned"})
        if acquisition.status not in {"downloaded", "already_downloaded"}:
            continue  # already rescheduled or closed by the manager
        try:
            result = automation.run(acquisition)
        except Exception as error:  # an unexpected bug must not stop the worker
            result = VODAutomationResult(acquisition.vod_id, "error", message=f"erreur inattendue : {error!r}")
        for line in format_vod_automation_result(result):
            report(line, result.status in {"error", "partial"})
        outcome = manager.record_automation(
            acquisition.stream_id, acquisition.vod_id, result.status,
            retry_at=result.retry_at, error=result.message,
        )
        if outcome == "abandoned":
            report(f"VOD {acquisition.vod_id} abandonnee apres {MAX_ATTEMPTS} echecs (fichiers conserves).", True)
        elif outcome == "retry":
            report(f"VOD {acquisition.vod_id} : nouvel essai automatique plus tard.", True)
        elif outcome == "waiting":
            report(
                f"VOD {acquisition.vod_id} : Gemini indisponible, nouvel essai apres "
                f"{result.retry_at:%Y-%m-%d %H:%M} UTC.", True,
            )
        cleanup()
    return count


def format_vod_automation_result(result: VODAutomationResult) -> list[str]:
    lines: list[str] = []
    if result.processing is not None:
        lines.extend(format_vod_processing_result(result.processing))
    if result.selection is not None:
        lines.append(format_vod_highlight_selection(result.selection))
    if result.shorts is not None:
        lines.extend(format_vod_shorts_result(result.shorts))
    for key, metadata in result.metadata:
        lines.append(f"  [titre] {key} : {metadata.title}")
    summary = f"Pipeline VOD {result.vod_id} : {result.status}"
    if result.message:
        summary += f" ({result.message})"
    if isinstance(result.timings, tuple) and result.timings:
        summary += " | durees : " + ", ".join(f"{stage} {seconds / 60:.1f} min" for stage, seconds in result.timings)
    lines.append(summary)
    return lines
