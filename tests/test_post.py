import json
from datetime import date
from pathlib import Path

import pytest
import requests
from PIL import Image

from osrads.post import PostError, caption, pick_variant, post_photo, publish_daily

TODAY = date(2026, 12, 16)
LINK = "https://example.com"


def brief(**overrides):
    b = {
        "pain_point": {"id": "pp-storm-damage", "text": "Storm damage"},
        "allowed_angles": ["rain-delays", "after-the-storm"],
        "cta": "Get a Free Quote",
        "link": LINK,
        "approved_offer_facts": ["Free inspections", "Same-week repairs"],
        "context": {"weather": {"high_f": 45}},
    }
    b.update(overrides)
    return b


def proposal(**overrides):
    p = {
        "pain_point_id": "pp-storm-damage",
        "angle": "rain-delays",
        "headline": "Roof leaks after the rain?",
        "punchline": "Free inspections, same-week repairs.",
        "pain_points": ["Water stains on ceilings", "Drafts in the attic"],
        "cta_text": "Get a Free Quote",
        "facts_used": ["Free inspections"],
    }
    p.update(overrides)
    return p


def variant(tmp_path, index=1, status="proposed", score=80, **overrides):
    img = tmp_path / f"variant-{index}.png"
    Image.new("RGB", (10, 10), "white").save(img)
    v = {"index": index, "pain_point_id": "pp-storm-damage", "angle": "rain-delays", "status": status,
         "score": score, "proposal": proposal(), "brief": brief(), "image": str(img), "template": "bold"}
    v.update(overrides)
    return v


def write_manifest(path: Path, variants):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"date": TODAY.isoformat(), "variants": variants}))
    return path


class FakeGraph:
    def __init__(self):
        self.calls = []

    def photo(self, page_id, token, image, message, version):
        self.calls.append(("photo", page_id, image.name, message))
        return "photo-123"

    def video(self, page_id, token, video, description, version):
        self.calls.append(("video", page_id, video.name, description))
        return "video-456"


def run(tmp_path, graph, **kw):
    kwargs = dict(today=TODAY, page_id="PAGE", token="TOKEN",
                  state_path=tmp_path / "last_post.json", history_path=tmp_path / "posts.jsonl",
                  post_photo_fn=graph.photo, post_video_fn=graph.video)
    kwargs.update(kw)
    return publish_daily(tmp_path / "manifest.json", tmp_path / "manifest-reel.json", **kwargs)


def test_pick_variant_takes_first_proposed_passing_variant(tmp_path):
    manifest = {"variants": [
        variant(tmp_path, 1, status="needs_review", score=60),
        variant(tmp_path, 2, status="proposed", score=75),
        variant(tmp_path, 3, status="proposed", score=90),
    ]}
    assert pick_variant(manifest)["index"] == 2


def test_pick_variant_none_when_nothing_passes(tmp_path):
    assert pick_variant({"variants": [variant(tmp_path, 1, status="needs_review", score=50)]}) is None


def test_caption_has_headline_points_cta_and_link():
    text = caption(proposal(), LINK)
    assert "Roof leaks after the rain?" in text
    assert "• Water stains on ceilings" in text
    assert text.endswith(f"Get a Free Quote: {LINK}")


def test_dry_run_posts_nothing_and_writes_no_state(tmp_path):
    write_manifest(tmp_path / "manifest.json", [variant(tmp_path)])
    graph = FakeGraph()
    results = run(tmp_path, graph, dry_run=True)
    assert results["image"]["status"] == "dry-run"
    assert graph.calls == []
    assert not (tmp_path / "last_post.json").exists()


def test_posts_image_and_reel_then_records_them(tmp_path):
    write_manifest(tmp_path / "manifest.json", [variant(tmp_path)])
    reel = variant(tmp_path, 1, image=str(tmp_path / "reel.mp4"), still=str(tmp_path / "still.png"), template="reel",
                   proposal=proposal(headline="Crews on call this weekend"))
    write_manifest(tmp_path / "manifest-reel.json", [reel])
    graph = FakeGraph()
    results = run(tmp_path, graph)
    assert results["image"]["id"] == "photo-123"
    assert results["reel"]["id"] == "video-456"
    assert [c[0] for c in graph.calls] == ["photo", "video"]
    state = json.loads((tmp_path / "last_post.json").read_text())
    assert state == {"date": TODAY.isoformat(), "image": "photo-123", "reel": "video-456"}
    history = (tmp_path / "posts.jsonl").read_text().splitlines()
    assert len(history) == 2


def test_second_run_same_day_does_not_repost(tmp_path):
    write_manifest(tmp_path / "manifest.json", [variant(tmp_path)])
    graph = FakeGraph()
    run(tmp_path, graph, dry_run=False, post_video_fn=graph.video)
    again = FakeGraph()
    results = run(tmp_path, again)
    assert results["image"]["status"] == "skipped"
    assert again.calls == []


