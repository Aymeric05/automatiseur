"""GTA 6 launch week: boosted until launch_event.END, then exactly as before."""

from datetime import datetime, timedelta, timezone
from pathlib import Path
import tempfile
from unittest.mock import Mock, patch

from twitch_auto_clipper import launch_event
from twitch_auto_clipper.shorts_metadata import build_short_metadata
from twitch_auto_clipper.twitch_api import LiveStream
from twitch_auto_clipper.twitch_monitor import MonitoredStream, MonitoringCycle, TwitchStreamMonitor
from twitch_auto_clipper.vod_acquisition import TOP_STREAMER_CLIP_BUDGET, TwitchVODAcquisitionManager

DURING = launch_event.END - timedelta(days=3)
AFTER = launch_event.END + timedelta(minutes=1)


def stream(stream_id: str, viewers: int, game: str) -> LiveStream:
    return LiveStream(stream_id=stream_id, broadcaster_id=f"b-{stream_id}", broadcaster_login=stream_id,
                      broadcaster_name=stream_id, viewer_count=viewers, title="t", game_name=game,
                      language="en", started_at="2026-11-19T00:00:00Z")


def test_only_gta_6_is_recognised_and_only_during_the_week():
    for name in ("Grand Theft Auto VI", "grand theft auto 6", "GTA VI", "GTA 6"):
        assert launch_event.boosted(name, DURING), name
        assert not launch_event.boosted(name, AFTER), name
    for name in ("Grand Theft Auto V", "Grand Theft Auto: Vice City", "Grand Theft Auto Vice City", "GTA V", "", None):
        assert not launch_event.boosted(name, DURING), name


def test_monitor_follows_smaller_gta_6_streams_during_the_week_only():
    for end, expected_minimum, expected in ((datetime(2100, 1, 1, tzinfo=timezone.utc), 1000, {"gta6"}),
                                            (datetime(2000, 1, 1, tzinfo=timezone.utc), 5000, set())):
        client = Mock()
        client.fetch_english_streams.return_value = [stream("gta6", 2000, "Grand Theft Auto VI"),
                                                     stream("other", 2000, "Fortnite")]
        with tempfile.TemporaryDirectory() as directory, patch.object(launch_event, "END", end):
            cycle = TwitchStreamMonitor(client=client, state_path=Path(directory) / "s.json").poll_once()
        client.fetch_english_streams.assert_called_once_with(min_viewers=expected_minimum)
        assert {m.stream.stream_id for m in cycle.streams} == expected


def test_queue_puts_gta_6_first_with_the_top_list_treatment_then_returns_to_normal():
    with tempfile.TemporaryDirectory() as directory:
        clock = [DURING]
        manager = TwitchVODAcquisitionManager(api_client=Mock(), input_dir=Path(directory) / "in",
                                              state_path=Path(directory) / "s.json", clock=lambda: clock[0])
        manager.process_cycle(MonitoringCycle(ended_streams=(
            MonitoredStream(stream("gta6", 1500, "Grand Theft Auto VI"), 5),
            MonitoredStream(stream("big", 60_000, "Fortnite"), 15),
        )))
        jobs = manager._jobs
        ranked = lambda: [s for s, _ in sorted(jobs.items(), key=lambda e: manager._priority(*e))]
        assert ranked() == ["gta6", "big"]
        assert manager._budget("gta6", 5, "Grand Theft Auto VI") == TOP_STREAMER_CLIP_BUDGET
        assert manager._max_age(jobs["gta6"]) == timedelta(days=3)
        clock[0] = AFTER  # exactly the behaviour before the launch week
        assert ranked() == ["big", "gta6"]
        assert manager._budget("gta6", 5, "Grand Theft Auto VI") == 5
        assert manager._max_age(jobs["gta6"]) == timedelta(hours=48)


def test_titles_and_hashtags_name_gta_6_during_the_week_only():
    options = dict(broadcaster_name="Kai", broadcaster_login="kai", vod_id="1",
                   segments=[{"start": 0, "end": 5, "text": "No way he did that."}], clip_start=0, clip_end=5,
                   game_name="Grand Theft Auto VI", title="Kai Steals A Police Car")
    with patch.object(launch_event, "END", datetime(2100, 1, 1, tzinfo=timezone.utc)):
        during = build_short_metadata(**options)
        already = build_short_metadata(**{**options, "title": "Kai's First GTA 6 Heist"})
    with patch.object(launch_event, "END", datetime(2000, 1, 1, tzinfo=timezone.utc)):
        after = build_short_metadata(**options)
    assert during.title.endswith("(GTA 6)") and "#gta6" in during.description
    assert not already.title.endswith("(GTA 6)")  # never twice
    assert "GTA 6" not in after.title and "#gta6" not in after.description


