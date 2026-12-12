"""Code checks on Ollama's proposal. The model proposes; these checks decide."""
from __future__ import annotations

import difflib
import json
import re
from pathlib import Path

import jsonschema

ROOT = Path(__file__).resolve().parents[2]
COPY_SCHEMA = json.loads((ROOT / "schemas" / "copy.json").read_text())
SIMILARITY_LIMIT = 0.8


def _numbers(text: str) -> set[str]:
    return set(re.findall(r"\d+(?:[.,]\d+)?", text))


def validate_proposal(proposal: dict, brief: dict, past_headlines: list[str]) -> list[str]:
    errors: list[str] = []
    try:
        jsonschema.validate(proposal, COPY_SCHEMA)
    except jsonschema.ValidationError as e:
        return [f"schema: {e.message}"]

    if proposal["pain_point_id"] != brief["pain_point"]["id"]:
        errors.append("pain_point_id does not match the brief")
    if proposal["angle"] not in brief["allowed_angles"]:
        errors.append(f"angle '{proposal['angle']}' is not allowed for this pain point")
    if proposal["cta_text"] != brief["cta"]:
        errors.append("cta_text must equal the brief cta")
    if not set(proposal["facts_used"]) <= set(brief["approved_offer_facts"]):
        errors.append("facts_used includes something that is not an approved offer fact")

    # Any number in the copy must come from an approved fact or the weather context.
    allowed_numbers: set[str] = set()
    for fact in brief["approved_offer_facts"]:
        allowed_numbers |= _numbers(fact)
    weather = brief["context"].get("weather")
    if weather:
        allowed_numbers |= _numbers(json.dumps(weather))
    all_copy = " ".join([proposal["headline"], proposal["punchline"], *proposal["pain_points"]])
    invented = _numbers(all_copy) - allowed_numbers
    if invented:
        errors.append(f"copy has numbers not found in the brief: {sorted(invented)}")

    for past in past_headlines:
        if difflib.SequenceMatcher(None, proposal["headline"].lower(), past.lower()).ratio() >= SIMILARITY_LIMIT:
            errors.append(f"headline is too similar to a past post: '{past}'")
            break

    if brief.get("storm_flag") is False and "storm" in proposal["angle"]:
        errors.append("storm angle used but storm_flag is false")

    return errors
