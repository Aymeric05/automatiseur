"""Tests for private YouTube publication and post-upload cleanup."""

from pathlib import Path
import os
import json
import tempfile
import unittest
from unittest.mock import patch

from twitch_auto_clipper.shorts_metadata import ShortMetadata
from datetime import date, datetime, timedelta, timezone

from twitch_auto_clipper.daily_quota import DailyQuota
from twitch_auto_clipper.streamer_lists import load_top_streamers
from twitch_auto_clipper.shorts_upload import VODShortsUploader, format_short_upload_result
from twitch_auto_clipper.vod_shorts import VODShortResult
from twitch_auto_clipper.youtube import YouTubeUploadError

METADATA = ShortMetadata(title="Streamer: “no way”", description="“no way”")


class ShortsUploadTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.source = self.tmp / "vod_1.mp4"
        self.source.write_bytes(b"source")
        self.transcript = self.tmp / "vod_1_transcript.json"
        self.transcript.write_text("[]", encoding="utf-8")
        self.manifest = self.tmp / "vod_1_processing.json"
        self.manifest.write_text(json.dumps({"vod_id": "vod_1"}), encoding="utf-8")
        self.short_path = self.tmp / "vod_1_candidate_1_short.mp4"
        self.short_path.write_bytes(b"short")

    def tearDown(self):
        self._tmp.cleanup()

    def _short(self, status="generated"):
        return VODShortResult(
            vod_id="vod_1", candidate_id="candidate_1", source_path=self.source,
            output_path=self.short_path, start=15.0, end=35.0, clip_budget=2,
            gemini_score=88.0, gemini_justification="why", status=status,
        )

    def _manifest(self):
        return json.loads(self.manifest.read_text(encoding="utf-8"))

    def _assert_protected_files_kept(self):
        self.assertTrue(self.source.is_file())
        self.assertTrue(self.transcript.is_file())
        self.assertTrue(self.manifest.is_file())

    def test_confirmed_upload_is_private_recorded_and_deletes_local_short(self):
        calls = []

        def uploader(path, title, description, privacy, secrets, token, **kwargs):
            calls.append((path, title, privacy, kwargs))
            return "yt123", "https://www.youtube.com/watch?v=yt123"

        result = VODShortsUploader(self.tmp, uploader=uploader).upload("vod_1", self._short(), METADATA)

        self.assertEqual(result.status, "uploaded")
        self.assertTrue(result.local_file_deleted)
        self.assertFalse(self.short_path.exists())
        self.assertEqual(calls[0][2], "private")
        self.assertFalse(calls[0][3]["made_for_kids"])
        self.assertFalse(calls[0][3]["allow_browser"])  # unattended upload never waits for a sign-in
        record = self._manifest()["youtube_uploads"]["candidate_1"]
        self.assertEqual(record["video_id"], "yt123")
        self.assertEqual(record["privacy"], "private")
        self.assertEqual(record["title"], METADATA.title)
        self._assert_protected_files_kept()

    def test_visibility_is_private_unless_configured(self):
        calls = []

        def uploader(path, title, description, privacy, *args, **kwargs):
            calls.append(privacy)
            return "yt1", "https://youtu.be/yt1"

        VODShortsUploader(self.tmp, uploader=uploader, privacy="public").upload("vod_1", self._short(), METADATA)
        self.assertEqual(calls, ["public"])
        self.assertEqual(self._manifest()["youtube_uploads"]["candidate_1"]["privacy"], "public")
        with self.assertRaises(ValueError):
            VODShortsUploader(self.tmp, privacy="everyone")

    def test_failed_upload_keeps_local_short(self):
        def uploader(*args, **kwargs):
            raise YouTubeUploadError("quota exceeded")

        result = VODShortsUploader(self.tmp, uploader=uploader).upload("vod_1", self._short(), METADATA)

        self.assertEqual(result.status, "error")
        self.assertTrue(self.short_path.is_file())
        self.assertNotIn("youtube_uploads", self._manifest())
        self.assertIn("quota", self._manifest()["youtube_upload_errors"]["candidate_1"])
        self._assert_protected_files_kept()

    def test_unexpected_exception_keeps_local_short(self):
        def uploader(*args, **kwargs):
            raise ConnectionResetError("network dropped")

        result = VODShortsUploader(self.tmp, uploader=uploader).upload("vod_1", self._short(), METADATA)

        self.assertEqual(result.status, "error")
        self.assertTrue(self.short_path.is_file())

    def test_interruption_propagates_and_keeps_local_short(self):
        def uploader(*args, **kwargs):
            raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            VODShortsUploader(self.tmp, uploader=uploader).upload("vod_1", self._short(), METADATA)
        self.assertTrue(self.short_path.is_file())
        self.assertNotIn("youtube_uploads", self._manifest())

    def test_unconfirmed_upload_without_video_id_keeps_local_short(self):
        result = VODShortsUploader(self.tmp, uploader=lambda *a, **k: ("", "")).upload(
            "vod_1", self._short(), METADATA
        )
        self.assertEqual(result.status, "error")
        self.assertTrue(self.short_path.is_file())

    def test_already_uploaded_short_is_not_uploaded_twice(self):
        self.manifest.write_text(json.dumps({"youtube_uploads": {
            "candidate_1": {"video_id": "old", "url": "https://youtu.be/old"}
        }}), encoding="utf-8")
        calls = []
        result = VODShortsUploader(self.tmp, uploader=lambda *a, **k: calls.append(a)).upload(
            "vod_1", self._short(), METADATA
        )
        self.assertEqual(result.status, "already_uploaded")
        self.assertEqual(result.video_id, "old")
        self.assertEqual(calls, [])

    def test_errored_short_is_skipped(self):
        calls = []
        result = VODShortsUploader(self.tmp, uploader=lambda *a, **k: calls.append(a)).upload(
            "vod_1", self._short(status="error"), METADATA
        )
        self.assertEqual(result.status, "skipped")
        self.assertEqual(calls, [])

    def test_cleanup_never_deletes_non_short_files(self):
        self.assertFalse(VODShortsUploader._delete_local(self.source))
        self.assertFalse(VODShortsUploader._delete_local(self.transcript))
        self._assert_protected_files_kept()

    def test_daily_quota_defers_without_calling_youtube(self):
        calls = []
        uploader = VODShortsUploader(self.tmp, uploader=lambda *a, **k: calls.append(a), daily_upload_limit=1)
        uploader.quota.record_use()

        result = uploader.upload("vod_1", self._short(), METADATA)

        self.assertEqual(result.status, "deferred")
        self.assertEqual(calls, [])
        self.assertTrue(self.short_path.is_file())
        self.assertIn("en attente", format_short_upload_result(result))

    def test_format_mentions_kept_file_on_failure(self):
        result = VODShortsUploader(
            self.tmp, uploader=lambda *a, **k: (_ for _ in ()).throw(YouTubeUploadError("x"))
        ).upload("vod_1", self._short(), METADATA)
        self.assertIn("fichier local conserve", format_short_upload_result(result))


