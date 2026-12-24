from osrads.design import SIZES
from osrads.styles import STYLES, STYLE_COUNT, pick_style, style_palette
from osrads.render import LayoutError


def test_one_hundred_distinct_styles():
    keys = {(s["layout"], s["animation"], s["font"], s["mode"], s["hue"]) for s in STYLES}
    assert len(STYLES) == STYLE_COUNT == 100
    assert len(keys) == 100


def test_every_style_passes_text_contrast():
    for s in STYLES:
        p = style_palette(s)
        assert p["button_contrast"] >= 4.5, s["index"]
        assert p["body_contrast"] >= 4.5, s["index"]


def test_cooldown_cycles_all_hundred_before_any_repeat():
    history = []
    used = []
    for _ in range(100):
        s = pick_style(history)
        used.append(s["index"])
        history.append({"style": s["index"]})  # simulate an approval
    assert sorted(used) == list(range(100))
    assert pick_style(history)["index"] == used[0]  # the 101st pick starts the cycle again


def test_batch_picks_never_share_a_style():
    picked = set()
    for _ in range(3):
        s = pick_style([], exclude=picked)
        picked.add(s["index"])
    assert len(picked) == 3


def test_font_files_are_bundled():
    from osrads.styles import FONTS, FONT_DIR
    for _, file in FONTS:
        assert (FONT_DIR / file).exists(), file
