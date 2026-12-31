"""Publish generated Shorts to YouTube and clean up confirmed uploads."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import json
import math
from pathlib import Path
import random
from typing import Any, Callable, NamedTuple

from . import launch_event
from .daily_quota import RollingQuota
from .highlights import _overlap_ratio
from .competitors import load_competitor_shorts
from .performance import PerformanceModel, external_points, features
from .shorts_metadata import ShortMetadata
from .streamer_lists import add_streamer, load_top_streamers
from .vod_shorts import VODShortResult
from .youtube import PROCESSING_PROBLEM, fetch_video_statistics, find_uploaded_video, upload_video

UPLOAD_PRIVACY = "private"  # default visibility of automatic uploads
UPLOAD_PRIVACIES = frozenset({"private", "unlisted", "public"})
# LiveActions! tries one more upload an hour beyond its 10 a day, but never more than this in 24 hours.
UPLOAD_CEILING = 15
QUOTA_ERROR_REASONS = ("quotaExceeded", "uploadLimitExceeded", "dailyLimitExceeded")
# The reserve keeps the best Shorts only: the next ones to publish (as many as
# YouTube allows in 24 hours) and backups, ready to go when the computer is
# turned on before new Shorts are rendered. Worse ones are deleted at once.
RESERVE_SIZE = 30
# A moment is rendered only if it would rank among the best RENDER_RANK: the ones below are
# almost always pushed out by better Shorts before being published (82 renders a day for 10).
RENDER_RANK = 15
# PeakMoments only (owner, 2026-12-22, after 18 HasanAbi Shorts in a row): past this many Shorts, a
# streamer's others rank behind everyone else's in the reserve, and a streamer is never published
# more than MAX_IN_A_ROW times in a row (the channel waits for someone else).
MAX_PER_STREAMER = 3
MAX_IN_A_ROW = 2
# Both sizes are for 10 uploads a day: a channel publishing fewer keeps (and renders, and so
# downloads) proportionally fewer, e.g. PeakMoments at 4 a day: a reserve of 12, the best 6 rendered.
REFERENCE_DAILY_UPLOADS = 10
# Peak Live Moments only (owner, 2026-12-31): 1 upload a day, its best Short, while the channel recovers from
# the burst of 2026-12-21 (median 4 views since). The reserve keeps its size; the usual limit returns by itself.
IRL_SLOW_UNTIL = datetime(2027, 1, 15, tzinfo=timezone.utc)
IRL_SLOW_UPLOADS = 1
# Only the best of a real choice goes out: below this many ready Shorts, wait for more
# (an unused upload slot is not lost: it stays free until used).
RESERVE_MIN_TO_PUBLISH = 5
# Two parts of one live ("<vod id>p<n>") can cover the same stretch: Shorts of different parts
# sharing more than this of the shorter one are the same moment, published once.
MAX_PART_OVERLAP = 0.3
MIN_PUBLISHED_SECONDS = 15.0  # shorter, nobody understands the situation
RESERVE_MAX_AGE = timedelta(days=14)  # older Shorts leave the reserve
# A Short with muted swear words must be clearly better to beat a clean one.
PROFANITY_PENALTY = 10
CHAT_SOURCE_BONUS = 10  # added to the score of LiveActions! Shorts whose moment the chat spotted
PUBLICATION_HOUR = timedelta(hours=1)
# Gemini compares the reserve's Shorts side by side when it changed, at most this often.
ARBITRATION_INTERVAL = timedelta(hours=12)  # a Gemini request each time: the daily quota is small
STATISTICS_INTERVAL = timedelta(hours=6)  # views of the published Shorts, read 4 times a day
# Views kept at these ages (days), to compare Shorts published on different days.
VIEW_SNAPSHOT_DAYS = (1, 3, 7)
STATISTICS_DAYS = 30  # Shorts followed after their publication
PUBLICATION_MARGIN = timedelta(minutes=5)
# A top streamer "stands out" with at least this many times the peak viewers of the next one.
STANDOUT_FACTOR = 2
FAVORED_SCORE_BONUS = 15  # added to the Gemini score (0-100) of favored streamers' Shorts
# The biggest streamers of the list win at a similar quality: (rank at most, bonus).
RANK_BONUSES = ((5, 10), (15, 5))


def _made_in_another_part(vod_id: str, start: float, end: float, others: list[tuple[str, float, float]]) -> bool:
    """Whether one of ``others`` (vod id, start, end) is this moment, made from another part of the same live."""
    return any(
        other_id != vod_id and other_id.split("p")[0] == vod_id.split("p")[0]
        and _overlap_ratio({"start": start, "end": end}, {"start": low, "end": high}) > MAX_PART_OVERLAP
        for other_id, low, high in others
    )


@dataclass(frozen=True)
class ShortUploadResult:
    candidate_id: str
    output_path: Path
    status: str  # "uploaded" | "already_uploaded" | "deferred" | "skipped" | "error"
    video_id: str | None = None
    url: str | None = None
    title: str | None = None
    local_file_deleted: bool = False
    error: str | None = None


class _ReadyShort(NamedTuple):
    vod_id: str
    login: str
    peak_viewers: int
    failed: bool  # its last upload failed
    muted: bool  # swear words were muted
    short: VODShortResult
    metadata: ShortMetadata
    game: str = ""  # the stream's Twitch category
    shared: bool = False  # also wanted by the other channel (GTA 6 launch week): never deleted here


class VODShortsUploader:
    """Upload each generated Short once, then delete the local copy.

    ``publish_next`` keeps the reserve (the best Shorts of every completed
    VOD) and picks which Short goes next.

    The local video is removed only after YouTube returned a video ID and that
    ID has been saved in the VOD manifest. Any failure, exception or
    interruption leaves the local file in place so it can be retried.
    Only the Short itself is deleted: never the source VOD, the transcript,
    the chat files or the manifests.
    """

    def __init__(
        self,
        output_dir: Path = Path("data/output"),
        uploader: Callable[..., tuple[str, str]] | None = None,
        client_secrets_path: Path = Path("credentials.json"),
        token_path: Path = Path("youtube-token.json"),
        expected_channel_id: str | None = None,
        delete_after_upload: bool = True,
        daily_upload_limit: int | None = None,
        privacy: str = UPLOAD_PRIVACY,
        top_streamers: frozenset[str] = frozenset(),
        favored_streamers: frozenset[str] = frozenset(),
        streamer_ranks: dict[str, int] | None = None,
        check_seconds: float = 60.0,
        min_reserve: int = RESERVE_MIN_TO_PUBLISH,
        clock: Callable[[], datetime] | None = None,
        random_source: Callable[[], float] = random.random,
        statistics_fetcher: Callable[..., dict[str, dict[str, int]]] | None = None,
        uploaded_finder: Callable[..., tuple[str, str] | None] | None = None,
        retention_fetcher: Callable[[list[str], str], dict[str, dict[str, float]]] | None = None,
        blocked_streamers_path: Path | None = None,
        protected_streamers: frozenset[str] = frozenset(),
        channel: str = "gaming",
        publishing: bool = True,
        arbiter: Callable[[list[dict[str, Any]]], dict[str, float]] | None = None,
        after_upload: Callable[[Path, ShortMetadata], None] | None = None,
        recent_uploads: Callable[[], dict[str, datetime]] | None = None,
        account: str | None = None,
    ) -> None:
        if privacy not in UPLOAD_PRIVACIES:
            raise ValueError(f"privacy must be one of {sorted(UPLOAD_PRIVACIES)}")
        self.output_dir = output_dir
        # YouTube keeps uploads of an API project it has not audited private anyway.
        self.privacy = privacy
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        # The YouTube channel this publisher fills ("gaming" or "irl"): only its Shorts, with
        # its own state files (the gaming channel keeps the original names).
        self.channel = channel
        # A second YouTube channel publishing from the same reserve (old PeakMoments, "irl_old"): its own
        # limit, history and statistics. Each Short goes to one of the two; only the main one trims the reserve.
        self.account = account or channel
        # Called with each Short published on YouTube, before its file is deleted (the TikTok draft).
        self.after_upload = after_upload
        # What is really online on the channel (id and time), read before each upload: an upload the
        # app does not know of still counts (39 went out beyond the limits on 2026-12-21).
        self._recent_uploads = recent_uploads
        # False until the channel is authorized: its reserve is kept up to date, nothing is uploaded.
        self.publishing = publishing
        prefix = "" if self.account == "gaming" else f"{self.account}_"
        # Uploads allowed in any 24 hours (YouTube's limit is a rolling window, per channel).
        # None: no local limit and no spreading (YouTube's refusals are still honoured).
        self.quota = (
            RollingQuota(output_dir / f"{prefix}youtube_uploads.json", daily_upload_limit, clock=self._clock,
                         # PeakMoments' 4 a day is the owner's choice (2026-12-16), not YouTube's limit:
                         # never probed beyond (it published 8 in 24 h on 2026-12-18).
                         probe=channel == "gaming", ceiling=UPLOAD_CEILING)
            if daily_upload_limit is not None
            else None
        )
        self._daily_upload_limit = daily_upload_limit
        share = min(1.0, (daily_upload_limit or REFERENCE_DAILY_UPLOADS) / REFERENCE_DAILY_UPLOADS)
        self.reserve_size = round(RESERVE_SIZE * share)
        self.render_rank = max(1, round(RENDER_RANK * share))
        self.schedule_path = output_dir / f"{prefix}publication_hour.json"
        self.top_streamers = frozenset(login.lower() for login in top_streamers)
        self.favored_streamers = frozenset(login.lower() for login in favored_streamers)
        # Position in this channel's top streamers list (1 = first): the higher, the bigger the bonus.
        self.streamer_ranks = {login.lower(): rank for login, rank in (streamer_ranks or {}).items()}
        self.check_seconds = check_seconds  # how often publish_next is called
        self.min_reserve = min_reserve  # with a limit: ready Shorts needed before publishing
        self._random = random_source
        # Every published Short, with its views: what works best is measured, not guessed.
        self.history_path = output_dir / "published_shorts.json"
        self._statistics_fetcher = statistics_fetcher or fetch_video_statistics
        # Finds an upload YouTube received although the app saw it fail (never sent twice).
        self._uploaded_finder = uploaded_finder or find_uploaded_video
        # Share of each Short watched (YouTube Analytics); None: views only.
        self._retention_fetcher = retention_fetcher
        # No Short of these streamers is published; one gets added when YouTube removes,
        # rejects or blocks one of their Shorts (see refresh_statistics).
        self.blocked_streamers_path = blocked_streamers_path
        # The owner's lists (top and favored streamers): never blacklisted automatically.
        self.protected_streamers = frozenset(login.lower() for login in protected_streamers)
        self._statistics_retry_at: datetime | None = None
        self._published_spans: list[tuple[str, float, float]] = []  # (vod id, start, end), see _ready_shorts
        # Comparative scores of the reserve (see _arbitrate); None: per-live Gemini scores only.
        self._arbiter = arbiter
        self.arbitration_path = output_dir / f"{'' if channel == 'gaming' else channel + '_'}reserve_ranking.json"
        self._uploader = uploader or upload_video
        self.client_secrets_path = client_secrets_path
        self.token_path = token_path
        self.expected_channel_id = expected_channel_id
        self.delete_after_upload = delete_after_upload

    def upload(
        self,
        vod_id: str,
        short: VODShortResult,
        metadata: ShortMetadata,
        game: str = "",
    ) -> ShortUploadResult:
        manifest_path = self.output_dir / f"{vod_id}_processing.json"
        recorded = {"game": game}
        manifest = self._load_manifest(manifest_path)
        uploads = manifest.get("youtube_uploads", {})
        if isinstance(uploads, dict) and short.key in uploads:
            previous = uploads[short.key]
            self._delete_local(short.output_path)
            return ShortUploadResult(
                short.candidate_id,
                short.output_path,
                "already_uploaded",
                video_id=previous.get("video_id") if isinstance(previous, dict) else None,
                url=previous.get("url") if isinstance(previous, dict) else None,
            )
        if short.status not in {"generated", "already_exists"}:
            return ShortUploadResult(
                short.candidate_id, short.output_path, "skipped",
                error=f"Short non disponible ({short.status}).",
            )
        if not short.output_path.is_file() or short.output_path.stat().st_size == 0:
            return ShortUploadResult(
                short.candidate_id, short.output_path, "error",
                error=f"Fichier video introuvable ou vide : {short.output_path}",
            )
        if self.quota is not None and self._recent_uploads is not None:
            try:
                online = self._recent_uploads()
            except Exception as error:  # limits not verified: nothing goes out, tried again later
                return ShortUploadResult(
                    short.candidate_id, short.output_path, "error", title=metadata.title,
                    error=f"Shorts en ligne non verifies, rien n'est envoye : {error}",
                )
            known = {entry.get("video_id") for entry in self._load_history()["shorts"]}
            self.quota.add_uses([moment for video_id, moment in online.items() if video_id not in known])
        errors = manifest.get("youtube_upload_errors")
        if isinstance(errors, dict) and short.key in errors:
            # Its last upload failed: it may have reached YouTube anyway (a drop before the answer).
            try:
                found = self._uploaded_finder(
                    metadata.title, self.client_secrets_path, self.token_path, self.expected_channel_id
                )
            except Exception:
                found = None  # unknown: the upload below is tried as usual
            if found:
                return self._uploaded(manifest, manifest_path, short, metadata, *found, **recorded)
        if self.quota is not None and not self.quota.available():
            return ShortUploadResult(
                short.candidate_id, short.output_path, "deferred", title=metadata.title,
                error=self._deferred_message(),
            )

        try:
            video_id, url = self._uploader(
                short.output_path,
                metadata.title,
                metadata.description,
                self.privacy,
                self.client_secrets_path,
                self.token_path,
                made_for_kids=False,  # never declared "made for kids": widest audience
                expected_channel_id=self.expected_channel_id,
                allow_browser=False,  # unattended: never wait for a sign-in page
                category_id="20" if self.channel == "gaming" else "24",  # Gaming, else Entertainment
            )
        except Exception as error:
            reason = next((reason for reason in QUOTA_ERROR_REASONS if reason in str(error)), None)
            if reason:
                # Not a failure of this Short: YouTube's limit is reached for now.
                if self.quota is not None:
                    self.quota.mark_exhausted()
                return ShortUploadResult(
                    short.candidate_id, short.output_path, "deferred", title=metadata.title,
                    error=f"YouTube refuse l'upload ({reason}). {self._deferred_message()}",
                )
            if "Traitement YouTube abandonne" in str(error) and self.quota is not None:
                self.quota.record_use()  # it reached YouTube: counted in the day's uploads
            self._record_error(manifest_path, short.key, str(error))  # file kept: sent again later
            return ShortUploadResult(
                short.candidate_id, short.output_path, "error",
                title=metadata.title, error=str(error),
            )
        if not isinstance(video_id, str) or not video_id:
            error = "YouTube n'a pas confirme l'upload (aucun identifiant video)."
            self._record_error(manifest_path, short.key, error)
            return ShortUploadResult(
                short.candidate_id, short.output_path, "error",
                title=metadata.title, error=error,
            )

        if self.quota is not None:
            self.quota.record_use()
        return self._uploaded(manifest, manifest_path, short, metadata, video_id, url, **recorded)

    def _uploaded(
        self, manifest: dict[str, Any], manifest_path: Path, short: VODShortResult,
        metadata: ShortMetadata, video_id: str, url: str, game: str = "",
    ) -> ShortUploadResult:
        """Record a Short that is on YouTube, then delete the local copy."""
        self._record_publication(manifest, short, metadata, video_id, url, game)
        try:
            self._record_upload(manifest_path, short, metadata, video_id, url)
        except (OSError, ValueError) as error:
            # Uploaded but not recorded: keep the file so nothing is lost.
            return ShortUploadResult(
                short.candidate_id, short.output_path, "uploaded",
                video_id=video_id, url=url, title=metadata.title,
                error=f"Upload confirme mais manifest non mis a jour : {error}",
            )
        if self.after_upload is not None:
            try:
                self.after_upload(short.output_path, metadata)
            except Exception:  # never blocks the YouTube publications
                pass
        deleted = self._delete_local(short.output_path) if self.delete_after_upload else False
        return ShortUploadResult(
            short.candidate_id,
            short.output_path,
            "uploaded",
            video_id=video_id,
            url=url,
            title=metadata.title,
            local_file_deleted=deleted,
        )

    def publish_next(self) -> tuple[str, ShortUploadResult] | None:
        """Keep the reserve, and upload its best Short when an upload is due.

        The reserve is every ready Short of the completed VODs, ranked (see
        ``_rank_key``): only the best ``RESERVE_SIZE`` are kept, and each new
        Short takes its place in the ranking. With a limit, uploads are made as
        soon as YouTube allows them (start-up included), spread over an hour
        (see ``_publication_window``). Returns the VOD id and the upload
        result, or None when no upload was due or no Short is ready.
        """
        if self.quota is not None and self.account == "irl":
            slow = self._clock() < IRL_SLOW_UNTIL
            self.quota.limit = min(IRL_SLOW_UPLOADS, self._daily_upload_limit) if slow else self._daily_upload_limit
        ready = self._ready_shorts()
        ready = self._without_repeats(self._ranked(ready))
        for item in ready[self.reserve_size:]:
            if not item.shared and self.account == self.channel:  # the other channel may still publish it
                self._delete_local(item.short.output_path)  # below the top 30: never kept
        ready = ready[:self.reserve_size]
        if self.channel == "gaming" and launch_event.active(self._clock()):
            # GTA 6 launch week: what LiveActions! keeps; PeakMoments only takes GTA 6 Shorts left out.
            self._write_manifest(self.output_dir / launch_event.KEPT_FILE,
                                 {"kept": [f"{item.vod_id}/{item.short.key}" for item in ready]})
        if self._arbitrate(ready):
            ready = self._ranked(ready)
        repeated = self._repeated_streamer()
        candidates = [item for item in ready if item.login != repeated]
        if not candidates or not self.publishing or (
            self.quota is not None
            and (len(ready) < self.min_reserve or not self._upload_due(self._publication_window()))
        ):
            return None
        best = candidates[0]
        return best.vod_id, self.upload(best.vod_id, best.short, best.metadata, game=best.game)

    def _ranked(self, ready: list[_ReadyShort]) -> list[_ReadyShort]:
        """The reserve, best first (see ``_rank_key``), varied on PeakMoments (``MAX_PER_STREAMER``)."""
        ranked = sorted(ready, key=self._rank_key(ready), reverse=True)
        if self.channel != "irl":
            return ranked
        seen: dict[str, int] = {}
        places = []
        for item in ranked:
            seen[item.login] = seen.get(item.login, 0) + 1
            places.append((item.failed, seen[item.login] > MAX_PER_STREAMER))
        return [item for _, item in sorted(zip(places, ranked), key=lambda pair: pair[0])]

    def _without_repeats(self, ranked: list[_ReadyShort]) -> list[_ReadyShort]:
        """The ranked reserve, a moment made from two parts of a live kept once (its best Short)."""
        kept: list[_ReadyShort] = []
        for item in ranked:
            spans = [(other.vod_id, other.short.start, other.short.end) for other in kept]
            if not _made_in_another_part(item.vod_id, item.short.start, item.short.end, spans):
                kept.append(item)
            elif not item.shared:
                self._delete_local(item.short.output_path)
        return kept

    def _repeated_streamer(self) -> str | None:
        """The streamer of PeakMoments' last ``MAX_IN_A_ROW`` Shorts, if the same: someone else goes next."""
        if self.channel != "irl":
            return None
        published = [short for short in self._load_history()["shorts"] if short.get("channel") == self.account]
        published.sort(key=lambda short: str(short.get("uploaded_at") or ""))
        last = [str(short.get("streamer") or "").lower() for short in published[-MAX_IN_A_ROW:]]
        return last[0] if len(last) == MAX_IN_A_ROW and len(set(last)) == 1 else None

    def _publication_window(self) -> tuple[datetime, datetime] | None:
        """The hour over which the uploads YouTube allows are spread.

        A window opens as soon as an upload is possible (at start-up too, when
        the computer was off or asleep) and lasts one hour; another one opens
        whenever uploads are possible again.
        """
        now = self._clock()
        try:
            state = json.loads(self.schedule_path.read_text(encoding="utf-8"))
            window = datetime.fromisoformat(state["start"]), datetime.fromisoformat(state["end"])
        except (OSError, json.JSONDecodeError, KeyError, TypeError, ValueError):
            window = None
        if window is not None and window[0] <= now < window[1]:
            return window
        if self.quota.remaining() <= 0:
            return None
        window = now, now + PUBLICATION_HOUR
        self._write_manifest(self.schedule_path, {"start": window[0].isoformat(), "end": window[1].isoformat()})
        return window

    def _upload_due(self, window: tuple[datetime, datetime] | None) -> bool:
        """Spread the allowed uploads at random moments of the window."""
        if window is None:
            return False
        remaining = self.quota.remaining()
        now = self._clock()
        if remaining <= 0 or not window[0] <= now < window[1]:
            return False
        # Leave a few minutes at the end so the last uploads still fit in the window.
        checks_left = (window[1] - PUBLICATION_MARGIN - now) / timedelta(seconds=self.check_seconds)
        return self._random() < remaining / max(checks_left, 1.0)

    def _rank_key(self, ready: list[_ReadyShort]) -> Callable[[_ReadyShort], tuple[Any, ...]]:
        """Ranking of the reserve, best first with ``reverse=True``.

        A streamer of ``top_streamers`` who clearly stands out (the only one of
        the list with Shorts ready, or at least ``STANDOUT_FACTOR`` times the
        peak viewers of the next one) goes first, then the other listed
        streamers, then everyone else; within each group, the best Gemini
        score (plus ``FAVORED_SCORE_BONUS`` for ``favored_streamers`` and
        ``RANK_BONUSES`` for the first ones of the list, plus or minus the points
        learned from the published Shorts' real results (see performance.py),
        minus ``PROFANITY_PENALTY`` when swear words were muted), then the biggest
        clip budget. A Short whose last upload failed goes last, so it never
        blocks the others.
        """
        peaks: dict[str, int] = {}
        for item in ready:
            if item.login in self.top_streamers:
                peaks[item.login] = max(peaks.get(item.login, 0), item.peak_viewers)
        ranked = sorted(peaks.items(), key=lambda entry: entry[1], reverse=True)
        standout = (
            ranked[0][0]
            if ranked and (len(ranked) == 1 or ranked[0][1] >= STANDOUT_FACTOR * ranked[1][1])
            else None
        )
        compared = self._comparative_scores()
        model = self._model()
        return lambda item: (
            not item.failed,
            # GTA 6 launch week: its Shorts go out first on LiveActions! (on PeakMoments, score only).
            self.channel == "gaming" and launch_event.boosted(item.game, self._clock()),
            item.login == standout,
            item.login in self.top_streamers,
            # Gemini's score, weighted by how well it predicted the real results (around 70).
            70 + model.gemini_weight * (compared.get(self._reserve_id(item), item.short.gemini_score or 0) - 70)
            + (FAVORED_SCORE_BONUS if item.login in self.favored_streamers else 0)
            # Chat-spotted moments made 4 of LiveActions!' 5 biggest hits (owner, 2026-12-11).
            + (CHAT_SOURCE_BONUS if self.channel == "gaming" and item.short.source == "chat" else 0)
            - (PROFANITY_PENALTY if item.muted else 0)
            + self._rank_bonus(item.login)
            + model.points(self._features(item)),
            item.short.clip_budget,
        )

    def _model(self) -> PerformanceModel:
        """Points learned from this channel's published Shorts, from the latest results."""
        return PerformanceModel(
            self._load_history()["shorts"], self.channel, self._clock(), self.top_streamers,
            external=external_points(load_competitor_shorts(self.output_dir), self.channel),
        )

    @staticmethod
    def _features(item: _ReadyShort) -> dict[str, Any]:
        return {
            "streamer": item.login, "source": item.short.source, "emotion": item.short.emotion,
            "seconds": item.short.end - item.short.start, "cold_open": item.short.cold_open, "game": item.game,
        }

    def would_enter_reserve(
        self, moment: dict[str, Any], login: str, vod_id: str, clip_budget: int, game: str = "", ahead: int = 0,
    ) -> bool:
        """Whether a moment, once rendered, would rank among this channel's best ``RENDER_RANK``.

        One that would be deleted right away is never rendered. ``ahead``: better moments of the
        same VOD already admitted, which will take their places in the ranking too.
        """
        if ahead >= self.render_rank:
            return False
        ready = self._ready_shorts()
        start, end = float(moment.get("start") or 0), float(moment.get("end") or 0)
        spans = [(item.vod_id, item.short.start, item.short.end) for item in ready]
        if _made_in_another_part(vod_id, start, end, spans + self._published_spans):
            return False
        if len(ready) + ahead < self.render_rank:
            return True
        candidate = _ReadyShort(
            vod_id=vod_id, login=login.lower(), peak_viewers=0, failed=False, muted=False,
            short=VODShortResult(
                vod_id=vod_id, candidate_id="new", source_path="", output_path=Path(),
                start=start, end=end, clip_budget=clip_budget,
                gemini_score=float(moment.get("gemini_score") or 0),
                gemini_justification=None, status="already_exists",
                source=str(moment.get("source") or "transcript"), emotion=moment.get("emotion"),
                cold_open=moment.get("peak") is not None,
            ),
            metadata=ShortMetadata(title="", description=""),
            game=game,
        )
        if self.channel == "irl":
            return self._ranked([*ready, candidate]).index(candidate) + ahead < self.render_rank
        key = self._rank_key(ready)
        ready.sort(key=key, reverse=True)
        return key(candidate) > key(ready[self.render_rank - 1 - ahead])

    def _rank_bonus(self, login: str) -> int:
        rank = self.streamer_ranks.get(login)
        return next((bonus for last, bonus in RANK_BONUSES if rank is not None and rank <= last), 0)

    @staticmethod
    def _reserve_id(item: _ReadyShort) -> str:
        return f"{item.vod_id}:{item.short.key}"

    def _comparative_scores(self) -> dict[str, float]:
        try:
            scores = json.loads(self.arbitration_path.read_text(encoding="utf-8")).get("scores")
        except (OSError, json.JSONDecodeError, AttributeError):
            return {}
        return scores if isinstance(scores, dict) else {}

    def _arbitrate(self, ready: list[_ReadyShort]) -> bool:
        """Have Gemini compare the reserve's Shorts side by side; True when scores changed.

        Each Short's Gemini score was given within its own live: here the
        reserve is ranked as a whole, at most every ``ARBITRATION_INTERVAL``
        and only when its content changed. A failure keeps the previous scores.
        """
        if self._arbiter is None or len(ready) < 2:
            return False
        now = self._clock()
        try:
            state = json.loads(self.arbitration_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            state = {}
        state = state if isinstance(state, dict) else {}
        ids = sorted(self._reserve_id(item) for item in ready)
        try:
            if now - datetime.fromisoformat(state["at"]) < ARBITRATION_INTERVAL:
                return False
        except (KeyError, TypeError, ValueError):
            pass
        if ids == state.get("ids"):
            return False
        described = []
        for item in ready:
            described.append({
                "id": self._reserve_id(item),
                "streamer": item.login,
                "peak_viewers": item.peak_viewers,
                "title": item.metadata.title,
                "description": item.metadata.description.split("\n\n#")[0][:600],
                "seconds": round(item.short.end - item.short.start),
                "live_score": item.short.gemini_score,
                "why": item.short.gemini_justification,
            })
        try:
            scores = self._arbiter(described)
        except Exception:
            scores = None  # Gemini unavailable: retried at the next interval
        self._write_manifest(self.arbitration_path, {
            "at": now.isoformat(), "ids": ids,
            "scores": scores if scores else state.get("scores", {}),
        })
        return bool(scores)

    def _ready_shorts(self) -> list[_ReadyShort]:
        expired_before = (self._clock() - RESERVE_MAX_AGE).timestamp()
        blocked = load_top_streamers(self.blocked_streamers_path) if self.blocked_streamers_path else frozenset()
        kept_by_gaming = None  # GTA 6 launch week: LiveActions!' reserve (read once, when needed)
        ready = []
        spans: list[tuple[str, float, float]] = []  # every published moment, whatever the channel
        for manifest_path in self.output_dir.glob("*_processing.json"):
            try:
                manifest = self._load_manifest(manifest_path)
            except ValueError:
                continue
            if manifest.get("automation_status") != "completed":
                continue  # the worker may still be writing this VOD's files
            vod_id = str(manifest.get("vod_id") or manifest_path.name.removesuffix("_processing.json"))
            uploads, errors, metadata, generated = (
                value if isinstance(value, dict) else {}
                for value in (
                    manifest.get("youtube_uploads"),
                    manifest.get("youtube_upload_errors"),
                    manifest.get("shorts_metadata"),
                    manifest.get("generated_shorts"),
                )
            )
            # A moment rendered again with other bounds (a VOD retried once Gemini is back) is
            # still one Short: published once, and only its newest render is kept.
            def moment(key: str) -> tuple[Any, Any]:
                return generated[key].get("candidate_id", key), generated[key].get("candidate_start")

            renders = {
                key: self.output_dir / str(record.get("file", ""))
                for key, record in generated.items() if isinstance(record, dict)
            }
            published = {moment(key) for key in uploads if key in renders}
            for key in uploads.keys() & renders.keys():
                spans.append((vod_id, float(generated[key].get("start") or 0), float(generated[key].get("end") or 0)))
            newest: dict[tuple[Any, Any], str] = {}
            for key, path in renders.items():
                if key not in uploads and path.is_file():
                    other = newest.get(moment(key))
                    if other is None or path.stat().st_mtime > renders[other].stat().st_mtime:
                        newest[moment(key)] = key
            for key, record in generated.items():
                meta = metadata.get(key)
                if key in uploads or not isinstance(record, dict) or not isinstance(meta, dict):
                    continue
                if (record.get("channel") or "gaming") != self.channel:
                    if not (self.channel == "irl" and launch_event.also_for_irl(record, manifest.get("game_name"), self._clock())):
                        continue  # the other channel's publisher takes care of it
                    if kept_by_gaming is None:
                        try:
                            kept_by_gaming = set(self._load_manifest(self.output_dir / launch_event.KEPT_FILE)["kept"])
                        except (KeyError, TypeError, ValueError, OSError):
                            kept_by_gaming = {"*"}  # unknown: LiveActions! keeps everything
                    if "*" in kept_by_gaming or f"{vod_id}/{key}" in kept_by_gaming:
                        continue  # LiveActions! still means to publish it: never taken from it
                path = renders[key]
                if not path.name.endswith("_short.mp4") or not path.is_file():
                    continue
                if moment(key) in published or newest.get(moment(key)) != key:
                    self._delete_local(path)
                    continue
                try:
                    too_short = float(record["end"]) - float(record["start"]) < MIN_PUBLISHED_SECONDS
                except (KeyError, TypeError, ValueError):
                    too_short = True
                if (
                    not record.get("profanity_filtered") or too_short or path.stat().st_mtime < expired_before
                    or str(manifest.get("broadcaster_login", "")).lower() in blocked
                ):
                    # Rendered before swear words were muted, too short, too old or of a
                    # blocked streamer: never published.
                    self._delete_local(path)
                    continue
                try:
                    short = VODShortResult(
                        vod_id=vod_id,
                        candidate_id=str(record.get("candidate_id", key)),
                        source_path="",
                        output_path=path,
                        start=float(record.get("start", 0)),
                        end=float(record.get("end", 0)),
                        clip_budget=int(manifest.get("clip_budget") or 0),
                        gemini_score=float(record.get("gemini_score") or 0),
                        gemini_justification=record.get("gemini_justification"),
                        status="already_exists",
                        clip_id=key,
                        candidate_start=record.get("candidate_start"),
                        muted=bool(record.get("muted")),
                        source=str(record.get("source") or "transcript"),
                        emotion=record.get("emotion"),
                        cold_open=bool(record.get("cold_open")),
                    )
                    peak_viewers = int(manifest.get("peak_viewers") or 0)
                except (TypeError, ValueError):
                    continue
                ready.append(_ReadyShort(
                    vod_id=vod_id,
                    login=str(manifest.get("broadcaster_login", "")).lower(),
                    peak_viewers=peak_viewers,
                    failed=key in errors,
                    muted=bool(record.get("muted")),
                    short=short,
                    metadata=ShortMetadata(
                        title=str(meta.get("title", "")), description=str(meta.get("description", "")),
                    ),
                    game=str(manifest.get("game_name") or ""),
                    shared=launch_event.also_for_irl(record, manifest.get("game_name"), self._clock()),
                ))
        self._published_spans = spans
        fresh = []
        for item in ready:
            if not _made_in_another_part(item.vod_id, item.short.start, item.short.end, spans):
                fresh.append(item)
            elif not item.shared:
                self._delete_local(item.short.output_path)
        return fresh

    def refresh_statistics(self) -> str | None:
        """Every few hours, read the views of the Shorts published in the last 30 days.

        A Short that YouTube removed (missing at two readings in a row),
        rejected or blocked puts its streamer on the blocked list.

        The views a Short has at 1, 3 and 7 days are kept (``views_1d``...),
        with its retention when ``retention_fetcher`` is set (``retention_pct``:
        average share watched, ``avg_view_seconds``, ``engaged_views``).

        Returns a summary line when they were read (or why they could not be).
        """
        now = self._clock()
        if self._statistics_retry_at is not None and now < self._statistics_retry_at:
            return None
        history = self._load_history()
        # Per channel: both share the history, and one channel's reading must not skip the other's.
        fetched_key = "fetched_at" if self.account == "gaming" else f"{self.account}_fetched_at"
        last = history.get(fetched_key)
        try:
            if last and now - datetime.fromisoformat(last) < STATISTICS_INTERVAL:
                return None
        except (TypeError, ValueError):
            pass
        followed = []
        for entry in history["shorts"]:
            if entry.get("channel", "gaming") != self.account:
                continue  # read by the other channel's publisher, with its own authorization
            try:
                if now - datetime.fromisoformat(entry["uploaded_at"]) < timedelta(days=STATISTICS_DAYS):
                    followed.append(entry)
            except (KeyError, TypeError, ValueError):
                continue
        if not followed:
            return None
        try:
            known = {entry.get("video_id") for entry in history["shorts"]}
            cut = {  # uploads cut halfway, unknown to the app
                video_id: moment for video_id, moment in (self._recent_uploads() if self._recent_uploads else {}).items()
                if video_id not in known and now - moment > timedelta(days=1)
            }
            statistics = self._statistics_fetcher(
                [*(entry["video_id"] for entry in followed), *cut], self.client_secrets_path, self.token_path
            )
        except Exception as error:
            self._statistics_retry_at = now + timedelta(hours=1)
            return f"Statistiques YouTube non lues ({error}) : nouvel essai dans une heure."
        newly_blocked = []
        for entry in followed:
            values = dict(statistics.get(entry["video_id"]) or {})
            problem = values.pop("problem", None)
            if problem == PROCESSING_PROBLEM and now - datetime.fromisoformat(entry["uploaded_at"]) < timedelta(days=1):
                problem = None  # still normal
            elif problem is None and values and entry.get("problem") == PROCESSING_PROBLEM:
                entry.pop("problem")  # finished at last
            if not values and not problem:
                # Missing from YouTube: removed (or deleted in Studio). Confirmed at the next reading.
                problem = "retire de YouTube" if entry.get("missing_since") else None
                entry.setdefault("missing_since", now.isoformat(timespec="seconds"))
            else:
                entry.pop("missing_since", None)
            if problem:
                known = entry.get("problem")  # already handled: deleting it later must not count again
                entry["problem"] = problem
                # A rejection, or a Short gone without any earlier problem (a copyright takedown: it
                # comes with a strike, 3 close the channel), blacklists the streamer. A Short the owner
                # deletes was flagged first (restricted, claimed): ``known`` above, never counted. A
                # music claim (blocked in some countries) or an age restriction alone is only noted.
                serious = problem.startswith("rejete") or problem == "retire de YouTube"
                protected = str(entry.get("streamer") or "").lower() in self.protected_streamers
                if not known and serious and not protected and self.blocked_streamers_path and entry.get("streamer") and add_streamer(
                    self.blocked_streamers_path, entry["streamer"],
                    f"auto {now:%Y-%m-%d}: Short {entry['video_id']} {problem}",
                ):
                    newly_blocked.append(f"{entry['streamer']} ({problem})")
            entry.update(values)
            age = now - datetime.fromisoformat(entry["uploaded_at"])
            for days in VIEW_SNAPSHOT_DAYS:
                if age >= timedelta(days=days) and "views" in entry:
                    entry.setdefault(f"views_{days}d", entry["views"])
        retention_note = ""
        if self._retention_fetcher is not None:
            first_day = min(datetime.fromisoformat(entry["uploaded_at"]) for entry in followed) - timedelta(days=1)
            try:
                retention = self._retention_fetcher(
                    [entry["video_id"] for entry in followed], first_day.date().isoformat()
                )
                for entry in followed:
                    entry.update(retention.get(entry["video_id"], {}))
                retention_note = f" ; retention lue pour {len(retention)} Shorts"
            except Exception as error:  # not authorized or unavailable: views only
                retention_note = f" ; retention non lue ({error})"
        history[fetched_key] = now.isoformat()
        self._write_manifest(self.history_path, history)
        stuck = [str(entry.get("title")) for entry in followed if entry.get("problem") == PROCESSING_PROBLEM]
        stuck += [f"video {i}" for i in cut if (statistics.get(i) or {}).get("problem") == PROCESSING_PROBLEM]
        total = sum(entry.get("views", 0) for entry in followed)
        best = max(followed, key=lambda entry: entry.get("views", 0))
        return (
            f"Statistiques YouTube : {len(followed)} Shorts sur {STATISTICS_DAYS} jours, {total} vues ; "
            f"meilleur : {best.get('title', best['video_id'])} ({best.get('views', 0)} vues)"
            + retention_note
            + (f" ; BLOQUES EN TRAITEMENT depuis plus de 24 h, a supprimer : {', '.join(stuck)}" if stuck else "")
            + (f" ; liste noire : {', '.join(newly_blocked)}" if newly_blocked else "")
        )

    def _load_history(self) -> dict[str, Any]:
        try:
            history = json.loads(self.history_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            history = None
        if not isinstance(history, dict) or not isinstance(history.get("shorts"), list):
            history = {"fetched_at": None, "shorts": []}
        return history

    def _record_publication(
        self, manifest: dict[str, Any], short: VODShortResult, metadata: ShortMetadata,
        video_id: str, url: str, game: str = "",
    ) -> None:
        """Remember the published Short and what it was made of, to compare views later.

        ``predicted_points``: the points the learned ranking gave it at that time,
        checked later against its real results (see performance.PerformanceModel).
        """
        history = self._load_history()
        lead_in = short.candidate_start - short.start if short.candidate_start is not None else None
        generated = manifest.get("generated_shorts")
        record = generated.get(short.key) if isinstance(generated, dict) else None
        record = record if isinstance(record, dict) else {}
        streamer = str(manifest.get("broadcaster_login", ""))
        history["shorts"].append({
            "video_id": video_id,
            "channel": self.account,
            "url": url,
            "title": metadata.title,
            "vod_id": short.vod_id,
            "streamer": streamer,
            "list_rank": self.streamer_ranks.get(streamer.lower()),  # place in the channel's top streamers list
            "peak_viewers": manifest.get("peak_viewers"),
            "gemini_score": short.gemini_score,
            "compared_score": self._comparative_scores().get(f"{short.vod_id}:{short.key}"),
            # Where the moment comes from (transcript, chat or emotion) and how it was made.
            **{key: record.get(key) for key in ("source", "emotion", "hook", "focus_x", "cold_open", "experiments", "bounds")},
            "seconds": round(short.end - short.start, 1),
            "lead_in_seconds": round(lead_in, 1) if lead_in is not None else None,
            "muted": short.muted,
            "game": game or manifest.get("game_name"),
            "uploaded_at": self._clock().isoformat(timespec="seconds"),
        })
        entry = history["shorts"][-1]
        entry["predicted_points"] = round(self._model().raw_points(entry), 2)
        try:
            self._write_manifest(self.history_path, history)
        except OSError:
            pass  # the upload itself is recorded in the VOD manifest

    def _deferred_message(self) -> str:
        if self.quota is None:
            return "Nouvel essai au prochain passage."
        retry = self.quota.next_reset()
        return (
            f"Limite YouTube atteinte ({len(self.quota.uses())} envois sur 24 h), Short garde en reserve : "
            f"nouvel essai apres {retry:%Y-%m-%d %H:%M} UTC."
        )

    # ------------------------------------------------------------------
    # Manifest helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _load_manifest(path: Path) -> dict[str, Any]:
        try:
            manifest = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, json.JSONDecodeError) as error:
            raise ValueError(f"Unable to read VOD manifest: {error}") from error
        if not isinstance(manifest, dict):
            raise ValueError("VOD manifest has an invalid format.")
        return manifest

    def _record_upload(
        self,
        manifest_path: Path,
        short: VODShortResult,
        metadata: ShortMetadata,
        video_id: str,
        url: str,
    ) -> None:
        manifest = self._load_manifest(manifest_path)
        uploads = manifest.get("youtube_uploads")
        if not isinstance(uploads, dict):
            uploads = {}
        uploads[short.key] = {
            "candidate_id": short.candidate_id,
            "video_id": video_id,
            "url": url,
            "privacy": self.privacy,
            "title": metadata.title,
            "description": metadata.description,
            "file": short.output_path.name,
            "start": short.start,
            "end": short.end,
            "gemini_score": short.gemini_score,
            "uploaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        manifest["youtube_uploads"] = uploads
        errors = manifest.get("youtube_upload_errors")
        if isinstance(errors, dict):
            errors.pop(short.key, None)
            if not errors:
                manifest.pop("youtube_upload_errors", None)
        self._write_manifest(manifest_path, manifest)

    def _record_error(self, manifest_path: Path, candidate_id: str, error: str) -> None:
        try:
            manifest = self._load_manifest(manifest_path)
            errors = manifest.get("youtube_upload_errors")
            if not isinstance(errors, dict):
                errors = {}
            errors[candidate_id] = error
            manifest["youtube_upload_errors"] = errors
            self._write_manifest(manifest_path, manifest)
        except (OSError, ValueError):
            pass  # Keep the original upload error visible to the caller.

    @staticmethod
    def _write_manifest(path: Path, manifest: dict[str, Any]) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = path.with_name(f"{path.name}.tmp")
        temporary_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        temporary_path.replace(path)

    @staticmethod
    def _delete_local(path: Path) -> bool:
        if path.suffix.lower() != ".mp4" or not path.name.endswith("_short.mp4"):
            return False  # Only generated Shorts may be cleaned up.
        try:
            path.unlink()
        except FileNotFoundError:
            return False
        except OSError:
            return False
        return True


def format_short_upload_result(result: ShortUploadResult) -> str:
    if result.status == "uploaded":
        cleanup = "fichier local supprime" if result.local_file_deleted else "fichier local conserve"
        line = f"  [publie] {result.candidate_id} -> {result.url} ({cleanup})"
        return f"{line} - {result.error}" if result.error else line
    if result.status == "already_uploaded":
        return f"  [deja publie] {result.candidate_id} -> {result.url}"
    if result.status == "skipped":
        return f"  [non publie] {result.candidate_id} : {result.error}"
    if result.status == "deferred":
        return f"  [en attente] {result.candidate_id} : {result.error} (fichier local conserve)"
    return f"  [echec upload] {result.candidate_id} : {result.error} (fichier local conserve)"
