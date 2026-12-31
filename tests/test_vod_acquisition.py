from datetime import datetime, timedelta, timezone
from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from twitch_auto_clipper.twitch_api import LiveStream, TwitchAPIError, TwitchVOD
from twitch_auto_clipper.twitch_monitor import MonitoringCycle, MonitoredStream
from twitch_auto_clipper.vod_acquisition import (
    TOP_STREAMER_CLIP_BUDGET,
    MAX_ATTEMPTS,
    RETRY_BASE_SECONDS,
    TwitchVODAcquisitionManager,
    VOD_WAIT_SECONDS,
    find_downloaded_audio,
)


def monitored_stream(stream_id: str = "stream-1", budget: int = 5) -> MonitoredStream:
    return MonitoredStream(
        LiveStream(
            stream_id=stream_id,
            broadcaster_id="broadcaster-1",
            broadcaster_login="login",
            broadcaster_name="Broadcaster",
            viewer_count=10_000,
            title="Live title",
            game_name="Game",
            language="en",
            started_at="2026-09-25T12:00:00Z",
        ),
        budget,
    )


def vod(vod_id: str = "vod-1", stream_id: str = "stream-1") -> TwitchVOD:
    return TwitchVOD(vod_id, stream_id, "broadcaster-1", "Archive title")


