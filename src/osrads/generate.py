"""Command line: `propose` makes 2 to 3 variants for review; `approve` logs one to history."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from osrads import colors, llm
from osrads.context import TZ, build_brief, build_candidates, load_weather
from osrads.grade import PASS_SCORE, grade
from osrads.history import append_approved, read_history, recent_headlines
from osrads.render import LayoutError, render_post
from osrads.reel import render_reel
from osrads.templates import TEMPLATES
from osrads.validate import validate_proposal
from osrads.vision import review_image

ROOT = Path(__file__).resolve().parents[2]
PLACEHOLDER = "REPLACE"


def _render(template: str, brief: dict, proposal: dict, palette: dict, out: Path, size: str, font_path: str | None) -> Path:
    if template == "standard":
        return render_post(brief, proposal, palette, out, size, font_path)
    return TEMPLATES[template](brief, proposal, palette, out, font_path)


def choose_templates(proposal: dict) -> list[str]:
    """Rule-based order: short punchy headlines get the bold layout first, longer ones get light first."""
    words = len(proposal["headline"].split())
    return ["bold", "light", "dark"] if words <= 9 else ["light", "dark", "bold"]


def load_config(path: Path) -> dict:
    config = json.loads(path.read_text())
    if PLACEHOLDER in json.dumps(config):
        raise SystemExit(f"{path} still has REPLACE_ placeholders. Fill in company, product, audience, offer facts, and link.")
    return config


def propose(config_path: Path, count: int = 3, size: str = "square", llm_call=llm.generate_json,
            cache_dir: Path = ROOT / "cache", history_path: Path = ROOT / "history" / "posts.jsonl",
            out_root: Path = ROOT / "output", now: datetime | None = None, font_path: str | None = None,
            template: str = "auto", review: bool = False, review_call=review_image,
            fmt: str = "image") -> Path:
    config = load_config(config_path)
    now = now or datetime.now(TZ)
    today = now.date()
    history = read_history(history_path)
    past_headlines = recent_headlines(history_path)
    weather = load_weather(cache_dir, now)
    picks = build_candidates(config, history_path, today, count, weather)

    out_dir = out_root / today.isoformat()
    out_dir.mkdir(parents=True, exist_ok=True)
    variants = []
    for i, (pain_point, angle) in enumerate(picks, start=1):
        brief = build_brief(config, pain_point, angle, cache_dir, history_path, now)
        brief["proof"] = config.get("proof_line", "")
        palette = colors.palette(config["colors"]["brand"], config["colors"]["background"])
        palette["accent"] = config["colors"].get("accent", palette["accent"])
        variant = {"index": i, "pain_point_id": pain_point["id"], "angle": angle, "brief": brief,
                   "colors": palette, "status": "failed", "errors": [], "renders": []}

        prompt = llm.build_prompt(brief)
        proposal = None
        for attempt in range(2):  # one retry, with the errors fed back
            try:
                candidate = llm_call(prompt)
            except Exception as e:  # Ollama down or returned bad JSON
                variant["errors"].append(f"ollama: {e}")
                break
            errors = validate_proposal(candidate, brief, past_headlines)
            if not errors:
                proposal = candidate
                break
            variant["errors"] = errors
            prompt = llm.build_prompt(brief) + "\nFix these problems in your previous answer: " + "; ".join(errors)
        if proposal is None:
            variants.append(variant)
            continue

        if fmt == "reel":
            # Video: render the animation, grade its final still frame, keep the MP4 as the variant's file.
            video = out_dir / f"variant-{i}-reel.mp4"
            still = out_dir / f"variant-{i}-reel-still.png"
            try:
                render_reel(brief, proposal, palette, video, font_path, still_path=still)
            except (LayoutError, ValueError) as e:
                variant["renders"].append({"template": "reel", "error": str(e)})
                variant["errors"].append(f"reel: {e}")
                variants.append(variant)
                continue
            result = grade(still, brief, proposal, palette)
            variant["renders"].append({"template": "reel", "image": str(video), "still": str(still), **result})
            variant.update(status="proposed" if result["passes"] else "needs_review", proposal=proposal,
                           image=str(video), still=str(still), template="reel", score=result["score"])
            if review:
                variant["review"] = review_call(still)
            variants.append(variant)
            continue

        # Try layouts in order, grade each render with code, keep the best one.
        order = choose_templates(proposal) if template == "auto" else [template]
        best = None
        for name in order:
            out = out_dir / f"variant-{i}-{name}.png"
            try:
                _render(name, brief, proposal, palette, out, size, font_path)
            except LayoutError as e:
                variant["renders"].append({"template": name, "error": str(e)})
                continue
            result = grade(out, brief, proposal, palette)
            variant["renders"].append({"template": name, "image": str(out), **result})
            if best is None or result["score"] > best["score"]:
                best = {"template": name, "image": str(out), **result}
            if result["passes"] and template == "auto":
                break  # first layout that passes is good enough

        if best is None:
            variant["errors"].append("no layout could render this copy")
            variants.append(variant)
            continue

        variant.update(status="proposed" if best["passes"] else "needs_review", proposal=proposal,
                       image=best["image"], template=best["template"], score=best["score"])
        if review:
            variant["review"] = review_call(Path(best["image"]))  # None if no vision model is running
        variants.append(variant)

    manifest = {"date": today.isoformat(), "config": str(config_path), "history_entries": len(history),
                "pass_score": PASS_SCORE, "variants": variants}
    # Reels get their own manifest so an image run and a reel run on the same day don't overwrite each other.
    manifest_path = out_dir / ("manifest-reel.json" if fmt == "reel" else "manifest.json")
    manifest_path.write_text(json.dumps(manifest, indent=2))
    return manifest_path


def approve(manifest_path: Path, index: int, history_path: Path = ROOT / "history" / "posts.jsonl") -> dict:
    manifest = json.loads(manifest_path.read_text())
    variant = next((v for v in manifest["variants"] if v["index"] == index), None)
    if variant is None or variant["status"] not in ("proposed", "needs_review"):
        raise SystemExit(f"variant {index} is not a proposed post")
    entry = {
        "date": manifest["date"],
        "pain_point_id": variant["pain_point_id"],
        "angle": variant["angle"],
        "headline": variant["proposal"]["headline"],
        "image": variant["image"],
    }
    append_approved(history_path, entry)
    variant["status"] = "approved"
    manifest_path.write_text(json.dumps(manifest, indent=2))
    return entry


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="osrads")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("propose", help="make 2 to 3 post variants for review")
    p.add_argument("--config", type=Path, default=ROOT / "config" / "brand.json")
    p.add_argument("--count", type=int, default=3, choices=[2, 3])
    p.add_argument("--size", choices=["square", "portrait"], default="square")
    p.add_argument("--font", default=None, help="path to brand TTF font")
    p.add_argument("--template", choices=["auto", "dark", "light", "bold", "standard"], default="auto")
    p.add_argument("--review", action="store_true", help="also ask a local vision model to review each post")
    p.add_argument("--format", choices=["image", "reel"], default="image", help="still image or 9:16 animated video")

    a = sub.add_parser("approve", help="approve one variant and log it to history")
    a.add_argument("manifest", type=Path)
    a.add_argument("index", type=int)

    args = parser.parse_args(argv)
    if args.cmd == "propose":
        path = propose(args.config, args.count, args.size, font_path=args.font, template=args.template,
                       review=args.review, fmt=args.format)
        print(f"Wrote {path}")
        return 0
    entry = approve(args.manifest, args.index)
    print(f"Approved: {entry['headline']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
