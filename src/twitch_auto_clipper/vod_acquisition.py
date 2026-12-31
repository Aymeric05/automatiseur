"""Persistent queue of ended monitored streams whose VOD must be processed."""

from dataclasses import asdict, dataclass, replace
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import shutil
import time
from threading import Event, Lock
from typing import Any, Callable, Iterator

from . import launch_event
from .twitch import TwitchDownloadError, download_twitch_vod, vod_url
from .twitch_api import LiveStream, TwitchAPIClient, TwitchAPIError
from .twitch_monitor import (
    MonitoredStream,
    MonitoringCycle,
    TwitchStreamMonitor,
)

RETRY_BASE_SECONDS = 300  # first retry after 5 minutes, then twice as long each time
RETRY_MAX_SECONDS = 6 * 3600
MAX_ATTEMPTS = 8  # failed acquisitions or pipeline runs before a job is abandoned
VOD_WAIT_SECONDS = 24 * 3600  # still no VOD a day after the end: disabled or deleted
MIN_FREE_BYTES = 2 * 1024**3  # never start a download with less free space
# Unpublished Shorts expire after 48 hours: an older VOD is no longer worth processing.
MAX_JOB_AGE_SECONDS = 48 * 3600
# The owner's lists (top and favored streamers) get more time and more tries: their VODs are
# never lost to a slow or failing download (the reserve keeps Shorts 14 days, Twitch VODs 7+).
TOP_STREAMER_JOB_AGE_SECONDS = 3 * 24 * 3600  # owner, 2026-11-17
TOP_STREAMER_MAX_ATTEMPTS = 12  # past the 8th try, one every 6 hours: about 1.5 days of failures
TOP_STREAMER_CLIP_BUDGET = 30  # moments asked to Gemini for a streamer of the top list
GTA_V_NAMES = frozenset({"grand theft auto v", "gta v", "gta 5"})  # Twitch category names: budget halved
# About what the worker processes within MAX_JOB_AGE_SECONDS: worse jobs are dropped.
MAX_QUEUED_JOBS = 40
# Live clipping (LIVE_CLIPPING=1): a stream still live is processed in parts of
# LIVE_PART_SECONDS, each downloaded on its own; its last part once it ends. Every part's audio
# starts LIVE_PART_LEAD earlier (the context of a moment near the cut); a moment belongs to the
# part where it starts, after LIVE_PART_KEEP_LEAD before the cut, so none is made twice.
LIVE_PART_SECONDS = 2 * 3600
LIVE_PART_LEAD = 300
LIVE_PART_KEEP_LEAD = 150
LIVE_LAG_SECONDS = 120  # the live VOD is a little behind the stream
MAX_VOD_SECONDS = 8 * 3600  # of a longer VOD (a 24-48 h stream), only the last 8 hours are processed
WAITING_AHEAD = 12  # VODs transcribed ahead while Gemini is closed (~600 MB of audio each)
MEMORY_SIZE = 2000  # processed and abandoned streams remembered (never queued twice)
AUDIO_SUFFIXES = frozenset({".mp4", ".m4a", ".aac", ".ts", ".webm", ".mkv", ".mp3", ".opus"})


@dataclass(frozen=True)
class VODAcquisitionResult:
    stream_id: str
    clip_budget: int
    status: str
    broadcaster_id: str
    broadcaster_login: str
    broadcaster_name: str
    vod_id: str | None = None
    downloaded_path: Path | None = None
    error: str | None = None
    game_name: str = ""
    peak_viewers: int = 0
    seconds: float | None = None  # download time
    keep_from: float | None = None  # live part: only the moments starting in [keep_from, keep_until)
    keep_until: float | None = None


@dataclass(frozen=True)
class VODMonitoringCycle:
    monitoring_cycle: MonitoringCycle
    acquisition_results: tuple[VODAcquisitionResult, ...] = ()