class Clock:
    def __init__(self) -> None:
        self.now = datetime(2026, 10, 12, 12, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += timedelta(seconds=seconds)


class VODAcquisitionTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.clock = Clock()
        self.client = Mock()
        self.client.find_vod_for_stream.return_value = vod()
        self.download = Mock(side_effect=self._fake_download)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _fake_download(self, url: str, input_dir: Path) -> Path:
        path = input_dir / f"{url.rsplit('/', 1)[-1]}_audio.mp4"
        path.write_bytes(b"audio")
        return path

    def manager(self) -> TwitchVODAcquisitionManager:
        return TwitchVODAcquisitionManager(
            api_client=self.client,
            input_dir=self.root / "input",
            state_path=self.root / "state" / "vods.json",
            downloader=self.download,
            clock=self.clock,
        )

    def state(self) -> dict:
        return json.loads((self.root / "state" / "vods.json").read_text(encoding="utf-8"))

    def test_ended_stream_is_queued_then_acquired_and_closed_once(self) -> None:
        manager = self.manager()
        cycle = MonitoringCycle(ended_streams=(monitored_stream(),))

        queued = manager.process_cycle(cycle)
        self.assertEqual(queued[0].status, "queued")
        self.client.find_vod_for_stream.assert_not_called()  # the monitoring thread never waits

        [acquisition] = list(manager.acquire_due())
        self.assertEqual((acquisition.status, acquisition.vod_id, acquisition.clip_budget), ("downloaded", "vod-1", 5))
        self.assertEqual(acquisition.downloaded_path, self.root / "input" / "vod-1_audio.mp4")
        self.download.assert_called_once_with("https://www.twitch.tv/videos/vod-1", self.root / "input")

        self.assertEqual(manager.record_automation("stream-1", "vod-1", "completed"), "done")
        self.assertEqual(list(manager.acquire_due()), [])
        self.assertEqual(manager.process_cycle(cycle)[0].status, "already_processed")
        self.assertEqual(self.state()["processed_streams"], {"stream-1": "vod-1"})
        self.assertEqual(self.state()["jobs"], {})
        self.download.assert_called_once()

    def test_a_vod_that_could_not_enter_the_reserve_is_never_downloaded(self) -> None:
        manager = self.manager()
        asked = []
        manager.worth_downloading = lambda *args: asked.append(args) or False
        manager.process_cycle(MonitoringCycle(ended_streams=(monitored_stream(),)))

        [acquisition] = list(manager.acquire_due())
        self.assertEqual((acquisition.status, acquisition.vod_id), ("skipped_reserve", "vod-1"))
        self.assertEqual(asked, [("login", "vod-1", 5, "Game")])
        self.download.assert_not_called()  # no bandwidth spent on it
        self.assertEqual(self.state()["jobs"], {})  # closed, never retried
        self.assertEqual(self.state()["processed_streams"], {"stream-1": "vod-1"})
        self.assertIsNone(manager.prefetch(3))

    def test_a_new_download_rate_applies_to_the_next_download(self) -> None:
        manager = TwitchVODAcquisitionManager(
            api_client=self.client, input_dir=self.root / "input",
            state_path=self.root / "state" / "vods.json", clock=self.clock, rate_limit=1000,
        )
        manager.process_cycle(MonitoringCycle(ended_streams=(monitored_stream(),)))
        manager.rate_limit = 5000  # measured again an hour later
        with patch("twitch_auto_clipper.vod_acquisition.download_twitch_vod", side_effect=self._fake_download_kw) as download:
            list(manager.acquire_due())
        self.assertEqual(download.call_args.kwargs["rate_limit"], 5000)

    def _fake_download_kw(self, url, input_dir, **kwargs):
        return self._fake_download(url, input_dir)

    def test_queued_job_survives_a_restart_even_mid_processing(self) -> None:
        first = self.manager()
        first.process_cycle(MonitoringCycle(ended_streams=(monitored_stream(),)))
        list(first.acquire_due())  # crash before record_automation: job not closed

        restarted = self.manager()
        [acquisition] = list(restarted.acquire_due())
        self.assertEqual(acquisition.status, "already_downloaded")  # audio reused
        self.download.assert_called_once()

    def test_unavailable_vod_is_checked_again_without_spending_an_attempt(self) -> None:
        self.client.find_vod_for_stream.side_effect = [None, vod()]
        manager = self.manager()
        manager.process_cycle(MonitoringCycle(ended_streams=(monitored_stream(),)))

        self.assertEqual([a.status for a in manager.acquire_due()], ["vod_not_available"])
        self.assertEqual(list(manager.acquire_due()), [])  # not due yet
        self.assertEqual(self.state()["jobs"]["stream-1"]["attempts"], 0)
        self.clock.advance(RETRY_BASE_SECONDS)
        self.assertEqual([a.status for a in manager.acquire_due()], ["downloaded"])

    def test_vod_never_published_is_abandoned_after_a_day(self) -> None:
        self.client.find_vod_for_stream.return_value = None
        manager = self.manager()
        manager.process_cycle(MonitoringCycle(ended_streams=(monitored_stream(),)))
        self.clock.advance(VOD_WAIT_SECONDS + 1)

        [acquisition] = list(manager.acquire_due())
        self.assertEqual(acquisition.status, "abandoned")
        self.assertIn("stream-1", self.state()["abandoned"])
        self.assertEqual(manager.process_cycle(
            MonitoringCycle(ended_streams=(monitored_stream(),))
        )[0].status, "already_processed")

    def test_biggest_streams_are_processed_first(self) -> None:
        self.client.find_vod_for_stream.side_effect = lambda broadcaster, stream_id: vod(f"vod-{stream_id}", stream_id)
        manager = self.manager()
        manager.process_cycle(MonitoringCycle(ended_streams=(monitored_stream("small", budget=2),)))
        self.clock.advance(60)
        manager.process_cycle(MonitoringCycle(ended_streams=(monitored_stream("big", budget=10),)))
        self.assertEqual([a.stream_id for a in manager.acquire_due()], ["big", "small"])

    def test_prefetch_downloads_the_next_vods_ahead_and_the_worker_takes_only_downloaded_ones(self) -> None:
        self.client.find_vod_for_stream.side_effect = lambda broadcaster, stream_id: vod(f"vod-{stream_id}", stream_id)
        manager = self.manager()
        for stream_id, budget in (("a", 10), ("b", 5), ("c", 2)):
            manager.process_cycle(MonitoringCycle(ended_streams=(monitored_stream(stream_id, budget=budget),)))
        self.assertEqual(list(manager.acquire_due(download=False)), [])  # nothing downloaded yet
        chats = []
        self.assertEqual(manager.prefetch(2, chats.append).stream_id, "a")
        self.assertEqual(manager.prefetch(2, chats.append).stream_id, "b")
        self.assertIsNone(manager.prefetch(2, chats.append))  # two VODs ahead: enough
        self.assertEqual(chats, ["vod-a", "vod-b"])
        self.assertEqual([a.status for a in manager.acquire_due(download=False)], ["already_downloaded"] * 2)
        manager.record_automation("a", "vod-a", "completed")
        (self.root / "input" / "vod-a_audio.mp4").unlink()  # the worker's cleanup
        self.assertEqual(manager.prefetch(2).stream_id, "c")

    def test_vods_waiting_for_gemini_let_the_app_transcribe_ahead_up_to_a_limit(self) -> None:
        self.client.find_vod_for_stream.side_effect = lambda broadcaster, stream_id: vod(f"vod-{stream_id}", stream_id)
        manager = self.manager()
        for stream_id in ("a", "b", "c"):
            manager.process_cycle(MonitoringCycle(ended_streams=(monitored_stream(stream_id),)))
        manager.prefetch(2)
        manager.prefetch(2)
        for stream_id in ("a", "b"):  # Gemini saturated: both sent back to wait
            manager.record_automation(stream_id, f"vod-{stream_id}", "waiting_gemini",
                                      retry_at=self.clock.now + timedelta(hours=10))
        # Transcribed and only waiting for Gemini's quota: the next VOD is prepared meanwhile.
        self.assertEqual(manager.prefetch(2).stream_id, "c")
        with patch("twitch_auto_clipper.vod_acquisition.WAITING_AHEAD", 2):
            manager.record_automation("c", "vod-c", "waiting_gemini", retry_at=self.clock.now + timedelta(hours=10))
            manager.process_cycle(MonitoringCycle(ended_streams=(monitored_stream("d"),)))
            self.assertIsNone(manager.prefetch(2))  # enough waiting: their audio would only expire

    def test_two_workers_never_take_the_same_vod(self) -> None:
        self.client.find_vod_for_stream.side_effect = lambda broadcaster, stream_id: vod(f"vod-{stream_id}", stream_id)
        manager = self.manager()
        for stream_id in ("a", "b"):
            manager.process_cycle(MonitoringCycle(ended_streams=(monitored_stream(stream_id),)))
            manager.prefetch(3)
        first, second = manager.acquire_due(download=False), manager.acquire_due(download=False)
        taken = [next(first).stream_id, next(second).stream_id]
        self.assertEqual(sorted(taken), ["a", "b"])
        self.assertEqual(list(manager.acquire_due(download=False)), [])  # both still being processed
        manager.record_automation(taken[0], f"vod-{taken[0]}", "error")  # retried later: free again
        self.assertEqual(manager.record_automation(taken[1], f"vod-{taken[1]}", "completed"), "done")

    def test_a_worker_never_retakes_a_vod_another_one_just_sent_back_to_wait(self) -> None:
        self.client.find_vod_for_stream.side_effect = lambda broadcaster, stream_id: vod(f"vod-{stream_id}", stream_id)
        manager = self.manager()
        for stream_id in ("a", "b", "c"):
            manager.process_cycle(MonitoringCycle(ended_streams=(monitored_stream(stream_id),)))
            manager.prefetch(3)
        second = manager.acquire_due(download=False)
        one = next(second).stream_id  # its list of due jobs is made here
        two = next(manager.acquire_due(download=False)).stream_id
        manager.record_automation(two, f"vod-{two}", "waiting_gemini", retry_at=self.clock.now + timedelta(minutes=10))
        rest = [a.stream_id for a in second]
        self.assertNotIn(two, rest)  # sent back to wait: not taken again from the old list
        self.assertEqual(sorted([one, two, *rest]), ["a", "b", "c"])

    def test_top_streamer_gets_the_top_budget_and_carries_its_peak(self) -> None:
        manager = TwitchVODAcquisitionManager(
            api_client=self.client, input_dir=self.root / "input", state_path=self.root / "state" / "vods.json",
            downloader=self.download, clock=self.clock, top_streamers=frozenset({"LOGIN"}),
        )
        live = monitored_stream(budget=5)
        manager.process_cycle(MonitoringCycle(ended_streams=(live,)))
        [acquisition] = list(manager.acquire_due())
        self.assertEqual((acquisition.clip_budget, acquisition.peak_viewers), (TOP_STREAMER_CLIP_BUDGET, 10_000))

    def test_gta_v_gets_half_the_budget(self) -> None:
        manager = TwitchVODAcquisitionManager(
            api_client=self.client, input_dir=self.root / "input", state_path=self.root / "state" / "vods.json",
            downloader=self.download, clock=self.clock, top_streamers=frozenset({"LOGIN"}),
        )
        live = monitored_stream(budget=5)
        live = MonitoredStream(replace(live.stream, game_name="Grand Theft Auto V"), 5)
        manager.process_cycle(MonitoringCycle(ended_streams=(live,)))
        [acquisition] = list(manager.acquire_due())
        self.assertEqual(acquisition.clip_budget, TOP_STREAMER_CLIP_BUDGET // 2)

    def test_biggest_peak_goes_first_even_if_it_ended_last(self) -> None:
        manager = self.manager()
        small, big = monitored_stream("stream-small", budget=5), monitored_stream("stream-big", budget=5)
        big = MonitoredStream(big.stream, 5, peak_viewer_count=57_000)
        manager.process_cycle(MonitoringCycle(ended_streams=(small,)))
        self.clock.advance(3600)
        manager.process_cycle(MonitoringCycle(ended_streams=(big,)))
        self.client.find_vod_for_stream.side_effect = lambda broadcaster, stream_id: vod(f"vod-{stream_id}", stream_id)
        order = [result.stream_id for result in manager.acquire_due()]
        self.assertEqual(order, ["stream-big", "stream-small"])

    def test_job_too_old_to_publish_is_dropped_with_its_audio(self) -> None:
        manager = self.manager()
        manager.process_cycle(MonitoringCycle(ended_streams=(monitored_stream(),)))
        list(manager.acquire_due())
        manager.record_automation("stream-1", "vod-1", "error", error="boom")
        audio = self.root / "input" / "vod-1_audio.mp4"
        self.assertTrue(audio.is_file())
        self.clock.advance(49 * 3600)
        self.assertEqual(list(manager.acquire_due()), [])  # dropped before any work
        self.assertFalse(audio.exists())
        self.assertEqual(manager.pending_jobs, 0)
        self.assertIn("trop ancien", self.state()["abandoned"]["stream-1"]["error"])

    def test_a_whitelisted_streamer_s_vod_gets_more_time_and_more_tries(self) -> None:
        from twitch_auto_clipper.vod_acquisition import TOP_STREAMER_MAX_ATTEMPTS

        manager = TwitchVODAcquisitionManager(
            api_client=self.client, input_dir=self.root / "input", state_path=self.root / "state" / "vods.json",
            downloader=self.download, clock=self.clock, top_streamers=frozenset({"Login"}),
        )
        manager.process_cycle(MonitoringCycle(ended_streams=(monitored_stream(),)))
        for _ in range(MAX_ATTEMPTS):  # as many failures as abandon another streamer's VOD
            manager.record_automation("stream-1", "vod-1", "error", error="boom")
        self.assertEqual(manager.pending_jobs, 1)
        self.clock.advance(49 * 3600)  # past the 48 h of the others
        self.assertEqual(list(manager.acquire_due())[0].status, "downloaded")
        manager.record_automation("stream-1", "vod-1", "error", error="boom")
        self.clock.advance(24 * 3600)  # 3 days and more: dropped
        self.assertEqual(list(manager.acquire_due()), [])
        self.assertIn("trop ancien", self.state()["abandoned"]["stream-1"]["error"])
        self.assertGreater(TOP_STREAMER_MAX_ATTEMPTS, MAX_ATTEMPTS)

    def test_the_queue_keeps_only_the_jobs_it_can_process(self) -> None:
        from twitch_auto_clipper.vod_acquisition import MAX_QUEUED_JOBS

        manager = self.manager()
        streams = tuple(monitored_stream(f"stream-{i}", budget=2) for i in range(MAX_QUEUED_JOBS + 5))
        streams = tuple(MonitoredStream(s.stream, 2, peak_viewer_count=20000 + i) for i, s in enumerate(streams))
        manager.process_cycle(MonitoringCycle(ended_streams=streams))
        self.client.find_vod_for_stream.return_value = None  # nothing to download: only the purge matters
        list(manager.acquire_due())
        self.assertEqual(manager.pending_jobs, MAX_QUEUED_JOBS)
        self.assertNotIn("stream-0", self.state()["jobs"])  # the smallest peaks were dropped

    def test_a_blocked_streamer_is_never_queued_and_their_queued_vods_are_dropped(self) -> None:
        blocked = set()
        manager = TwitchVODAcquisitionManager(
            api_client=self.client, input_dir=self.root / "input", state_path=self.root / "state" / "vods.json",
            downloader=self.download, clock=self.clock, blocked_streamers=lambda: frozenset(blocked),
        )
        manager.process_cycle(MonitoringCycle(ended_streams=(monitored_stream("stream-1"),)))
        list(manager.acquire_due())
        manager.record_automation("stream-1", "vod-1", "error", error="boom")
        audio = self.root / "input" / "vod-1_audio.mp4"
        blocked.add("login")  # added while the app runs (a YouTube warning)
        self.assertEqual(list(manager.acquire_due()), [])  # dropped before any work
        self.assertFalse(audio.exists())
        self.assertIn("liste noire", self.state()["abandoned"]["stream-1"]["error"])
        result = manager.process_cycle(MonitoringCycle(ended_streams=(monitored_stream("stream-2"),)))
        self.assertEqual(result[0].status, "skipped_blocked")
        self.assertEqual(manager.pending_jobs, 0)

    def test_zero_budget_is_never_queued(self) -> None:
        manager = self.manager()
        result = manager.process_cycle(MonitoringCycle(ended_streams=(monitored_stream(budget=0),)))
        self.assertEqual(result[0].status, "skipped_zero_budget")
        self.assertEqual(list(manager.acquire_due()), [])
        self.client.find_vod_for_stream.assert_not_called()

    def test_api_error_is_retried_later_with_a_growing_delay(self) -> None:
        self.client.find_vod_for_stream.side_effect = [TwitchAPIError("temporary"), vod()]
        manager = self.manager()
        manager.process_cycle(MonitoringCycle(ended_streams=(monitored_stream(),)))

        self.assertEqual([a.status for a in manager.acquire_due()], ["error"])
        self.assertEqual(self.state()["jobs"]["stream-1"]["attempts"], 1)
        self.assertEqual(list(manager.acquire_due()), [])
        self.clock.advance(RETRY_BASE_SECONDS)
        self.assertEqual([a.status for a in manager.acquire_due()], ["downloaded"])

    def test_pipeline_failures_are_retried_then_abandoned(self) -> None:
        manager = self.manager()
        manager.process_cycle(MonitoringCycle(ended_streams=(monitored_stream(),)))
        delays = []
        for attempt in range(1, MAX_ATTEMPTS + 1):
            [acquisition] = list(manager.acquire_due())
            outcome = manager.record_automation("stream-1", "vod-1", "error", error="Gemini indisponible")
            if attempt < MAX_ATTEMPTS:
                self.assertEqual(outcome, "retry")
                retry_at = datetime.fromisoformat(self.state()["jobs"]["stream-1"]["next_attempt_at"])
                delays.append((retry_at - self.clock.now).total_seconds())
                self.clock.now = retry_at
        self.assertEqual(outcome, "abandoned")
        self.assertEqual(delays[:3], [RETRY_BASE_SECONDS, 2 * RETRY_BASE_SECONDS, 4 * RETRY_BASE_SECONDS])
        self.assertEqual(self.state()["abandoned"]["stream-1"]["error"], "Gemini indisponible")
        self.assertTrue((self.root / "input" / "vod-1_audio.mp4").is_file())  # kept for inspection

    def test_waiting_for_the_upload_quota_spends_no_attempt(self) -> None:
        manager = self.manager()
        manager.process_cycle(MonitoringCycle(ended_streams=(monitored_stream(),)))
        list(manager.acquire_due())
        reset = self.clock.now + timedelta(hours=10)

        self.assertEqual(manager.record_automation("stream-1", "vod-1", "waiting_gemini", retry_at=reset), "waiting")
        job = self.state()["jobs"]["stream-1"]
        self.assertEqual((job["attempts"], datetime.fromisoformat(job["next_attempt_at"])), (0, reset))
        self.clock.now = reset
        self.assertEqual([a.status for a in manager.acquire_due()], ["already_downloaded"])
        later = self.clock.now + timedelta(hours=1)
        self.assertEqual(manager.record_automation("stream-1", "vod-1", "waiting_gemini", retry_at=later), "waiting")
        self.assertEqual(self.state()["jobs"]["stream-1"]["attempts"], 0)

    def test_low_disk_space_stops_before_downloading(self) -> None:
        manager = self.manager()
        manager.process_cycle(MonitoringCycle(ended_streams=(monitored_stream(),)))
        with patch("twitch_auto_clipper.vod_acquisition.shutil.disk_usage", return_value=Mock(free=10)):
            [acquisition] = list(manager.acquire_due())
        self.assertEqual(acquisition.status, "error")
        self.assertIn("espace disque insuffisant", acquisition.error)
        self.download.assert_not_called()

    def test_corrupt_state_is_reported_instead_of_ignored(self) -> None:
        (self.root / "state").mkdir()
        (self.root / "state" / "vods.json").write_text('{"jobs": {"s": {"stream": {}}}}', encoding="utf-8")
        with self.assertRaises(ValueError):
            self.manager()

    def test_only_complete_audio_files_are_reused(self) -> None:
        directory = self.root / "input"
        directory.mkdir()
        (directory / "vod-1_audio.mp4.part").write_bytes(b"partial")
        (directory / "vod-1_audio.temp.mp4").write_bytes(b"fixup in progress")
        self.assertIsNone(find_downloaded_audio(directory, "vod-1"))
        (directory / "vod-1_audio.mp4").write_bytes(b"audio")
        self.assertEqual(find_downloaded_audio(directory, "vod-1"), directory / "vod-1_audio.mp4")
        # A live part cut by the app stopping has no offset file: downloaded again.
        (directory / "123p2_audio.m4a").write_bytes(b"cut")
        self.assertIsNone(find_downloaded_audio(directory, "123p2"))
        (directory / "123p2_audio.offset").write_text("7200.000", encoding="utf-8")
        self.assertEqual(find_downloaded_audio(directory, "123p2"), directory / "123p2_audio.m4a")


if __name__ == "__main__":
    unittest.main()
