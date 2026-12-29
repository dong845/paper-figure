"""Faults ten blind runs reported on 2026-12-25 that were still there on 2026-12-29."""
import importlib.util
import json
from pathlib import Path

from PIL import Image

from paperfig import page
from paperfig.rebuild import _legend_problems, check_concepts, shape_note
from paperfig.solids import dots_cells

ROOT = Path(__file__).resolve().parent.parent


def _generator():
    spec = importlib.util.spec_from_file_location("gen", ROOT / "scripts" / "generate_images_codex.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_nothing_is_added_to_a_prompt_about_its_shape():
    gen = _generator()
    assert gen._orient_clause(gen._orientation_for({}, "auto")) == ""
    src = (ROOT / "scripts" / "generate_images_codex.py").read_text()
    assert '"auto"], default="auto"' in src and "--orientation" not in (ROOT / "SKILL.md").read_text()


def test_a_render_that_missed_its_shape_is_named(tmp_path):
    for n, size in (("a", (1672, 941)), ("b", (2000, 860)), ("c", (1000, 500))):
        Image.new("RGB", size, "white").save(tmp_path / f"concept-{n}.png")
    said = "COMPOSITION: one line.\n\nSTYLE: x. A method figure, wide (aspect about 2.3 : 1)."
    (tmp_path / "manifest.json").write_text(json.dumps([{"filename": f"concept-{n}.png", "prompt": said if n != "c" else "no shape"} for n in "abc"]))
    assert "asked for 2.30 : 1 — draw it again (--overwrite --only concept-a)" in shape_note(tmp_path / "concept-a.png")
    assert "draw it again" not in shape_note(tmp_path / "concept-b.png") and shape_note(tmp_path / "concept-c.png") == "2.00 : 1"


def test_words_that_are_not_places_are_not_positions(tmp_path):
    def probs(shared):
        items = [{"filename": f"concept-{n}.png", "prompt": f"COMPOSITION: {n}.\n\n{shared}\n\nSTYLE: {n}. aspect about 2.4 : 1, 1/70 of the image width"} for n in "abc"]
        (tmp_path / "manifest.json").write_text(json.dumps(items))
        return [p for p in check_concepts(tmp_path / "manifest.json") if "places things" in p]
    assert not probs("The gate runs right before the decoder; what is left (the residual) is kept; the top-3 slices go on.")
    assert probs("The gate sits next to the decoder.") and probs("The decoder is on the right.")


def test_a_prompt_must_state_the_shape(tmp_path):
    (tmp_path / "manifest.json").write_text(json.dumps([{"filename": "concept-a.png", "prompt": "COMPOSITION: x.\n\nSTYLE: y"}]))
    assert any("say the figure's shape" in p for p in check_concepts(tmp_path / "manifest.json"))


def test_a_frozen_box_that_says_so_needs_no_legend_entry():
    box = lambda t: {"elements": [{"id": "e", "kind": "box", "state": "frozen", "text": t}]}  # noqa: E731
    assert not _legend_problems(box("Frozen encoder")) and _legend_problems(box("Encoder"))


def test_dots_run_down_a_tall_box_and_quotes_open_in_latex():
    assert [c["geo"][0] for c in dots_cells(10, 60)] == [0, 0, 0] and dots_cells(10, 60)[2]["geo"][1] == 50
    assert page.latex('the "gate" opens') == "the ``gate'' opens"


def test_a_label_and_its_icon_stay_inside_a_trapezoid(tmp_path):
    """"Text / encoder" under a snowflake lay on the slanted bottom edge; in an upright one the icon crossed the side (2026-12-29)."""
    from paperfig.rebuild import TRAPEZOID_CUT, Rebuild
    Image.new("RGB", (1200, 420), "white").save(tmp_path / "r.png")
    els = [{"id": t, "kind": "box", "box": [30 + 290 * k, 40, w, h], "shape": "trapezoid", "taper": t, "state": "frozen", "text": txt}
           for k, (t, w, h, txt) in enumerate((("in", 200, 120, "Text<br>encoder"), ("out", 200, 120, "Decoder"), ("up", 170, 64, "CLIP"), ("down", 170, 64, "CLIP")))]
    (tmp_path / "scene.json").write_text(json.dumps({"render": "r.png", "print_width_in": 7, "elements": els, "edges": []}))
    r = Rebuild(tmp_path / "scene.json")
    r.build(tmp_path / "b", formats=())
    for e in els:
        el = r.els[e["id"]]
        x, y, w, h = el.box
        room = r._badge_room(el, ("snowflake",), e["text"], r._size("label", e), False, r.t["family"])
        cut = min(w, h) * TRAPEZOID_CUT
        ix, iy, iw, ih = room["icons"][0]
        for px, py in ((ix, iy), (ix + iw, iy), (ix, iy + ih), (ix + iw, iy + ih)):
            along = {"in": (px - x) / w, "out": 1 - (px - x) / w, "up": 1 - (py - y) / h, "down": (py - y) / h}[e["taper"]]
            across, size = (py - y, h) if e["taper"] in ("in", "out") else (px - x, w)
            assert cut * along <= across <= size - cut * along, e["id"]


def test_other_is_not_a_shared_method():
    from paperfig.kb import match
    assert match(family="other", architecture=["other"], training=["other"], n=3) == [] and match(family="contrastive-vlp", n=3)


def test_what_a_removed_part_lacked_is_settled_and_a_free_name_is_not():
    from paperfig.claims import problems
    text = "The gate multiplies the score by the mask before the sum is taken over all frames."
    old = {"verdicts": [{"id": "gate#1", "verdict": "supported", "quote": "multiplies the score by the mask"},
                        {"id": "sum#2", "verdict": "supported", "quote": "the sum is taken over all frames"}],
           "missing": [{"part": "gate", "text": "the threshold", "quote": "multiplies the score"}, {"part": "the loss", "text": "its weight", "quote": "the sum is taken"}]}
    both = [{"id": "gate#1", "text": "a"}, {"id": "sum#2", "text": "b"}]
    assert len(problems(both, [old], {}, text)) == 2
    left = problems(both[1:], [old], {}, text)
    assert len(left) == 1 and "the loss" in left[0]
