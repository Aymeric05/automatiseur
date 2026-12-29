"""Where each Short starts and ends, chosen by Gemini from the timestamped transcript.

A Short must open on the context needed to understand it and end on its
punchline or the end of the reaction, never in the middle of a sentence or a
story. Gemini reads the sentences around each moment, with their times, picks
both bounds among them, and says when a moment cannot stand alone.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .gemini_evaluation import GEMINI_FALLBACK_MODELS, _generate_json

WINDOW_SECONDS = 45.0  # sentences shown before and after each moment (enough to reach the conclusion)
MIN_SECONDS = 15.0
MAX_SECONDS = 58.0  # a Short stays under a minute, cold open included
LINKING_WORDS = {"And", "But", "So", "Because", "Cause", "Or", "Then", "Well", "Also", "Yeah"}  # a sentence opening on one continues
MAX_SENTENCES_BACK = 3
# A Short whose last words end on one of these (no final punctuation) stops mid-sentence.
# Openings of a quiz question asked without "?" (trivia streams: "Name a classic ballpark food").
QUIZ_PROMPTS = ("name a ", "name an ", "name the ", "name one ", "guess ")
DANGLING_WORDS = {
    "and", "but", "or", "so", "because", "the", "a", "an", "to", "of", "with", "if", "that", "like",
    "i", "she", "he", "they", "we", "you", "it", "my", "your", "his", "her", "their", "oh", "then", "when",
}
TRIM_SCHEMA = {
    "type": "object",
    "properties": {
        "moments": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "start": {"type": "number"},
                    "end": {"type": "number"},
                    "complete": {"type": "boolean"},
                    "reason": {"type": "string"},
                },
                "required": ["id", "start", "end", "complete"],
            },
        }
    },
    "required": ["moments"],
}


def trim_moments(
    moments: list[dict[str, Any]],
    sentences: list[dict[str, Any]],
    streamer: str = "",
    guide: dict[str, Any] | None = None,
    model: str = "gemini-3.6-flash",
    quota_dir: Path | None = None,
    daily_limit: int = 20,
    fallback_models: tuple[str, ...] = GEMINI_FALLBACK_MODELS,
) -> list[dict[str, Any] | None]:
    """Per moment, its new ``start``/``end`` (and ``trim_reason``), or None when Gemini finds
    it cannot be understood alone. One request for all the moments of a VOD. ``guide``: how
    the Shorts that work on the big clip channels are made (format_guide.json, written by the daily optimization loop)."""
    guide = guide or {}
    low, high = guide.get("ideal_seconds") or (MIN_SECONDS, MAX_SECONDS)
    max_seconds = max(MAX_SECONDS, high)  # an experiment's ideal_seconds may ask for longer Shorts
    context = []
    for index, moment in enumerate(moments, start=1):
        start = float(moment.get("highlight_start", moment["start"]))
        end = float(moment.get("highlight_end", moment["end"]))
        context.append({
            "id": f"m{index}",
            "moment": [round(start, 1), round(end, 1)],
            "title": moment.get("gemini_title") or "",
            "sentences": [
                [round(s["start"], 1), round(s["end"], 1), s["text"]]
                for s in sentences
                if s["end"] > start - WINDOW_SECONDS and s["start"] < end + WINDOW_SECONDS
            ],
        })
    prompt = (
        (f"Streamer : {streamer}. " if streamer else "")
        + "Chaque moment ci-dessous deviendra un YouTube Short. sentences liste les phrases "
        "dites autour du moment, [debut, fin, texte] en secondes. Pour chaque moment, choisis "
        "start (le debut d'une phrase de la liste) et end (la fin d'une phrase de la liste) pour "
        "que le Short raconte un sujet complet. Priorite absolue : il commence au debut du sujet "
        "(ce qui declenche la situation, la question posee, le debut de l'histoire), sans longue "
        "introduction inutile, et il ne s'arrete qu'une fois le sujet conclu : la reponse a la "
        "question, la chute de l'histoire, le resultat de l'action et la reaction qui suit. Lis "
        "les phrases qui suivent le moment pour trouver cette conclusion : si le sujet continue, "
        "end va plus loin. Jamais au milieu d'une phrase, d'une explication ou d'une histoire. "
        "end ne tombe jamais sur une question encore sans reponse (\"What is that?\") ni sur le "
        "debut d'une nouvelle scene : va jusqu'a la reponse ou la reaction qui la conclut. "
        "start ne tombe jamais sur une phrase qui en continue une autre (\"that means...\", "
        "\"and then...\", une suite de phrase) : remonte a la phrase qui pose le sujet. "
        "Si le streamer repond a une question (\"I don't think I could...\"), start va a la "
        "phrase ou la question est posee ou lue a voix haute ; si elle n'est jamais dite, "
        "complete vaut false. "
        "Si le streamer lit un texte a voix haute (article, post, tweet), start va au debut de "
        "sa lecture (le titre ou la premiere phrase lue) et end apres la fin du passage lu et sa "
        "reaction ; jamais au milieu du texte lu, jamais sur le debut d'une nouvelle lecture. "
        f"Duree entre {MIN_SECONDS:.0f} et {max_seconds:.0f} secondes, idealement entre {low:.0f} "
        f"et {high:.0f} secondes, mais un Short complet passe toujours avant un Short court. "
        + "".join(f"Regle observee sur les Shorts qui marchent : {rule} " for rule in guide.get("rules", []))
        + "complete vaut false si, meme avec les meilleures bornes, le moment ne se "
        "comprend pas sans le reste du live, n'a pas de vraie chute, ou si sa conclusion arrive "
        f"au-dela de {max_seconds:.0f} secondes. reason explique en une "
        'phrase courte. Retourne un JSON {"moments":[{"id":"m1","start":0,"end":0,'
        '"complete":true,"reason":"..."}]} avec exactement les id fournis.\n\n'
        + json.dumps(context, ensure_ascii=False)
    )
    text, _ = _generate_json(prompt, TRIM_SCHEMA, model, quota_dir, daily_limit, fallback_models)
    return parse_trims(text, moments, sentences, max_seconds)


def _enclosing_start(value: float, sentences: list[dict[str, Any]]) -> float:
    """``value`` pulled back to the start of the sentence it falls inside, else left alone."""
    for sentence in sentences:
        if sentence["start"] <= value < sentence["end"]:
            return float(sentence["start"])
    return value


def _settled_start(start: float, end: float, sentences: list[dict[str, Any]], max_seconds: float) -> float:
    """``start`` pulled back while it opens on a fragment of the sentence before (3 sentences at most).

    "when the deal is done you see your cat..." (gaming 2026-11-16) and "And that's how little
    you know about me..." (irl 2026-11-20) began mid-subject, "Well, it's not white room torture
    if..." (irl 2026-12-03) and "Yeah, he does too..." (irl 2026-12-28) on a reply: a sentence in lowercase or opened
    by a linking word continues the previous one, which sets up what the Short is about. That one
    may be linked too ("So I went to the doctor" back to "And I was like, okay", irl 2026-12-29).
    """
    for index, sentence in enumerate(sentences):
        if abs(sentence["start"] - start) <= 0.05:
            for back in range(index, max(index - MAX_SENTENCES_BACK, 0), -1):
                text = str(sentences[back].get("text", "")).lstrip()
                if not (text[:1].islower() or text.split(" ", 1)[0].strip(",") in LINKING_WORDS):
                    break
                earlier = float(sentences[back - 1]["start"])
                if end - earlier > max_seconds:
                    break
                start = earlier
            break
    return start


def _past_question(start: float, end: float, sentences: list[dict[str, Any]], max_seconds: float) -> float:
    """``end`` moved to the next sentence's end when the Short would stop on a question.

    A question left unanswered was still seen ending Shorts after the prompt rule (2/8 on
    2026-11-13, 5/8 on 2026-11-11): the answer follows in the next sentence. With no answer
    in reach, the question opens a new subject ("... What do we think about mid boss?",
    gaming 2026-11-17): the Short stops at the sentence before, if it stays long enough.
    A quiz prompt is a question too, even without "?" ("... Name an Olympic gymnastics gold
    medalist to Paris 2024.", gaming 2026-11-29).
    """
    for index, sentence in enumerate(sentences):
        text = str(sentence.get("text", "")).strip()
        if abs(sentence["end"] - end) <= 0.05 and (text.endswith("?") or text.lower().startswith(QUIZ_PROMPTS)):
            answer = sentences[index + 1] if index + 1 < len(sentences) else None
            if answer and answer["start"] - end <= 2.0 and answer["end"] - start <= max_seconds:
                return float(answer["end"])
            if index and sentences[index - 1]["end"] - start >= MIN_SECONDS:
                return float(sentences[index - 1]["end"])
            break
    return end


def _settled_end(start: float, end: float, sentences: list[dict[str, Any]], max_seconds: float) -> float:
    """``end`` without a dangling last fragment, then past a question to its answer.

    A last "sentence" of one word with no final punctuation is the start of the next
    scene ("... There's no quest. Oh", gaming 2026-11-14; "... Okay. Tell", 2026-11-08):
    the Short stops at the sentence before, if it stays long enough. So does one trailing off
    ("... Oh She", "... J of K And...", irl 2026-11-14): it stops at its last whole Whisper segment.
    """
    for index, sentence in enumerate(sentences):
        if abs(sentence["end"] - end) <= 0.05:
            text = str(sentence.get("text", "")).strip()
            words = text.split()
            dangling = text.endswith(("...", "…")) or (
                text[-1:] not in ".!?" and (len(words) == 1 or words[-1].strip(",").lower() in DANGLING_WORDS)
            )
            # Where to stop instead: the end of the sentence's previous Whisper segment, else the sentence before.
            earlier = list(sentence.get("cuts", [])) + ([float(sentences[index - 1]["end"])] if index else [])
            if dangling:
                end = next((cut for cut in sorted(earlier, reverse=True) if cut - start >= MIN_SECONDS), end)
            break
    return _past_question(start, end, sentences, max_seconds)


def snap_ends(
    moments: list[dict[str, Any]], sentences: list[dict[str, Any]], max_seconds: float = MAX_SECONDS
) -> list[dict[str, Any]]:
    """Each moment's ``start``/``end`` snapped to a sentence boundary, so it never cuts mid-sentence.

    ``end`` is pushed forward to the next sentence end, ``start`` pulled back to the start of
    the sentence it falls inside (never later: that would drop the context already captured).
    Used when Gemini's trim could not be reached at all (quota, network): without it, a moment
    kept its raw heuristic bounds, unsnapped.
    """
    ends = sorted(s["end"] for s in sentences)
    snapped = []
    for moment in moments:
        start = float(moment.get("start", 0))
        end = float(moment.get("end", 0))
        new_end = next((value for value in ends if value >= end - 0.05), end)
        new_start = _settled_start(_enclosing_start(start, sentences), new_end, sentences, max_seconds)
        new_end = _settled_end(new_start, new_end, sentences, max_seconds)
        if new_start != start or new_end != end:
            snapped.append({**moment, "start": round(new_start, 2), "end": round(new_end, 2)})
        else:
            snapped.append(moment)
    return snapped


def parse_trims(
    text: str,
    moments: list[dict[str, Any]],
    sentences: list[dict[str, Any]],
    max_seconds: float = MAX_SECONDS,
) -> list[dict[str, Any] | None]:
    """Gemini's bounds, snapped to the sentences and kept within the Short limits.

    A moment Gemini left out or answered badly keeps its bounds, snapped to the
    nearest sentence end so it still never stops mid-word; one it finds
    incomplete is None (not rendered).
    """
    found: list[dict[str, Any] | None] = [{} for _ in moments]
    starts = sorted(s["start"] for s in sentences)
    ends = sorted(s["end"] for s in sentences)

    def snap_fallback_ends() -> None:
        # A moment Gemini left out or answered badly: never left at a raw, unsnapped start
        # either (it must not open mid-sentence, without the context of its own sentence).
        for index, moment in enumerate(moments):
            if found[index] is None or found[index]:
                continue
            start = float(moment.get("start", 0))
            end = float(moment.get("end", 0))
            snapped_end = next((value for value in ends if value >= end - 0.05), end)
            new_start = _settled_start(_enclosing_start(start, sentences), snapped_end, sentences, max_seconds)
            snapped_end = _settled_end(new_start, snapped_end, sentences, max_seconds)
            fallback: dict[str, Any] = {}
            if new_start != start:
                fallback["start"] = round(new_start, 2)
            if snapped_end != end:
                fallback["end"] = round(snapped_end, 2)
            if fallback:
                found[index] = fallback

    try:
        answers = json.loads(text).get("moments")
    except (json.JSONDecodeError, AttributeError):
        snap_fallback_ends()
        return found
    for answer in answers if isinstance(answers, list) else []:
        if not isinstance(answer, dict) or not str(answer.get("id", "")).startswith("m"):
            continue
        try:
            index = int(str(answer["id"])[1:]) - 1
            start, end = float(answer["start"]), float(answer["end"])
        except (KeyError, TypeError, ValueError):
            continue
        if not 0 <= index < len(moments):
            continue
        if answer.get("complete") is False:
            found[index] = None
            continue
        # Snapped to the nearest real sentence bounds (Gemini may round the times).
        start = min(starts, key=lambda value: abs(value - start), default=start)
        end = min(ends, key=lambda value: abs(value - end), default=end)
        if end - start < MIN_SECONDS:
            end = next((value for value in ends if value - start >= MIN_SECONDS), start + MIN_SECONDS)
        if end - start > max_seconds or end <= start:
            continue  # unusable answer: the moment keeps its bounds
        start = _settled_start(start, end, sentences, max_seconds)
        end = _settled_end(start, end, sentences, max_seconds)
        found[index] = {"start": round(start, 2), "end": round(end, 2), "trim_reason": answer.get("reason")}
    snap_fallback_ends()
    return found
