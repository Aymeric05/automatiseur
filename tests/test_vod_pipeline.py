"""Tests for the end-to-end VOD automation pipeline (all externals mocked)."""

from dataclasses import replace
from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch

from twitch_auto_clipper.shorts_upload import VODShortsUploader
from twitch_auto_clipper.vod_acquisition import VODAcquisitionResult
from twitch_auto_clipper.vod_highlights import VODHighlightSelector
from twitch_auto_clipper.vod_pipeline import VODAutomationPipeline, format_vod_automation_result
from twitch_auto_clipper.vod_processing import VODProcessingPipeline
from twitch_auto_clipper.vod_shorts import VODShortsGenerator

TRANSCRIPT = [
    {
        "start": 20.0, "end": 24.0, "text": "No way! Insane clip!",
        "words": [
            {"start": 20.0, "end": 20.5, "word": "No"},
            {"start": 20.5, "end": 21.0, "word": "way!"},
            {"start": 21.0, "end": 22.0, "word": "Insane"},
            {"start": 22.0, "end": 23.0, "word": "clip!"},
        ],
    },
    {"start": 100.0, "end": 104.0, "text": "Let's go! Amazing!"},
]


def fake_gemini(candidates, transcript, requested_count, model, **options):
    return [
        {"candidate_id": f"candidate_{i}", "interesting": True, "score": 90 - i,
         "justification": f"why {i}"}
        for i in range(1, requested_count + 1)
    ]


def fake_ffmpeg(command):
    Path(command[-1]).write_bytes(b"mp4")


class VODAutomationPipelineTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.source = self.tmp / "vod_1.mp4"
        self.source.write_bytes(b"source video")
        self.transcriptions = 0
        self.uploads = []

    def tearDown(self):
        self._tmp.cleanup()

    def _acquisition(self, budget=2, source=None, status="downloaded"):
        return VODAcquisitionResult(
            stream_id="stream_1", clip_budget=budget, status=status,
            broadcaster_id="b1", broadcaster_login="streamer", broadcaster_name="Streamer",
            vod_id="vod_1", downloaded_path=source or self.source,
        )

    def _transcriber(self, path, **kwargs):
        self.transcriptions += 1
        return TRANSCRIPT

    def _upload(self, path, title, description, privacy, *args, **kwargs):
        self.uploads.append({"path": path, "title": title, "privacy": privacy})
        return f"yt{len(self.uploads)}", f"https://youtu.be/yt{len(self.uploads)}"

    def _pipeline(self, transcriber=None, ffmpeg=fake_ffmpeg):
        def no_chat(url, path):
            raise OSError("TwitchDownloaderCLI missing")

        return VODAutomationPipeline(
            processing_pipeline=VODProcessingPipeline(
                self.tmp, transcriber=transcriber or self._transcriber, chat_downloader=no_chat
            ),
            highlight_selector=VODHighlightSelector(self.tmp),
            shorts_generator=VODShortsGenerator(
                self.tmp, ffmpeg_runner=ffmpeg, duration_probe=lambda _p: 600.0
            ),
            output_dir=self.tmp,
        )

    def _manifest(self):
        return json.loads((self.tmp / "vod_1_processing.json").read_text(encoding="utf-8"))

    @patch("twitch_auto_clipper.vod_highlights.select_candidates", side_effect=fake_gemini)
    def test_full_pipeline_leaves_shorts_and_metadata_ready_to_publish(self, gemini):
        result = self._pipeline().run(self._acquisition(budget=2))

        self.assertEqual(result.status, "completed", format_vod_automation_result(result))
        gemini.assert_called_once()
        self.assertEqual(gemini.call_args.kwargs["requested_count"], 2)
        self.assertEqual(result.shorts.generated_count, 2)
        self.assertEqual(len(list(self.tmp.glob("*_short.mp4"))), 2)  # waiting for publication
        self.assertTrue(self.source.is_file())
        self.assertTrue((self.tmp / "vod_1_transcript.json").is_file())
        manifest = self._manifest()
        keys = {short.key for short in result.shorts.shorts}
        self.assertEqual(set(manifest["generated_shorts"]), keys)
        self.assertEqual(set(manifest["shorts_metadata"]), keys)
        self.assertEqual(manifest["automation_status"], "completed")

    def _render_with_focus(self, focus, game_name=""):
        commands = []

        def ffmpeg(command):
            commands.append(" ".join(command))
            fake_ffmpeg(command)

        pipeline = self._pipeline(ffmpeg=ffmpeg)
        pipeline.focus_finder = focus
        result = pipeline.run(replace(self._acquisition(budget=2), game_name=game_name))
        self.assertEqual(result.status, "completed", format_vod_automation_result(result))
        return commands

    @patch("twitch_auto_clipper.vod_highlights.select_candidates", side_effect=fake_gemini)
    def test_gemini_bounds_are_used_and_a_moment_that_cannot_stand_alone_is_not_rendered(self, gemini):
        pipeline = self._pipeline()
        pipeline.moment_trimmer = lambda moments, sentences, streamer, guide: [{"start": 15.0, "end": 40.0}, None]
        result = pipeline.run(self._acquisition(budget=2))
        self.assertEqual(result.status, "completed", format_vod_automation_result(result))
        self.assertEqual([(short.start, short.end) for short in result.shorts.shorts], [(14.5, 41.0)])  # + render margins
        self.assertEqual([short["bounds"] for short in self._manifest()["generated_shorts"].values()], ["gemini"])
        self.assertIn("entonnoir : 2 retenus, 1 complets", result.message)
        self.assertTrue(all(short["rendered_at"] for short in self._manifest()["generated_shorts"].values()))
        self.assertTrue(all(short["spoken"] for short in self._manifest()["generated_shorts"].values()))  # its words, for the loop

    def test_trim_with_only_a_fallback_end_does_not_crash(self):
        # A moment Gemini's trim call only partially fixed (end snapped to a sentence
        # boundary, no "start") must not crash reaction_peak with a missing key.
        pipeline = self._pipeline()
        pipeline.moment_trimmer = lambda moments, sentences, streamer, guide: [{"end": 40.0}]
        moments = ({"start": 10.0, "end": 35.0},)
        kept = pipeline._trimmed(moments, TRANSCRIPT, self.source, "Streamer")
        self.assertEqual([(moment["start"], moment["end"]) for moment in kept], [(10.0, 40.0)])

    def test_a_moment_still_too_long_after_trim_is_not_rendered(self):
        # Gemini refused the trim of a 180 s moment: it kept its raw bounds and became a 180 s Short.
        pipeline = self._pipeline()
        pipeline.moment_trimmer = lambda moments, sentences, streamer, guide: [{}, {}]
        moments = ({"start": 10.0, "end": 190.0}, {"start": 10.0, "end": 40.0})
        kept = pipeline._trimmed(moments, TRANSCRIPT, self.source, "Streamer")
        self.assertEqual([(moment["start"], moment["end"]) for moment in kept], [(10.0, 40.0)])

    @patch("twitch_auto_clipper.vod_highlights.select_candidates")
    def test_a_moment_about_a_video_game_goes_to_the_gaming_channel_even_on_the_webcam(self, gemini):
        gemini.side_effect = lambda *args, **kwargs: [
            {**evaluation, "video_game": evaluation["candidate_id"] == "candidate_1"} for evaluation in fake_gemini(*args, **kwargs)
        ]
        self._render_with_focus(lambda vod_id, times: [{"gaming": False}] * len(times))  # webcam frames only
        channels = sorted(short["channel"] for short in self._manifest()["generated_shorts"].values())
        self.assertEqual(channels, ["gaming", "irl"])

    @patch("twitch_auto_clipper.vod_highlights.select_candidates", side_effect=fake_gemini)
    def test_music_under_a_moment_is_dropped_or_removed_when_loud_and_the_moment_is_good(self, gemini):
        pipeline = self._pipeline()
        profiles = iter([
            {"whole": 0.28, "rest": 0.2, "rest_level": -30.0},  # a quiet music bed (the blocked Emiru Short): dropped
            {"whole": 0.6, "rest": 0.9, "rest_level": -10.0},  # loud music under a moment scored 88: removed
        ])
        pipeline.music_checker = lambda audio, start, end: next(profiles)
        cleaned = []
        with patch("twitch_auto_clipper.music.keep_voices_only", side_effect=lambda video: cleaned.append(video) or True):
            result = pipeline.run(replace(self._acquisition(budget=2), game_name="Just Chatting"))
        self.assertEqual(result.status, "completed", format_vod_automation_result(result))
        self.assertEqual(len(result.shorts.shorts), 1)
        self.assertEqual(len(cleaned), 1)  # its sound replaced by the voices only
        self.assertIn("1 sans musique (1 musique retiree)", result.message)

    def test_a_game_soundtrack_is_not_taken_for_stream_music(self):
        from twitch_auto_clipper.vod_pipeline import VODAutomationPipeline

        pipeline = VODAutomationPipeline(music_checker=lambda audio, start, end: {"whole": 0.3, "rest": 0.5, "rest_level": -3.0})
        moment = {"start": 0, "end": 30, "channel": "gaming", "gemini_score": 70}
        self.assertEqual(pipeline._music_verdict(Path("a.mp4"), moment), "ok")
        # GTA's music is its car radios' licensed songs: judged like a stream's (the warned xQc Short).
        pipeline = VODAutomationPipeline(music_checker=lambda audio, start, end: {"whole": 0.34, "rest": 0.5, "rest_level": -7.8})
        self.assertEqual(pipeline._music_verdict(Path("a.mp4"), moment, "Grand Theft Auto VI"), "drop")
        self.assertEqual(pipeline._music_verdict(Path("a.mp4"), moment, "Fortnite"), "ok")

    @patch("twitch_auto_clipper.vod_highlights.select_candidates", side_effect=fake_gemini)
    def test_a_moment_whose_picture_does_not_move_is_never_rendered(self, gemini):
        pipeline = self._pipeline()
        checked = []
        pipeline.still_checker = lambda vod_id, start, end, focus_x, facecam: checked.append(start) or (0.9 if len(checked) == 1 else 0.1)
        result = pipeline.run(self._acquisition(budget=2))  # a game stream
        self.assertEqual(result.status, "completed", format_vod_automation_result(result))
        self.assertEqual(len(checked), 2)
        self.assertEqual(len(result.shorts.shorts), 1)
        self.assertIn("1 avec du mouvement", result.message)

    def test_a_vod_that_could_not_enter_the_reserve_costs_no_transcription_nor_gemini(self):
        pipeline = self._pipeline()
        asked = []
        pipeline.reserve_gate = lambda moment, login, vod_id, budget: asked.append(moment["gemini_score"]) or False
        result = pipeline.run(self._acquisition(budget=2))
        self.assertEqual(result.status, "completed")
        self.assertIn("Aucune chance", result.message)
        self.assertEqual(asked, [95])  # even a 95 would not enter
        self.assertEqual(self.transcriptions, 0)

    @patch("twitch_auto_clipper.vod_highlights.select_candidates", side_effect=fake_gemini)
    def test_moments_that_could_not_enter_the_reserve_are_not_sent_to_the_trim(self, gemini):
        pipeline = self._pipeline()
        trims = []
        pipeline.moment_trimmer = lambda moments, sentences, streamer, guide: trims.append(1) or [{} for _ in moments]
        # Before any moment is known the VOD has its chance; then only a length of about 20 s would do, or nothing.
        for shortest, trimmed in ((0.0, 0), (25.0, 1)):
            pipeline.reserve_gate = lambda moment, login, vod_id, budget, ahead=0: (
                "gemini_justification" not in moment and "source" not in moment
                or moment["end"] - moment["start"] < shortest
            )
            result = pipeline.run(self._acquisition(budget=2))
            self.assertEqual(result.status, "completed", format_vod_automation_result(result))
            self.assertEqual(len(trims), trimmed)
            self.assertEqual("avant le trim" in result.message, not trimmed)

    @patch("twitch_auto_clipper.vod_highlights.select_candidates", side_effect=fake_gemini)
    def test_a_game_moment_found_by_voice_emotion_alone_is_never_rendered(self, gemini):
        pipeline = self._pipeline()
        pipeline.skip_gaming_emotion = True
        rendered = pipeline.run(self._acquisition(budget=2))  # a game stream, moments from the transcript
        self.assertEqual(rendered.status, "completed")
        self.assertTrue(rendered.shorts.shorts)
        moment = {"start": 0.0, "end": 30.0, "channel": "gaming", "source": "emotion"}
        irl = {**moment, "channel": "irl"}
        self.assertTrue(pipeline._skipped_source(moment, {}))
        self.assertFalse(pipeline._skipped_source({**moment, "source": "chat"}, {}))
        self.assertFalse(pipeline._skipped_source(irl, {}))
        self.assertTrue(pipeline._skipped_source(irl, {"skip_emotion": True}))  # A/B variant B
        chat = {**irl, "source": "chat"}
        self.assertFalse(pipeline._skipped_source(chat, {"skip_emotion": True}))
        self.assertTrue(pipeline._skipped_source(chat, {"skip_chat": True}))  # A/B irl_no_chat_v1
        self.assertFalse(pipeline._skipped_source({**moment, "source": "chat"}, {"skip_chat": True}))  # gaming keeps chat

    def test_a_stream_on_camera_is_never_checked_for_a_frozen_picture(self):
        from twitch_auto_clipper.vod_pipeline import VODAutomationPipeline

        pipeline = VODAutomationPipeline(still_checker=lambda *args: 1.0)
        self.assertFalse(pipeline._frozen("v", {"start": 0, "end": 30, "channel": "irl"}))
        self.assertTrue(pipeline._frozen("v", {"start": 0, "end": 30, "channel": "gaming"}))

    @patch("twitch_auto_clipper.vod_highlights.select_candidates", side_effect=fake_gemini)
    def test_a_webcam_over_a_shared_screen_splits_the_short_with_subtitles_at_the_seam(self, gemini):
        cam = {"focus_x": 0.6, "gaming": True, "facecam": [0.0, 0.7, 0.25, 1.0]}

        def focus(vod_id, times):  # the first Short: webcam over the screen; the second: a camera shot
            return [cam, cam, {"focus_x": 0.6, "gaming": True}, {"gaming": False}, {"gaming": False}, {"gaming": False}]

        commands = self._render_with_focus(focus)
        split = [command for command in commands if "vstack" in command]
        self.assertEqual(len(split), 1)
        self.assertIn("scale=1080:700", split[0])

    def test_the_split_hook_sits_on_the_seam(self):
        from twitch_auto_clipper.vod_shorts import _build_short_ffmpeg_command

        command = " ".join(_build_short_ffmpeg_command(
            "in.mp4", Path("out.mp4"), 0.0, 5.0, "null", hook_path=Path("hook.png"), hook_y="700-h/2"))
        self.assertIn("overlay=(W-w)/2:700-h/2", command)

    def test_the_screen_under_the_webcam_leaves_the_webcam_out_when_it_can(self):
        from twitch_auto_clipper.vod_shorts import _screen_window

        self.assertEqual(_screen_window(960, 1500, 1920), 482)  # webcam far right: centered
        self.assertEqual(_screen_window(700, 0, 400), 400)  # webcam on the left: just beside it
        self.assertEqual(_screen_window(300, 0, 400), 0)  # the center is under the webcam: shown anyway

    @patch("twitch_auto_clipper.vod_highlights.select_candidates", side_effect=fake_gemini)
    def test_each_shot_of_a_short_is_framed_on_its_own(self, gemini):
        commands = []

        def ffmpeg(command):
            commands.append(" ".join(command))
            fake_ffmpeg(command)

        pipeline = self._pipeline(ffmpeg=ffmpeg)
        pipeline.scene_finder = lambda vod_id, start, end: [start + 5]  # two shots per Short
        pipeline.focus_finder = lambda vod_id, times: [{"gaming": False}, {"focus_x": 0.8, "gaming": False}] * (len(times) // 2)
        result = pipeline.run(replace(self._acquisition(budget=2), game_name="Just Chatting"))
        self.assertEqual(result.status, "completed", format_vod_automation_result(result))
        framings = [command for command in commands if "concat=n=2:v=1:a=0" in command]
        self.assertEqual(len(framings), 2)  # both Shorts: two shots joined
        self.assertIn("0.800*iw-ow/2", framings[0])  # the second shot on the shared screen

    def test_shots_filter_numbers_its_labels_and_cuts_at_each_shot(self):
        from twitch_auto_clipper.vod_shorts import _build_shots_filter

        graph = _build_shots_filter(
            [{"from": 10.0, "focus_x": None}, {"from": 14.0, "focus_x": 0.5, "facecam": [0.0, 0.7, 0.2, 1.0]}],
            10.0, 20.0, lambda x: "null")
        self.assertTrue(graph.startswith("split=2[sh0][sh1];[sh0]trim=start=0.000:end=4.000"))
        self.assertIn("[sh1]trim=start=4.000:end=11.000,setpts=PTS-STARTPTS,scale=1920:1080", graph)
        self.assertIn("[s1pa]", graph)  # the split filter's labels, numbered per shot

    def test_split_subtitles_are_centered_on_the_seam(self):
        from twitch_auto_clipper.subtitles import generate_ass_subtitles

        path = generate_ass_subtitles([{"words": [{"word": "wow", "start": 0.0, "end": 0.5}]}],
                                      self.tmp / "s.ass", position=(540, 700))
        self.assertIn(r"{\an5\pos(540,700)}", path.read_text(encoding="utf-8-sig"))

    @patch("twitch_auto_clipper.vod_highlights.select_candidates", side_effect=fake_gemini)
    def test_screen_shorts_are_centered_on_what_matters(self, gemini):
        asked = []

        def focus(vod_id, times):
            asked.append((vod_id, len(times)))
            # Three frames per Short: the first mostly a screen (one camera frame), the second a camera shot.
            return [{"focus_x": 0.25, "gaming": True}, {"gaming": True}, {"focus_x": 0.27, "gaming": True},
                    {"gaming": False}, {"gaming": False}, {"focus_x": 0.9, "gaming": False}]

        commands = self._render_with_focus(focus)
        self.assertEqual(asked, [("vod_1", 6)])
        self.assertEqual(sum("0.260*iw-ow/2" in command for command in commands), 1)  # median of the screen frames
        shorts = sorted(self._manifest()["generated_shorts"].values(), key=lambda short: str(short["focus_x"]))
        self.assertEqual([(short["focus_x"], short["channel"]) for short in shorts], [(0.26, "gaming"), (None, "irl")])

    @patch("twitch_auto_clipper.vod_highlights.select_candidates", side_effect=fake_gemini)
    def test_shorts_stay_centered_when_the_focus_is_unknown_or_the_stream_is_irl(self, gemini):
        def broken(vod_id, times):
            raise RuntimeError("Gemini unavailable")

        self.assertFalse(any("iw-ow/2" in command for command in self._render_with_focus(broken)))
        for path in self.tmp.glob("vod_1_*"):
            path.unlink()
        asked = []
        self._render_with_focus(lambda vod_id, times: asked.append(times) or [{"focus_x": 0.27}] * len(times), "IRL")
        self.assertEqual(asked, [])

    @patch("twitch_auto_clipper.vod_highlights.select_candidates", side_effect=fake_gemini)
    def test_completed_vod_shorts_are_published_best_score_first_then_cleaned_up(self, gemini):
        self._pipeline().run(self._acquisition(budget=2))
        uploader = VODShortsUploader(self.tmp, uploader=self._upload)

        vod_id, first = uploader.publish_next()
        self.assertEqual((vod_id, first.candidate_id, first.status), ("vod_1", "candidate_1", "uploaded"))
        self.assertEqual(uploader.publish_next()[1].candidate_id, "candidate_2")  # score 88 < 89
        self.assertIsNone(uploader.publish_next())  # nothing left
        self.assertEqual(list(self.tmp.glob("*_short.mp4")), [])
        self.assertEqual({u["privacy"] for u in self.uploads}, {"private"})
        self.assertTrue(self.uploads[0]["title"].startswith("Streamer: “"))
        self.assertEqual(set(self._manifest()["youtube_uploads"]), set(self._manifest()["generated_shorts"]))

        rerun = self._pipeline().run(self._acquisition(budget=2))  # a rerun never re-renders them
        self.assertEqual({s.status for s in rerun.shorts.shorts}, {"already_uploaded"})
        self.assertIsNone(uploader.publish_next())

    @patch("twitch_auto_clipper.vod_highlights.select_candidates", side_effect=fake_gemini)
    def test_rerun_resumes_without_redoing_finished_work(self, gemini):
        self._pipeline().run(self._acquisition(budget=2))
        ffmpeg_calls = []

        def counting_ffmpeg(command):
            ffmpeg_calls.append(command)
            fake_ffmpeg(command)

        result = self._pipeline(ffmpeg=counting_ffmpeg).run(self._acquisition(budget=2))

        self.assertEqual(result.status, "completed")
        self.assertEqual(self.transcriptions, 1)
        # Where the time goes: each stage's duration, also printed in the summary line.
        self.assertEqual([stage for stage, _ in result.timings],
                         ["transcription et chat", "selection Gemini", "analyse (trim, cadrage, musique)", "rendu"])
        self.assertIn("durees : transcription et chat", format_vod_automation_result(result)[-1])
        self.assertEqual(gemini.call_count, 1)  # selection file reused
        self.assertEqual(ffmpeg_calls, [])  # existing Shorts not regenerated
        self.assertEqual({s.status for s in result.shorts.shorts}, {"already_exists"})

    @patch("twitch_auto_clipper.vod_highlights.select_candidates", side_effect=fake_gemini)
    def test_a_live_part_renders_only_the_moments_starting_in_its_own_stretch(self, gemini):
        from dataclasses import replace

        full = self._pipeline().run(self._acquisition(budget=2))
        starts = sorted(short.start for short in full.shorts.shorts)
        self.assertGreaterEqual(len(starts), 2)
        part = replace(self._acquisition(budget=2), vod_id="vod_1p2", keep_from=starts[1] - 0.01, keep_until=None)
        result = self._pipeline().run(part)
        self.assertEqual(result.status, "completed")
        self.assertTrue(result.shorts.shorts)
        self.assertTrue(all(short.start >= starts[1] - 5 for short in result.shorts.shorts))
        self.assertLess(len(result.shorts.shorts), len(full.shorts.shorts))  # the earlier ones belong to part 1

    @patch("twitch_auto_clipper.vod_highlights.select_candidates")
    def test_moments_gemini_finds_uninteresting_are_never_rendered(self, gemini):
        def mixed(candidates, transcript, requested_count, model, **options):
            return [
                {"candidate_id": "candidate_1", "interesting": True, "score": 80, "justification": "Drole."},
                {"candidate_id": "candidate_2", "interesting": False, "score": 20, "justification": "Plat."},
            ]

        gemini.side_effect = mixed
        result = self._pipeline().run(self._acquisition(budget=2))
        self.assertEqual(result.status, "completed")
        self.assertEqual([short.candidate_id for short in result.shorts.shorts], ["candidate_1"])
        self.assertEqual(len(list(self.tmp.glob("*_short.mp4"))), 1)

        gemini.side_effect = lambda *a, **k: [
            {"candidate_id": "candidate_1", "interesting": False, "score": 10, "justification": "Rien."},
        ]
        (self.tmp / "vod_2_audio.mp4").write_bytes(b"audio")
        boring = VODAcquisitionResult(
            stream_id="stream_2", clip_budget=1, status="downloaded", broadcaster_id="b1",
            broadcaster_login="streamer", broadcaster_name="Streamer", vod_id="vod_2",
            downloaded_path=self.tmp / "vod_2_audio.mp4",
        )
        pipeline = self._pipeline()
        pipeline.delete_sources_on_success = True
        result = pipeline.run(boring)
        self.assertEqual((result.status, result.shorts), ("completed", None))
        self.assertIn("interessant", result.message)
        self.assertFalse((self.tmp / "vod_2_audio.mp4").exists())  # nothing kept for a dull VOD

    @patch("twitch_auto_clipper.vod_highlights.select_candidates")
    def test_moments_below_the_minimum_score_are_never_rendered(self, gemini):
        gemini.side_effect = lambda *a, **k: [
            {"candidate_id": "candidate_1", "interesting": True, "score": 60, "justification": "Ok."},
            {"candidate_id": "candidate_2", "interesting": True, "score": 59, "justification": "Moyen."},
        ]
        result = self._pipeline().run(self._acquisition(budget=2))
        self.assertEqual([short.candidate_id for short in result.shorts.shorts], ["candidate_1"])

    @patch("twitch_auto_clipper.vod_highlights.select_candidates", side_effect=fake_gemini)
    def test_a_moment_with_a_slur_is_never_rendered(self, gemini):
        slur = [{"start": 100.0, "end": 104.0, "text": "You retard!",
                 "words": [{"start": 100.0, "end": 100.5, "word": "You"},
                           {"start": 100.5, "end": 101.0, "word": "retard!"}]}]
        pipeline = self._pipeline(transcriber=lambda path, **kwargs: TRANSCRIPT[:1] + slur)
        result = pipeline.run(self._acquisition(budget=2))
        texts = [short.candidate_start for short in result.shorts.shorts]
        self.assertTrue(texts and all(start < 50 for start in texts))  # only the clean moment

    @patch("twitch_auto_clipper.vod_highlights.select_candidates", side_effect=fake_gemini)
    def test_zero_budget_skips_everything(self, gemini):
        result = self._pipeline().run(self._acquisition(budget=0))
        self.assertEqual(result.status, "skipped")
        gemini.assert_not_called()
        self.assertEqual(self.transcriptions, 0)

    @patch("twitch_auto_clipper.vod_highlights.select_candidates", side_effect=fake_gemini)
    def test_invalid_vod_skips_everything(self, gemini):
        empty = self.tmp / "empty.mp4"
        empty.write_bytes(b"")
        for acquisition in (
            self._acquisition(source=empty),
            self._acquisition(source=self.tmp / "missing.mp4"),
            self._acquisition(status="vod_not_available"),
        ):
            self.assertEqual(self._pipeline().run(acquisition).status, "skipped")
        gemini.assert_not_called()

    @patch("twitch_auto_clipper.vod_highlights.select_candidates", side_effect=fake_gemini)
    def test_transcription_failure_stops_before_gemini(self, gemini):
        def broken(path, **kwargs):
            raise RuntimeError("whisper crashed")

        result = self._pipeline(transcriber=broken).run(self._acquisition())
        self.assertEqual(result.status, "error")
        gemini.assert_not_called()

    @patch(
        "twitch_auto_clipper.vod_highlights.select_candidates",
        side_effect=__import__("twitch_auto_clipper.gemini_evaluation", fromlist=["x"]).GeminiEvaluationError("Gemini a retourne un JSON invalide."),
    )
    def test_gemini_failure_stops_before_shorts(self, gemini):
        result = self._pipeline().run(self._acquisition())
        self.assertEqual(result.status, "error")
        self.assertIsNone(result.shorts)
        self.assertEqual(list(self.tmp.glob("*_short.mp4")), [])

    @patch(
        "twitch_auto_clipper.vod_highlights.select_candidates",
        side_effect=__import__("twitch_auto_clipper.gemini_evaluation", fromlist=["x"]).GeminiEvaluationError(
            "Echec de l'appel Gemini : Error code: 429 - Your project has exceeded a quota."
        ),
    )
    def test_gemini_quota_is_a_wait_not_a_failure(self, gemini):
        result = self._pipeline().run(self._acquisition())
        self.assertEqual(result.status, "waiting_gemini")
        self.assertIsNotNone(result.retry_at)
        self.assertIsNone(result.shorts)

    def test_gemini_retry_time_follows_googles_retry_delay(self):
        from datetime import datetime, timezone

        from twitch_auto_clipper.vod_pipeline import _gemini_retry_at

        now = datetime.now(timezone.utc)
        quota = _gemini_retry_at("429 RESOURCE_EXHAUSTED ... 'retryDelay': '17458s'")
        self.assertAlmostEqual((quota - now).total_seconds(), 17458 + 60, delta=5)
        overloaded = _gemini_retry_at("503 UNAVAILABLE. This model is currently experiencing high demand.")
        self.assertAlmostEqual((overloaded - now).total_seconds(), 1800, delta=5)
        self.assertIsNone(_gemini_retry_at("Gemini a retourne un JSON invalide."))

    @patch("twitch_auto_clipper.vod_highlights.select_candidates", side_effect=fake_gemini)
    def test_one_ffmpeg_failure_keeps_the_other_short_but_waits_for_a_retry(self, gemini):
        calls = []

        def ffmpeg(command):
            calls.append(command)
            if len(calls) == 1:
                raise OSError("disk full")
            fake_ffmpeg(command)

        result = self._pipeline(ffmpeg=ffmpeg).run(self._acquisition(budget=2))
        self.assertEqual(result.status, "partial")
        self.assertEqual(result.shorts.status, "partial")
        self.assertEqual(len(list(self.tmp.glob("*_short.mp4"))), 1)
        # Not completed yet: nothing of this VOD is published before the retry.
        self.assertIsNone(VODShortsUploader(self.tmp, uploader=self._upload).publish_next())

    @patch("twitch_auto_clipper.vod_highlights.select_candidates", side_effect=fake_gemini)
    def test_youtube_quota_refusal_closes_the_upload_day(self, gemini):
        def refused(*args, **kwargs):
            raise RuntimeError('<HttpError 403 "reason": "quotaExceeded">')

        from datetime import datetime, timezone

        self._pipeline().run(self._acquisition(budget=1))
        uploader = VODShortsUploader(
            self.tmp, uploader=refused, daily_upload_limit=6, random_source=lambda: 0.0, min_reserve=1,
            clock=lambda: datetime(2026, 10, 14, 7, 30, tzinfo=timezone.utc),  # publication hour
        )

        self.assertEqual(uploader.publish_next()[1].status, "deferred")
        self.assertFalse(uploader.quota.available())  # no more tries today
        self.assertIsNone(uploader.publish_next())
        self.assertNotIn("youtube_upload_errors", self._manifest())
        self.assertEqual(len(list(self.tmp.glob("*_short.mp4"))), 1)  # kept for tomorrow

    @patch("twitch_auto_clipper.vod_highlights.select_candidates", side_effect=fake_gemini)
    def test_completed_vod_keeps_only_its_shorts_and_manifest(self, gemini):
        audio = self.tmp / "vod_1_audio.mp4"
        audio.write_bytes(b"audio")
        leftover = self.tmp / "vod_1_audio.mp4.part-Frag12.part"  # an interrupted download
        leftover.write_bytes(b"part")
        (self.tmp / "vod_1_chat.json").write_text('{"comments": []}', encoding="utf-8")
        sources = []
        pipeline = self._pipeline()
        pipeline.video_source = lambda acquisition: sources.append(acquisition) or self.source
        pipeline.delete_sources_on_success = True

        result = pipeline.run(self._acquisition(budget=1, source=audio))

        self.assertEqual(result.status, "completed")
        self.assertEqual(len(sources), 1)  # the Shorts read the video source, not the audio
        self.assertFalse(audio.exists())
        self.assertFalse(leftover.exists())
        self.assertEqual(
            sorted(path.name for path in self.tmp.iterdir() if path.name.startswith("vod_1_")),
            sorted(["vod_1_processing.json", *(p.name for p in self.tmp.glob("*_short.mp4"))]),
        )  # unpublished Short and manifest only
        self.assertIn("vod_1_audio.mp4", self._manifest()["deleted_sources"])
        self.assertIn("title", next(iter(self._manifest()["shorts_metadata"].values())))

    @patch("twitch_auto_clipper.vod_highlights.select_candidates", side_effect=fake_gemini)
    def test_unfinished_vod_keeps_its_sources(self, gemini):
        audio = self.tmp / "vod_1_audio.mp4"
        audio.write_bytes(b"audio")

        def broken_ffmpeg(command):
            raise OSError("disk full")

        pipeline = self._pipeline(ffmpeg=broken_ffmpeg)
        pipeline.delete_sources_on_success = True
        pipeline.video_source = lambda acquisition: self.source

        self.assertEqual(pipeline.run(self._acquisition(budget=1, source=audio)).status, "partial")
        self.assertTrue(audio.is_file())


class DueVODWorkerTests(unittest.TestCase):
    def test_worker_runs_each_ready_job_and_reports_its_outcome(self):
        from unittest.mock import Mock

        from twitch_auto_clipper.vod_pipeline import process_due_vods

        ready = VODAcquisitionResult("s1", 2, "downloaded", "b", "login", "Name", "v1", Path("v1_audio.mp4"))
        waiting = VODAcquisitionResult("s2", 2, "vod_not_available", "b", "login", "Name")
        manager = Mock()
        manager.input_dir = manager_dir = Path(tempfile.mkdtemp())
        self.addCleanup(__import__("shutil").rmtree, manager_dir)
        manager.active_vod_ids.return_value = set()
        manager.acquire_due.return_value = iter([ready, waiting])
        manager.record_automation.return_value = "retry"
        automation = Mock()
        automation.output_dir = manager_dir
        automation.run.side_effect = RuntimeError("bug")  # must not stop the worker
        lines = []

        count = process_due_vods(manager, automation, lambda line, error: lines.append((line, error)))

        self.assertEqual(count, 2)
        automation.run.assert_called_once_with(ready)  # the unavailable VOD is not processed
        manager.record_automation.assert_called_once()
        self.assertEqual(manager.record_automation.call_args.args[:3], ("s1", "v1", "error"))
        self.assertTrue(any("nouvel essai" in line for line, error in lines))


class NearDuplicateTests(unittest.TestCase):
    def test_overlapping_moments_keep_only_the_best(self):
        from twitch_auto_clipper.vod_pipeline import without_near_duplicates

        moments = [
            {"start": 100.0, "end": 130.0, "gemini_score": 70},
            {"start": 110.0, "end": 140.0, "gemini_score": 90},  # same scene, better
            {"start": 300.0, "end": 330.0, "gemini_score": 60},
        ]
        kept = without_near_duplicates(moments)
        self.assertEqual([m["gemini_score"] for m in kept], [90, 60])


class CleanupTests(unittest.TestCase):
    def test_only_the_reserve_and_recent_manifests_of_finished_vods_stay(self):
        import os
        import time

        from twitch_auto_clipper.vod_pipeline import cleanup_finished_vods

        with tempfile.TemporaryDirectory() as directory:
            input_dir, output_dir = Path(directory, "input"), Path(directory, "output")
            input_dir.mkdir()
            output_dir.mkdir()

            def write(folder, name, days, content="x"):
                path = folder / name
                path.write_text(content, encoding="utf-8")
                moment = time.time() - days * 86400
                os.utime(path, (moment, moment))

            completed = json.dumps({
                "automation_status": "completed",
                "generated_shorts": {key: {"file": f"4p2_{key}_short.mp4"} for key in ("1-9", "10-19", "20-29")},
                "youtube_uploads": {"10-19": {}},
            })
            write(input_dir, "1p1_audio.m4a", 1)
            write(input_dir, "1p1_audio.offset", 1)
            write(input_dir, "3p1_audio.m4a", 1)  # job still queued
            write(input_dir, "6p1_audio.m4a", 0)  # just written: maybe a new job
            write(input_dir, "demo.mp4", 90)
            write(output_dir, "1p1_processing.json", 1, '{"automation_status": "waiting_gemini"}')
            write(output_dir, "2_processing.json", 31, '{"automation_status": "completed"}')
            write(output_dir, "4p2_processing.json", 2, completed)
            write(output_dir, "4p2_transcript.json", 2)
            write(output_dir, "4p2_1-9_short.mp4", 2)  # in the reserve
            write(output_dir, "4p2_10-19_short.mp4", 2)  # published
            write(output_dir, "4p2_20-29_short.mp4", 15)  # too old
            write(output_dir, "4p2_30-39_short.mp4", 2)  # not in the manifest: never published
            write(output_dir, "5_1-9_short.mp4", 2)  # failed VOD
            write(output_dir, "monitor.log", 90)

            done = cleanup_finished_vods(input_dir, output_dir, active_vod_ids={"3p1"})

            self.assertEqual(sorted(done), ["1p1", "2", "4p2", "5"])
            remaining = sorted(p.name for p in [*input_dir.iterdir(), *output_dir.iterdir()])
            self.assertEqual(remaining, [
                "1p1_processing.json", "3p1_audio.m4a", "4p2_1-9_short.mp4", "4p2_processing.json",
                "6p1_audio.m4a", "demo.mp4", "monitor.log",
            ])


class StaleTemporaryFilesTests(unittest.TestCase):
    def test_temporary_files_of_a_cut_run_go_after_six_hours(self):
        import os
        import time

        from twitch_auto_clipper.vod_pipeline import cleanup_finished_vods

        with tempfile.TemporaryDirectory() as directory:
            input_dir, output_dir = Path(directory, "input"), Path(directory, "output")
            (output_dir / "tmp" / "tmpabc").mkdir(parents=True)
            input_dir.mkdir()
            old = [input_dir / "7_audio.mp4.part", input_dir / "7_audio.mp4.ytdl", input_dir / "7_audio.temp.mp4",
                   output_dir / "7p2_1.0-20.0_short.tmp.mp4", output_dir / "7_1.0-20.0_short_hook.png"]
            fresh = input_dir / "8_audio.mp4.part"  # a download in progress
            mine = input_dir / "my_video.part.mp4"  # a file the user put there: never touched
            for path in [*old, fresh, mine]:
                path.write_bytes(b"x")
            seven_hours_ago = time.time() - 7 * 3600
            for path in [*old, mine, output_dir / "tmp" / "tmpabc"]:
                os.utime(path, (seven_hours_ago, seven_hours_ago))

            cleanup_finished_vods(input_dir, output_dir, active_vod_ids={"7", "7p2", "8"})

            self.assertFalse(any(path.exists() for path in old))
            self.assertFalse((output_dir / "tmp" / "tmpabc").exists())
            self.assertTrue(fresh.exists())
            self.assertTrue(mine.exists())


class ManifestStatusTests(unittest.TestCase):
    @patch("twitch_auto_clipper.vod_highlights.select_candidates", side_effect=fake_gemini)
    def test_run_records_the_final_status_in_the_manifest(self, gemini):
        with tempfile.TemporaryDirectory() as directory:
            tmp = Path(directory)
            source = tmp / "vod_1.mp4"
            source.write_bytes(b"video")
            pipeline = VODAutomationPipeline(
                processing_pipeline=VODProcessingPipeline(
                    tmp, transcriber=lambda *a, **k: TRANSCRIPT,
                    chat_downloader=lambda *a: (_ for _ in ()).throw(OSError("no chat")),
                ),
                highlight_selector=VODHighlightSelector(tmp),
                shorts_generator=VODShortsGenerator(
                    tmp, ffmpeg_runner=fake_ffmpeg, duration_probe=lambda _p: 600.0
                ),
                output_dir=tmp,
            )
            pipeline.run(VODAcquisitionResult(
                "stream_1", 1, "downloaded", "b", "streamer", "Streamer", "vod_1", source
            ))
            manifest = json.loads((tmp / "vod_1_processing.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["automation_status"], "completed")


if __name__ == "__main__":
    unittest.main()


class OffsetTests(unittest.TestCase):
    def test_times_of_a_file_cut_to_the_last_hours_go_back_to_vod_seconds(self):
        from twitch_auto_clipper.vod_processing import _shifted

        segments = [{"start": 1.0, "end": 2.5, "text": "hi", "words": [{"word": "hi", "start": 1.0, "end": 1.4}]}]
        shifted = _shifted(segments, 3600.0)
        self.assertEqual((shifted[0]["start"], shifted[0]["end"], shifted[0]["words"][0]["start"]), (3601.0, 3602.5, 3601.0))
        self.assertIs(_shifted(segments, 0.0), segments)
