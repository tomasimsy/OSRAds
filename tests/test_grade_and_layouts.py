import json
from datetime import datetime
from pathlib import Path

from PIL import Image

from osrads import colors
from osrads.generate import choose_templates, propose
from osrads.grade import PASS_SCORE, grade, whitespace_ratio
from osrads.context import TZ, build_brief
from osrads.templates import TEMPLATES, render_bold, render_dark, render_light

NOW = datetime(2026, 12, 12, 12, 0, tzinfo=TZ)


def make_config(tmp_path):
    logo = tmp_path / "logo.png"
    Image.new("RGBA", (10, 10), (255, 255, 255, 255)).save(logo)
    return {
        "company": {"name": "One Square Roof", "logo_path": str(logo)},
        "product": "Roofing", "audience": "Homeowners", "cta": "Get Your Free Estimate",
        "link": "https://onesquareroof.com", "approved_offer_facts": ["Free estimate", "Fifteen years combined experience"],
        "colors": {"brand": "#1F4E79", "background": "#FFFFFF", "accent": "#E8A84F"},
        "location": {"country": "US", "state": "NC", "city": "Charlotte", "hemisphere": "northern"},
        "pain_points": [{"id": "pp-storm-damage", "text": "Storm damage", "angles": ["roof-leaks"]}],
        "proof_line": "15 years of roofing experience",
    }


def sample(config):
    return {
        "pain_point_id": "pp-storm-damage", "angle": "roof-leaks",
        "headline": "Leaking after the storm? Get a free estimate",
        "punchline": "Fifteen years of roofing experience, and the estimate is free.",
        "pain_points": ["Drips that show up after every rain", "Repairs that keep getting pushed back"],
        "cta_text": config["cta"], "facts_used": ["Free estimate"],
    }


def test_short_headline_prefers_bold_long_prefers_light():
    short = {"headline": "Leaking? Get a free estimate"}
    long = {"headline": "Leaking after the big storm last week? Get a free roof estimate from a local crew today"}
    assert choose_templates(short)[0] == "bold"
    assert choose_templates(long)[0] == "light"


def test_every_template_renders_and_grades_above_pass(tmp_path):
    config = make_config(tmp_path)
    brief = build_brief(config, config["pain_points"][0], "roof-leaks", tmp_path / "c", tmp_path / "h.jsonl", NOW)
    brief["proof"] = config["proof_line"]
    proposal = sample(config)
    palette = colors.palette("#1F4E79", "#FFFFFF")
    palette["accent"] = "#E8A84F"
    for name, fn in [("bold", render_bold), ("light", render_light), ("dark", render_dark)]:
        out = fn(brief, proposal, palette, tmp_path / f"{name}.png")
        result = grade(out, brief, proposal, palette)
        assert result["passes"], (name, result)
        assert result["parts"]["required_info"] == 100


def test_whitespace_ratio_is_between_zero_and_one(tmp_path):
    flat = tmp_path / "flat.png"
    Image.new("RGB", (1080, 1080), (255, 255, 255)).save(flat)
    assert whitespace_ratio(flat) == 1.0


def test_propose_auto_picks_passing_layout_and_records_scores(tmp_path):
    config = make_config(tmp_path)
    config_path = tmp_path / "brand.json"
    config_path.write_text(json.dumps(config))
    proposal = sample(config)
    manifest_path = propose(config_path, count=2, llm_call=lambda p: proposal, cache_dir=tmp_path / "c", template="auto",
                            history_path=tmp_path / "h.jsonl", out_root=tmp_path / "out", now=NOW)
    manifest = json.loads(manifest_path.read_text())
    assert manifest["pass_score"] == PASS_SCORE
    proposed = [v for v in manifest["variants"] if v["status"] == "proposed"]
    assert proposed, manifest
    for v in proposed:
        assert v["template"] in TEMPLATES
        assert v["score"] >= PASS_SCORE
        assert v["review"] if "review" in v else True


def test_review_is_recorded_when_requested(tmp_path):
    config = make_config(tmp_path)
    config_path = tmp_path / "brand.json"
    config_path.write_text(json.dumps(config))
    proposal = sample(config)
    manifest_path = propose(config_path, count=2, llm_call=lambda p: proposal, cache_dir=tmp_path / "c", template="auto",
                            history_path=tmp_path / "h.jsonl", out_root=tmp_path / "out", now=NOW,
                            review=True, review_call=lambda path: {"ok": True, "notes": "clear headline"})
    manifest = json.loads(manifest_path.read_text())
    for v in manifest["variants"]:
        if v["status"] == "proposed":
            assert v["review"] == {"ok": True, "notes": "clear headline"}
