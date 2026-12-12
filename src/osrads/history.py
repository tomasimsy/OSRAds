"""Approved-post history: the log that keeps each post different from the last."""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path


def read_history(path: Path) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def append_approved(path: Path, entry: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        f.write(json.dumps(entry, sort_keys=True) + "\n")


def last_used(path: Path, pain_point_id: str, angle: str | None = None) -> date | None:
    """Most recent approval date for a pain point (and angle, if given)."""
    dates = [
        date.fromisoformat(e["date"])
        for e in read_history(path)
        if e.get("pain_point_id") == pain_point_id and (angle is None or e.get("angle") == angle)
    ]
    return max(dates) if dates else None


def recent_headlines(path: Path) -> list[str]:
    return [e["headline"] for e in read_history(path) if e.get("headline")]