SLOW_UNTIL = datetime(2026, 1, 15, tzinfo=timezone.utc)


class PublishNextTests(unittest.TestCase):
    def setUp(self):
        # The slow weeks of Peak Live Moments are over, except in their own test (which sets its clock).
        past = patch("twitch_auto_clipper.shorts_upload.IRL_SLOW_UNTIL", SLOW_UNTIL)
        past.start()
        self.addCleanup(past.stop)
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.uploaded = []

    def tearDown(self):
        self._tmp.cleanup()

    def _vod(self, vod_id, scores, status="completed", budget=2):
        generated, metadata = {}, {}
        for index, score in enumerate(scores):
            key = f"{index}.0-{index + 5}.0"
            (self.tmp / f"{vod_id}_{key}_short.mp4").write_bytes(b"short")
            generated[key] = {"candidate_id": f"candidate_{index + 1}", "file": f"{vod_id}_{key}_short.mp4",
                              "start": float(index), "end": index + 20.0, "gemini_score": score,
                              "profanity_filtered": True}
            metadata[key] = {"title": f"{vod_id} {score}", "description": "d"}
        (self.tmp / f"{vod_id}_processing.json").write_text(json.dumps({
            "vod_id": vod_id, "clip_budget": budget, "automation_status": status,
            "generated_shorts": generated, "shorts_metadata": metadata,
        }), encoding="utf-8")

    def _upload(self, path, title, *args, **kwargs):
        self.uploaded.append(title)
        return f"yt{len(self.uploaded)}", "https://youtu.be/x"

    def test_best_score_of_all_completed_vods_goes_first(self):
        self._vod("early", [60, 70])
        self._vod("late", [95])
        self._vod("running", [99], status="partial")  # still being processed
        uploader = VODShortsUploader(self.tmp, uploader=self._upload)
        while uploader.publish_next():
            pass
        self.assertEqual(self.uploaded, ["late 95", "early 70", "early 60"])

    def test_a_moment_rendered_twice_is_published_once(self):
        self._vod("retried", [80, 90, 70])
        manifest = self.tmp / "retried_processing.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        records = list(data["generated_shorts"].values())
        for record in records[:2]:  # same moment, rendered again with other bounds
            record.update(candidate_id="candidate_49", candidate_start=16315.0)
        os.utime(self.tmp / records[0]["file"], (1, 1))  # the older render
        manifest.write_text(json.dumps(data), encoding="utf-8")
        uploader = VODShortsUploader(self.tmp, uploader=self._upload)
        while uploader.publish_next():
            pass
        self.assertEqual(self.uploaded, ["retried 90", "retried 70"])
        self.assertFalse((self.tmp / records[0]["file"]).exists())

    def test_a_blocked_streamers_shorts_are_deleted_never_published(self):
        self._vod("warned", [99])
        self._vod("fine", [50])
        manifest = self.tmp / "warned_processing.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["broadcaster_login"] = "Caedrel"
        manifest.write_text(json.dumps(data), encoding="utf-8")
        blocked = self.tmp / "blocked.txt"
        blocked.write_text("caedrel  # warnings\n", encoding="utf-8")
        uploader = VODShortsUploader(self.tmp, uploader=self._upload, blocked_streamers_path=blocked)
        while uploader.publish_next():
            pass
        self.assertEqual(self.uploaded, ["fine 50"])
        self.assertEqual(list(self.tmp.glob("warned_*_short.mp4")), [])

    def test_each_channel_publishes_only_its_own_shorts_with_its_own_limit(self):
        self._vod("game", [80, 70])
        self._vod("chat", [90, 60])
        manifest = self.tmp / "chat_processing.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        for record in data["generated_shorts"].values():
            record["channel"] = "irl"
        manifest.write_text(json.dumps(data), encoding="utf-8")
        waiting = VODShortsUploader(self.tmp, uploader=self._upload, channel="irl", publishing=False)
        self.assertIsNone(waiting.publish_next())  # not authorized yet: kept in reserve
        self.assertEqual(len(list(self.tmp.glob("chat_*_short.mp4"))), 2)
        for channel in ("gaming", "irl"):
            uploader = VODShortsUploader(self.tmp, uploader=self._upload, channel=channel, daily_upload_limit=10, min_reserve=1)
            uploader._random = lambda: 0.0  # an upload is due right away
            while uploader.publish_next():
                pass
        self.assertEqual(self.uploaded, ["game 80", "game 70", "chat 90", "chat 60"])
        self.assertTrue((self.tmp / "youtube_uploads.json").is_file())
        self.assertTrue((self.tmp / "irl_youtube_uploads.json").is_file())  # its own 10 a day
        history = json.loads((self.tmp / "published_shorts.json").read_text(encoding="utf-8"))["shorts"]
        self.assertEqual([entry["channel"] for entry in history], ["gaming", "gaming", "irl", "irl"])

    def test_an_upload_seen_failing_but_received_by_youtube_is_never_sent_twice(self):
        self._vod("cut", [80])
        manifest = self.tmp / "cut_processing.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["youtube_upload_errors"] = {"0.0-5.0": "The write operation timed out"}
        manifest.write_text(json.dumps(data), encoding="utf-8")
        searched = []

        def finder(title, *args):
            searched.append(title)
            return "ytX", "https://youtu.be/ytX"

        uploader = VODShortsUploader(self.tmp, uploader=self._upload, uploaded_finder=finder, daily_upload_limit=10)
        uploader.quota.mark_exhausted()  # YouTube's limit reached: it is only recorded, not uploaded
        _, result = uploader.publish_next() or (None, uploader.upload("cut", *uploader._ready_shorts()[0][5:8]))
        self.assertEqual((result.status, result.video_id), ("uploaded", "ytX"))
        self.assertEqual((self.uploaded, searched), ([], ["cut 80"]))
        self.assertEqual(list(self.tmp.glob("cut_*_short.mp4")), [])
        self.assertIn("0.0-5.0", json.loads(manifest.read_text(encoding="utf-8"))["youtube_uploads"])

    def test_a_moment_made_from_two_parts_of_a_live_is_published_once(self):
        """2026-12-28: "2970371021p1" and "...p3" covered the same stretch, the same moments went out twice."""
        self._vod("777p1", [80])  # 0-20 s
        self._vod("777p3", [90])  # the same moment, better
        self._vod("888p1", [70])  # another live: the same times mean nothing
        uploader = VODShortsUploader(self.tmp, uploader=self._upload)
        same, later = {"start": 2, "end": 25, "gemini_score": 99}, {"start": 100, "end": 130, "gemini_score": 99}
        self.assertFalse(uploader.would_enter_reserve(same, "someone", "777p4", 2))  # in the reserve
        while uploader.publish_next():
            pass
        self.assertEqual(self.uploaded, ["777p3 90", "888p1 70"])
        self.assertEqual(list(self.tmp.glob("777p1_*_short.mp4")), [])
        self.assertFalse(uploader.would_enter_reserve(same, "someone", "777p4", 2))  # published
        self.assertTrue(uploader.would_enter_reserve(later, "someone", "777p4", 2))
        self._vod("777p5", [95])  # rendered meanwhile by another worker
        self.assertIsNone(uploader.publish_next())
        self.assertEqual(len(self.uploaded), 2)

    def test_below_the_top_30_nothing_is_kept_nor_rendered(self):
        from twitch_auto_clipper import shorts_upload

        with patch.object(shorts_upload, "RESERVE_SIZE", 2), patch.object(shorts_upload, "RENDER_RANK", 2):
            self._vod("good", [90, 80])
            self._vod("weak", [40])
            uploader = VODShortsUploader(self.tmp, uploader=self._upload, publishing=False)
            uploader.publish_next()
            self.assertEqual(list(self.tmp.glob("weak_*_short.mp4")), [])  # deleted at once
            self.assertFalse(uploader.would_enter_reserve({"gemini_score": 50}, "someone", "v9", 2))
            self.assertTrue(uploader.would_enter_reserve({"gemini_score": 95}, "someone", "v9", 2))
            # A better moment of the same VOD already admitted takes one of the 2 places.
            self.assertFalse(uploader.would_enter_reserve({"gemini_score": 85}, "someone", "v9", 2, ahead=1))
            self.assertFalse(uploader.would_enter_reserve({"gemini_score": 99}, "someone", "v9", 2, ahead=2))

    def test_the_old_channel_shares_the_reserve_with_its_own_limit(self):
        self._irl("a", "emiru", [90, 60])
        self._irl("b", "kaicenat", [80, 50])
        main = self._guarded(None)
        main.quota.limit = main._daily_upload_limit = 1
        old = VODShortsUploader(self.tmp, uploader=self._upload, daily_upload_limit=2, min_reserve=1, channel="irl",
                                account="irl_old", random_source=lambda: 0.0)
        old.reserve_size = 3
        for _ in range(3):
            main.publish_next()
            old.publish_next()
        self.assertEqual(self.uploaded, ["a 90", "b 80", "a 60"])  # each Short on one channel only
        self.assertEqual(len(list(self.tmp.glob("b_*_short.mp4"))), 1)  # the last one waits
        history = json.loads((self.tmp / "published_shorts.json").read_text(encoding="utf-8"))["shorts"]
        self.assertEqual([entry["channel"] for entry in history], ["irl", "irl_old", "irl_old"])
        self.assertTrue((self.tmp / "irl_old_youtube_uploads.json").is_file())

    def test_peak_live_moments_publishes_one_short_a_day_until_the_slow_weeks_end(self):
        self._irl("a", "emiru", [90])
        self._irl("b", "kaicenat", [80])
        self._irl("c", "lacy", [70])
        now = [SLOW_UNTIL - timedelta(days=1, hours=1)]
        uploader = self._guarded(None, clock=lambda: now[0])
        for _ in range(3):
            uploader.publish_next()
        self.assertEqual(self.uploaded, ["a 90"])  # the best one only
        self.assertEqual(uploader.reserve_size, 12)  # sized for the usual 4 a day
        now[0] = SLOW_UNTIL
        for _ in range(3):
            uploader.publish_next()
        self.assertEqual(self.uploaded, ["a 90", "b 80", "c 70"])

    def _guarded(self, online, **options):
        return VODShortsUploader(self.tmp, uploader=self._upload, daily_upload_limit=4, min_reserve=1, channel="irl",
                                 random_source=lambda: 0.0, recent_uploads=online, **options)

    def test_uploads_the_app_does_not_know_of_count_in_the_limit(self):
        self._irl("v", "emiru", [90])
        now = datetime.now(timezone.utc)
        uploader = self._guarded(lambda: {f"x{n}": now - timedelta(hours=n) for n in range(1, 5)})
        self.assertEqual(uploader.publish_next()[1].status, "deferred")
        self.assertEqual(self.uploaded, [])
        self.assertIsNone(uploader.publish_next())  # remembered: YouTube is not asked again

    def test_nothing_is_sent_when_the_channel_cannot_be_checked(self):
        self._irl("v", "emiru", [90])

        def down():
            raise RuntimeError("network")

        self.assertEqual(self._guarded(down).publish_next()[1].status, "error")
        self.assertEqual(self.uploaded, [])
        # The Short is not marked as failed: it keeps its place.
        self.assertNotIn("youtube_upload_errors", json.loads((self.tmp / "v_processing.json").read_text(encoding="utf-8")))

    def test_known_uploads_are_not_counted_twice(self):
        self._irl("a", "emiru", [90])
        self._irl("b", "kaicenat", [80])
        now, online = datetime.now(timezone.utc), {}
        uploader = self._guarded(lambda: online)
        uploader.publish_next()
        online["yt1"] = now  # the one just published
        uploader.publish_next()
        self.assertEqual(len(uploader.quota.uses()), 2)

    def test_a_short_stuck_in_processing_for_a_day_is_reported(self):
        now = datetime.now(timezone.utc)
        (self.tmp / "published_shorts.json").write_text(json.dumps({"shorts": [
            {"video_id": "old", "title": "Stuck", "uploaded_at": (now - timedelta(days=2)).isoformat()},
            {"video_id": "new", "title": "Recent", "uploaded_at": now.isoformat()},
        ]}), encoding="utf-8")
        stats = {i: {"views": 0, "likes": 0, "comments": 0, "problem": "traitement YouTube bloque"} for i in ("old", "new", "cut")}
        line = VODShortsUploader(self.tmp, uploader=self._upload, statistics_fetcher=lambda *a: stats,
                                  recent_uploads=lambda: {"cut": now - timedelta(days=2)}).refresh_statistics()
        self.assertIn("a supprimer : Stuck, video cut", line)
        self.assertNotIn("Recent,", line)

    def _irl(self, vod_id, login, scores):
        self._vod(vod_id, scores)
        manifest = self.tmp / f"{vod_id}_processing.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["broadcaster_login"] = login
        for record in data["generated_shorts"].values():
            record["channel"] = "irl"
        manifest.write_text(json.dumps(data), encoding="utf-8")

    def test_peakmoments_never_publishes_a_streamer_more_than_twice_in_a_row(self):
        self._irl("h", "hasanabi", [99, 98, 97, 96])
        self._irl("e", "emiru", [50])
        uploader = VODShortsUploader(self.tmp, uploader=self._upload, channel="irl")
        while uploader.publish_next():
            pass
        self.assertEqual(self.uploaded, ["h 99", "h 98", "e 50", "h 97", "h 96"])
        self._irl("h2", "hasanabi", [95])
        self.assertIsNone(uploader.publish_next())  # waits for someone else

    def test_a_streamer_filling_peakmoments_reserve_leaves_room_for_the_others(self):
        self._irl("h", "hasanabi", [99, 98, 97, 96, 95, 94])
        uploader = VODShortsUploader(self.tmp, uploader=self._upload, channel="irl", daily_upload_limit=4,
                                     publishing=False)
        self.assertTrue(uploader.would_enter_reserve({"gemini_score": 50}, "emiru", "v9", 2))
        self.assertFalse(uploader.would_enter_reserve({"gemini_score": 50}, "hasanabi", "v9", 2))

    def test_shorts_rendered_without_the_profanity_filter_are_never_published(self):
        self._vod("old", [99])
        manifest = self.tmp / "old_processing.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        for record in data["generated_shorts"].values():
            record.pop("profanity_filtered")
        manifest.write_text(json.dumps(data), encoding="utf-8")
        self._vod("new", [50])
        uploader = VODShortsUploader(self.tmp, uploader=self._upload)
        while uploader.publish_next():
            pass
        self.assertEqual(self.uploaded, ["new 50"])

    def test_a_failed_short_goes_after_the_others(self):
        self._vod("v", [90, 50])
        fail = [True]

        def flaky(path, title, *args, **kwargs):
            if fail.pop() if fail else False:
                raise RuntimeError("network")
            return self._upload(path, title)

        uploader = VODShortsUploader(self.tmp, uploader=flaky)
        self.assertEqual(uploader.publish_next()[1].status, "error")
        uploader.publish_next()
        self.assertEqual(self.uploaded, ["v 50"])  # the failed one waits behind
        uploader.publish_next()
        self.assertEqual(self.uploaded, ["v 50", "v 90"])

    def _clocked(self, now, limit=20, rolls=lambda: 0.0, top=(), min_reserve=1):
        return VODShortsUploader(
            self.tmp, uploader=self._upload, daily_upload_limit=limit,
            clock=lambda: now[0], random_source=rolls, top_streamers=frozenset(top), min_reserve=min_reserve,
        )

    def test_beyond_the_known_limit_one_upload_an_hour_is_tried_until_youtube_refuses(self):
        self._vod("v", [90, 80])
        batch = datetime(2026, 10, 15, 17, 0, tzinfo=timezone.utc)
        (self.tmp / "youtube_uploads.json").write_text(json.dumps({  # 10 uploads from 17:00 to 17:09
            "uses": [(batch + timedelta(minutes=i)).isoformat() for i in range(10)], "retry_after": None,
        }), encoding="utf-8")
        now = [batch + timedelta(minutes=50)]
        uploader = self._clocked(now, limit=10)
        self.assertIsNone(uploader.publish_next())  # the last upload is less than an hour old
        now[0] = batch + timedelta(minutes=69)
        self.assertIsNotNone(uploader.publish_next())  # an hour later: YouTube decides
        self.assertEqual(self.uploaded, ["v 90"])

    def test_the_hour_spreads_the_day_quota_at_random_moments(self):
        import random

        self._vod("v", list(range(50, 75)))  # 25 ready Shorts, 20 allowed
        now = [datetime(2026, 10, 16, 7, 0, tzinfo=timezone.utc)]
        uploader = self._clocked(now, rolls=random.Random(4).random)
        moments = []
        while now[0] < datetime(2026, 10, 16, 8, 0, tzinfo=timezone.utc):
            if uploader.publish_next():
                moments.append(now[0])
            now[0] += timedelta(seconds=60)
        self.assertEqual(len(moments), 20)
        self.assertGreater(moments[-1] - moments[0], timedelta(minutes=30))  # not all at once
        self.assertLess(moments[-1], datetime(2026, 10, 16, 8, 0, tzinfo=timezone.utc))
        self.assertEqual(self.uploaded[0], "v 74")  # best first

    def test_a_refusal_keeps_every_short_for_the_next_day(self):
        self._vod("v", [90, 80, 70])
        now = [datetime(2026, 10, 16, 7, 0, tzinfo=timezone.utc)]
        uploader = self._clocked(now, limit=10)
        uploader._uploader = lambda *a, **k: (_ for _ in ()).throw(RuntimeError('<HttpError 403 "reason": "uploadLimitExceeded">'))
        vod_id, result = uploader.publish_next()
        self.assertEqual(result.status, "deferred")
        self.assertIn("uploadLimitExceeded", result.error)
        self.assertEqual(len(list(self.tmp.glob("v_*_short.mp4"))), 3)  # nothing was published: nothing deleted
        self.assertIsNone(uploader.publish_next())  # paused after the refusal
        uploader._uploader = self._upload
        now[0] += timedelta(hours=1)
        self.assertIsNotNone(uploader.publish_next())  # tried again an hour later
        self.assertEqual(self.uploaded, ["v 90"])

    def _age(self, vod_id, moment):
        import os

        for short in self.tmp.glob(f"{vod_id}_*_short.mp4"):
            os.utime(short, (moment.timestamp(), moment.timestamp()))

    def test_the_reserve_keeps_only_the_best_shorts_for_two_weeks_at_most(self):
        from twitch_auto_clipper.shorts_upload import RESERVE_SIZE

        self._vod("old", [95])
        self._age("old", datetime(2026, 10, 3, tzinfo=timezone.utc))  # 13 days old, among the best
        self._vod("stale", [98])
        self._age("stale", datetime(2026, 10, 1, 11, 0, tzinfo=timezone.utc))  # 15 days old: deleted
        self._vod("new", list(range(1, RESERVE_SIZE + 5)))
        now = [datetime(2026, 10, 16, 12, 0, tzinfo=timezone.utc)]
        uploader = self._clocked(now, limit=10, rolls=lambda: 1.0)  # no upload due
        self.assertIsNone(uploader.publish_next())
        kept = sorted(self.tmp.glob("*_short.mp4"))
        self.assertEqual(len(kept), RESERVE_SIZE)
        self.assertTrue(any(p.name.startswith("old_") for p in kept))
        self.assertFalse(any(p.name.startswith("stale_") for p in kept))
        self.assertFalse(any(p.name.startswith("new_0.0-") for p in kept))  # the worst score went
        self._vod("better", [99])  # a better newcomer pushes the worst kept one out
        uploader.publish_next()
        self.assertEqual(len(list(self.tmp.glob("*_short.mp4"))), RESERVE_SIZE)
        self.assertTrue(any(p.name.startswith("better_") for p in self.tmp.glob("*_short.mp4")))

    def test_publication_waits_for_enough_choice_and_skips_too_short_shorts(self):
        self._vod("v", list(range(70, 79)))  # 9 ready Shorts: not enough choice yet
        now = [datetime(2026, 10, 16, 12, 0, tzinfo=timezone.utc)]
        uploader = self._clocked(now, limit=10, min_reserve=10)
        self.assertIsNone(uploader.publish_next())
        self._vod("w", [99, 98])
        manifest = self.tmp / "w_processing.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        first = next(iter(data["generated_shorts"].values()))
        first["end"] = first["start"] + 8.0  # an 8-second Short: never published
        manifest.write_text(json.dumps(data), encoding="utf-8")
        self.assertIsNotNone(uploader.publish_next())  # 10 ready Shorts now
        self.assertEqual(self.uploaded, ["w 98"])
        self.assertEqual(len(list(self.tmp.glob("w_*_short.mp4"))), 0)  # the short one was deleted

    def test_gemini_compares_the_reserve_side_by_side_when_it_changed(self):
        self._vod("a", [90])
        self._vod("b", [70])
        now = [datetime(2026, 10, 16, 12, 0, tzinfo=timezone.utc)]
        calls = []

        def arbiter(shorts):
            calls.append(sorted(short["id"] for short in shorts))
            return {short["id"]: (95 if short["id"].startswith("b:") else 40) for short in shorts}

        uploader = VODShortsUploader(self.tmp, uploader=self._upload, clock=lambda: now[0], arbiter=arbiter)
        uploader.publish_next()
        self.assertEqual(self.uploaded, ["b 70"])  # b won the side-by-side comparison
        self.assertEqual(len(calls), 1)
        self._vod("c", [80])
        uploader.publish_next()
        self.assertEqual(len(calls), 1)  # changed, but compared less than 12 hours ago
        self._vod("d", [60])
        self._vod("e", [50])
        now[0] += timedelta(hours=12)
        uploader.publish_next()
        self.assertEqual(len(calls), 2)  # changed and 12 hours later: compared again

    def test_the_first_streamers_of_the_list_win_at_a_similar_quality(self):
        self._vod("second", [80])  # list rank 2: +10
        self._vod("third", [85])  # list rank 20: no bonus
        for vod_id, login in (("second", "kaicenat"), ("third", "caedrel")):
            manifest = self.tmp / f"{vod_id}_processing.json"
            data = json.loads(manifest.read_text(encoding="utf-8"))
            data.update(broadcaster_login=login, peak_viewers=30000)
            manifest.write_text(json.dumps(data), encoding="utf-8")
        uploader = VODShortsUploader(
            self.tmp, uploader=self._upload, top_streamers=frozenset({"kaicenat", "caedrel"}),
            streamer_ranks={"KaiCenat": 2, "caedrel": 20},
        )
        uploader.publish_next()
        self.assertEqual(self.uploaded, ["second 80"])  # 80 + 10 > 85

    def test_a_short_with_muted_swear_words_must_be_clearly_better(self):
        self._vod("clean", [80])
        self._vod("swears", [85, 95])
        manifest = self.tmp / "swears_processing.json"
        data = json.loads(manifest.read_text(encoding="utf-8"))
        for record in data["generated_shorts"].values():
            record["muted"] = True
        manifest.write_text(json.dumps(data), encoding="utf-8")
        uploader = VODShortsUploader(self.tmp, uploader=self._upload)
        while uploader.publish_next():
            pass
        self.assertEqual(self.uploaded, ["swears 95", "clean 80", "swears 85"])  # 95-10 > 80 > 85-10

    def test_favored_streamers_get_a_score_bonus(self):
        self._vod("listed", [70])
        self._vod("favored", [60])
        self._vod("plain", [74])
        for vod_id, login in (("listed", "xqc"), ("favored", "emiru"), ("plain", "small")):
            manifest = self.tmp / f"{vod_id}_processing.json"
            data = json.loads(manifest.read_text(encoding="utf-8"))
            data.update(broadcaster_login=login, peak_viewers=20000)
            manifest.write_text(json.dumps(data), encoding="utf-8")
        uploader = VODShortsUploader(
            self.tmp, uploader=self._upload,
            top_streamers=frozenset({"xqc", "emiru", "other_top"}), favored_streamers=frozenset({"Emiru"}),
        )
        while uploader.publish_next():
            pass
        self.assertEqual(self.uploaded, ["favored 60", "listed 70", "plain 74"])  # 60 + 15 > 70

    def test_a_standout_top_streamer_goes_first_then_the_list_then_the_others(self):
        self._vod("other", [99], budget=5)
        self._vod("listed", [60], budget=20)
        self._vod("star", [40, 30], budget=20)
        for vod_id, login, peak in (("other", "small", 5000), ("listed", "xqc", 30000), ("star", "kaicenat", 90000)):
            manifest = self.tmp / f"{vod_id}_processing.json"
            data = json.loads(manifest.read_text(encoding="utf-8"))
            data.update(broadcaster_login=login, peak_viewers=peak)
            manifest.write_text(json.dumps(data), encoding="utf-8")
        uploader = VODShortsUploader(self.tmp, uploader=self._upload, top_streamers=frozenset({"KaiCenat", "xqc"}))
        while uploader.publish_next():
            pass
        self.assertEqual(self.uploaded, ["star 40", "star 30", "listed 60", "other 99"])

        self.uploaded.clear()
        self._vod("star", [40], budget=20)  # 40000 peak: no longer twice xqc's
        data = json.loads((self.tmp / "star_processing.json").read_text(encoding="utf-8"))
        data.update(broadcaster_login="kaicenat", peak_viewers=40000)
        (self.tmp / "star_processing.json").write_text(json.dumps(data), encoding="utf-8")
        self._vod("listed", [60], budget=20)
        data = json.loads((self.tmp / "listed_processing.json").read_text(encoding="utf-8"))
        data.update(broadcaster_login="xqc", peak_viewers=30000)
        (self.tmp / "listed_processing.json").write_text(json.dumps(data), encoding="utf-8")
        while uploader.publish_next():
            pass
        self.assertEqual(self.uploaded, ["listed 60", "star 40"])  # best score of the list


