"""Named layouts. Each takes the same inputs and writes a PNG, so the generator can choose one."""
from __future__ import annotations

import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from osrads.colors import hex_to_rgb
from osrads.render import LayoutError, _font, _wrap

SIZE = (1080, 1080)
DISPLAY_FONT = Path(__file__).resolve().parents[2] / "brand" / "fonts" / "BigShoulders-Bold.ttf"
LAYOUTS = json.loads((Path(__file__).resolve().parents[2] / "config" / "layouts.json").read_text())["templates"]
MARGIN = 84
WHITE = (255, 255, 255)
SOFT = (214, 226, 238)


def _shade(rgb: tuple[int, int, int], factor: float) -> tuple[int, int, int]:
    return tuple(round(c * factor) for c in rgb)


def render_dark(brief: dict, proposal: dict, colors: dict, out_path: Path, font_path: str | None = None) -> Path:
    """Dark brand gradient, large white headline, amber accent and CTA, roof-line graphic."""
    W, H = SIZE
    top = hex_to_rgb(colors["brand"])
    bottom = _shade(top, 0.4)
    amber = hex_to_rgb(colors["accent"])
    ink = _shade(top, 0.25)

    img = Image.new("RGB", (W, H), bottom)
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / (H - 1)
        d.line([(0, y), (W, y)], fill=tuple(round(top[i] * (1 - t) + bottom[i] * t) for i in range(3)))

    # Roof-line graphic on the right: layered translucent triangles.
    layers = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layers)
    ld.polygon([(520, 170), (1080, 560), (1080, 330)], fill=(255, 255, 255, 28))
    ld.polygon([(600, 200), (1080, 520), (1080, 420)], fill=(*amber, 70))
    ld.polygon([(700, 250), (1080, 470), (1080, 455)], fill=(*amber, 150))
    img = Image.alpha_composite(img.convert("RGBA"), layers).convert("RGB")
    d = ImageDraw.Draw(img)

    text_w = W - 2 * MARGIN
    d.text((MARGIN, 96), brief["company"]["name"].upper(), font=_font(font_path, 40), fill=WHITE)
    d.line([(MARGIN, 150), (MARGIN + 180, 150)], fill=amber, width=5)

    btn_top = H - 280
    bullets = proposal["pain_points"]

    def layout(head_size: int, sub_size: int) -> tuple[list[str], list[str], int]:
        hf, sf = _font(font_path, head_size), _font(font_path, sub_size)
        head_lines = _wrap(d, proposal["headline"], hf, text_w - 120)
        sub_lines = _wrap(d, proposal["punchline"], sf, text_w)
        end = 290 + len(head_lines) * (head_size + 12) + 22 + len(sub_lines) * (sub_size + 10) + 26 + len(bullets) * 56
        return head_lines, sub_lines, end

    # Shrink the headline and punchline until everything fits above the button.
    for head_size, sub_size in [(h, 56 if h > 84 else 48) for h in LAYOUTS["dark"]["headline_sizes"]]:
        head_lines, sub_lines, end = layout(head_size, sub_size)
        if end <= btn_top - 30:
            break
    else:
        raise LayoutError(f"text overflows even at smallest size: content ends at {end}, button starts at {btn_top}")

    y = 290
    head_font = _font(font_path, head_size)
    for line in head_lines:
        d.text((MARGIN, y), line, font=head_font, fill=WHITE)
        y += head_size + 12
    y += 22
    sub_font = _font(font_path, sub_size)
    for line in sub_lines:
        d.text((MARGIN, y), line, font=sub_font, fill=amber)
        y += sub_size + 10
    y += 26
    bullet_font = _font(font_path, 36)
    for point in bullets:
        d.ellipse([MARGIN, y + 14, MARGIN + 18, y + 32], fill=amber)
        d.text((MARGIN + 46, y), point, font=bullet_font, fill=SOFT)
        y += 56

    # CTA button, fixed to the lower area; fail if the text runs into it.
    btn_w, btn_h = 600, 112
    d.rounded_rectangle([MARGIN, btn_top, MARGIN + btn_w, btn_top + btn_h], radius=28, fill=amber)
    d.text((MARGIN + btn_w // 2, btn_top + btn_h // 2), proposal["cta_text"],
           font=_font(font_path, 46), fill=ink, anchor="mm")

    d.text((MARGIN, H - 114), brief["link"].replace("https://", "").rstrip("/"), font=_font(font_path, 34), fill=WHITE)
    if brief.get("proof"):
        d.text((W - MARGIN, H - 114), brief["proof"], font=_font(font_path, 30), fill=SOFT, anchor="ra")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, "PNG")
    return out_path


