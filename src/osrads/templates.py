"""Named layouts. Each takes the same inputs and writes a PNG, so the generator can choose one."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

from osrads.colors import hex_to_rgb
from osrads.render import LayoutError, _font, _wrap

SIZE = (1080, 1080)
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
    for head_size, sub_size in [(92, 56), (84, 52), (76, 48), (68, 44)]:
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
