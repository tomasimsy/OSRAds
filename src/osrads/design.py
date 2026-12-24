"""Draws a post in one style from the library: layout, type, colors, and for reels one-shot motion.

Stills use the end state of the motion (t = DURATION). Reels step t through the same drawing."""
from __future__ import annotations

import math
import shutil
import subprocess
import tempfile
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFont

from osrads.render import LayoutError
from osrads.styles import FONT_DIR

SIZES = {"square": (1080, 1080), "portrait": (1080, 1350), "reel": (1080, 1920)}
MARGIN = 84
DURATION = 5.0
FPS = 30
TAG_H = 52
BODY_FILE = "Inter-Regular.ttf"
HEAVY_FILE = "Inter-ExtraBold.ttf"
HEADLINE_FRACTIONS = [0.25, 0.22, 0.20, 0.18, 0.165, 0.15, 0.135, 0.12, 0.105, 0.095, 0.085]


@lru_cache(maxsize=512)
def _font(file: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_DIR / file), size)


def _clamp(x: float) -> float:
    return min(max(x, 0.0), 1.0)


def _ease(x: float) -> float:
    x = _clamp(x)
    return 1 - (1 - x) ** 3


_MEASURE = ImageDraw.Draw(Image.new("L", (1, 1)))


def _lines(text: str, font, max_w: int) -> list[str]:
    """Greedy word wrap, measured with the real font."""
    words, out, cur = text.split(), [], ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if _MEASURE.textlength(trial, font=font) <= max_w or not cur:
            cur = trial
        else:
            out.append(cur)
            cur = w
    if cur:
        out.append(cur)
    return out


def _text_block(lines: list[str], font, color, step: int, align: str = "left") -> Image.Image:
    widths = [_MEASURE.textlength(l, font=font) for l in lines]
    asc, desc = font.getmetrics()
    w = int(math.ceil(max(widths))) + 6
    h = (len(lines) - 1) * step + asc + desc + 6
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for i, line in enumerate(lines):
        x = {"center": (w - widths[i]) / 2, "right": w - 3 - widths[i]}.get(align, 3)
        d.text((x, 3 + i * step), line, font=font, fill=color)
    return img


