"""Animated 9:16 reel renderer. Each text block fades and slides in on its own timeline,
then the frames are encoded to an H.264 MP4 with ffmpeg. Separate from the still-image templates."""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw

from osrads.colors import hex_to_rgb
from osrads.render import LayoutError, _font, _wrap
from osrads.templates import DISPLAY_FONT, LAYOUTS, MARGIN, WHITE, SOFT, _shade

REEL_SIZE = (1080, 1920)
FPS = 30
DURATION = 5.0
HOLD_FROM = 3.4  # after this time nothing moves; the last frame is the still used for grading

# (name, start seconds, slide-in direction) for each block
TIMELINE = {
    "company": (0.0, "down"),
    "headline": (0.3, "up"),
    "bar": (0.9, "none"),
    "punchline": (1.1, "right"),
    "pain_0": (1.6, "left"),
    "pain_1": (2.0, "left"),
    "pain_2": (2.4, "left"),
    "cta": (2.9, "up"),
    "footer": (3.2, "none"),
}
ANIM_LEN = 0.6  # seconds each block takes to settle


def _ease(t: float) -> float:
    t = min(max(t, 0.0), 1.0)
    return 1 - (1 - t) ** 3


def _progress(now: float, start: float) -> float:
    return _ease((now - start) / ANIM_LEN)


def _offset(direction: str, p: float) -> tuple[int, int]:
    gap = 1 - p
    if direction == "up":
        return 0, round(60 * gap)
    if direction == "down":
        return 0, round(-40 * gap)
    if direction == "left":
        return round(-120 * gap), 0
    if direction == "right":
        return round(120 * gap), 0
    return 0, 0


def render_frame(brief: dict, proposal: dict, colors: dict, now: float, font_path: str | None,
                 base: Image.Image, geo: dict) -> Image.Image:
    """Draw one frame at time `now` on top of the cached background."""
    W, H = REEL_SIZE
    amber = hex_to_rgb(colors["accent"])
    ink = _shade(hex_to_rgb(colors["brand"]), 0.25)
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)

    def block(name: str, draw_fn):
        start, direction = TIMELINE[name]
        p = _progress(now, start) if direction != "none" or name == "bar" else (1.0 if now >= start else 0.0)
        if now < start:
            return
        dx, dy = _offset(direction, p)
        alpha = round(255 * min(1.0, p if direction != "none" else 1.0))
        draw_fn(dx, dy, alpha)

    def text_at(x, y, s, font, color, alpha, anchor=None):
        r, g, b = color
        d.text((x, y), s, font=font, fill=(r, g, b, alpha), anchor=anchor)

    # company name at top-left
    block("company", lambda dx, dy, a: text_at(MARGIN + dx, 150 + dy, brief["company"]["name"].upper(),
                                               _font(font_path, 40), WHITE, a))

    # headline (display font), last word amber
    head_font, head_size, head_lines = geo["head"]

    def headline(dx, dy, a):
        y = geo["head_y"] + dy
        for line in head_lines:
            text_at(MARGIN + dx, y, line, head_font, WHITE, a)
            y += round(head_size * 0.92)

    block("headline", headline)

    # accent bar grows from the left
    def bar(dx, dy, a):
        p = _progress(now, TIMELINE["bar"][0])
        w = round(180 * p)
        if w > 0:
            d.rectangle([MARGIN, geo["bar_y"], MARGIN + w, geo["bar_y"] + 8], fill=(*amber, 255))

    block("bar", bar)

    # punchline slides in from the right
    def punch(dx, dy, a):
        y = geo["punch_y"] + dy
        for line in geo["punch_lines"]:
            text_at(MARGIN + dx, y, line, geo["punch_font"], amber, a)
            y += geo["punch_size"] + 10

    block("punchline", punch)

    # pain points each fly in from the left
    for i, point in enumerate(proposal["pain_points"][:3]):
        def pain(dx, dy, a, i=i, point=point):
            y = geo["pain_y"] + i * 96 + dy
            d.ellipse([MARGIN + dx, y + 18, MARGIN + dx + 22, y + 40], fill=(*amber, a))
            text_at(MARGIN + 52 + dx, y, point, geo["pain_font"], SOFT, a)

        block(f"pain_{i}", pain)

    # CTA button pops up near the bottom
    def cta(dx, dy, a):
        y0 = geo["cta_y"] + dy
        d.rounded_rectangle([MARGIN + dx, y0, MARGIN + 600 + dx, y0 + 124], radius=30, fill=(*amber, a))
        text_at(MARGIN + 300 + dx, y0 + 62, proposal["cta_text"], _font(font_path, 48), ink, a, anchor="mm")

    block("cta", cta)

    def footer(dx, dy, a):
        text_at(MARGIN, H - 130, brief["link"].replace("https://", "").rstrip("/"), _font(font_path, 36), WHITE, a)
        if brief.get("proof"):
            text_at(W - MARGIN, H - 130, brief["proof"], _font(font_path, 30), SOFT, a, anchor="ra")

    block("footer", footer)

    return Image.alpha_composite(base, layer).convert("RGB")


