# OSRAds

## Purpose
OSRAds generates Facebook ad images (Instagram-style posts) fully offline. Ollama writes the ad copy as JSON. A template renders the picture. Posts are published to the configured Facebook Page automatically, once per day, when the computer is on and online (see Posting). No per-post human approval is required.

## Pipeline
0. Context step (plain code, no model): load brand and location config, compute date context (America/New_York, season, Northern Hemisphere, US and NC holidays within a window), load weather from the chosen source, pick a pain point and angle not used recently (from the post history log), then write `brief.json` matching `schemas/brief.json`. Ollama never computes dates, seasons, or weather.
1. Input brief: company name, logo file, product, audience, approved offer facts, CTA, link, plus the context fields above.
2. Ollama writes copy as JSON from the brief only: headline, punchline, 2 to 3 pain points, CTA text.
3. Validate the JSON against the schema. Retry on malformed output.
4. Derive colors from the brand color using contrast rules (text needs at least 4.5:1).
5. Render the design from a template to PNG.
6. Run layout checks (text fits, logo present, safe margins) and a similarity check against the post history log.
7. Save 2 to 3 variants, pick one (the first variant that passes the layout checks and scores 70 or more), publish it per Posting, and log it to the history log.

## Posting
- Once per day, at any time the computer is on and online. If offline, skip and retry on the next run.
- Each day publishes one still image (from `manifest.json`) and one reel (from `manifest-reel.json`) to the configured Facebook Page via the Meta Graph API. No per-post approval.
- Only copy that passes schema validation, the content rules in `.claude/rules/ads-policy.md`, and the layout checks may be posted.
- Page ID and access token come from environment variables, never from the repo. Name them `OSRADS_FB_PAGE_ID` and `OSRADS_FB_TOKEN`.
- Command: `PYTHONPATH=src python3 -m osrads.post` (add `--dry-run` to check and print without posting). Optional: `OSRADS_FB_API_VERSION`.
- Reels: `PYTHONPATH=src python3 -m osrads.generate propose --count 3 --format reel` writes `output/<date>/manifest-reel.json`.
- State: `cache/last_post.json` records each kind's post per day, so a rerun the same day does not repost.
- Manual fallback: `approve` still logs a chosen variant to history.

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
- Set up fonts (setup only, needs npm): `bash scripts/fetch_fonts.sh`
- Propose 2 or 3 variants: `PYTHONPATH=src python3 -m osrads.generate propose --count 3 --format portrait` (`--format square` for 1:1, `--format reel` for 9:16 MP4; default template is `library`; `--review` adds a local vision model's notes)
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

## Style library (default)
- `src/osrads/styles.py`: 100 styles. Style i uses the same layout, animation, font and colors as post i of the Roofing studio sample. The sample's text is not used; copy comes only from approved facts.
- Each style is a mix of 10 layouts, 10 one-shot animations, 20 fonts (bundled in `brand/fonts/`), and a hue-based palette. Text colors are nudged until they pass 4.5:1.
- `pick_style` picks the least recently used style, so a style comes back only after the other 99 have been used. Approved posts record their style index in `history/posts.jsonl`.
- `src/osrads/design.py` draws a post in its style. Stills at 1:1 and 4:5; reels at 9:16 with 30 fps and one-shot motion, encoded with ffmpeg. Each reel is graded from its resting frame.
- When copy doesn't fit a square post, the tag is dropped first and then a pain point (pain points carry the message). Every style fits every size with the sample copy (tests cover this).

## Layout choice and grading (legacy templates, `--template auto`)
- `config/layouts.json` holds the layout presets and headline sizes as data.
- `choose_templates` picks the order by rule: headlines of 9 words or fewer try `bold` first, longer ones try `light` first.
- `src/osrads/grade.py` scores each render 0 to 100 with code (required info, headline focus, contrast, whitespace). A score of 70 or more passes.
- `src/osrads/vision.py` is an optional review by a local vision model (`llava`). It only adds notes; if the model isn't running, it's skipped.
- Each variant records its template, score, and any review in `manifest.json`. Variants below 70 are marked `needs_review`.

## Status
- Built: weather fetch and alerts cache, context step, holiday and season logic, pain point rotation, Ollama client, validation, color rules, 100-style library with cooldown, stills (1:1, 4:5) and 9:16 reels, legacy templates (`dark`, `light`, `bold`), grading, optional vision review, propose/approve CLI, daily posting (`osrads.post`) with mocked tests.
- Posting is tested with a mocked Graph API only. It has not posted to Facebook yet. Reels use the `/videos` endpoint, which may post as a regular video rather than a Reel; check this against Meta's current Reels API before relying on it.
- Not yet done: a real Ollama run, a real vision model run, your logo at `brand/logo.png`, and the daily schedule's contact header.
- Tested with a mock model. Run a real Ollama check once the logo is in place.
- Network use: only `scripts/fetch_fonts.sh` (setup, npm registry, Google Fonts under open licenses). The app itself runs offline.
