import json
from datetime import datetime

from PIL import Image

from osrads import colors
from osrads.context import TZ, build_brief
from osrads.templates import render_dark

NOW = datetime(2026, 12, 12, 12, 0, tzinfo=TZ)


def test_dark_template_renders_instagram_size(tmp_path):
    logo = tmp_path / "logo.png"
    Image.new("RGBA", (10, 10)).save(logo)
    config = {
        "company": {"name": "One Square Roof", "logo_path": str(logo)},
        "product": "Roofing", "audience": "Homeowners", "cta": "Get Your Free Estimate",
        "link": "https://onesquareroof.com", "approved_offer_facts": ["Free estimate"],
        "colors": {"brand": "#1F4E79", "background": "#FFFFFF", "accent": "#E8A84F"},
        "location": {"country": "US", "state": "NC", "city": "Charlotte", "hemisphere": "northern"},
        "pain_points": [{"id": "pp-storm-damage", "text": "Storm damage", "angles": ["roof-leaks"]}],
        "proof_line": "15 years of roofing experience",
    }
    pp = config["pain_points"][0]
    brief = build_brief(config, pp, "roof-leaks", tmp_path / "cache", tmp_path / "h.jsonl", NOW)
    brief["proof"] = config["proof_line"]
    proposal = {
        "pain_point_id": "pp-storm-damage", "angle": "roof-leaks",
        "headline": "Leaking after the storm?", "punchline": "Get a free estimate today.",
        "pain_points": ["Drips after every rain", "Repairs that keep getting pushed back"],
        "cta_text": config["cta"], "facts_used": ["Free estimate"],
    }
    palette = colors.palette("#1F4E79", "#FFFFFF")
    palette["accent"] = "#E8A84F"
    out = render_dark(brief, proposal, palette, tmp_path / "ad.png")
    with Image.open(out) as img:
        assert img.size == (1080, 1080)
