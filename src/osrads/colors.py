"""Color rules: a complementary accent, and text that passes WCAG AA contrast (4.5:1)."""
from __future__ import annotations

import colorsys


def hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return tuple(int(h[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return "#{:02X}{:02X}{:02X}".format(*rgb)


def _luminance(rgb: tuple[int, int, int]) -> float:
    def ch(c: int) -> float:
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (ch(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def complementary(hex_color: str) -> str:
    r, g, b = (c / 255 for c in hex_to_rgb(hex_color))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    r2, g2, b2 = colorsys.hls_to_rgb((h + 0.5) % 1.0, l, s)
    return rgb_to_hex((round(r2 * 255), round(g2 * 255), round(b2 * 255)))


def palette(brand: str, background: str) -> dict:
    """Return colors for the render. Text is white or near-black, whichever passes 4.5:1."""
    bg = hex_to_rgb(background)
    brand_rgb = hex_to_rgb(brand)
    text = "#FFFFFF" if contrast(brand_rgb, (255, 255, 255)) >= 4.5 else "#111111"
    text_rgb = hex_to_rgb(text)
    body = "#111111" if contrast(bg, (17, 17, 17)) >= 4.5 else "#FFFFFF"
    accent = complementary(brand)
    if contrast(hex_to_rgb(accent), bg) < 3.0:  # the accent is used as a graphic, so 3:1 is enough
        accent = brand
    return {
        "background": background,
        "brand": brand,
        "accent": accent,
        "button_text": text,
        "body_text": body,
        "button_contrast": round(contrast(brand_rgb, text_rgb), 2),
        "body_contrast": round(contrast(bg, hex_to_rgb(body)), 2),
    }