def _background(colors: dict) -> Image.Image:
    W, H = REEL_SIZE
    top = hex_to_rgb(colors["brand"])
    bottom = _shade(top, 0.4)
    img = Image.new("RGB", (W, H), bottom)
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / (H - 1)
        d.line([(0, y), (W, y)], fill=tuple(round(top[i] * (1 - t) + bottom[i] * t) for i in range(3)))
    return img.convert("RGBA")


def _layout(brief: dict, proposal: dict, colors: dict, font_path: str | None) -> dict:
    """Pick the largest headline size whose whole stack ends above the CTA; fail otherwise."""
    W, H = REEL_SIZE
    text_w = W - 2 * MARGIN
    cta_y = H - 270
    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    punch_size = 60
    punch_font = _font(font_path, punch_size)
    punch_lines = _wrap(probe, proposal["punchline"], punch_font, text_w)
    pain_count = len(proposal["pain_points"][:3])
    for size in LAYOUTS["bold"]["headline_sizes"]:
        head_font = _font(font_path or str(DISPLAY_FONT), size)
        head_lines = _wrap(probe, proposal["headline"].upper(), head_font, text_w)
        head_y = 280
        bar_y = head_y + len(head_lines) * round(size * 0.92) + 30
        punch_y = bar_y + 50
        pain_y = punch_y + len(punch_lines) * (punch_size + 10) + 60
        pain_end = pain_y + pain_count * 96
        if len(head_lines) <= 6 and pain_end <= cta_y - 30:
            return {
                "head": (head_font, size, head_lines), "head_y": head_y, "bar_y": bar_y,
                "punch_font": punch_font, "punch_size": punch_size, "punch_lines": punch_lines, "punch_y": punch_y,
                "pain_font": _font(font_path, 44), "pain_y": pain_y, "cta_y": cta_y,
            }
    raise LayoutError("reel text does not fit above the CTA at any headline size")


def render_reel(brief: dict, proposal: dict, colors: dict, out_path: Path, font_path: str | None = None,
                fps: int = FPS, still_path: Path | None = None) -> Path:
    """Write an MP4 to out_path. Also writes the last frame to still_path for grading."""
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg is not installed; cannot encode the reel")
    geo = _layout(brief, proposal, colors, font_path)
    base = _background(colors)
    frames = int(DURATION * fps)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        last = None
        for n in range(frames):
            t = n / fps
            last = render_frame(brief, proposal, colors, t, font_path, base, geo)
            last.save(Path(tmp) / f"f{n:04d}.png")
        if still_path is not None:
            still_path.parent.mkdir(parents=True, exist_ok=True)
            last.save(still_path, "PNG")
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", str(Path(tmp) / "f%04d.png"),
             "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out_path)],
            check=True,
        )
    return out_path