class StatisticsTests(unittest.TestCase):
    def test_published_shorts_are_remembered_and_their_views_read_every_6_hours(self):
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            short_path = tmp / "v_1.0-20.0_short.mp4"
            short_path.write_bytes(b"short")
            (tmp / "v_processing.json").write_text(json.dumps({"broadcaster_login": "kaicenat"}), encoding="utf-8")
            now = [datetime(2026, 10, 16, 18, 0, tzinfo=timezone.utc)]
            calls = []

            def stats(ids, *args):
                calls.append(ids)
                return {"yt1": {"views": 1200, "likes": 80, "comments": 5}}

            uploader = VODShortsUploader(
                tmp, uploader=lambda *a, **k: ("yt1", "https://youtu.be/yt1"),
                clock=lambda: now[0], statistics_fetcher=stats,
            )
            short = VODShortResult(
                vod_id="v", candidate_id="candidate_1", source_path="", output_path=short_path,
                start=1.0, end=20.0, clip_budget=20, gemini_score=90.0, gemini_justification=None,
                status="already_exists", candidate_start=9.0, clip_id="1.0-20.0", muted=True,
            )
            uploader.upload("v", short, METADATA)
            history = json.loads((tmp / "published_shorts.json").read_text(encoding="utf-8"))
            entry = history["shorts"][0]
            self.assertEqual((entry["video_id"], entry["streamer"], entry["seconds"], entry["lead_in_seconds"]),
                             ("yt1", "kaicenat", 19.0, 8.0))

            summary = uploader.refresh_statistics()
            self.assertIn("1200 vues", summary)
            self.assertIsNone(uploader.refresh_statistics())  # not again before 6 hours
            now[0] += timedelta(hours=6)
            uploader.refresh_statistics()
            self.assertEqual(calls, [["yt1"], ["yt1"]])
            saved = json.loads((tmp / "published_shorts.json").read_text(encoding="utf-8"))["shorts"][0]
            self.assertEqual((saved["views"], saved["likes"]), (1200, 80))

    def test_what_a_short_was_made_of_and_its_views_at_1_3_7_days_are_kept(self):
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            short_path = tmp / "v_1.0-20.0_short.mp4"
            short_path.write_bytes(b"short")
            (tmp / "v_processing.json").write_text(json.dumps({
                "broadcaster_login": "KaiCenat",
                "generated_shorts": {"1.0-20.0": {"source": "emotion", "emotion": "laughter", "hook": "Wait 😂"}},
            }), encoding="utf-8")
            (tmp / "reserve_ranking.json").write_text(json.dumps({"scores": {"v:1.0-20.0": 77}}), encoding="utf-8")
            now = [datetime(2026, 10, 16, 18, 0, tzinfo=timezone.utc)]
            views = [100]
            uploader = VODShortsUploader(
                tmp, uploader=lambda *a, **k: ("yt1", "https://youtu.be/yt1"), clock=lambda: now[0],
                statistics_fetcher=lambda ids, *a: {"yt1": {"views": views[0]}}, streamer_ranks={"kaicenat": 3},
            )
            uploader.upload("v", VODShortResult(
                vod_id="v", candidate_id="candidate_1", source_path="", output_path=short_path,
                start=1.0, end=20.0, clip_budget=20, gemini_score=90.0, gemini_justification=None,
                status="already_exists", clip_id="1.0-20.0",
            ), METADATA)
            for hours, count in ((6, 300), (25, 1000), (73, 5000), (100, 6000)):
                now[0] = datetime(2026, 10, 16, 18, 0, tzinfo=timezone.utc) + timedelta(hours=hours)
                views[0] = count
                uploader.refresh_statistics()
            entry = json.loads((tmp / "published_shorts.json").read_text(encoding="utf-8"))["shorts"][0]
            self.assertEqual(
                [entry[key] for key in ("source", "emotion", "hook", "compared_score", "list_rank")],
                ["emotion", "laughter", "Wait 😂", 77, 3],
            )
            self.assertEqual((entry["views"], entry["views_1d"], entry["views_3d"]), (6000, 1000, 5000))
            self.assertNotIn("views_7d", entry)

    def test_retention_is_read_with_the_views_when_authorized(self):
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            now = datetime(2026, 10, 16, 18, 0, tzinfo=timezone.utc)
            (tmp / "published_shorts.json").write_text(json.dumps({"fetched_at": None, "shorts": [
                {"video_id": "yt1", "uploaded_at": "2026-10-14T09:00:00+00:00"}]}), encoding="utf-8")
            asked = []

            def retention(ids, start_date):
                asked.append((ids, start_date))
                return {"yt1": {"retention_pct": 87.5, "avg_view_seconds": 21.0, "engaged_views": 900}}

            uploader = VODShortsUploader(
                tmp, clock=lambda: now, statistics_fetcher=lambda ids, *a: {"yt1": {"views": 1000}},
                retention_fetcher=retention,
            )
            self.assertIn("retention lue pour 1 Shorts", uploader.refresh_statistics())
            self.assertEqual(asked, [(["yt1"], "2026-10-13")])  # from the day before the first upload
            entry = json.loads((tmp / "published_shorts.json").read_text(encoding="utf-8"))["shorts"][0]
            self.assertEqual((entry["views"], entry["retention_pct"]), (1000, 87.5))

            def not_authorized(ids, start_date):
                raise RuntimeError("Retention non autorisee")

            uploader = VODShortsUploader(
                tmp, clock=lambda: now + timedelta(hours=6),
                statistics_fetcher=lambda ids, *a: {"yt1": {"views": 1100}}, retention_fetcher=not_authorized,
            )
            self.assertIn("retention non lue", uploader.refresh_statistics())  # the views are still read
            entry = json.loads((tmp / "published_shorts.json").read_text(encoding="utf-8"))["shorts"][0]
            self.assertEqual((entry["views"], entry["retention_pct"]), (1100, 87.5))

    def test_a_rejection_or_a_takedown_blacklists_the_streamer_but_not_a_flagged_short_deleted_later(self):
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            now = [datetime(2026, 10, 18, 12, 0, tzinfo=timezone.utc)]
            (tmp / "published_shorts.json").write_text(json.dumps({"fetched_at": None, "shorts": [
                {"video_id": "gone", "streamer": "takedown", "uploaded_at": "2026-10-16T09:00:00+00:00"},
                {"video_id": "claimed", "streamer": "music", "uploaded_at": "2026-10-16T09:00:00+00:00"},
                {"video_id": "adult", "streamer": "mature", "uploaded_at": "2026-10-16T09:00:00+00:00"},
                {"video_id": "struck", "streamer": "esports", "uploaded_at": "2026-10-16T09:00:00+00:00"},
            ]}), encoding="utf-8")
            blocked = tmp / "blocked.txt"
            stats = {"claimed": {"views": 5, "problem": "bloque dans 3 pays"},
                     "adult": {"views": 7, "problem": "restreint aux adultes"},
                     "struck": {"views": 0, "problem": "rejete (copyright)"}}
            uploader = VODShortsUploader(
                tmp, clock=lambda: now[0], statistics_fetcher=lambda ids, *a: stats, blocked_streamers_path=blocked,
            )
            self.assertIn("liste noire : esports (rejete (copyright))", uploader.refresh_statistics())
            now[0] += timedelta(hours=6)
            del stats["adult"]  # the owner deletes the restricted Short: already flagged, not counted
            self.assertIn("liste noire : takedown (retire de YouTube)", uploader.refresh_statistics())
            self.assertEqual(load_top_streamers(blocked), frozenset({"esports", "takedown"}))
            entries = json.loads((tmp / "published_shorts.json").read_text(encoding="utf-8"))["shorts"]
            self.assertEqual([entry.get("problem") for entry in entries],
                             ["retire de YouTube", "bloque dans 3 pays", "restreint aux adultes", "rejete (copyright)"])

    def test_a_streamer_of_the_owner_s_lists_is_never_blacklisted(self):
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            (tmp / "published_shorts.json").write_text(json.dumps({"fetched_at": None, "shorts": [
                {"video_id": "struck", "streamer": "kaicenat", "uploaded_at": "2026-10-16T09:00:00+00:00"},
            ]}), encoding="utf-8")
            blocked = tmp / "blocked.txt"
            uploader = VODShortsUploader(
                tmp, clock=lambda: datetime(2026, 10, 18, 12, 0, tzinfo=timezone.utc),
                statistics_fetcher=lambda ids, *a: {"struck": {"views": 0, "problem": "rejete (copyright)"}},
                blocked_streamers_path=blocked, protected_streamers=frozenset({"KaiCenat"}),
            )
            self.assertNotIn("liste noire", uploader.refresh_statistics())
            self.assertEqual(load_top_streamers(blocked), frozenset())
            entries = json.loads((tmp / "published_shorts.json").read_text(encoding="utf-8"))["shorts"]
            self.assertEqual(entries[0]["problem"], "rejete (copyright)")  # still noted

    def test_each_channel_reads_its_own_statistics_even_right_after_the_other(self):
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            now = datetime(2026, 10, 18, 12, 0, tzinfo=timezone.utc)
            (tmp / "published_shorts.json").write_text(json.dumps({"fetched_at": None, "shorts": [
                {"video_id": "g", "uploaded_at": "2026-10-16T09:00:00+00:00"},
                {"video_id": "i", "channel": "irl", "uploaded_at": "2026-10-16T09:00:00+00:00"},
            ]}), encoding="utf-8")
            read = []
            fetch = lambda ids, *a: read.extend(ids) or {video_id: {"views": 10} for video_id in ids}
            for channel in ("gaming", "irl"):
                VODShortsUploader(tmp, clock=lambda: now, statistics_fetcher=fetch, channel=channel).refresh_statistics()
            self.assertEqual(read, ["g", "i"])

    def test_a_failed_reading_is_retried_an_hour_later(self):
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            now = [datetime(2026, 10, 16, 18, 0, tzinfo=timezone.utc)]
            (tmp / "published_shorts.json").write_text(json.dumps({"fetched_at": None, "shorts": [
                {"video_id": "yt1", "uploaded_at": now[0].isoformat()}]}), encoding="utf-8")
            attempts = []

            def broken(ids, *args):
                attempts.append(ids)
                raise RuntimeError("network down")

            uploader = VODShortsUploader(tmp, clock=lambda: now[0], statistics_fetcher=broken)
            self.assertIn("non lues", uploader.refresh_statistics())
            self.assertIsNone(uploader.refresh_statistics())
            now[0] += timedelta(hours=1)
            uploader.refresh_statistics()
            self.assertEqual(len(attempts), 2)


