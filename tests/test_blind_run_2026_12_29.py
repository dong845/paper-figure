"""Faults the blind run of 2026-12-29 met: the first with the native `cells` and `curve` elements."""
import json

import pytest
from PIL import Image

from paperfig.rebuild import Rebuild, _weight_on
from paperfig.solids import bar_boxes, curve_points, shaping

WAVE = [0.1] * 128 + [0.9] * 128 + [0.6] * 128


def build(tmp_path, elements, edges=()):
    Image.new("RGB", (1200, 500), "white").save(tmp_path / "r.png")
    (tmp_path / "scene.json").write_text(json.dumps({"render": "r.png", "print_width_in": 7, "elements": elements, "edges": list(edges)}))
    r = Rebuild(tmp_path / "scene.json")
    r.build(tmp_path / "b", formats=())
    return r, [(f["code"], f["message"]) for f in json.loads((tmp_path / "b" / "fig.lint.json").read_text())["findings"]]


def test_a_curve_carries_only_the_points_that_shape_it():
    pts = curve_points(900, 100, [WAVE])[0]
    assert len(pts) == 6 and pts[0] == (0, 90) and pts[-1] == (900, 40)  # each step's two corners and the two ends
    bow = [(x, (x / 30) ** 2) for x in range(100)]
    kept = shaping(bow)
    assert 4 < len(kept) < 40 and all(min(abs(y - (y0 + (y1 - y0) * (x - x0) / (x1 - x0))) for (x0, y0), (x1, y1) in zip(kept, kept[1:]) if x0 <= x <= x1) <= 0.25
                                      for x, y in bow)


def test_what_stands_in_a_plot_does_not_overlap_it_but_a_label_on_its_line_does(tmp_path):
    plot = {"id": "p", "kind": "curve", "box": [100, 100, 800, 200], "values": WAVE, "axes": True}
    ok = [{"id": "t", "kind": "text", "box": [120, 120, 200, 40], "text": "window score"},
          {"id": "b", "kind": "bars", "box": [120, 200, 200, 100], "values": [0.2, None, 0.4], "align": "bottom", "fill": "#dbe8f8"}]
    _, found = build(tmp_path, [plot, *ok])
    assert not [m for c, m in found if c == "overlap" and "'p'" in m]
    _, found = build(tmp_path, [plot, dict(ok[0], box=[120, 260, 200, 40])])
    assert [m for c, m in found if c == "overlap" and "'p'" in m]


def test_a_plot_is_no_wall_for_a_line_and_no_empty_panel(tmp_path):
    plot = {"id": "p", "kind": "curve", "box": [300, 60, 500, 300], "values": [0.1, 0.1], "axes": True}
    ends = [{"id": "a", "kind": "box", "box": [60, 100, 120, 60], "text": "A"}, {"id": "b", "kind": "box", "box": [920, 100, 120, 60], "text": "B"}]
    label = {"id": "t", "kind": "text", "box": [320, 70, 160, 30], "text": "score", "in": "p"}
    codes = [c for c, _ in build(tmp_path, [plot, *ends, label], [{"from": "a", "to": "b"}])[1]]
    assert "line-through" not in codes and "panel-empty" not in codes
    through = build(tmp_path, [dict(plot, values=[0.0, 1.0]), *ends], [{"from": "a", "to": "b"}])[1]
    assert any(c == "line-through" for c, _ in through)


def test_the_line_that_makes_the_crossings_is_named(tmp_path):
    els = [{"id": "top", "kind": "box", "box": [540, 10, 120, 40], "text": "Clip"}, {"id": "low", "kind": "box", "box": [540, 440, 120, 40], "text": "Windows"}]
    edges = [{"id": "long", "from": "top", "to": "low"}]
    for k in range(3):
        els += [{"id": f"l{k}", "kind": "box", "box": [60, 90 + 110 * k, 160, 60], "text": f"In {k}"}, {"id": f"r{k}", "kind": "box", "box": [980, 90 + 110 * k, 160, 60], "text": f"Out {k}"}]
        edges.append({"id": f"h{k}", "from": f"l{k}", "to": f"r{k}"})
    said = [m for c, m in build(tmp_path, els, edges)[1] if c == "line-crossings"]
    assert said and "3 of them by line long ('top' → 'low')" in said[0] and "`port` tags" in said[0]
    assert not [m for c, m in build(tmp_path, els[:-4], edges[:-2])[1] if c == "line-crossings"]


def test_a_bar_can_be_absent():
    boxes = bar_boxes(100, 50, [0.5, None, 0.0])
    assert boxes[1] is None and boxes[2][3] == 1.0 and boxes[2][0] > boxes[0][0] * 2


@pytest.mark.parametrize("label,weight,ok", [("λ_t, one per frame", "λ_t", True), ("one per frame: λ_t", "λ_t", True), ("1 − w, per step", "w", False), ("1 − w", "w", False)])
def test_a_weight_may_be_followed_by_a_word_on_it(label, weight, ok):
    assert _weight_on(label, weight) is ok


def test_a_run_gets_cards_it_can_read_from_a_packed_install(tmp_path, monkeypatch):
    from pathlib import Path
    from paperfig import kb
    hits = kb.arrangements(None, None, None, "overview", 2, None)
    here = kb.readable(hits, tmp_path)
    assert all(Path(h["file"]).is_file() for h in here) and not (tmp_path / "kb-cards").exists()
    real = kb.load_kb

    def packed(*a, **k):
        base = real(*a, **k)
        base.cards = {i: dict(c, _file=str(tmp_path / "gone" / f"{i}.json")) for i, c in base.cards.items()}
        return base
    monkeypatch.setattr(kb, "load_kb", packed)
    out = kb.readable(hits, tmp_path)
    assert all(Path(h["file"]).parent.name == "kb-cards" and json.loads(Path(h["file"]).read_text())["id"] == h["id"] for h in out)


@pytest.mark.parametrize("venue,env", [("eccv", "figure"), ("cvpr", "figure*")])
def test_a_one_column_venue_gets_no_starred_float(tmp_path, venue, env):
    from paperfig.run import figure_tex
    (tmp_path / "report.md").write_text('## Caption draft\nThe "gate" opens.\n')
    (tmp_path / "fig.pdf").write_bytes(b"%PDF")
    (tmp_path / "fig.scene.json").write_text('{"width": "double"}')
    tex = figure_tex(tmp_path, {"figure": {"venue": venue, "type": "overview"}, "paper": {"title": "X"}}).read_text()
    assert f"\\begin{{{env}}}[t]" in tex and "width=\\textwidth" in tex and "``gate''" in tex