def test_offline_skips_and_leaves_state_for_retry(tmp_path):
    write_manifest(tmp_path / "manifest.json", [variant(tmp_path)])

    def offline(*a, **k):
        raise requests.ConnectionError("no network")

    graph = FakeGraph()
    results = run(tmp_path, graph, post_photo_fn=offline)
    assert results["image"]["status"] == "skipped"
    assert "offline" in results["image"]["reason"]
    assert not (tmp_path / "last_post.json").exists()


def test_graph_error_is_reported_as_failed(tmp_path):
    write_manifest(tmp_path / "manifest.json", [variant(tmp_path)])

    def rejected(*a, **k):
        raise PostError("Graph API returned 400: bad token")

    results = run(tmp_path, FakeGraph(), post_photo_fn=rejected)
    assert results["image"]["status"] == "failed"


def test_content_rule_violation_blocks_post(tmp_path):
    bad = variant(tmp_path, proposal=proposal(punchline="Save 50% today."))
    write_manifest(tmp_path / "manifest.json", [bad])
    graph = FakeGraph()
    results = run(tmp_path, graph)
    assert results["image"]["status"] == "blocked"
    assert graph.calls == []


def test_missing_credentials_refuse_real_post(tmp_path):
    write_manifest(tmp_path / "manifest.json", [variant(tmp_path)])
    with pytest.raises(SystemExit):
        run(tmp_path, FakeGraph(), page_id=None, token=None)


def test_photo_error_message_does_not_include_token(tmp_path, monkeypatch):
    img = tmp_path / "a.png"
    Image.new("RGB", (4, 4)).save(img)

    class Resp:
        status_code = 400
        text = '{"error": "bad"}'

    monkeypatch.setattr("osrads.post.requests.post", lambda *a, **k: Resp())
    with pytest.raises(PostError) as e:
        post_photo("PAGE", "SECRET-TOKEN", img, "hi")
    assert "SECRET-TOKEN" not in str(e.value)


def test_only_reel_skips_still(tmp_path):
    write_manifest(tmp_path / "manifest.json", [variant(tmp_path)])
    reel = variant(tmp_path, 1, image=str(tmp_path / "reel.mp4"), still=str(tmp_path / "still.png"), template="reel",
                   proposal=proposal(headline="Crews on call this weekend"))
    write_manifest(tmp_path / "manifest-reel.json", [reel])
    graph = FakeGraph()
    results = run(tmp_path, graph, only="reel")
    assert "image" not in results
    assert [c[0] for c in graph.calls] == ["video"]


def test_posts_to_page_and_profile_with_separate_state(tmp_path):
    write_manifest(tmp_path / "manifest.json", [variant(tmp_path)])
    graph = FakeGraph()
    results = run(tmp_path, graph, user_token="USER")
    assert results["image"]["id"] == "photo-123"
    assert results["image-profile"]["id"] == "photo-123"
    assert [c[1] for c in graph.calls] == ["PAGE", "me"]
    state = json.loads((tmp_path / "last_post.json").read_text())
    assert state == {"date": TODAY.isoformat(), "image": "photo-123", "image-profile": "photo-123"}
    # One history entry per kind, even when two targets received it.
    assert len((tmp_path / "posts.jsonl").read_text().splitlines()) == 1
    manifest = json.loads((tmp_path / "manifest.json").read_text())
    assert manifest["variants"][0]["status"] == "posted"


def test_profile_only_target_skips_page(tmp_path):
    write_manifest(tmp_path / "manifest.json", [variant(tmp_path)])
    graph = FakeGraph()
    results = run(tmp_path, graph, page_id=None, token=None, user_token="USER", only_target="profile")
    assert "image" not in results
    assert results["image-profile"]["status"] == "posted"
    assert [c[1] for c in graph.calls] == ["me"]


def test_profile_repost_same_day_is_skipped_while_page_retries(tmp_path):
    write_manifest(tmp_path / "manifest.json", [variant(tmp_path)])
    (tmp_path / "last_post.json").write_text(json.dumps({"date": TODAY.isoformat(), "image-profile": "old"}))
    graph = FakeGraph()
    results = run(tmp_path, graph, user_token="USER")
    assert results["image-profile"]["status"] == "skipped"
    assert results["image"]["status"] == "posted"
    assert [c[1] for c in graph.calls] == ["PAGE"]


def test_profile_offline_does_not_block_page(tmp_path):
    write_manifest(tmp_path / "manifest.json", [variant(tmp_path)])
    graph = FakeGraph()
    calls = []

    def photo(page_id, token, image, message, version):
        calls.append(page_id)
        if page_id == "me":
            raise requests.ConnectionError("no network")
        return "photo-page"

    results = run(tmp_path, graph, user_token="USER", post_photo_fn=photo)
    assert results["image"]["status"] == "posted"
    assert results["image-profile"]["status"] == "skipped"
    assert calls == ["PAGE", "me"]