def _pill(text: str, font, fg, bg, pad_x: int, h: int) -> Image.Image:
    tw = int(math.ceil(_MEASURE.textlength(text, font=font)))
    img = Image.new("RGBA", (tw + 2 * pad_x, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, img.width - 1, h - 1], radius=h // 4, fill=bg)
    d.text((pad_x, h // 2), text, font=font, fill=fg, anchor="lm")
    return img


def _pain_row(text: str, font, dot, fg) -> Image.Image:
    tw = int(math.ceil(_MEASURE.textlength(text, font=font)))
    h = font.getmetrics()[0] + font.getmetrics()[1] + 6
    img = Image.new("RGBA", (tw + 56, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cy = h // 2
    d.ellipse([3, cy - 9, 21, cy + 9], fill=dot)
    d.text((48, 3), text, font=font, fill=fg)
    return img


def _block_h(n_lines: int, step: int, font) -> int:
    asc, desc = font.getmetrics()
    return (n_lines - 1) * step + asc + desc + 6


def _x_for(align: str, W: int, width: int) -> int:
    if align == "center":
        return (W - width) // 2
    if align == "right":
        return W - MARGIN - width
    return MARGIN


def _paste(out: Image.Image, img: Image.Image, x: float, y: float) -> None:
    x, y = round(x), round(y)
    sx, sy = max(0, -x), max(0, -y)
    dx, dy = max(0, x), max(0, y)
    w = min(img.width - sx, out.width - dx)
    h = min(img.height - sy, out.height - dy)
    if w <= 0 or h <= 0:
        return
    out.alpha_composite(img.crop((sx, sy, sx + w, sy + h)), dest=(dx, dy))


def _with_alpha(img: Image.Image, alpha: float) -> Image.Image:
    if alpha >= 1:
        return img
    out = img.copy()
    out.putalpha(img.getchannel("A").point(lambda v: int(v * alpha)))
    return out


def prepare(brief: dict, proposal: dict, style: dict, size_name: str) -> dict:
    """Lay out one post in one style. Returns the base image and the elements that move in a reel."""
    W, H = SIZES[size_name]
    lay = style["layout"]
    fg, bg, accent, accent_fg = style["fg"], style["bg"], style["accent"], style["accent_fg"]
    align = {"inner-box": "center", "right-align": "right"}.get(lay, "left")
    cut = lay == "cut-band"
    head_color = accent_fg if cut else fg
    company = brief["company"]["name"].upper()
    tag_text = brief.get("pain_point", {}).get("text", "").upper()
    compact = False

    base = Image.new("RGBA", (W, H), (*bg, 255))
    layer_deco = ImageDraw.Draw(base)
    if lay == "grid":
        for x in range(0, W, 20):
            layer_deco.line([(x, 0), (x, H)], fill=(*style["grid"], 255))
        for y in range(0, H, 20):
            layer_deco.line([(0, y), (W, y)], fill=(*style["grid"], 255))
    band_h = 84 if lay == "ticker" else 0
    company_y = band_h + 20 if lay == "ticker" else int(H * 0.065)
    top_gap = 96 if lay == "ticker" else 110
    if size_name == "square":
        company_y = min(company_y, 46) if lay != "ticker" else company_y
        top_gap = 96 if lay != "ticker" else 96
    reserve = 226 if size_name == "square" else max(300, int(H * 0.16))
    cta_top = H - reserve
    footer_y = H - 64 if size_name == "square" else H - 92
    text_w = W - 2 * MARGIN - (60 if lay in ("inner-box", "card") else 0)

    # Largest headline that fits above the CTA. Order: 3 pain points with tag, 3 without, 2 with, 2 without;
    # the compact spacing is tried last. Pain points carry the message, so they are kept before the tag.
    chosen = None
    for compact in (False, True):
      pain_step, pain_size, sub_factor = (70, 34, 0.26) if compact else (84, 40, 0.30)
      for n_pains in (3, 2):
        for with_tag in (True, False):
            for f in HEADLINE_FRACTIONS:
                hsize = round(W * f)
                head_font = _font(style["font_file"], hsize)
                step = round(hsize * 0.92)
                head_lines = _lines(proposal["headline"], head_font, text_w)
                if len(head_lines) > 6:
                    continue
                sub_size = max(32, min(56, round(hsize * sub_factor)))
                sub_font = _font(BODY_FILE, sub_size)
                sub_lines = _lines(proposal["punchline"], sub_font, text_w)
                top = company_y + top_gap
                h = 0
                if with_tag:
                    h += TAG_H + 26
                h += _block_h(len(head_lines), step, head_font) + 28
                h += _block_h(len(sub_lines), round(sub_size * 1.25), sub_font) + 36
                h += n_pains * pain_step
                if top + h <= cta_top - 40:
                    chosen = dict(head_font=head_font, hsize=hsize, step=step, head_lines=head_lines,
                                  sub_font=sub_font, sub_size=sub_size, sub_lines=sub_lines,
                                  pain_step=pain_step, pain_size=pain_size, with_tag=with_tag, top=top,
                                  n_pains=n_pains)
                    break
            if chosen:
                break
        if chosen:
            break
      if chosen:
        break
    if not chosen:
        raise LayoutError("copy does not fit this style at any headline size")

    c = chosen
    elements: list[dict] = []
    y = c["top"]

    # Company line (top)
    company_img = _text_block([company], _font(HEAVY_FILE, 40), (*(accent_fg if cut else fg), 255), 0, align)
    elements.append({"name": "company", "img": company_img, "x": _x_for(align, W, company_img.width), "y": company_y,
                     "enter": (0.0, "down"), "role": "company"})

    # Ornament behind the stack (orb for layout 6)
    if lay == "orb":
        orb = Image.new("RGBA", (300, 300), (0, 0, 0, 0))
        od = ImageDraw.Draw(orb)
        for k in range(0, 360, 30):
            od.arc([10, 10, 290, 290], start=k, end=k + 16, fill=(*accent, 255), width=14)
        elements.insert(0, {"name": "orb", "img": orb, "x": W - 190, "y": -110, "enter": (0.0, "none"), "role": "orb"})

    # Tag
    tag_bottom = y
    if c["with_tag"]:
        if cut:
            tag_img = _pill(tag_text, _font(HEAVY_FILE, 30), accent_fg, (0, 0, 0, 56), 18, TAG_H)
        else:
            tag_img = _pill(tag_text, _font(HEAVY_FILE, 30), accent_fg, (*accent, 255), 18, TAG_H)
        elements.append({"name": "tag", "img": tag_img, "x": _x_for(align, W, tag_img.width), "y": y,
                         "enter": (0.0, "down"), "role": "tag"})
        y += TAG_H + 26

    # Headline
    head_img = _text_block(c["head_lines"], c["head_font"], (*head_color, 255), c["step"], align)
    head_x = _x_for(align, W, head_img.width)
    head_y = y
    elements.append({"name": "headline", "img": head_img, "x": head_x, "y": head_y,
                     "enter": (0.3, "up"), "role": "headline"})
    y += _block_h(len(c["head_lines"]), c["step"], c["head_font"]) + 28
    head_bottom = y - 28

    # Sub line (punchline)
    sub_img = _text_block(c["sub_lines"], c["sub_font"], (*fg, 230), round(c["sub_size"] * 1.25), align)
    elements.append({"name": "sub", "img": sub_img, "x": _x_for(align, W, sub_img.width), "y": y,
                     "enter": (1.0, "up"), "role": "sub"})
    y += _block_h(len(c["sub_lines"]), round(c["sub_size"] * 1.25), c["sub_font"]) + 36
    body_top = c["top"] - 30 if not c["with_tag"] else tag_bottom - 30

    # Pain points
    pain_font = _font(BODY_FILE, c["pain_size"])
    pain_end = y
    for i, point in enumerate(proposal["pain_points"][:c["n_pains"]]):
        row = _pain_row(point, pain_font, (*accent, 255), (*fg, 230))
        elements.append({"name": f"pain{i}", "img": row, "x": _x_for(align, W, row.width), "y": y,
                         "enter": (1.5 + 0.4 * i, "left"), "role": "pains"})
        y += c["pain_step"]
        pain_end = y
    body_bottom = pain_end + 6

    # Card and box decorations need the body bounds, so they go on the base image.
    if lay == "inner-box":
        layer_deco.rectangle([MARGIN - 30, body_top, W - MARGIN + 30, body_bottom + 24],
                             outline=(*accent, 255), width=3)
    if lay == "card":
        card = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(card).rounded_rectangle([MARGIN - 36, body_top - 6, W - MARGIN + 36, body_bottom + 30],
                                              radius=22, fill=(*style["card"], 255))
        card = card.rotate(style["tilt"], resample=Image.BICUBIC, center=(W / 2, (body_top + body_bottom) / 2))
        base.alpha_composite(card)
    if lay == "cut-band":
        bottom = head_bottom + 60
        layer_deco.polygon([(0, 0), (W, 0), (W, bottom), (0, bottom - 90)], fill=(*accent, 255))
    if lay == "top-bar":
        layer_deco.rectangle([0, 0, W, 7], fill=(*accent, 255))
    if lay == "left-bar":
        layer_deco.rectangle([0, 0, 9, H], fill=(*accent, 255))
    if lay == "frame":
        layer_deco.rectangle([0, 0, W - 1, H - 1], outline=(*accent, 255), width=8)
    if lay == "ticker":
        layer_deco.rectangle([0, 0, W, band_h], fill=(*accent, 255))
        ticker = f"• FREE ESTIMATE • {company} • FREE ESTIMATE • {company} •"
        t_img = _text_block([ticker], _font(HEAVY_FILE, 30), (*accent_fg, 255), 0)
        _paste(base, t_img, MARGIN, (band_h - t_img.height) // 2)

    # CTA button
    cta_font = _font(HEAVY_FILE, 44 if not compact else 40)
    cta_text = proposal["cta_text"]
    cta_h = 116 if not compact else 104
    cta_w = max(420, int(_MEASURE.textlength(cta_text, font=cta_font)) + 96)
    cta = Image.new("RGBA", (cta_w, cta_h), (0, 0, 0, 0))
    ImageDraw.Draw(cta).rounded_rectangle([0, 0, cta_w - 1, cta_h - 1], radius=28, fill=(*accent, 255))
    ImageDraw.Draw(cta).text((cta_w // 2, cta_h // 2), cta_text, font=cta_font, fill=(*accent_fg, 255), anchor="mm")
    elements.append({"name": "cta", "img": cta, "x": _x_for(align, W, cta_w), "y": cta_top,
                     "enter": (2.8, "up"), "role": "cta", "cta_center": (cta_w / 2, cta_h / 2)})

    # Footer: link on the left, proof on the right
    foot = Image.new("RGBA", (W - 2 * MARGIN, 60), (0, 0, 0, 0))
    fd = ImageDraw.Draw(foot)
    fd.text((0, 30), brief["link"].replace("https://", "").rstrip("/"), font=_font(BODY_FILE, 36), fill=(*fg, 210), anchor="lm")
    if brief.get("proof"):
        fd.text((foot.width, 30), brief["proof"], font=_font(BODY_FILE, 30), fill=(*fg, 210), anchor="rm")
    elements.append({"name": "footer", "img": foot, "x": MARGIN, "y": footer_y,
                     "enter": (3.1, "none"), "role": "footer"})

    return {"base": base, "elements": elements, "style": style, "size": (W, H),
            "head_box": (head_x, head_y, head_img.width, head_img.height)}


def _transform(img: Image.Image, scale: float, rot: float) -> Image.Image:
    if rot:
        img = img.rotate(rot, resample=Image.BICUBIC, center=(img.width / 2, img.height / 2))
    if scale != 1.0:
        img = img.resize((max(1, round(img.width * scale)), max(1, round(img.height * scale))), Image.LANCZOS)
    return img


def compose(scene: dict, t: float) -> Image.Image:
    """Draw the post at time t (seconds). t = DURATION is the resting state used for stills and grading."""
    W, H = scene["size"]
    style = scene["style"]
    anim = style["animation"]
    accent = style["accent"]
    out = scene["base"].copy()

    for el in scene["elements"]:
        role = el["role"]
        dx = dy = rot = 0.0
        scale = 1.0
        alpha = 1.0
        start, direction = el["enter"]
        p = _ease((t - start) / 0.6)
        if t < start:
            continue
        alpha = p
        if direction == "up":
            dy = 40 * (1 - p)
        elif direction == "down":
            dy = -30 * (1 - p)
        elif direction == "left":
            dx = -120 * (1 - p)
        elif direction == "right":
            dx = 120 * (1 - p)

        if role == "headline":
            if anim == "slide-in":
                p2 = _ease((t - 0.3) / 0.9)
                dx, dy, alpha = -60 * (1 - p2), 0.0, p2
            if anim == "pulse":
                scale *= 1 + 0.03 * math.sin(math.pi * _clamp((t - 1.2) / 0.6))
            if anim == "float":
                dy += -10 * math.sin(math.pi * _clamp((t - 1.2) / 0.8))
            if anim == "shake" and 1.5 <= t <= 1.9:
                dx += 6 * math.sin(2 * math.pi * (t - 1.5) * 10)
            if anim == "flicker" and 1.0 <= t <= 1.8 and int(t * 14) % 5 == 0:
                alpha *= 0.5
        if role == "tag" and anim == "bounce-tag" and 0.3 <= t <= 1.2:
            dy += -12 * abs(math.sin(math.pi * (t - 0.3) / 0.9))
        if role == "orb" and anim == "spin":
            rot = 360 * t / DURATION

        sprite = _transform(_with_alpha(el["img"], alpha), scale, rot)
        x = el["x"] + dx - (sprite.width - el["img"].width) / 2
        y = el["y"] + dy - (sprite.height - el["img"].height) / 2
        _paste(out, sprite, x, y)

        if role == "headline" and anim == "shimmer" and 1.0 <= t <= 2.4:
            sweep = _clamp((t - 1.0) / 1.4)
            band = Image.new("RGBA", sprite.size, (255, 255, 255, 0))
            bd = ImageDraw.Draw(band)
            bx = -sprite.width + sweep * 2.2 * sprite.width
            bd.polygon([(bx, 0), (bx + sprite.width * 0.45, 0), (bx + sprite.width * 0.1, sprite.height),
                        (bx - sprite.width * 0.35, sprite.height)], fill=(255, 255, 255, 70))
            band.putalpha(ImageChops.multiply(band.getchannel("A"), sprite.getchannel("A")))
            _paste(out, band, x, y)

        if role == "cta" and anim == "glow-ring":
            pr = _clamp((t - (start + 0.6)) / 1.2)
            if 0 < pr < 1:
                r = 60 + 60 * pr
                cx, cy = el["x"] + el["cta_center"][0], el["y"] + el["cta_center"][1]
                ring = Image.new("RGBA", (int(2 * r) + 12, int(2 * r) + 12), (0, 0, 0, 0))
                ImageDraw.Draw(ring).ellipse([6, 6, 2 * r + 6, 2 * r + 6], outline=(*accent, int(180 * (1 - pr))), width=6)
                _paste(out, ring, cx - r - 6, cy - r - 6)

    if anim == "scan" and 0.6 <= t <= 2.2:
        sy = int(H * (0.04 + 0.9 * _clamp((t - 0.6) / 1.6)))
        bar = Image.new("RGBA", (W, 4), (*accent, 220))
        _paste(out, bar, 0, sy)
    return out.convert("RGB")


def render_still(brief: dict, proposal: dict, style: dict, size_name: str, out_path: Path) -> Path:
    scene = prepare(brief, proposal, style, size_name)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    compose(scene, DURATION).save(out_path, "PNG")
    return out_path


def render_reel(brief: dict, proposal: dict, style: dict, out_path: Path, still_path: Path | None = None,
                fps: int = FPS) -> Path:
    """Write a 9:16 MP4 with one-shot motion. Also writes the resting frame to still_path for grading."""
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg is not installed; cannot encode the reel")
    scene = prepare(brief, proposal, style, "reel")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    frames = int(DURATION * fps)
    with tempfile.TemporaryDirectory() as tmp:
        for n in range(frames):
            compose(scene, n / fps).save(Path(tmp) / f"f{n:04d}.png")
        if still_path is not None:
            still_path.parent.mkdir(parents=True, exist_ok=True)
            compose(scene, DURATION).save(still_path, "PNG")
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", str(Path(tmp) / "f%04d.png"),
             "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out_path)],
            check=True,
        )
    return out_path
