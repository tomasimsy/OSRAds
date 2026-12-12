import json
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from PIL import Image

from osrads import colors
from osrads.context import TZ, build_brief, build_candidates, season_for
from osrads.generate import approve, propose
from osrads.holidays import holidays_near, us_federal_holidays
from osrads.history import append_approved, last_used, read_history
from osrads.llm import build_prompt
from osrads.render import render_post
from osrads.validate import validate_proposal

NOW = datetime(2026, 12, 12, 11, 30, tzinfo=TZ)

CONFIG = {
    "company": {"name": "Test Co", "logo_path": "LOGO"},
    "product": "Roof repair",
    "audience": "Homeowners",
    "cta": "Get a Free Quote",
    "link": "https://example.com",
    "approved_offer_facts": ["Free inspections", "Same-week repairs"],
    "colors": {"brand": "#1F4E79", "background": "#FFFFFF"},
    "location": {"country": "US", "state": "NC", "city": "Charlotte", "zip": "28269", "hemisphere": "northern"},
    "pain_points": [
        {"id": "pp-storm-damage", "text": "Storm damage", "angles": ["rain-delays", "after-the-storm"]},
        {"id": "pp-winter-cost", "text": "Drafts", "angles": ["cold-snap", "winter-prep"]},
        {"id": "pp-slow-quotes", "text": "Slow quotes", "angles": ["no-wait", "first-call"]},
    ],
    "holiday_window_days": 14,
}


def write_cache(cache_dir, fetched_at=NOW, storm=False):
    cache_dir.mkdir(parents=True, exist_ok=True)
    (cache_dir / "weather.json").write_text(json.dumps({
        "fetched_at": fetched_at.isoformat(),
        "current": {"observed_at": "x", "description": "Clear", "temp_f": 46},
        "past_7_days": [{"date": "2026-12-11", "high_f": 56, "low_f": 39, "precip_mm": 0}],
        "forecast_14_periods": [{"start": "x", "name": "Monday", "temp_f": 68, "short": "Rain", "precip_pct": 100}],
    }))
    (cache_dir / "alerts.json").write_text(json.dumps({
        "fetched_at": fetched_at.isoformat(), "active_alerts": [],
        "storm_flag": {"flagged": storm, "reason": "forecast: Monday Thunderstorms"} if storm else {"flagged": False},
    }))


def make_logo(path):
    Image.new("RGBA", (200, 100), (255, 255, 255, 255)).save(path)


def fake_llm_factory(pp_id, angle):
    def call(prompt):
        return {
            "pain_point_id": pp_id, "angle": angle,
            "headline": f"Fix it before the next storm {pp_id}",
            "punchline": "Free inspections, no waiting.",
            "pain_points": ["Leaks after rain", "Wasted weekends"],
            "cta_text": "Get a Free Quote", "facts_used": ["Free inspections"],
        }
    return call


def test_season_flips_in_southern_hemisphere():
    assert season_for(date(2026, 12, 12)) == "winter"
    assert season_for(date(2026, 12, 12), "southern") == "summer"


def test_holidays_computed_correctly():
    holidays = dict(us_federal_holidays(2026))
    assert holidays["Thanksgiving"] == date(2026, 11, 26)
    assert holidays["Memorial Day"] == date(2026, 5, 25)
    near = holidays_near(date(2026, 12, 20), 14)
    assert any(h["name"] == "Christmas Day" for h in near)


def test_stale_weather_is_skipped(tmp_path):
    write_cache(tmp_path, fetched_at=NOW - timedelta(days=2))
    brief = build_brief(CONFIG, CONFIG["pain_points"][0], "rain-delays", tmp_path, tmp_path / "h.jsonl", NOW)
    assert brief["context"]["weather"] is None


def test_fresh_weather_is_included(tmp_path):
    write_cache(tmp_path)
    brief = build_brief(CONFIG, CONFIG["pain_points"][0], "rain-delays", tmp_path, tmp_path / "h.jsonl", NOW)
    assert brief["context"]["weather"]["current"]["temp_f"] == 46
    assert brief["context"]["season"] == "winter"


def test_rotation_avoids_recent_pain_points(tmp_path):
    history = tmp_path / "posts.jsonl"
    append_approved(history, {"date": "2026-12-11", "pain_point_id": "pp-storm-damage", "angle": "rain-delays", "headline": "x"})
    picks = build_candidates(CONFIG, history, date(2026, 12, 12), 2, None)
    ids = [pp["id"] for pp, _ in picks]
    assert "pp-storm-damage" not in ids[:1]
    assert len(set(ids)) == 2


