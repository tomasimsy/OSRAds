"""Context step: plain code, no model. Builds the brief that Ollama is allowed to see."""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from osrads.holidays import holidays_near
from osrads.history import last_used

TZ = ZoneInfo("America/New_York")
MAX_WEATHER_AGE = timedelta(hours=36)


def season_for(d: date, hemisphere: str = "northern") -> str:
    """Meteorological seasons. Southern Hemisphere flips them."""
    m = d.month
    if m in (12, 1, 2):
        season = "winter"
    elif m in (3, 4, 5):
        season = "spring"
    elif m in (6, 7, 8):
        season = "summer"
    else:
        season = "fall"
    if hemisphere == "southern":
        season = {"winter": "summer", "summer": "winter", "spring": "fall", "fall": "spring"}[season]
    return season


def load_weather(cache_dir: Path, now: datetime) -> dict | None:
    """Return a weather summary, or None if the cache is missing or too old to use."""
    weather_path = cache_dir / "weather.json"
    alerts_path = cache_dir / "alerts.json"
    if not weather_path.exists():
        return None
    weather = json.loads(weather_path.read_text())
    fetched = datetime.fromisoformat(weather["fetched_at"])
    if now - fetched > MAX_WEATHER_AGE:
        return None  # stale: the weather angle is skipped rather than advertising old conditions

    storm = {"flagged": False}
    if alerts_path.exists():
        storm = json.loads(alerts_path.read_text()).get("storm_flag", storm)

    return {
        "fetched_at": weather["fetched_at"],
        "current": weather["current"],
        "past_7_days": weather["past_7_days"],
        "next_7_days": weather["forecast_14_periods"][:14],
        "storm_flag": storm,
    }


def build_candidates(config: dict, history_path: Path, today: date, count: int, weather: dict | None) -> list[tuple[dict, str]]:
    """Pick (pain_point, angle) pairs that were used least recently, one per variant."""
    pain_points = config["pain_points"]
    storm = bool(weather and weather["storm_flag"]["flagged"])

    scored = []
    for pp in pain_points:
        pp_last = last_used(history_path, pp["id"])
        for angle in pp["angles"]:
            angle_last = last_used(history_path, pp["id"], angle)
            # Storm-driven weather gets the storm pain point first, if it hasn't been used this week.
            storm_bonus = 0 if (storm and "storm" in pp["id"] and (pp_last is None or (today - pp_last).days >= 7)) else 1
            scored.append((storm_bonus, pp_last or date.min, angle_last or date.min, pp, angle))

    scored.sort(key=lambda row: (row[0], row[1], row[2]))
    picks: list[tuple[dict, str]] = []
    used_ids: set[str] = set()
    for _, _, _, pp, angle in scored:
        if pp["id"] in used_ids:
            continue  # one variant per pain point so the three posts differ
        used_ids.add(pp["id"])
        picks.append((pp, angle))
        if len(picks) == count:
            break
    return picks


def build_brief(config: dict, pain_point: dict, angle: str, cache_dir: Path, history_path: Path, now: datetime | None = None) -> dict:
    now = now or datetime.now(TZ)
    today = now.date()
    loc = config["location"]
    weather = load_weather(cache_dir, now)
    storm = bool(weather and weather["storm_flag"]["flagged"])
    window = config.get("holiday_window_days", 14)

    context = {
        "date": today.isoformat(),
        "timezone": "America/New_York",
        "season": season_for(today, loc.get("hemisphere", "northern")),
        "hemisphere": loc.get("hemisphere", "northern"),
        "location": {"country": loc["country"], "state": loc["state"], "city": loc["city"]},
        "holidays_in_window": holidays_near(today, window),
        "weather": None,
    }
    if weather:
        context["weather"] = {
            "current": weather["current"],
            "past_7_days": weather["past_7_days"],
            "next_7_days": weather["next_7_days"],
            "storm_flag": weather["storm_flag"],
        }

    return {
        "company": {"name": config["company"]["name"], "logo_path": config["company"]["logo_path"]},
        "product": config["product"],
        "audience": config["audience"],
        "pain_point": {"id": pain_point["id"], "text": pain_point["text"]},
        "angle": angle,
        "allowed_angles": pain_point["angles"],
        "storm_flag": storm,
        "cta": config["cta"],
        "link": config["link"],
        "approved_offer_facts": config["approved_offer_facts"],
        "context": context,
    }
