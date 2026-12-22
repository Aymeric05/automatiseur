"""A/B tests of how the Shorts are made, one channel at a time.

``config/experiments.json`` lists the running tests: each one changes a few settings for
half of a channel's VODs (variant "B", drawn from the VOD id, so the same VOD always gets
the same variant) while the other half keeps the current way ("A"). Both halves are
published over the same days, so their results compare cleanly. Every Short records its
variants; the daily optimization loop reads the results and keeps the winner.

Settings a test can change (variant "B" only):
- ``selection_rules``: rules added to Gemini's moment selection (moment, hook, title);
- ``trim_rules`` and ``ideal_seconds``: rules and target length for each Short's bounds;
- ``cold_open``: false turns the cold open off.
- ``skip_emotion``: true drops the moments found by voice emotion alone before they are rendered.
- ``skip_chat``: true drops the moments found by the chat alone before they are rendered (PeakMoments).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

CONFIG = Path(__file__).resolve().parents[2] / "config" / "experiments.json"

# Permanent settings adopted from a concluded A/B test's winning "b" (see optimization_journal.md).
DEFAULTS: dict[str, dict[str, Any]] = {
    # gaming_length_v1 (2026-10-24 to 2026-11-01): longer Shorts retained clearly better
    # (69.3% vs 61.7%, perf tied) once both variants reached 20+ measured Shorts.
    # gaming_tight_start_v1 (2026-11-16 to 2026-11-24): subject set in the first seconds, perf 0.3 vs
    # -0.1, retention 44.2% vs 40.1% (B 31 Shorts / 16 VODs, A 22 / 10).
    # Owner's decision (2026-12-11), from our own published Shorts (11-02 to 12-03, GTA left out,
    # views at 3 days): 25-30 s median 3354 and 81% retention, over 60 s median 641 and 41%.
    "gaming": {"ideal_seconds": [25, 45], "trim_rules": [
        "Le sujet est pose des les 3 premieres secondes (question, enjeu ou action deja lancee) : "
        "pas d'introduction calme.",
        "Si le declencheur arrive tard, commence a la phrase juste avant lui, jamais plus tot.",
    ]},
    # Owner's decision (2026-11-12): political commentary does worst on the big IRL clip channels
    # (0.19-0.26 times their median views) and ours (HasanAbi monologues ending mid-sentence).
    "irl": {"selection_rules": [
        "Evite les longs monologues politiques ou de commentaire d'actualite (le streamer qui explique "
        "son avis seul face camera) : ce sont les Shorts qui marchent le moins. Prefere une situation, "
        "une interaction, une reaction ou une histoire avec une chute.",
        # irl_on_camera_v1 (2026-11-28 to 2026-12-09): retention 61.6% vs 49.3%, perf -0.3 vs -0.4
        # (B 35 Shorts / 12 VODs, A 53 / 20).
        "Prefere un moment ou ce qui compte se passe a l'image : une personne presente qui parle ou agit "
        "avec le streamer, une action physique, une reaction visible.",
        "Evite les moments ou le streamer lit ou commente un post, un article, une declaration, le chat ou "
        "une video : rien ne se passe a l'image.",
    ]},
}


def running(channel: str, path: Path = CONFIG) -> list[dict[str, Any]]:
    try:
        tests = json.loads(path.read_text(encoding="utf-8")).get("experiments", [])
    except (OSError, json.JSONDecodeError, AttributeError):
        return []
    return [test for test in tests if isinstance(test, dict) and test.get("channel") == channel and test.get("id")
            and not test.get("paused")]  # paused: kept for the record, applied to no VOD


def variant(test_id: str, vod_id: str) -> str:
    return "B" if int(hashlib.sha1(f"{test_id}:{vod_id}".encode()).hexdigest(), 16) % 2 else "A"


def for_vod(vod_id: str, channel: str, path: Path = CONFIG) -> tuple[dict[str, str], dict[str, Any]]:
    """This VOD's variant in each running test of the channel, and the settings of its "B" tests."""
    variants, settings = {}, dict(DEFAULTS.get(channel, {}))
    for test in running(channel, path):
        variants[test["id"]] = variant(test["id"], vod_id)
        if variants[test["id"]] == "B":
            for key, value in (test.get("b") or {}).items():
                # Rules add up; a length range replaces the default one.
                if key.endswith("_rules") and isinstance(value, list) and isinstance(settings.get(key), list):
                    settings[key] = settings[key] + value
                else:
                    settings[key] = value
    return variants, settings


def rules_text(rules: list[str]) -> str:
    return "Regles a appliquer en plus :\n" + "\n".join(f"- {rule}" for rule in rules) if rules else ""
