#!/usr/bin/env bash
# Fetch Charlotte, NC weather from the National Weather Service and write cache/weather.json and cache/alerts.json.
# Network use is limited to this script (see .claude/rules/offline.md). The generator only reads the cache.
set -euo pipefail

# NWS requires a User-Agent with a contact address. Set NWS_CONTACT to your real email.
CONTACT="${NWS_CONTACT:-contact@example.com}"
UA="(OSRAds, ${CONTACT})"
LAT="35.3102"
LON="-80.7340"
STATION="KCLT"
CACHE_DIR="$(cd "$(dirname "$0")/../.." && pwd)/cache"
mkdir -p "$CACHE_DIR"

get() { curl -sS --fail -m 60 -H "User-Agent: $UA" -H "Accept: application/geo+json" "$1"; }

NOW="$(date -Is)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

get "https://api.weather.gov/points/${LAT},${LON}" > "$TMP/points.json"
get "$(jq -r '.properties.forecast' "$TMP/points.json")" > "$TMP/forecast.json"
get "https://api.weather.gov/alerts/active?point=${LAT},${LON}" > "$TMP/alerts.json"

# Past 7 days of observations from the nearest airport station. Window is computed in UTC.
START="$(date -u -d '7 days ago' +%Y-%m-%dT00:00:00Z)"
END="$(date -u +%Y-%m-%dT23:59:59Z)"
get "https://api.weather.gov/stations/${STATION}/observations?start=${START}&end=${END}&limit=500" > "$TMP/obs.json"

jq -n --arg fetched "$NOW" --slurpfile f "$TMP/forecast.json" --slurpfile o "$TMP/obs.json" '{
  fetched_at: $fetched,
  source: "api.weather.gov (NWS)",
  location: {city: "Charlotte", state: "NC", zip: "28269", lat: 35.3102, lon: -80.734},
  station: {id: "KCLT"},
  past_7_days: [$o[0].features[].properties | {t: .timestamp[0:10], tc: .temperature.value, p: .precipitationLastHour.value}]
    | group_by(.t)
    | map({date: .[0].t, high_f: ((map(.tc // empty) | max // 0)*9/5+32 | round), low_f: ((map(.tc // empty) | min // 0)*9/5+32 | round), precip_mm: (map(.p // 0) | add)}),
  current: {observed_at: $o[0].features[0].properties.timestamp, description: $o[0].features[0].properties.textDescription, temp_f: (($o[0].features[0].properties.temperature.value // 0)*9/5+32 | round)},
  forecast_14_periods: [$f[0].properties.periods[] | {start: .startTime, name: .name, temp_f: .temperature, short: .shortForecast, precip_pct: .probabilityOfPrecipitation.value}]
}' > "$CACHE_DIR/weather.json"

jq -n --arg fetched "$NOW" --slurpfile a "$TMP/alerts.json" --slurpfile w "$CACHE_DIR/weather.json" '{
  fetched_at: $fetched,
  source: "api.weather.gov/alerts/active (NWS)",
  point: {lat: 35.3102, lon: -80.734},
  active_alerts: [$a[0].features[].properties | {event, severity, urgency, headline, onset, ends, areaDesc}],
  storm_flag: (
    [$w[0].forecast_14_periods[] | select(.short | test("Thunder|Storm|Wind|Snow|Ice|Freez"; "i"))] as $risky
    | if ($a[0].features | length) > 0 or ($risky | length) > 0
      then {flagged: true, reason: (if ($a[0].features | length) > 0 then "active NWS alert" else "forecast: " + ($risky[0].name + " " + $risky[0].short) end)}
      else {flagged: false} end
  )
}' > "$CACHE_DIR/alerts.json"

echo "Wrote $CACHE_DIR/weather.json and $CACHE_DIR/alerts.json at $NOW"
