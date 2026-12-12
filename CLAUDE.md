# OSRAds

## Purpose
OSRAds generates Facebook ad images (Instagram-style posts) fully offline. Ollama writes the ad copy as JSON. A template renders the picture. A person approves each post before it is used.

## Pipeline
0. Context step (plain code, no model): load brand and location config, compute date context (America/New_York, season, Northern Hemisphere, US and NC holidays within a window), load weather from the chosen source, pick a pain point and angle not used recently (from the post history log), then write `brief.json` matching `schemas/brief.json`. Ollama never computes dates, seasons, or weather.
1. Input brief: company name, logo file, product, audience, approved offer facts, CTA, link, plus the context fields above.
2. Ollama writes copy as JSON from the brief only: headline, punchline, 2 to 3 pain points, CTA text.
3. Validate the JSON against the schema. Retry on malformed output.
4. Derive colors from the brand color using contrast rules (text needs at least 4.5:1).
5. Render the design from a template to PNG.
6. Run layout checks (text fits, logo present, safe margins) and a similarity check against the post history log.
7. Save 2 to 3 variants for human review, and log each approved post to the history log.

## Location and weather
- Business location: United States, North Carolina. Northern Hemisphere seasons.
- Weather source: TBD (manual input, scheduled cache, or seasonal only). Must follow `.claude/rules/offline.md`.

## Layout
- `prompts/`: Ollama prompt templates
- `schemas/`: JSON schema for ad copy
- `templates/`: layout templates
- `brand/`: logos, fonts, and brand color config (inputs, not generated)
- `output/`: rendered PNGs (not committed)
- `src/`: generator code
- `tests/`: tests

## Commands
- Tests: `python3 -m pytest -q tests`
- Weather refresh (network, run daily): `NWS_CONTACT=OSRAds bash src/weather/fetch.sh`
- Propose 2 or 3 variants: `PYTHONPATH=src python3 -m osrads.generate propose --count 3`
- Approve one variant (logs it to history): `PYTHONPATH=src python3 -m osrads.generate approve output/<date>/manifest.json 1`
- `propose` refuses to run until `config/brand.json` has no REPLACE_ placeholders.

## Tech stack
- Python 3.13, Pillow (rendering), jsonschema (validation), requests (local Ollama client)
- Ollama model: `OSRADS_MODEL` env var, default `llama3.1`; server at `http://localhost:11434`
- Weather: National Weather Service API, fetched by `src/weather/fetch.sh` only

## Conventions
- Outputs are 1080x1080 (square) or 1080x1350 (4:5 portrait), PNG.
- Copy comes only from approved offer facts in the brief.
- Rules that must never be broken live in `.claude/rules/`.

## Status
- Built: weather fetch and alerts cache, context step, holiday and season logic, pain point rotation, Ollama client, validation, color rules, Pillow renderer, propose/approve CLI, 12 passing tests.
- Not yet done: real brand inputs (`config/brand.json` placeholders, `brand/logo.png`, optional `brand/font.ttf`), a live Ollama run, and the daily schedule's contact header.
- Tested with a mock model. Run a real Ollama check once the brand config is filled in.
