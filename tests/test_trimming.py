import json
import unittest

from twitch_auto_clipper.trimming import parse_trims, snap_ends

SENTENCES = [{"start": 10.0 * i, "end": 10.0 * i + 8, "text": f"Sentence {i}."} for i in range(12)]


class TrimTests(unittest.TestCase):
    def test_bounds_snap_to_sentences_and_incomplete_moments_are_dropped(self):
        moments = [{"start": 30.0, "end": 40.0}] * 4
        answer = json.dumps({"moments": [
            {"id": "m1", "start": 19.6, "end": 58.3, "complete": True, "reason": "setup then punchline"},
            {"id": "m2", "start": 30, "end": 40, "complete": False},  # needs the rest of the live
            {"id": "m3", "start": 0, "end": 110, "complete": True},  # longer than a Short: keeps its bounds
            {"id": "m4", "start": 30, "end": 38, "complete": True},  # too short: extended to a sentence end
        ]})
        trims = parse_trims(answer, moments, SENTENCES)
        self.assertEqual(trims[0], {"start": 20.0, "end": 58.0, "trim_reason": "setup then punchline"})
        self.assertIsNone(trims[1])
        # Unusable Gemini answer: original end (40.0, mid-sentence) still snaps to a sentence end.
        self.assertEqual(trims[2], {"end": 48.0})
        self.assertEqual((trims[3]["start"], trims[3]["end"]), (30.0, 48.0))
        self.assertEqual(parse_trims("not json", moments, SENTENCES), [{"end": 48.0}] * 4)

    def test_fallback_end_is_left_alone_when_already_on_a_sentence_end(self):
        moments = [{"start": 10.0, "end": 18.0}]
        self.assertEqual(parse_trims("not json", moments, SENTENCES), [{}])

    def test_fallback_start_is_pulled_back_to_its_sentence_start(self):
        # A moment Gemini could not answer for keeps its raw start: it must not open
        # mid-sentence (no context) any more than it may end mid-sentence.
        moments = [{"start": 32.0, "end": 40.0}]
        self.assertEqual(parse_trims("not json", moments, SENTENCES), [{"start": 30.0, "end": 48.0}])

    def test_experiment_max_seconds_allows_longer_shorts(self):
        # gaming_length_v1 (ideal_seconds up to 90s): a 70s answer must not be
        # rejected by the default 58s cap when a higher max_seconds is passed.
        moments = [{"start": 10.0, "end": 20.0}]
        answer = json.dumps({"moments": [
            {"id": "m1", "start": 10, "end": 80, "complete": True, "reason": "long arc"},
        ]})
        trims = parse_trims(answer, moments, SENTENCES, max_seconds=90.0)
        self.assertEqual(trims[0], {"start": 10.0, "end": 78.0, "trim_reason": "long arc"})


    def test_snap_ends_pushes_mid_sentence_bounds_to_sentence_edges(self):
        # When Gemini's trim call fails outright, a moment must not keep a raw
        # mid-sentence start or end: both snap to a sentence boundary.
        moments = [{"start": 32.0, "end": 40.0}, {"start": 10.0, "end": 18.0}]
        snapped = snap_ends(moments, SENTENCES)
        self.assertEqual((snapped[0]["start"], snapped[0]["end"]), (30.0, 48.0))
        self.assertEqual(snapped[1], moments[1])  # already on sentence boundaries: untouched


if __name__ == "__main__":
    unittest.main()