class RollingQuotaTests(unittest.TestCase):
    def test_uses_count_over_a_rolling_24_hours_and_survive_a_restart(self):
        from twitch_auto_clipper.daily_quota import RollingQuota

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "uploads.json"
            now = [datetime(2026, 10, 15, 17, 0, tzinfo=timezone.utc)]
            quota = RollingQuota(path, limit=2, clock=lambda: now[0])
            quota.record_use()
            now[0] += timedelta(hours=10)
            quota.record_use()
            self.assertFalse(RollingQuota(path, 2, clock=lambda: now[0]).available())
            self.assertEqual(quota.next_reset(), datetime(2026, 10, 16, 4, 0, tzinfo=timezone.utc))
            now[0] = datetime(2026, 10, 16, 4, 0, tzinfo=timezone.utc)
            self.assertEqual(quota.remaining(), 1)  # beyond the limit: one try an hour
            now[0] = datetime(2026, 10, 16, 17, 0, tzinfo=timezone.utc)
            self.assertEqual(quota.remaining(), 1)  # the first use left the window
            quota.mark_exhausted()  # YouTube refused anyway
            self.assertEqual(quota.remaining(), 0)
            now[0] += timedelta(hours=1)
            self.assertEqual(quota.remaining(), 1)

    def test_a_cap_chosen_by_the_owner_is_never_probed_beyond(self):
        from twitch_auto_clipper.daily_quota import RollingQuota

        with tempfile.TemporaryDirectory() as directory:
            now = [datetime(2026, 12, 18, 12, 0, tzinfo=timezone.utc)]
            quota = RollingQuota(Path(directory) / "irl_uploads.json", 4, clock=lambda: now[0], probe=False)
            for _ in range(4):
                quota.record_use()
            now[0] += timedelta(hours=5)
            self.assertEqual(quota.remaining(), 0)


    def test_never_more_than_the_ceiling_probes_included(self):
        from twitch_auto_clipper.daily_quota import RollingQuota

        with tempfile.TemporaryDirectory() as directory:
            now = [datetime(2026, 12, 27, 12, 0, tzinfo=timezone.utc)]
            quota = RollingQuota(Path(directory) / "u.json", 2, clock=lambda: now[0], ceiling=3)
            quota.add_uses([now[0] - timedelta(hours=h) for h in (3, 2, 30)])  # 30 h ago: not counted
            self.assertEqual(quota.remaining(), 1)  # a probe
            quota.record_use()
            now[0] += timedelta(hours=5)
            self.assertEqual(quota.remaining(), 0)