def find_downloaded_audio(input_dir: Path, vod_id: str) -> Path | None:
    """Return the complete ``<vod_id>_audio.*`` file, ignoring yt-dlp temporary files.

    A live part ("<vod id>p<n>") is complete once its ``.offset`` is written: without it, the app
    was stopped during the download (a cut file retried 7 times on 2026-12-31)."""
    for path in sorted(input_dir.glob(f"{vod_id}_audio.*")):
        if (
            path.suffix.lower() in AUDIO_SUFFIXES
            and ".part" not in path.name
            and ".temp." not in path.name
            and path.is_file()
            and path.stat().st_size > 0
            and ("p" not in vod_id or path.with_name(f"{path.stem}.offset").is_file())
        ):
            return path
    return None


class TwitchVODAcquisitionManager:
    """Queue each eligible ended stream once, then acquire its VOD audio.

    The monitoring thread only queues jobs (``process_cycle``, no network
    access). A worker takes the due jobs (``acquire_due``) and reports how the
    pipeline went (``record_automation``). Jobs stay in the state file until
    their VOD is fully processed, so a failure, Ctrl+C or a reboot never loses
    them: they are retried later with a growing delay and abandoned only after
    ``MAX_ATTEMPTS`` failures, or when no VOD appears within ``VOD_WAIT_SECONDS``.
    """

    def __init__(
        self,
        monitor: TwitchStreamMonitor | None = None,
        api_client: TwitchAPIClient | None = None,
        input_dir: Path = Path("data/input"),
        state_path: Path = Path("data/output/twitch_vod_state.json"),
        downloader: Callable[[str, Path], Path] | None = None,
        clock: Callable[[], datetime] | None = None,
        top_streamers: frozenset[str] = frozenset(),
        rate_limit: int | None = None,
        blocked_streamers: Callable[[], frozenset[str]] = frozenset,
        live_parts: bool = False,
    ) -> None:
        self.monitor = monitor or TwitchStreamMonitor()
        self.api_client = api_client or self.monitor.client
        self.input_dir = input_dir
        self.state_path = state_path
        # Only the audio is downloaded: the Shorts read their video from Twitch.
        # rate_limit (bytes per second) keeps the connection usable for everyone else.
        # rate_limit is read at each download: the app adjusts it when the connection changes.
        self.rate_limit = rate_limit
        self.downloader = downloader or (lambda url, folder, **part: download_twitch_vod(
            url, folder, audio_only=True, quiet=True, rate_limit=self.rate_limit, last_seconds=MAX_VOD_SECONDS, **part
        ))
        self._clock = clock or (lambda: datetime.now(timezone.utc))
        # Logins whose VODs get TOP_STREAMER_CLIP_BUDGET moments (hence go first).
        self.top_streamers = frozenset(login.lower() for login in top_streamers)
        # Logins never processed (read at each use: the list grows while the app runs).
        self.blocked_streamers = blocked_streamers
        self._lock = Lock()  # the monitoring thread queues, the worker thread acquires
        self._processed_streams: dict[str, str] = {}
        self._processed_vod_ids: set[str] = set()
        self._jobs: dict[str, dict[str, Any]] = {}
        self._prefetching: set[str] = set()  # stream ids being downloaded ahead (see prefetch)
        self._claimed: set[str] = set()  # stream ids a worker is processing (several workers run)
        self._abandoned: dict[str, dict[str, Any]] = {}
        # (login, vod_id, clip_budget, game_name) -> False when the VOD could not enter its
        # channel's reserve: it is then never downloaded (set once the pipeline exists).
        self.worth_downloading: Callable[[str, str, int, str], bool] | None = None
        self.live_parts = live_parts
        self._live: dict[str, dict[str, Any]] = {}  # stream id -> parts queued and seconds covered
        self._load_state()

    @property
    def pending_jobs(self) -> int:
        return len(self._jobs)

    def active_vod_ids(self) -> set[str]:
        """VODs whose job is still queued (their files must be kept)."""
        with self._lock:
            return {_file_id(job) for job in self._jobs.values() if job.get("vod_id")}

    def poll_once(self) -> VODMonitoringCycle:
        cycle = self.monitor.poll_once()
        return VODMonitoringCycle(cycle, self.process_cycle(cycle))

    def process_cycle(self, cycle: MonitoringCycle) -> tuple[VODAcquisitionResult, ...]:
        """Queue the eligible streams that ended in this cycle."""
        if cycle.error:
            return ()
        results = []
        now = _iso(self._clock())
        blocked = self.blocked_streamers() if cycle.ended_streams or self.live_parts else frozenset()
        with self._lock:
            if self.live_parts:
                for monitored in cycle.streams:
                    results.extend(self._queue_live_part_locked(monitored, blocked, ended=False))
            for monitored in cycle.ended_streams:
                if monitored.stream.stream_id in self._live:  # processed live: only its last part is left
                    results.extend(self._queue_live_part_locked(monitored, blocked, ended=True))
                    continue
                stream = monitored.stream
                budget = self._budget(stream.broadcaster_login, monitored.clip_budget, stream.game_name)
                if stream.broadcaster_login.lower() in blocked:
                    results.append(_result(stream, 0, "skipped_blocked"))
                elif budget <= 0:
                    results.append(_result(stream, budget, "skipped_zero_budget"))
                elif stream.stream_id in self._processed_streams:
                    vod_id = self._processed_streams[stream.stream_id] or None
                    results.append(_result(stream, budget, "already_processed", vod_id=vod_id))
                elif stream.stream_id not in self._jobs:
                    self._jobs[stream.stream_id] = {
                        "stream": asdict(stream),
                        # Stored without the GTA 6 week's boost (recomputed at each use): after
                        # the week, a job queued during it is handled exactly as before.
                        "clip_budget": self._budget(stream.broadcaster_login, monitored.clip_budget),
                        "peak_viewers": monitored.peak_viewers,
                        "ended_at": now,
                        "vod_id": None,
                        "attempts": 0,
                        "next_attempt_at": now,
                        "last_error": None,
                    }
                    results.append(_result(stream, budget, "queued"))
            if any(result.status in {"queued", "queued_part"} for result in results):
                try:
                    self._save_state()
                except OSError as error:  # kept in memory, saved with the next change
                    results.append(_result(
                        (cycle.ended_streams or cycle.streams)[0].stream, 0, "error",
                        error=f"file d'attente non sauvegardee : {error}",
                    ))
        return tuple(results)

    def _queue_live_part_locked(
        self, monitored: MonitoredStream, blocked: frozenset[str], ended: bool
    ) -> list[VODAcquisitionResult]:
        """Queue the next part of a live stream once LIVE_PART_SECONDS more are on Twitch, or its last one."""
        stream = monitored.stream
        budget = self._budget(stream.broadcaster_login, monitored.clip_budget, stream.game_name)
        if stream.broadcaster_login.lower() in blocked or budget <= 0:
            return []
        live = self._live.get(stream.stream_id) or {"parts": 0, "until": 0.0}
        if ended:
            start, end = float(live["until"]), None
            self._live.pop(stream.stream_id, None)
            self._remember_locked(stream.stream_id, None)  # never queued again as a whole VOD
        else:
            try:
                elapsed = (self._clock() - _parse(stream.started_at)).total_seconds() - LIVE_LAG_SECONDS
            except (TypeError, ValueError):
                return []
            if elapsed - float(live["until"]) < LIVE_PART_SECONDS:
                return []
            # Seen live for the first time long after it started: its last MAX_VOD_SECONDS, like a VOD.
            start, end = max(float(live["until"]), elapsed - MAX_VOD_SECONDS), elapsed
            self._live[stream.stream_id] = {"parts": int(live["parts"]) + 1, "until": end}
        part = int(live["parts"]) + 1
        now = _iso(self._clock())
        self._jobs[f"{stream.stream_id}#p{part}"] = {
            "stream": asdict(stream),
            "clip_budget": self._budget(stream.broadcaster_login, monitored.clip_budget),
            "peak_viewers": monitored.peak_viewers,
            "ended_at": now,
            "vod_id": None,
            "attempts": 0,
            "next_attempt_at": now,
            "last_error": None,
            "part": part,
            "window": [start, end],
        }
        return [_result(stream, budget, "queued_part")]

    def acquire_due(self, download: bool = True, others_only: bool = False) -> Iterator[VODAcquisitionResult]:
        """Yield one acquisition per due job, biggest clip budget first.

        With ``download=False``, only the jobs whose audio is already downloaded
        (by ``prefetch``) are yielded.

        When VODs pile up, the top streamers' VODs are processed first, then
        the most watched streams (highest peak viewers), so a big live that
        just ended never waits behind smaller older ones.

        A "downloaded" or "already_downloaded" result must be followed by
        ``record_automation`` once the pipeline ran; every other result has
        already been rescheduled or abandoned here.
        """
        now = self._clock()
        with self._lock:
            self._purge_locked(now)
            due = sorted(
                # A VOD whose audio is already downloaded is finished first: its files never wait.
                (not self._started(job), *self._priority(stream_id, job))
                for stream_id, job in self._jobs.items()
                if _parse(job["next_attempt_at"]) <= now and stream_id not in self._prefetching
                and (download or self._started(job))
                # GTA 6 launch week: one worker is kept for the other streams (PeakMoments goes on).
                and not (others_only and self._gta6(job))
            )
        for *_, stream_id in due:
            with self._lock:
                job = {} if stream_id in self._claimed else dict(self._jobs.get(stream_id) or {})
                # The list is a snapshot: another worker may have sent this job back to wait meanwhile.
                if job and _parse(job["next_attempt_at"]) > self._clock():
                    job = {}
                if job:  # another worker never takes it until record_automation
                    self._claimed.add(stream_id)
            if job:
                result = replace(self._acquire(stream_id, job), peak_viewers=_peak(job))
                if result.status not in {"downloaded", "already_downloaded"}:
                    with self._lock:
                        self._claimed.discard(stream_id)  # already rescheduled or closed
                yield result

    def prefetch(self, ahead: int, extra: Callable[[str], Any] | None = None) -> VODAcquisitionResult | None:
        """Download the next due VOD's audio, then ``extra(vod_id)`` (its chat), while the worker is busy.

        The network waits no longer for the transcription and rendering, nor these
        for the network. At most ``ahead`` VODs stay downloaded (the one being
        processed and those waiting for Gemini included). Returns None when there
        is nothing to download.
        """
        now = self._clock()
        with self._lock:
            self._purge_locked(now)
            # Every downloaded VOD holds a place. Those already transcribed and only waiting for
            # Gemini (its daily quota closed) hold one of WAITING_AHEAD extra places instead: the
            # app keeps transcribing meanwhile, and they all go to Gemini as soon as it reopens.
            started = [job for job in self._jobs.values() if self._started(job)]
            waiting = sum(bool(job.get("waiting_gemini")) for job in started)
            if len(started) - waiting >= ahead or waiting >= WAITING_AHEAD:
                return None
            due = sorted(
                (*self._priority(stream_id, job), stream_id) for stream_id, job in self._jobs.items()
                if _parse(job["next_attempt_at"]) <= now and not self._started(job)
            )
            if not due:
                return None
            # GTA 6 launch week: one VOD of another stream is always downloaded, for the worker kept for them.
            others = [entry for entry in due if not self._gta6(self._jobs[entry[-1]])]
            if others and not any(self._started(job) and not self._gta6(job) for job in self._jobs.values()):
                due = others
            stream_id = due[0][-1]
            job = dict(self._jobs[stream_id])
            self._prefetching.add(stream_id)
        try:
            result = replace(self._acquire(stream_id, job), peak_viewers=_peak(job))
            if result.status == "downloaded" and extra is not None:
                try:
                    extra(str(result.vod_id))
                except Exception:  # the pipeline downloads it again
                    pass
            return result
        finally:
            with self._lock:
                self._prefetching.discard(stream_id)

    def record_automation(
        self,
        stream_id: str,
        vod_id: str | None,
        status: str,
        retry_at: datetime | None = None,
        error: str | None = None,
    ) -> str:
        """Close or reschedule a job after the pipeline; returns its new state."""
        with self._lock:
            # A live part's acquisition carries its stream's id; its job is "<stream id>#p<n>".
            stream_id = next((key for key, queued in self._jobs.items()
                              if vod_id and queued.get("vod_id") and _file_id(queued) == vod_id), stream_id)
            self._claimed.discard(stream_id)
            job = self._jobs.get(stream_id)
            if job is None:
                return "done"
            if status in {"completed", "skipped"}:
                self._finish_locked(stream_id, vod_id)
                outcome = "done"
            elif status == "waiting_gemini":
                # Only Gemini is missing (daily quota or overload).
                job["next_attempt_at"] = _iso(retry_at or self._clock() + timedelta(hours=1))
                job["last_error"] = error
                job["waiting_gemini"] = True
                outcome = "waiting"
            else:
                job.pop("waiting_gemini", None)
                outcome = "abandoned" if self._fail_locked(stream_id, error or status) else "retry"
            self._save_state()
        return outcome

    def run(
        self,
        on_cycle: Callable[[VODMonitoringCycle], None],
        stop_event: Event,
        max_cycles: int | None = None,
    ) -> None:
        def handle_monitoring_cycle(cycle: MonitoringCycle) -> None:
            on_cycle(VODMonitoringCycle(cycle, self.process_cycle(cycle)))

        self.monitor.run(handle_monitoring_cycle, stop_event, max_cycles=max_cycles)

    # ------------------------------------------------------------------
    # Acquisition of one job
    # ------------------------------------------------------------------

    def _acquire(self, stream_id: str, job: dict[str, Any]) -> VODAcquisitionResult:
        stream = LiveStream(**job["stream"])
        budget = self._budget(stream.broadcaster_login, int(job["clip_budget"]), stream.game_name)
        vod_id = job.get("vod_id")
        if self._clock() - _parse(job["ended_at"]) > self._max_age(job):
            error = "trop ancien : ses Shorts ne seraient plus publies"
            audio_path = find_downloaded_audio(self.input_dir, _file_id(job)) if vod_id else None
            if audio_path is not None:
                audio_path.unlink(missing_ok=True)  # nothing left to do with it
            with self._lock:
                self._abandon_locked(stream_id, vod_id, error)
                self._save_state()
            return _result(stream, budget, "abandoned", vod_id=vod_id, error=error)
        try:
            if not vod_id:
                vod = self.api_client.find_vod_for_stream(stream.broadcaster_id, stream.stream_id)
                if vod is None:
                    waited = self._clock() - _parse(job["ended_at"])
                    with self._lock:
                        if waited > timedelta(seconds=VOD_WAIT_SECONDS):
                            error = "aucune VOD publiee (desactivee ou supprimee par la chaine)"
                            self._abandon_locked(stream_id, None, error)
                            self._save_state()
                            return _result(stream, budget, "abandoned", error=error)
                        # A VOD normally appears right away: check again soon, without
                        # spending an attempt.
                        self._jobs[stream_id]["next_attempt_at"] = _iso(
                            self._clock() + timedelta(seconds=RETRY_BASE_SECONDS)
                        )
                        self._save_state()
                    return _result(stream, budget, "vod_not_available")
                vod_id = vod.vod_id
                with self._lock:
                    self._jobs[stream_id]["vod_id"] = vod_id
                    self._save_state()
            if job.get("window"):
                self._fit_window(stream_id, job, vod_id)
            # A live part is processed as its own "VOD" (files, manifest, Shorts): "<vod id>p<n>".
            vod_id = _file_id({**job, "vod_id": vod_id})
            keep = _keep_window(job)

            if vod_id in self._processed_vod_ids:
                with self._lock:
                    self._finish_locked(stream_id, vod_id)
                    self._save_state()
                return _result(stream, budget, "already_processed", vod_id=vod_id)

            audio_path = find_downloaded_audio(self.input_dir, vod_id)
            if audio_path is not None:
                return replace(_result(stream, budget, "already_downloaded", vod_id=vod_id, downloaded_path=audio_path), **keep)

            if self.worth_downloading is not None and not self.worth_downloading(
                stream.broadcaster_login, vod_id, budget, stream.game_name or ""
            ):
                with self._lock:
                    self._finish_locked(stream_id, vod_id)
                    self._save_state()
                return _result(stream, budget, "skipped_reserve", vod_id=vod_id)

            self.input_dir.mkdir(parents=True, exist_ok=True)
            free = shutil.disk_usage(self.input_dir).free
            if free < MIN_FREE_BYTES:
                raise OSError(f"espace disque insuffisant ({free // 1024**2} Mo libres)")
            started = time.monotonic()
            if job.get("window"):
                start, end = job["window"]
                lead = LIVE_PART_LEAD if start > 0 else 0
                audio_path = self.downloader(vod_url(vod_id), self.input_dir, section=(max(0.0, start - lead), end), name=vod_id)
            else:
                audio_path = self.downloader(vod_url(vod_id), self.input_dir)
            return replace(_result(stream, budget, "downloaded", vod_id=vod_id, downloaded_path=audio_path),
                           seconds=time.monotonic() - started, **keep)
        except (TwitchAPIError, TwitchDownloadError, OSError, ValueError) as error:
            with self._lock:
                abandoned = stream_id in self._jobs and self._fail_locked(stream_id, str(error))
                self._save_state()
            return _result(
                stream, budget, "abandoned" if abandoned else "error", vod_id=vod_id, error=str(error)
            )

    def _fit_window(self, stream_id: str, job: dict[str, Any], vod_id: str) -> None:
        """Move a live part that starts past the VOD's end onto the VOD's last stretch.

        Parts are cut on the time since the stream started, but a stream's cuts (disconnects)
        are not in its VOD: the VOD can be hours shorter (xQc 2026-11-22: 8 h 36 of VOD for ~13 h
        live), and a part past its end downloaded nothing, failing until abandoned.
        """
        vod = self.api_client.fetch_vod(vod_id)
        length = vod.seconds if vod is not None else None
        start, end = job["window"]
        if not length or start < length:
            return
        span = (end - start) if end is not None else LIVE_PART_SECONDS
        job["window"] = [max(0.0, length - span), None]
        with self._lock:
            if stream_id in self._jobs:
                self._jobs[stream_id]["window"] = job["window"]
                self._save_state()

    # ------------------------------------------------------------------
    # Job state (call with the lock held)
    # ------------------------------------------------------------------

    def _fail_locked(self, stream_id: str, error: str) -> bool:
        """Count a failed attempt; return True when the job is abandoned."""
        job = self._jobs[stream_id]
        job["attempts"] = int(job.get("attempts", 0)) + 1
        job["last_error"] = error
        if job["attempts"] >= (TOP_STREAMER_MAX_ATTEMPTS if self._listed(job) else MAX_ATTEMPTS):
            self._abandon_locked(stream_id, job.get("vod_id"), error)
            return True
        delay = min(RETRY_BASE_SECONDS * 2 ** (job["attempts"] - 1), RETRY_MAX_SECONDS)
        job["next_attempt_at"] = _iso(self._clock() + timedelta(seconds=delay))
        return False

    def _priority(self, stream_id: str, job: dict[str, Any]) -> tuple[Any, ...]:
        """GTA 6 during its launch week, then top streamers, then the highest peak viewers, then the oldest end."""
        game = job["stream"].get("game_name")
        budget = self._budget(job["stream"]["broadcaster_login"], int(job["clip_budget"]), game)
        return not launch_event.boosted(game, self._clock()), -budget, -_peak(job), job["ended_at"], stream_id

    def _started(self, job: dict[str, Any]) -> bool:
        return bool(job.get("vod_id")) and find_downloaded_audio(self.input_dir, _file_id(job)) is not None

    def _purge_locked(self, now: datetime) -> None:
        """Drop the jobs no longer worth processing; the worker's cleanup deletes their files.

        Older than MAX_JOB_AGE_SECONDS, their Shorts would be stale; beyond the
        MAX_QUEUED_JOBS best ones, they would never be reached before that; a
        blocked streamer's never make a Short.
        """
        ranked = sorted(self._jobs.items(), key=lambda entry: self._priority(*entry))
        blocked = self.blocked_streamers() if ranked else frozenset()
        dropped = False
        other_position = 0
        for position, (stream_id, job) in enumerate(ranked):
            too_old = now - _parse(job["ended_at"]) > self._max_age(job)
            is_blocked = job["stream"]["broadcaster_login"].lower() in blocked
            if not self._gta6(job):
                other_position += 1
            # GTA 6 launch week: the best OTHER_QUEUE other streams stay queued whatever their rank.
            if too_old or is_blocked or (position >= MAX_QUEUED_JOBS
                                         and (self._gta6(job) or other_position > launch_event.OTHER_QUEUE
                                              or not launch_event.active(now))):
                reason = (
                    "streamer en liste noire (blocked_streamers.txt)" if is_blocked
                    else "trop ancien : ses Shorts ne seraient plus publies" if too_old
                    else "file d'attente pleine : des VOD plus prioritaires passent avant"
                )
                self._abandon_locked(stream_id, job.get("vod_id"), reason)
                if job.get("vod_id"):  # its audio and any partial download (the worker cleans the rest)
                    for path in self.input_dir.glob(f"{_file_id(job)}_*"):
                        path.unlink(missing_ok=True)
                dropped = True
        if dropped:
            self._save_state()

    def _gta6(self, job: dict[str, Any]) -> bool:
        return launch_event.boosted(job["stream"].get("game_name"), self._clock())

    def _listed(self, job: dict[str, Any]) -> bool:
        # A GTA 6 stream during its launch week is handled like the owner's lists.
        return job["stream"]["broadcaster_login"].lower() in self.top_streamers or launch_event.boosted(
            job["stream"].get("game_name"), self._clock()
        )

    def _max_age(self, job: dict[str, Any]) -> timedelta:
        return timedelta(seconds=TOP_STREAMER_JOB_AGE_SECONDS if self._listed(job) else MAX_JOB_AGE_SECONDS)

    def _budget(self, login: str, budget: int, game_name: str | None = None) -> int:
        # Also applies to jobs queued before the streamer joined the list.
        if budget > 0 and (login.lower() in self.top_streamers or launch_event.boosted(game_name, self._clock())):
            budget = max(budget, TOP_STREAMER_CLIP_BUDGET)
        if budget > 1 and (game_name or "").strip().lower() in GTA_V_NAMES:
            # 89 % of GTA V renders were thrown away: Gemini keeps only its best half.
            budget //= 2
        return budget

    def _abandon_locked(self, stream_id: str, vod_id: str | None, error: str) -> None:
        # Files are kept for inspection; the stream is never queued again.
        job = self._jobs.pop(stream_id, {})
        self._abandoned[stream_id] = {
            "vod_id": vod_id,
            "broadcaster_login": job.get("stream", {}).get("broadcaster_login", ""),
            "error": error,
            "abandoned_at": _iso(self._clock()),
        }
        self._remember_locked(stream_id, vod_id)

    def _finish_locked(self, stream_id: str, vod_id: str | None) -> None:
        self._jobs.pop(stream_id, None)
        self._remember_locked(stream_id, vod_id)

    def _remember_locked(self, stream_id: str, vod_id: str | None) -> None:
        self._processed_streams[stream_id] = vod_id or ""
        if vod_id:
            self._processed_vod_ids.add(vod_id)

    def _remember_processed(self, stream_id: str, vod_id: str) -> None:
        with self._lock:
            self._finish_locked(stream_id, vod_id)
            self._save_state()

    def _load_state(self) -> None:
        try:
            state = json.loads(self.state_path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        except (OSError, json.JSONDecodeError) as error:
            raise ValueError(f"Unable to read Twitch VOD state: {error}") from error

        processed_streams = state.get("processed_streams", {})
        processed_vod_ids = state.get("processed_vod_ids", [])
        jobs = state.get("jobs", {})
        abandoned = state.get("abandoned", {})
        if (
            not isinstance(processed_streams, dict)
            or not isinstance(processed_vod_ids, list)
            or not isinstance(jobs, dict)
            or not isinstance(abandoned, dict)
        ):
            raise ValueError("Twitch VOD state has an invalid format.")
        try:
            for job in jobs.values():
                LiveStream(**job["stream"])
                _parse(job["ended_at"])
                _parse(job["next_attempt_at"])
                int(job["clip_budget"])
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(f"Twitch VOD state has an invalid job: {error}") from error
        self._processed_streams = {
            str(stream_id): str(vod_id or "")
            for stream_id, vod_id in processed_streams.items()
        }
        self._processed_vod_ids = set(processed_vod_ids) | {
            vod_id for vod_id in self._processed_streams.values() if vod_id
        }
        self._jobs = {str(stream_id): dict(job) for stream_id, job in jobs.items()}
        self._abandoned = dict(abandoned)
        self._live = dict(state.get("live_parts") or {})

    def _save_state(self) -> None:
        # Only recent streams can end again: older memories are dropped, oldest first.
        for memory in (self._processed_streams, self._abandoned):
            for stream_id in list(memory)[: max(0, len(memory) - MEMORY_SIZE)]:
                del memory[stream_id]
        if len(self._processed_vod_ids) > MEMORY_SIZE:
            # Numeric ids: the longest, then the largest, are the most recent.
            self._processed_vod_ids = set(
                sorted(self._processed_vod_ids, key=lambda vod_id: (len(vod_id), vod_id))[-MEMORY_SIZE:]
            )
        state = {
            "processed_streams": self._processed_streams,
            "processed_vod_ids": sorted(self._processed_vod_ids),
            "jobs": self._jobs,
            "abandoned": self._abandoned,
            "live_parts": self._live,
        }
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        temporary_path = self.state_path.with_name(f"{self.state_path.name}.tmp")
        temporary_path.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary_path.replace(self.state_path)


def _file_id(job: dict[str, Any]) -> str:
    """The id a job's files carry: its VOD's, or "<vod id>p<n>" for part n of a live stream."""
    return f"{job['vod_id']}p{job['part']}" if job.get("part") else str(job["vod_id"])


def _keep_window(job: dict[str, Any]) -> dict[str, float | None]:
    if not job.get("window"):
        return {}
    start, end = job["window"]
    return {"keep_from": start - LIVE_PART_KEEP_LEAD if start > 0 else None,
            "keep_until": end - LIVE_PART_KEEP_LEAD if end is not None else None}


def _iso(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).isoformat(timespec="seconds")


def _parse(value: str) -> datetime:
    return datetime.fromisoformat(value)


def _peak(job: dict[str, Any]) -> int:
    # Jobs queued before peaks were recorded fall back to their last viewer count.
    return int(job.get("peak_viewers") or job["stream"].get("viewer_count") or 0)


def _result(
    stream: LiveStream,
    clip_budget: int,
    status: str,
    vod_id: str | None = None,
    downloaded_path: Path | None = None,
    error: str | None = None,
) -> VODAcquisitionResult:
    return VODAcquisitionResult(
        stream_id=stream.stream_id,
        clip_budget=clip_budget,
        status=status,
        broadcaster_id=stream.broadcaster_id,
        broadcaster_login=stream.broadcaster_login,
        broadcaster_name=stream.broadcaster_name,
        vod_id=vod_id,
        downloaded_path=downloaded_path,
        error=error,
        game_name=stream.game_name,
    )


def format_vod_acquisition_result(result: VODAcquisitionResult) -> str:
    name = result.broadcaster_name or result.stream_id
    if result.status == "queued":
        return f"Stream termine ajoute a la file : {name} (budget {result.clip_budget} clips)."
    if result.status == "queued_part":
        return f"Partie du live en cours ajoutee a la file : {name} (budget {result.clip_budget} clips)."
    if result.status == "downloaded":
        took = f" (en {result.seconds / 60:.1f} min)" if result.seconds is not None else ""
        return f"Audio de la VOD {result.vod_id} telecharge{took} : {result.downloaded_path}"
    if result.status == "vod_not_available":
        return f"VOD pas encore disponible pour {name}; nouvel essai dans quelques minutes."
    if result.status == "skipped_blocked":
        return f"Stream de {name} ignore : streamer en liste noire."
    if result.status == "skipped_reserve":
        return f"VOD {result.vod_id} de {name} non telechargee : aucune chance d'entrer dans la reserve."
    if result.status == "skipped_zero_budget":
        return f"Stream {result.stream_id} ignore : budget de clips nul."
    if result.status == "already_downloaded":
        return f"Audio de la VOD {result.vod_id} deja present : {result.downloaded_path}"
    if result.status == "already_processed":
        return f"VOD {result.vod_id or '?'} deja traitee pour le stream {result.stream_id}."
    if result.status == "abandoned":
        return f"VOD de {name} abandonnee (fichiers conserves) : {result.error}"
    return f"Erreur VOD pour {name} (nouvel essai plus tard) : {result.error}"