def test_storm_flag_prefers_storm_pain_point(tmp_path):
    weather = {"storm_flag": {"flagged": True}}
    picks = build_candidates(CONFIG, tmp_path / "none.jsonl", date(2026, 12, 12), 1, weather)
    assert picks[0][0]["id"] == "pp-storm-damage"


def test_validator_blocks_invented_numbers_and_repeats(tmp_path):
    write_cache(tmp_path)
    brief = build_brief(CONFIG, CONFIG["pain_points"][0], "rain-delays", tmp_path, tmp_path / "h.jsonl", NOW)
    bad = fake_llm_factory("pp-storm-damage", "rain-delays")("")
    bad["punchline"] = "Save 50% today"
    errors = validate_proposal(bad, brief, [])
    assert any("numbers" in e for e in errors)

    good = fake_llm_factory("pp-storm-damage", "rain-delays")("")
    assert validate_proposal(good, brief, []) == []
    repeat = validate_proposal(good, brief, [good["headline"]])
    assert any("too similar" in e for e in repeat)


def test_validator_rejects_wrong_pain_point(tmp_path):
    write_cache(tmp_path)
    brief = build_brief(CONFIG, CONFIG["pain_points"][1], "cold-snap", tmp_path, tmp_path / "h.jsonl", NOW)
    proposal = fake_llm_factory("pp-storm-damage", "rain-delays")("")
    assert any("pain_point_id" in e for e in validate_proposal(proposal, brief, []))


def test_contrast_rules():
    palette = colors.palette("#1F4E79", "#FFFFFF")
    assert palette["button_contrast"] >= 4.5
    assert palette["body_contrast"] >= 4.5


def test_render_creates_instagram_size_png(tmp_path):
    write_cache(tmp_path / "cache")
    logo = tmp_path / "logo.png"
    make_logo(logo)
    config = {**CONFIG, "company": {"name": "Test Co", "logo_path": str(logo)}}
    brief = build_brief(config, CONFIG["pain_points"][0], "rain-delays", tmp_path / "cache", tmp_path / "h.jsonl", NOW)
    proposal = fake_llm_factory("pp-storm-damage", "rain-delays")("")
    out = render_post(brief, proposal, colors.palette("#1F4E79", "#FFFFFF"), tmp_path / "p.png")
    with Image.open(out) as img:
        assert img.size == (1080, 1080)


def test_propose_then_approve_end_to_end(tmp_path):
    write_cache(tmp_path / "cache")
    logo = tmp_path / "logo.png"
    make_logo(logo)
    config = {**CONFIG, "company": {"name": "Test Co", "logo_path": str(logo)}}
    config_path = tmp_path / "brand.json"
    config_path.write_text(json.dumps(config))

    def llm_call(prompt):
        # Mock: answer for whichever pain point the brief in this prompt names.
        brief = json.loads(prompt.split("BRIEF:\n", 1)[1])
        return fake_llm_factory(brief["pain_point"]["id"], brief["angle"])(prompt)

    history = tmp_path / "history" / "posts.jsonl"
    manifest_path = propose(config_path, count=3, llm_call=llm_call, cache_dir=tmp_path / "cache", template="standard",
                            history_path=history, out_root=tmp_path / "output", now=NOW)
    manifest = json.loads(manifest_path.read_text())
    proposed = [v for v in manifest["variants"] if v["status"] == "proposed"]
    assert len(proposed) == 3
    assert len({v["pain_point_id"] for v in proposed}) == 3

    entry = approve(manifest_path, 1, history)
    assert read_history(history)[0]["headline"] == entry["headline"]
    assert last_used(history, entry["pain_point_id"]) == date(2026, 12, 12)


def test_placeholder_config_is_refused(tmp_path):
    bad = tmp_path / "brand.json"
    bad.write_text(json.dumps({"company": {"name": "REPLACE_WITH_COMPANY_NAME"}}))
    with pytest.raises(SystemExit):
        propose(bad, llm_call=lambda p: {}, cache_dir=tmp_path, history_path=tmp_path / "h.jsonl",
                out_root=tmp_path / "o", now=NOW)