TEMPLATES = {"dark": render_dark}


def render_light(brief: dict, proposal: dict, colors: dict, out_path: Path, font_path: str | None = None) -> Path:
    """Warm off-white page, bold brand-color roof icon, pain points as cards, full-width CTA bar."""
    W, H = SIZE
    brand = hex_to_rgb(colors["brand"])
    amber = hex_to_rgb(colors["accent"])
    paper = (247, 244, 239)
    ink = _shade(brand, 0.35)
    img = Image.new("RGB", (W, H), paper)
    d = ImageDraw.Draw(img)

    # Roof icon: a stacked-triangle mark in the top-left, with a small amber sun-dot.
    d.polygon([(MARGIN, 210), (MARGIN + 150, 90), (MARGIN + 300, 210)], fill=brand)
    d.polygon([(MARGIN + 40, 210), (MARGIN + 150, 130), (MARGIN + 260, 210)], fill=paper)
    cx, cy = MARGIN + 236, 92
    d.ellipse([cx - 52, cy - 52, cx + 52, cy + 52], fill=(246, 225, 180))  # soft halo
    d.ellipse([cx - 36, cy - 36, cx + 36, cy + 36], fill=amber, outline=(255, 255, 255), width=5)  # coin
    d.text((MARGIN + 340, 104), brief["company"]["name"], font=_font(font_path, 46), fill=ink)

    text_w = W - 2 * MARGIN
    bullets = proposal["pain_points"]
    cta_bar_top = H - 210

    def layout(head_size: int, sub_size: int):
        hf, sf = _font(font_path, head_size), _font(font_path, sub_size)
        head_lines = _wrap(d, proposal["headline"], hf, text_w)
        sub_lines = _wrap(d, proposal["punchline"], sf, text_w)
        card_h = 92
        end = 280 + len(head_lines) * (head_size + 10) + 24 + len(sub_lines) * (sub_size + 8) + 30 + len(bullets) * (card_h + 18)
        return head_lines, sub_lines, end, card_h

    for head_size, sub_size in [(h, 46 if h > 96 else 40) for h in LAYOUTS["light"]["headline_sizes"]]:
        head_lines, sub_lines, end, card_h = layout(head_size, sub_size)
        if end <= cta_bar_top - 30:
            break
    else:
        raise LayoutError(f"text overflows even at smallest size: content ends at {end}, CTA bar starts at {cta_bar_top}")

    y = 280
    for line in head_lines:
        d.text((MARGIN, y), line, font=_font(font_path, head_size), fill=ink)
        y += head_size + 10
    d.rectangle([MARGIN, y + 6, MARGIN + 140, y + 16], fill=amber)  # amber underline under the headline
    y += 40
    for line in sub_lines:
        d.text((MARGIN, y), line, font=_font(font_path, sub_size), fill=brand)
        y += sub_size + 8
    y += 30

    card_font = _font(font_path, 34)
    for point in bullets:
        d.rounded_rectangle([MARGIN, y, W - MARGIN, y + card_h], radius=20, fill=(255, 255, 255), outline=(225, 219, 210), width=2)
        d.ellipse([MARGIN + 26, y + card_h // 2 - 16, MARGIN + 58, y + card_h // 2 + 16], fill=amber)
        d.text((MARGIN + 90, y + card_h // 2), point, font=card_font, fill=ink, anchor="lm")
        y += card_h + 18

    # Full-width CTA bar with the link underneath.
    d.rectangle([0, cta_bar_top, W, H], fill=brand)
    d.text((W // 2, cta_bar_top + 60), proposal["cta_text"], font=_font(font_path, 52), fill=(255, 255, 255), anchor="mm")
    d.text((W // 2, cta_bar_top + 128), brief["link"].replace("https://", "").rstrip("/"), font=_font(font_path, 32), fill=SOFT, anchor="mm")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, "PNG")
    return out_path


TEMPLATES["light"] = render_light


def render_bold(brief: dict, proposal: dict, colors: dict, out_path: Path, font_path: str | None = None) -> Path:
    """Oversized headline dominates; dark brand background; all other info kept but quieter."""
    W, H = SIZE
    top = hex_to_rgb(colors["brand"])
    bottom = _shade(top, 0.22)
    gold = hex_to_rgb(colors["accent"])
    img = Image.new("RGB", (W, H), bottom)
    d = ImageDraw.Draw(img)
    for y in range(H):
        t = y / (H - 1)
        d.line([(0, y), (W, y)], fill=tuple(round(top[i] * (1 - t) + bottom[i] * t) for i in range(3)))
    text_w = W - 2 * MARGIN

    # Logo spot top-left (uses the logo file if present), company name beside it.
    logo_path = Path(brief["company"]["logo_path"])
    if logo_path.exists():
        logo = Image.open(logo_path).convert("RGBA")
        logo.thumbnail((180, 110))
        img.paste(logo, (MARGIN, 70), logo)
    d.text((MARGIN + (200 if logo_path.exists() else 0), 100), brief["company"]["name"].upper(),
           font=_font(font_path, 38), fill=(255, 255, 255))

    # Headline: largest size where the whole stack (headline, punchline, pain points) fits above the CTA.
    pill_top = H - 250
    sub_font, bullet_font = _font(font_path, 40), _font(font_path, 32)
    sub_lines = _wrap(d, proposal["punchline"], sub_font, text_w)

    display = DISPLAY_FONT if DISPLAY_FONT.exists() else None
    headline_text = proposal["headline"].upper() if display else proposal["headline"]

    def head_font(size: int):
        return ImageFont.truetype(str(display), size) if display else _font(font_path, size)

    def stack_end(size: int) -> tuple[list[str], int]:
        head_lines = _wrap(d, headline_text, head_font(size), text_w)
        end = 250 + len(head_lines) * round(size * 0.92) + 36 + len(sub_lines) * 52 + 24 + len(proposal["pain_points"]) * 48
        return head_lines, end

    sizes = LAYOUTS["bold"]["headline_sizes"]
    for head_size in LAYOUTS["bold"]["headline_sizes"] if display else sizes:
        head_lines, end = stack_end(head_size)
        if len(head_lines) <= 3 and end <= pill_top - 30:
            break
    else:
        raise LayoutError(f"headline stack does not fit: content ends at {end}, CTA starts at {pill_top}")
    y = 250
    for i, line in enumerate(head_lines):
        last = i == len(head_lines) - 1
        d.text((MARGIN, y), line, font=head_font(head_size), fill=gold if last else (255, 255, 255))
        y += round(head_size * 0.92)

    # Punchline and pain points, smaller and lighter.
    y += 36
    for line in sub_lines:
        d.text((MARGIN, y), line, font=sub_font, fill=(225, 234, 243))
        y += 52
    y += 24
    for point in proposal["pain_points"]:
        d.ellipse([MARGIN, y + 13, MARGIN + 14, y + 27], fill=gold)
        d.text((MARGIN + 36, y), point, font=bullet_font, fill=(225, 234, 243))
        y += 48

    # CTA pill and footer; fail if the content runs into them.
    pill_w, pill_h = 560, 96
    d.rounded_rectangle([MARGIN, pill_top, MARGIN + pill_w, pill_top + pill_h], radius=48, fill=gold)
    d.text((MARGIN + pill_w // 2, pill_top + pill_h // 2), proposal["cta_text"],
           font=_font(font_path, 40), fill=_shade(top, 0.25), anchor="mm")
    d.text((MARGIN, H - 110), brief["link"].replace("https://", "").rstrip("/"), font=_font(font_path, 32), fill=(255, 255, 255))
    if brief.get("proof"):
        d.text((W - MARGIN, H - 110), brief["proof"], font=_font(font_path, 28), fill=(225, 234, 243), anchor="ra")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, "PNG")
    return out_path


TEMPLATES["bold"] = render_bold