class TrimPromptTests(unittest.TestCase):
    def test_end_on_a_question_reaches_the_answer(self):
        sentences = [dict(s) for s in SENTENCES]
        sentences[4]["text"] = "can they break?"
        sentences[5]["start"] = 49.0  # the answer comes right after
        answer = json.dumps({"moments": [{"id": "m1", "start": 20, "end": 48, "complete": True}]})
        self.assertEqual(parse_trims(answer, [{"start": 30.0, "end": 40.0}], sentences)[0]["end"], 58.0)
        self.assertEqual(snap_ends([{"start": 20.0, "end": 47.0}], sentences)[0]["end"], 58.0)

    def test_end_on_an_unanswered_question_stops_at_the_sentence_before(self):
        # Seen on LiveActions! 2026-11-17: "... Big belly What do we think about mid boss?"
        sentences = [dict(s) for s in SENTENCES]
        sentences[4]["text"] = "What do we think about mid boss?"
        sentences[5]["start"] = 52.0  # nothing answers it
        answer = json.dumps({"moments": [{"id": "m1", "start": 20, "end": 48, "complete": True}]})
        self.assertEqual(parse_trims(answer, [{"start": 30.0, "end": 40.0}], sentences)[0]["end"], 38.0)

    def test_end_on_an_unanswered_quiz_prompt_stops_at_the_sentence_before(self):
        # Seen on LiveActions! 2026-11-29: "... Name an Olympic gymnastics gold medalist to Paris 2024."
        sentences = [dict(s) for s in SENTENCES]
        sentences[4]["text"] = "Name an Olympic gymnastics gold medalist to Paris 2024."
        sentences[5]["start"] = 52.0
        answer = json.dumps({"moments": [{"id": "m1", "start": 20, "end": 48, "complete": True}]})
        self.assertEqual(parse_trims(answer, [{"start": 30.0, "end": 40.0}], sentences)[0]["end"], 38.0)

    def test_end_drops_a_dangling_fragment_of_the_next_scene(self):
        sentences = [dict(s) for s in SENTENCES]
        sentences[5]["text"] = "Oh"  # first word of what comes next, no punctuation
        answer = json.dumps({"moments": [{"id": "m1", "start": 20, "end": 58, "complete": True}]})
        self.assertEqual(parse_trims(answer, [{"start": 30.0, "end": 40.0}], sentences)[0]["end"], 48.0)
        self.assertEqual(snap_ends([{"start": 20.0, "end": 57.0}], sentences)[0]["end"], 48.0)

    def test_end_trailing_off_mid_sentence_stops_at_its_last_whole_segment(self):
        # Seen on PeakMoments 2026-11-14: "... She's fucking slow Oh She", "... there's J of K And..."
        from twitch_auto_clipper.highlights import split_sentences

        segments = [{"start": 10.0 * i, "end": 10.0 * i + 8, "text": f"sentence {i}."} for i in range(4)]
        segments += [{"start": 40.0, "end": 48.0, "text": "She's fucking slow"}, {"start": 48.5, "end": 49.5, "text": "Oh She"}]
        sentences = split_sentences(segments)
        self.assertEqual(sentences[-1]["cuts"], [48.0])
        answer = json.dumps({"moments": [{"id": "m1", "start": 20, "end": 49.5, "complete": True}]})
        self.assertEqual(parse_trims(answer, [{"start": 30.0, "end": 40.0}], sentences)[0]["end"], 48.0)
        sentences[-1]["text"] = "Because they're all J's Like, there's J of K And..."
        self.assertEqual(parse_trims(answer, [{"start": 30.0, "end": 40.0}], sentences)[0]["end"], 48.0)

    def test_start_on_a_lowercase_continuation_goes_back_one_sentence(self):
        # Seen on LiveActions! 2026-11-16: a Short opening on "when the deal is done you see..."
        sentences = [dict(s) for s in SENTENCES]
        sentences[3]["text"] = "when the deal is done you see your cat."
        answer = json.dumps({"moments": [{"id": "m1", "start": 30, "end": 58, "complete": True}]})
        self.assertEqual(parse_trims(answer, [{"start": 30.0, "end": 40.0}], sentences)[0]["start"], 20.0)
        self.assertEqual(snap_ends([{"start": 31.0, "end": 57.0}], sentences)[0]["start"], 20.0)
        # Nor on a linking word (PeakMoments 2026-11-20: "And that's how little you know about me").
        sentences[3]["text"] = "And that's how little you know about me."
        self.assertEqual(snap_ends([{"start": 31.0, "end": 57.0}], sentences)[0]["start"], 20.0)
        # Nor on a reply (PeakMoments 2026-12-03: "Well, it's not white room torture if...").
        sentences[3]["text"] = "Well, it's not white room torture if you see colors."
        self.assertEqual(snap_ends([{"start": 31.0, "end": 57.0}], sentences)[0]["start"], 20.0)
        # Nor on "Also" (PeakMoments 2026-12-11: "Also, check out this tree.").
        sentences[3]["text"] = "Also, check out this tree."
        self.assertEqual(snap_ends([{"start": 31.0, "end": 57.0}], sentences)[0]["start"], 20.0)
        # Nor on "Yeah" (PeakMoments 2026-12-28: "Yeah, he does too...").
        sentences[3]["text"] = "Yeah, he does too."
        self.assertEqual(snap_ends([{"start": 31.0, "end": 57.0}], sentences)[0]["start"], 20.0)
        # Nor on the sentence before when it is linked too (PeakMoments 2026-12-29: "And I was like, okay").
        linked = [dict(s) for s in sentences]
        linked[2]["text"] = "And I was like, okay, okay."
        self.assertEqual(snap_ends([{"start": 31.0, "end": 57.0}], linked)[0]["start"], linked[1]["start"])
        # Not when the sentence before would make the Short too long.
        answer = json.dumps({"moments": [{"id": "m1", "start": 30, "end": 88, "complete": True}]})
        self.assertEqual(parse_trims(answer, [{"start": 30.0, "end": 40.0}], sentences)[0]["start"], 30.0)

    def test_prompt_forbids_ending_on_an_unanswered_question(self):
        from unittest import mock

        from twitch_auto_clipper import trimming

        with mock.patch.object(trimming, "_generate_json", return_value=("not json", None)) as call:
            trimming.trim_moments([{"start": 30.0, "end": 40.0}], SENTENCES)
        self.assertIn("question encore sans reponse", call.call_args.args[0])
        # Nor start on an answer whose question is never heard (2026-11-22, both channels).
        self.assertIn("ou la question est posee ou lue a voix haute", call.call_args.args[0])
        # Nor start or end in the middle of a text read aloud (irl news commentary, 2026-12-01/02).
        self.assertIn("jamais au milieu du texte lu", call.call_args.args[0])
