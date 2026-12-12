"""Grade a rendered post with code. The system uses this to pick the best layout, not the model."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageStat

PASS_SCORE = 70
CELL = 40


def whitespace_ratio(path: Path) -> float:
    """Fraction of 40px cells that are visually quiet (low variance). Higher means more breathing room."""
    with Image.open(path) as img:
        gray = img.convert("L")
        w, h = gray.size
        quiet = total = 0
        for y in range(0, h - CELL + 1, CELL):
            for x in range(0, w - CELL + 1, CELL):
                stat = ImageStat.Stat(gray.crop((x, y, x + CELL, y + CELL)))
                total += 1
                if stat.stddev[0] < 12:
                    quiet += 1
        return quiet / total if total else 0.0


def grade(path: Path, brief: dict, proposal: dict, palette: dict) -> dict:
    """Return a 0 to 100 score with the parts that went into it."""
    parts: dict[str, int] = {}

    # Required information: every piece the post must carry is present.
    required = [
        bool(brief["company"]["name"]),
        bool(proposal["headline"]),
        bool(proposal["cta_text"]),
        bool(brief["link"]),
        2 <= len(proposal["pain_points"]) <= 3,
    ]
    parts["required_info"] = round(100 * sum(required) / len(required))

    # Headline dominance: short headlines are easier to read at a glance.
    words = len(proposal["headline"].split())
    parts["headline_focus"] = 100 if words <= 6 else 80 if words <= 9 else 50

    # Contrast: text against its background must pass WCAG AA.
    parts["contrast"] = 100 if min(palette["button_contrast"], palette["body_contrast"]) >= 4.5 else 0

    # Breathing room: quiet space around the text.
    ws = whitespace_ratio(path)
    parts["whitespace"] = round(min(ws / 0.15, 1.0) * 100)  # 15% quiet cells counts as full marks

    total = round(sum(parts.values()) / len(parts))
    return {"score": total, "parts": parts, "passes": total >= PASS_SCORE}
