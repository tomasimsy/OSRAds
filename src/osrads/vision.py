"""Optional visual review by a local vision model via Ollama. Advisory only; skipped if unavailable."""
from __future__ import annotations

import base64
import json
from pathlib import Path

import requests

DEFAULT_HOST = "http://localhost:11434"
DEFAULT_MODEL = "llava"


def review_image(path: Path, model: str = DEFAULT_MODEL, host: str = DEFAULT_HOST, timeout: int = 120) -> dict | None:
    """Ask a local vision model whether the post is clear. Returns None if the model is unavailable."""
    prompt = (
        "You review a Facebook ad image. Is the headline the first thing you see? Is the text readable? "
        "Is it cluttered? Reply with JSON only: {\"ok\": true or false, \"notes\": \"one short sentence\"}."
    )
    try:
        image_b64 = base64.b64encode(Path(path).read_bytes()).decode()
        resp = requests.post(
            f"{host}/api/generate",
            json={"model": model, "prompt": prompt, "images": [image_b64], "format": "json", "stream": False},
            timeout=timeout,
        )
        resp.raise_for_status()
        return json.loads(resp.json()["response"])
    except (requests.RequestException, ValueError, KeyError):
        return None