def test_peakmoments_may_take_a_webcam_gta_6_short_liveactions_leaves_out_during_the_week_only():
    import json
    from twitch_auto_clipper.shorts_upload import VODShortsUploader

    with tempfile.TemporaryDirectory() as directory:
        tmp = Path(directory)
        generated = {}
        for key, webcam in (("0.0-20.0", True), ("1.0-21.0", False)):
            (tmp / f"v_{key}_short.mp4").write_bytes(b"short")
            generated[key] = {"candidate_id": key, "file": f"v_{key}_short.mp4", "start": 0.0, "end": 20.0,
                              "gemini_score": 80, "profanity_filtered": True, "channel": "gaming", "on_webcam": webcam}
        (tmp / "v_processing.json").write_text(json.dumps({
            "vod_id": "v", "clip_budget": 25, "automation_status": "completed", "game_name": "Grand Theft Auto VI",
            "generated_shorts": generated,
            "shorts_metadata": {key: {"title": key, "description": "d"} for key in generated},
        }), encoding="utf-8")
        irl_ready = lambda now: [item.short.clip_id for item in VODShortsUploader(
            tmp, uploader=Mock(), channel="irl", clock=lambda: now)._ready_shorts()]
        assert irl_ready(DURING) == []  # LiveActions!' reserve unknown: it keeps everything
        kept = tmp / launch_event.KEPT_FILE
        kept.write_text(json.dumps({"kept": ["v/0.0-20.0"]}), encoding="utf-8")
        assert irl_ready(DURING) == []  # LiveActions! means to publish it: never taken
        kept.write_text(json.dumps({"kept": ["v/other"]}), encoding="utf-8")
        assert irl_ready(DURING) == ["0.0-20.0"]  # left out by LiveActions!: PeakMoments may take it
        assert irl_ready(AFTER) == []
        gaming = VODShortsUploader(tmp, uploader=Mock(), clock=lambda: DURING)
        assert [item.shared for item in gaming._ready_shorts()] == [True, False]  # kept for PeakMoments
        VODShortsUploader(tmp, uploader=Mock(), clock=lambda: DURING, publishing=False).publish_next()
        assert sorted(json.loads(kept.read_text(encoding="utf-8"))["kept"]) == ["v/0.0-20.0", "v/1.0-21.0"]


def test_one_worker_and_some_queue_places_stay_for_the_other_streams_during_the_week():
    from twitch_auto_clipper.twitch_api import TwitchVOD
    from twitch_auto_clipper.vod_acquisition import MAX_QUEUED_JOBS

    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        clock = [DURING]
        client = Mock()
        client.find_vod_for_stream.side_effect = lambda broadcaster, stream_id: TwitchVOD(f"v{stream_id}", stream_id, broadcaster, "t")

        def download(url, folder, **part):
            path = folder / f"{url.rsplit('/', 1)[-1]}_audio.mp4"
            path.write_bytes(b"audio")
            return path

        manager = TwitchVODAcquisitionManager(api_client=client, input_dir=root / "in", state_path=root / "s.json",
                                              downloader=download, clock=lambda: clock[0])
        gta = [MonitoredStream(stream(f"g{i}", 20_000, "Grand Theft Auto VI"), 10) for i in range(MAX_QUEUED_JOBS)]
        others = [MonitoredStream(stream(f"o{i}", 6_000, "Just Chatting"), 2) for i in range(3)]
        manager.process_cycle(MonitoringCycle(ended_streams=tuple(gta + others)))
        manager._purge_locked(clock[0])
        assert {f"o{i}" for i in range(3)} <= set(manager._jobs)  # kept although ranked after 50 GTA 6 jobs
        assert manager.prefetch(3).stream_id == "o0"  # one other stream always downloaded first
        assert manager.prefetch(3).stream_id == "g0"  # then GTA 6 first again
        assert [a.stream_id[0] for a in manager.acquire_due(download=False, others_only=True)] == ["o"]
        clock[0] = AFTER  # after the week: one queue again, as before
        manager._purge_locked(clock[0])
        assert len(manager._jobs) <= MAX_QUEUED_JOBS
