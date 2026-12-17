"""Daily Facebook posting: one still image and one reel per day, to the configured Page.

Runs only when the computer is online. Skips a kind if it was already posted today or is offline.
Posts only variants marked `proposed` (score >= PASS_SCORE) that still pass the content rules.
Set OSRADS_FB_PAGE_ID and OSRADS_FB_TOKEN in the environment; never put them in the repo.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date, datetime
from pathlib import Path

import requests

from osrads.context import TZ
from osrads.grade import PASS_SCORE
from osrads.history import append_approved, recent_headlines
from osrads.validate import validate_proposal

ROOT = Path(__file__).resolve().parents[2]
GRAPH_URL = "https://graph.facebook.com"
# Default Graph API version. Check Meta's current version before the first real run.
DEFAULT_API_VERSION = "v21.0"
STATE_PATH = ROOT / "cache" / "last_post.json"
HISTORY_PATH = ROOT / "history" / "posts.jsonl"


class PostError(RuntimeError):
    pass


def pick_variant(manifest: dict) -> dict | None:
    """First variant the generator proposed that meets the pass score."""
    for v in manifest.get("variants", []):
        if v.get("status") == "proposed" and v.get("score", 0) >= PASS_SCORE and v.get("proposal"):
            return v
    return None


def caption(proposal: dict, link: str) -> str:
    lines = [proposal["headline"], proposal["punchline"]]
    lines += [f"• {p}" for p in proposal["pain_points"]]
    lines.append(f"{proposal['cta_text']}: {link}")
    return "\n\n".join(lines)


def content_errors(variant: dict, history_path: Path) -> list[str]:
    """Re-run the content rules right before posting. The generator checked them once already."""
    return validate_proposal(variant["proposal"], variant["brief"], recent_headlines(history_path))


def posted_today(state_path: Path, kind: str, today: date) -> str | None:
    """Returns the Facebook post id if this kind was already posted today, else None."""
    try:
        state = json.loads(state_path.read_text())
    except (FileNotFoundError, ValueError):
        return None
    if state.get("date") == today.isoformat():
        return state.get(kind)
    return None


def record_posted(state_path: Path, kind: str, today: date, post_id: str) -> None:
    try:
        state = json.loads(state_path.read_text())
    except (FileNotFoundError, ValueError):
        state = {}
    if state.get("date") != today.isoformat():
        state = {"date": today.isoformat()}
    state[kind] = post_id
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(state, indent=2))


def _graph_id(resp: requests.Response) -> str:
    if resp.status_code >= 400:
        # Never echo the request, which contains the access token.
        raise PostError(f"Graph API returned {resp.status_code}: {resp.text[:200]}")
    return resp.json()["id"]


def post_photo(page_id: str, token: str, image: Path, message: str, version: str = DEFAULT_API_VERSION) -> str:
    with image.open("rb") as f:
        resp = requests.post(f"{GRAPH_URL}/{version}/{page_id}/photos",
                             data={"message": message, "published": "true", "access_token": token},
                             files={"source": f}, timeout=120)
    return _graph_id(resp)


def post_video(page_id: str, token: str, video: Path, description: str, version: str = DEFAULT_API_VERSION) -> str:
    with video.open("rb") as f:
        resp = requests.post(f"{GRAPH_URL}/{version}/{page_id}/videos",
                             data={"description": description, "published": "true", "access_token": token},
                             files={"source": f}, timeout=600)
    return _graph_id(resp)


def _load_manifest(path: Path) -> dict | None:
    return json.loads(path.read_text()) if path.exists() else None


def publish_daily(image_manifest: Path, reel_manifest: Path, *, today: date, page_id: str | None, token: str | None,
                  dry_run: bool = False, state_path: Path = STATE_PATH, history_path: Path = HISTORY_PATH,
                  api_version: str = DEFAULT_API_VERSION, post_photo_fn=post_photo, post_video_fn=post_video,
                  only: str = "both") -> dict:
    results: dict[str, dict] = {}
    for kind, manifest_path in (("image", image_manifest), ("reel", reel_manifest)):
        if only != "both" and kind != only:
            continue
        results[kind] = _publish_one(kind, manifest_path, today=today, page_id=page_id, token=token,
                                     dry_run=dry_run, state_path=state_path, history_path=history_path,
                                     api_version=api_version, post_photo_fn=post_photo_fn, post_video_fn=post_video_fn)
    return results


def _publish_one(kind, manifest_path, *, today, page_id, token, dry_run, state_path, history_path,
                 api_version, post_photo_fn, post_video_fn) -> dict:
    existing = posted_today(state_path, kind, today)
    if existing:
        return {"status": "skipped", "reason": f"already posted today (id {existing})"}

    manifest = _load_manifest(manifest_path)
    if manifest is None:
        return {"status": "skipped", "reason": f"no manifest at {manifest_path}"}
    variant = pick_variant(manifest)
    if variant is None:
        return {"status": "skipped", "reason": "no variant meets the pass score"}

    errors = content_errors(variant, history_path)
    if errors:
        return {"status": "blocked", "reason": "content rules: " + "; ".join(errors), "index": variant["index"]}

    message = caption(variant["proposal"], variant["brief"]["link"])
    media = Path(variant["still"] if kind == "reel" else variant["image"])
    if dry_run:
        return {"status": "dry-run", "index": variant["index"], "media": str(media), "caption": message}

    if not page_id or not token:
        raise SystemExit("Set OSRADS_FB_PAGE_ID and OSRADS_FB_TOKEN before posting (or use --dry-run).")

    try:
        if kind == "reel":
            post_id = post_video_fn(page_id, token, Path(variant["image"]), message, api_version)
        else:
            post_id = post_photo_fn(page_id, token, media, message, api_version)
    except requests.ConnectionError:
        return {"status": "skipped", "reason": "offline; will retry on the next run"}
    except PostError as e:
        return {"status": "failed", "reason": str(e)}

    record_posted(state_path, kind, today, post_id)
    append_approved(history_path, {
        "date": today.isoformat(),
        "pain_point_id": variant["pain_point_id"],
        "angle": variant["angle"],
        "headline": variant["proposal"]["headline"],
        "image": variant["image"],
        "facebook_id": post_id,
    })
    variant["status"] = "posted"
    manifest_path.write_text(json.dumps(manifest, indent=2))
    return {"status": "posted", "index": variant["index"], "id": post_id}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="osrads.post")
    today = datetime.now(TZ).date()
    default_dir = ROOT / "output" / today.isoformat()
    parser.add_argument("--image-manifest", type=Path, default=default_dir / "manifest.json")
    parser.add_argument("--reel-manifest", type=Path, default=default_dir / "manifest-reel.json")
    parser.add_argument("--dry-run", action="store_true", help="check and print what would be posted; send nothing")
    parser.add_argument("--only", choices=["both", "image", "reel"], default="both", help="post only this kind")
    args = parser.parse_args(argv)

    results = publish_daily(args.image_manifest, args.reel_manifest, today=today,
                            page_id=os.environ.get("OSRADS_FB_PAGE_ID"), token=os.environ.get("OSRADS_FB_TOKEN"),
                            dry_run=args.dry_run, api_version=os.environ.get("OSRADS_FB_API_VERSION", DEFAULT_API_VERSION),
                            only=args.only)
    for kind, result in results.items():
        print(f"{kind}: {json.dumps(result)}")
    return 1 if any(r["status"] == "failed" for r in results.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
