"""Local Ollama client. Talks only to the local Ollama server; never a remote endpoint."""
from __future__ import annotations

import json
import os

import requests

DEFAULT_HOST = "http://localhost:11434"
DEFAULT_MODEL = os.environ.get("OSRADS_MODEL", "llama3.1")


def build_prompt(brief: dict) -> str:
    """The model sees only the brief. It must not compute dates, seasons, or weather."""
    return (
        "You write Facebook ad copy for a local business. Use ONLY the facts in the brief below.\n"
        "Do not invent prices, discounts, guarantees, results, testimonials, or numbers.\n"
        "Use the given pain_point and angle exactly. The angle must be one of allowed_angles.\n"
        "If storm_flag is true you may build the angle around the storm; otherwise do not mention weather.\n"
        "Return ONLY a JSON object with these keys: pain_point_id, angle, headline, punchline, "
        "pain_points (2 to 3 short strings), cta_text (must equal the brief cta), facts_used (list of approved_offer_facts you used).\n\n"
        f"BRIEF:\n{json.dumps(brief, indent=2)}\n"
    )


def generate_json(prompt: str, model: str = DEFAULT_MODEL, host: str = DEFAULT_HOST, timeout: int = 120) -> dict:
    resp = requests.post(
        f"{host}/api/generate",
        json={"model": model, "prompt": prompt, "format": "json", "stream": False},
        timeout=timeout,
    )
    resp.raise_for_status()
    return json.loads(resp.json()["response"])
