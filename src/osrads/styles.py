"""The 100-style library. Style i takes the same layout, animation, font and colors as post i of the
Roofing studio sample, so every style is a unique mix. The copy never comes from the sample.

Picking: least recently used. A style is used again only after the other 99 have been used."""
from __future__ import annotations

import colorsys
from pathlib import Path

from osrads.colors import contrast

ROOT = Path(__file__).resolve().parents[2]
FONT_DIR = ROOT / "brand" / "fonts"
STYLE_COUNT = 100

# Same order as the sample's font list, with the file bundled in brand/fonts/.
FONTS = [
    ("Anton", "Anton-Regular.ttf"), ("Bebas Neue", "BebasNeue-Regular.ttf"),
    ("Playfair Display", "PlayfairDisplay-Bold.ttf"), ("Space Grotesk", "SpaceGrotesk-Bold.ttf"),
    ("Fira Code", "FiraCode-Bold.ttf"), ("Montserrat", "Montserrat-ExtraBold.ttf"),
    ("Oswald", "Oswald-Bold.ttf"), ("DM Serif Display", "DMSerifDisplay-Regular.ttf"),
    ("Righteous", "Righteous-Regular.ttf"), ("Plus Jakarta Sans", "PlusJakartaSans-ExtraBold.ttf"),
    ("Abril Fatface", "AbrilFatface-Regular.ttf"), ("Archivo Black", "ArchivoBlack-Regular.ttf"),
    ("Bungee", "Bungee-Regular.ttf"), ("Fraunces", "Fraunces-ExtraBold.ttf"),
    ("Kanit", "Kanit-ExtraBold.ttf"), ("Poppins", "Poppins-ExtraBold.ttf"),
    ("Rubik", "Rubik-ExtraBold.ttf"), ("Syne", "Syne-ExtraBold.ttf"),
    ("Unbounded", "Unbounded-ExtraBold.ttf"), ("Inter", "Inter-ExtraBold.ttf"),
]

LAYOUT_NAMES = ["top-bar", "inner-box", "cut-band", "grid", "left-bar",
                "card", "orb", "ticker", "right-align", "frame"]
ANIM_NAMES = ["pulse", "float", "slide-in", "glow-ring", "shake",
              "spin", "flicker", "bounce-tag", "scan", "shimmer"]


def _hsl(h: float, s: float, l: float) -> tuple[int, int, int]:
    r, g, b = colorsys.hls_to_rgb((h % 360) / 360, l, s)
    return round(r * 255), round(g * 255), round(b * 255)


def _mix(bg: tuple, color: tuple, alpha: float) -> tuple[int, int, int]:
    return tuple(round(bg[i] * (1 - alpha) + color[i] * alpha) for i in range(3))


def _readable(color: tuple, against: tuple, target: float = 4.5) -> tuple[int, int, int]:
    """Nudge the lightness of `color` away from `against` until contrast reaches the target, keeping the hue."""
    if contrast(color, against) >= target:
        return color
    h, l, s = colorsys.rgb_to_hls(*(c / 255 for c in color))
    step = -0.01 if colorsys.rgb_to_hls(*(c / 255 for c in against))[1] > l else 0.01
    for _ in range(100):
        l = min(max(l + step, 0.0), 1.0)
        candidate = tuple(round(c * 255) for c in colorsys.hls_to_rgb(h, l, s))
        if contrast(candidate, against) >= target or l in (0.0, 1.0):
            return candidate
    return candidate


def build_style(i: int) -> dict:
    hue = round((i * 137.508) % 360)
    dark = i % 2 == 0
    layout = i % 10
    anim = (i * 3) % 10
    font_name, font_file = FONTS[i % len(FONTS)]
    tilt = (-1 if dark else 1) * (1.1 + (i % 3) * 0.6)
    if dark:
        bg = _hsl(hue, 0.40, 0.10)
        fg = _hsl(hue, 0.22, 0.96)
        accent = _hsl(hue + 28, 0.92, 0.58)
        accent_fg = (9, 12, 17)
        card = _hsl(hue, 0.30, 0.16)
        grid = _mix(bg, _hsl(hue, 0.80, 0.70), 0.13)
    else:
        bg = _hsl(hue, 0.52, 0.95)
        fg = _hsl(hue, 0.45, 0.11)
        accent = _hsl(hue + 18, 0.84, 0.38)
        accent_fg = (255, 255, 255)
        card = (255, 255, 255)
        grid = _mix(bg, _hsl(hue, 0.60, 0.30), 0.09)
    accent = _readable(accent, accent_fg)  # tag and CTA text on the accent
    fg = _readable(fg, bg)                 # body text on the background
    return {
        "index": i, "name": f"style-{i:03d}", "hue": hue, "mode": "dark" if dark else "light",
        "layout": LAYOUT_NAMES[layout], "layout_id": layout,
        "animation": ANIM_NAMES[anim], "animation_id": anim,
        "font": font_name, "font_file": font_file, "tilt": tilt,
        "bg": bg, "fg": fg, "accent": accent, "accent_fg": accent_fg, "card": card, "grid": grid,
    }


STYLES = [build_style(i) for i in range(STYLE_COUNT)]


def style_palette(style: dict) -> dict:
    """Colors in the same keys the grader reads, plus hex values for the manifest."""
    hexs = lambda c: "#{:02X}{:02X}{:02X}".format(*c)  # noqa: E731
    return {
        "background": hexs(style["bg"]), "brand": hexs(style["accent"]), "accent": hexs(style["accent"]),
        "text": hexs(style["fg"]),
        "button_contrast": round(contrast(style["accent"], style["accent_fg"]), 2),
        "body_contrast": round(contrast(style["bg"], style["fg"]), 2),
    }


def style_summary(style: dict) -> dict:
    return {"index": style["index"], "layout": style["layout"], "animation": style["animation"],
            "font": style["font"], "mode": style["mode"]}


def pick_style(history: list[dict], exclude: set[int] = frozenset()) -> dict:
    """Least recently used style. `history` is the approved log; styles not in it count as never used."""
    last_used: dict[int, int] = {}
    for position, entry in enumerate(history):
        if "style" in entry:
            last_used[entry["style"]] = position
    candidates = [s for s in STYLES if s["index"] not in exclude]
    if not candidates:
        raise ValueError("no unused styles left in this batch")
    return min(candidates, key=lambda s: (last_used.get(s["index"], -1), s["index"]))
