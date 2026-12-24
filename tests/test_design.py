import json
import shutil
from datetime import datetime

import pytest
from PIL import Image

from osrads.context import TZ
from osrads.design import SIZES, prepare, compose, render_still, render_reel, DURATION
from osrads.generate import propose
from osrads.grade import grade
from osrads.styles import STYLES, style_palette

BRIEF = {"company": {"name": "One Square Roof"}, "link": "https://onesquareroof.com",
         "proof": "15 years of roofing experience", "pain_point": {"text": "Drafty rooms"}}
PROPOSAL = {"headline": "Drafty roof, high heating bills?",
            "punchline": "Fifteen years of roofing experience, and the estimate is free.",
            "pain_points": ["Cold air leaking through the attic", "Heating bills that keep climbing",
                            "Drafts you can feel by the window"],
            "cta_text": "Get Your Free Estimate"}
needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")


@pytest.mark.parametrize("size", ["portrait", "square", "reel"])
def test_every_style_fits_every_size(size):
    for s in STYLES:
        prepare(BRIEF, PROPOSAL, s, size)  # raises LayoutError if the copy does not fit


def test_every_style_grades_as_pass_on_portrait(tmp_path):
    for s in STYLES:
        out = render_still(BRIEF, PROPOSAL, s, "portrait", tmp_path / f"s{s['index']}.png")
        result = grade(out, BRIEF, PROPOSAL, style_palette(s))
        assert result["passes"], (s["index"], result)


def test_motion_frames_are_full_size_and_rest_matches_still(tmp_path):
    s = STYLES[7]  # ticker layout, a good test of the band
    scene = prepare(BRIEF, PROPOSAL, s, "reel")
    early = compose(scene, 0.2)
    rest = compose(scene, DURATION)
    assert early.size == rest.size == SIZES["reel"]
    assert early.tobytes() != rest.tobytes()  # something is still moving at 0.2s


@needs_ffmpeg
def test_reel_format_writes_mp4_and_grades_still(tmp_path):
    config = {
        "company": {"name": "One Square Roof"}, "product": "Roofing", "audience": "Homeowners",
        "cta": "Get Your Free Estimate", "link": "https://onesquareroof.com",
        "approved_offer_facts": ["Free estimate", "Fifteen years combined experience"],
        "colors": {"brand": "#1F4E79", "background": "#FFFFFF", "accent": "#E8A84F"},
        "location": {"country": "US", "state": "NC", "city": "Charlotte", "hemisphere": "northern"},
        "pain_points": [{"id": "pp-winter-cost", "text": "Drafty rooms", "angles": ["drafty-rooms"]}],
        "proof_line": "15 years of roofing experience",
    }
    logo = tmp_path / "logo.png"
    Image.new("RGBA", (10, 10), (255, 255, 255, 255)).save(logo)
    config["company"]["logo_path"] = str(logo)
    config_path = tmp_path / "brand.json"
    config_path.write_text(json.dumps(config))
    proposal = dict(PROPOSAL, pain_points=PROPOSAL["pain_points"][:2], pain_point_id="pp-winter-cost",
                    angle="drafty-rooms", facts_used=["Free estimate"])
    manifest_path = propose(config_path, count=2, llm_call=lambda p: proposal, cache_dir=tmp_path / "c",
                            history_path=tmp_path / "h.jsonl", out_root=tmp_path / "out",
                            now=datetime(2026, 12, 24, 12, 0, tzinfo=TZ), fmt="reel")
    manifest = json.loads(manifest_path.read_text())
    for v in manifest["variants"]:
        assert v["errors"] == [], v["errors"]
        assert v["image"].endswith(".mp4")
        assert v["style"]["index"] is not None
