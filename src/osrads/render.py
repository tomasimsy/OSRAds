"""Template renderer: Pillow, fully offline. Draws one Instagram-size PNG per proposal."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from osrads.colors import hex_to_rgb

MARGIN = 80
SIZES = {"square": (1080, 1080), "portrait": (1080, 1350)}


class LayoutError(Exception):
    pass


def _font(path: str | None, size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    if path and Path(path).exists():
        return ImageFont.truetype(path, size)
    return ImageFont.load_default(size=size)  # bundled fallback; set brand/font.ttf for the real brand font


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, max_width: int) -> list[str]:
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if draw.textlength(trial, font=font) <= max_width:
            line = trial
        else:
            if line:
                lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def _block_height(lines: list[str], font, spacing: int) -> int:
    return len(lines) * (font.size + spacing) if lines else 0


def render_post(brief: dict, proposal: dict, colors: dict, out_path: Path, size: str = "square", font_path: str | None = None) -> Path:
    width, height = SIZES[size]
    canvas = Image.new("RGB", (width, height), hex_to_rgb(colors["background"]))
    draw = ImageDraw.Draw(canvas)
    body_rgb = hex_to_rgb(colors["body_text"])
    brand_rgb = hex_to_rgb(colors["brand"])
    accent_rgb = hex_to_rgb(colors["accent"])
    text_width = width - 2 * MARGIN

    # Top band in the brand color, with the logo and company name.
    band_h = 200
    draw.rectangle([0, 0, width, band_h], fill=brand_rgb)
    logo_path = Path(brief["company"]["logo_path"])
    if logo_path.exists():
        logo = Image.open(logo_path).convert("RGBA")
        logo.thumbnail((220, 130))
        canvas.paste(logo, (MARGIN, (band_h - logo.height) // 2), logo)
    name_font = _font(font_path, 44)
    draw.text((width - MARGIN, band_h // 2), brief["company"]["name"], font=name_font,
              fill=hex_to_rgb(colors["button_text"]), anchor="rm")

    y = band_h + 70
    headline_font = _font(font_path, 84)
    lines = _wrap(draw, proposal["headline"], headline_font, text_width)
    for line in lines:
        draw.text((MARGIN, y), line, font=headline_font, fill=body_rgb)
        y += headline_font.size + 10
    y += 30

    punch_font = _font(font_path, 40)
    for line in _wrap(draw, proposal["punchline"], punch_font, text_width):
        draw.text((MARGIN, y), line, font=punch_font, fill=accent_rgb)
        y += punch_font.size + 8
    y += 50

    bullet_font = _font(font_path, 36)
    for point in proposal["pain_points"]:
        wrapped = _wrap(draw, point, bullet_font, text_width - 50)
        draw.ellipse([MARGIN, y + 12, MARGIN + 16, y + 28], fill=accent_rgb)
        for i, line in enumerate(wrapped):
            draw.text((MARGIN + 50, y + i * (bullet_font.size + 6)), line, font=bullet_font, fill=body_rgb)
        y += len(wrapped) * (bullet_font.size + 6) + 22

    # Button and link sit at the bottom, inside the safe margin.
    cta_font = _font(font_path, 48)
    link_font = _font(font_path, 28)
    btn_w, btn_h = min(text_width, 620), 110
    btn_top = height - MARGIN - btn_h - 60
    if y > btn_top - 20:
        raise LayoutError(f"text overflows: content ends at {y}, button starts at {btn_top}")
    draw.rounded_rectangle([MARGIN, btn_top, MARGIN + btn_w, btn_top + btn_h], radius=24, fill=brand_rgb)
    draw.text((MARGIN + btn_w // 2, btn_top + btn_h // 2), proposal["cta_text"], font=cta_font,
              fill=hex_to_rgb(colors["button_text"]), anchor="mm")
    draw.text((MARGIN, height - MARGIN), brief["link"], font=link_font, fill=body_rgb, anchor="lb")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, "PNG")
    return out_path