class DailyQuotaTests(unittest.TestCase):
    def test_quota_day_follows_midnight_pacific_time_and_is_persisted(self):
        with tempfile.TemporaryDirectory() as directory:
            now = [datetime(2026, 10, 16, 6, 59, tzinfo=timezone.utc)]  # 23:59 PDT
            path = Path(directory) / "quota.json"
            quota = DailyQuota(path, daily_limit=2, clock=lambda: now[0])
            quota.record_use()
            quota.record_use()
            self.assertFalse(DailyQuota(path, 2, clock=lambda: now[0]).available())  # survives a restart
            self.assertEqual(quota.next_reset(), datetime(2026, 10, 16, 7, 0, tzinfo=timezone.utc))
            now[0] = datetime(2026, 10, 16, 7, 0, tzinfo=timezone.utc)
            self.assertTrue(quota.available())  # new YouTube quota day
            quota.mark_exhausted()
            self.assertFalse(quota.available())
            self.assertEqual(quota.next_reset(), datetime(2026, 10, 17, 7, 0, tzinfo=timezone.utc))

    def test_winter_reset_is_one_hour_later_in_utc(self):
        from twitch_auto_clipper.daily_quota import _pacific_midnight

        self.assertEqual(_pacific_midnight(date(2026, 10, 31)), datetime(2026, 10, 31, 7, tzinfo=timezone.utc))
        self.assertEqual(_pacific_midnight(date(2026, 11, 1)), datetime(2026, 11, 1, 7, tzinfo=timezone.utc))
        self.assertEqual(_pacific_midnight(date(2026, 11, 2)), datetime(2026, 11, 2, 8, tzinfo=timezone.utc))
        self.assertEqual(_pacific_midnight(date(2027, 3, 14)), datetime(2027, 3, 14, 8, tzinfo=timezone.utc))
        self.assertEqual(_pacific_midnight(date(2027, 3, 15)), datetime(2027, 3, 15, 7, tzinfo=timezone.utc))

if __name__ == "__main__":
    unittest.main()


def test_a_channel_publishing_4_a_day_keeps_and_renders_proportionally_fewer(tmp_path):
    uploader = VODShortsUploader(tmp_path, uploader=lambda *a, **k: None, publishing=False, daily_upload_limit=4)
    assert (uploader.reserve_size, uploader.render_rank) == (12, 6)
