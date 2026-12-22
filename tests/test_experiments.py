import json
from pathlib import Path
import tempfile
import unittest

from twitch_auto_clipper.experiments import DEFAULTS, for_vod, rules_text, variant


class ExperimentTests(unittest.TestCase):
    def test_half_of_the_vods_get_variant_b_always_the_same_and_only_on_its_channel(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "experiments.json"
            config.write_text(json.dumps({"experiments": [
                {"id": "short_titles", "channel": "irl", "b": {"selection_rules": ["Titles under 35 characters."]}},
                {"id": "no_cold_open", "channel": "irl", "b": {"cold_open": False}},
                {"id": "gaming_only", "channel": "gaming", "b": {"ideal_seconds": [20, 40]}},
                {"id": "paused_one", "channel": "irl", "paused": "why", "b": {"skip_chat": True}},
            ]}), encoding="utf-8")
            sides = [variant("short_titles", str(vod)) for vod in range(200)]
            self.assertTrue(80 < sides.count("B") < 120)  # about half
            self.assertEqual(variant("short_titles", "42"), variant("short_titles", "42"))
            vod = next(str(v) for v in range(200) if variant("short_titles", str(v)) == "B")
            variants, settings = for_vod(vod, "irl", config)
            self.assertEqual(set(variants), {"short_titles", "no_cold_open"})  # never the gaming test
            self.assertEqual(settings["selection_rules"], DEFAULTS["irl"]["selection_rules"] + ["Titles under 35 characters."])
            self.assertEqual(for_vod("1", "irl", Path(directory) / "missing.json"), ({}, DEFAULTS["irl"]))
        self.assertIn("Titles under 35", rules_text(["Titles under 35 characters."]))
        self.assertEqual(rules_text([]), "")

    def test_a_channel_default_from_a_concluded_test_applies_even_without_a_running_test(self):
        # gaming_length_v1 concluded (2026-11-01): longer Shorts are now the gaming default.
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "missing.json"
            variants, settings = for_vod("1", "gaming", config)
            self.assertEqual(variants, {})
            self.assertEqual(settings, DEFAULTS["gaming"])
            self.assertEqual(for_vod("1", "irl", config), ({}, DEFAULTS["irl"]))  # the owner's rule against political monologues


if __name__ == "__main__":
    unittest.main()


def test_a_length_range_replaces_the_default_and_rules_add_up(tmp_path):
    import json

    from twitch_auto_clipper import experiments

    config = tmp_path / "experiments.json"
    config.write_text(json.dumps({"experiments": [{
        "id": "short", "channel": "gaming",
        "b": {"cold_open": False, "ideal_seconds": [15, 30], "trim_rules": ["court"]},
    }]}), encoding="utf-8")
    vod = next(str(n) for n in range(100) if experiments.variant("short", str(n)) == "B")
    _, settings = experiments.for_vod(vod, "gaming", config)
    assert settings["ideal_seconds"] == [15, 30]
    assert settings["cold_open"] is False
    assert settings["trim_rules"] == [*experiments.DEFAULTS["gaming"]["trim_rules"], "court"]
