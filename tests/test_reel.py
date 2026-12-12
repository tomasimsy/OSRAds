import json
import shutil
from datetime import datetime

import pytest
from PIL import Image

from osrads.context import TZ
from osrads.generate import propose

NOW = datetime(2026, 12, 12, 12, 0, tzinfo=TZ)
needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")


def make_config(tmp_path):
    logo = tmp_path / "logo.png"
    Image.new("RGBA", (10, 10), (255, 255, 255, 255)).save(logo)
    return {
        "company": {"name": "One Square Roof", "logo_path": str(logo)},
        "product": "Roofing", "audience": "Homeowners", "cta": "Get Your Free Estimate",
        "link": "https://onesquareroof.com",
        "approved_offer_facts": ["Free estimate", "Fifteen years combined experience"],
        "colors": {"brand": "#1F4E79", "background": "#FFFFFF", "accent": "#E8A84F"},
        "location": {"country": "US", "state": "NC", "city": "Charlotte", "hemisphere": "northern"},
        "pain_points": [{"id": "pp-storm-damage", "text": "Storm damage", "angles": ["roof-leaks"]}],
        "proof_line": "15 years of roofing experience",
    }


@needs_ffmpeg
def test_reel_format_writes_mp4_and_grades_still(tmp_path):
    config = make_config(tmp_path)
    config_path = tmp_path / "brand.json"
    config_path.write_text(json.dumps(config))
    proposal = {
        "pain_point_id": "pp-storm-damage", "angle": "roof-leaks",
        "headline": "Leaking after the storm? Get a free estimate",
        "punchline": "Fifteen years of roofing experience, and the estimate is free.",
        "pain_points": ["Drips that show up after every rain", "Repairs that keep getting pushed back"],
        "cta_text": config["cta"], "facts_used": ["Free estimate"],
    }
    manifest_path = propose(config_path, count=2, llm_call=lambda p: proposal, cache_dir=tmp_path / "c",
                            history_path=tmp_path / "h.jsonl", out_root=tmp_path / "out", now=NOW, fmt="reel")
    manifest = json.loads(manifest_path.read_text())
    proposed = [v for v in manifest["variants"] if v["status"] in ("proposed", "needs_review")]
    assert proposed, manifest
    for v in proposed:
        assert v["template"] == "reel"
        assert v["image"].endswith(".mp4")
        assert (tmp_path / "out" / manifest["date"] / f"variant-{v['index']}-reel.mp4").exists()
        assert v["score"] is not None
