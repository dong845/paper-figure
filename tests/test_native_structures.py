"""Grids of cells, graphs and curves drawn natively in a rebuilt scene (2026-12-29): eight recorded runs built them by hand from up to
257 boxes, or pasted them as one SVG that nobody could edit and no check could read."""
import json
import re

import pytest
from PIL import Image

from paperfig import claims
from paperfig.errors import PaperFigError
from paperfig.rebuild import Rebuild


def build(tmp_path, elements, edges=(), **kw):
    Image.new("RGB", (1000, 500), "white").save(tmp_path / "r.png")
    (tmp_path / "scene.json").write_text(json.dumps({"render": "r.png", "print_width_in": 7, "elements": elements, "edges": list(edges)}))
    rb = Rebuild(tmp_path / "scene.json")
    rb.build(tmp_path / "b", formats=(), **kw)
    lint = json.loads((tmp_path / "b" / "fig.lint.json").read_text())["findings"]
    return (tmp_path / "b" / "fig.drawio").read_text(), [(f["code"], f["message"]) for f in lint]


MASK = {"id": "mask", "kind": "cells", "box": [40, 40, 120, 120], "rows": ["x..", "xx.", "xxx"], "called": "the attention mask",
        "colors": {"x": "#a9c7ea/#193d66", ".": "#ffffff"}, "means": {"x": "read", ".": "masked"}, "stroke": "#5b7ba3"}


def test_every_cell_is_a_shape_of_its_own(tmp_path):
    xml, _ = build(tmp_path, [{**MASK, "mark": [[1, 0, 1, 3]]}])
    assert len(re.findall(r'id="mask\.c\d+_\d+"', xml)) == 9
    assert re.search(r'id="mask\.c0_0"[^>]*fillColor=#a9c7ea;strokeColor=#193d66', xml)
    assert re.search(r'id="mask\.c0_1"[^>]*fillColor=#ffffff;strokeColor=#5b7ba3', xml)
    assert 'id="mask.mark0"' in xml


def test_a_space_or_null_leaves_a_cell_out_and_values_tint(tmp_path):
    xml, _ = build(tmp_path, [{"id": "t", "kind": "cells", "box": [40, 40, 200, 30], "values": [0, 1, None, 0.5], "fill": "#336699", "stroke": "#112233", "gap": 4}])
    assert re.findall(r'id="t\.c0_(\d)"[^>]*fillColor=(#\w+)', xml) == [("0", "#ffffff"), ("1", "#336699"), ("3", "#99b2cc")]


@pytest.mark.parametrize("bad, says", [
    ({"rows": ["xx", "x"], "colors": {"x": "#aabbcc"}}, "same length"), ({"rows": ["xy"], "colors": {"x": "#aabbcc"}}, "no entry for 'y'"),
    ({"values": [0.2, 1.4]}, "from 0 to 1"), ({}, "cells take"), ({"values": [0.1, 0.2], "mark": [[0, 1, 1, 2]]}, "outside")])
def test_a_grid_that_cannot_be_drawn_says_why(tmp_path, bad, says):
    with pytest.raises(PaperFigError, match=says):
        build(tmp_path, [{"id": "m", "kind": "cells", "box": [40, 40, 120, 60], "fill": "#aabbcc", "stroke": "#112233", **bad}])


GRAPH = {"id": "g", "kind": "graph", "box": [300, 40, 200, 200], "called": "the sampled graph", "fill": "#d0dff1", "stroke": "#193d66",
         "nodes": {"i": {"at": [0.5, 0.5], "text": "<i>v</i><sub>i</sub>", "r": 20}, "a": [0, 0], "b": [1, 1]},
         "edges": ["a>i", {"pair": "b-i", "weight": 0.5, "line": "dash"}]}


def test_a_graph_is_nodes_with_lines_tied_to_them(tmp_path):
    xml, _ = build(tmp_path, [GRAPH])
    assert len(re.findall(r'id="g\.n\d"', xml)) == 3
    assert re.search(r'id="g\.e0"[^>]*endArrow=block[^>]*source="g\.n1" target="g\.n0"', xml)
    assert re.search(r'id="g\.e1"[^>]*endArrow=none[^>]*dashed=1[^>]*source="g\.n2" target="g\.n0"', xml)
    with pytest.raises(PaperFigError, match="joins two of its nodes"):
        build(tmp_path, [{**GRAPH, "edges": ["a-z"]}])


def test_a_line_that_stops_beside_a_graph_is_seen(tmp_path):
    box = {"id": "enc", "kind": "box", "box": [700, 100, 160, 80], "text": "Encoder", "fill": "#eef4fb", "stroke": "#193d66"}
    _, lint = build(tmp_path, [GRAPH, box], [{"from": "g", "to": "enc"}])
    assert any(c == "line-end-invisible" and "'g'" in m for c, m in lint)


def test_curves_are_lines_through_their_values(tmp_path):
    c = {"id": "s", "kind": "curve", "box": [40, 300, 300, 100], "values": [[0, 1, 0.5], [1, 0, 0]], "stroke": ["#193d66", "#c2410c"], "line": ["solid", "dash"], "axes": True}
    xml, _ = build(tmp_path, [c])
    assert set(re.findall(r'id="(s\.\w+)"', xml)) == {"s.l0", "s.l1", "s.axis_x", "s.axis_y"}
    assert re.search(r'id="s\.l0".*?<Array as="points"><mxPoint x="150\.00" y="0\.00"/>', xml)
    xml, _ = build(tmp_path, [{**c, "tracks": True}])  # the second curve has the lower strip to itself
    assert re.search(r'id="s\.l1".*?<mxPoint x="0\.00" y="50\.00" as="sourcePoint"/>', xml)


def test_a_kind_that_does_not_exist_is_named(tmp_path):
    with pytest.raises(PaperFigError, match="no kind 'matrix'"):
        build(tmp_path, [{**MASK, "kind": "matrix"}])


def test_the_claim_check_reads_the_pattern_and_the_edges():
    said = {c["id"].split("#")[0]: c["text"] for c in claims.of_scene({"elements": [MASK, GRAPH]})}
    assert "3 rows × 3 columns of cells, x = read, . = masked: x.. / xx. / xxx" in said["mask"]
    assert "3 nodes with the edges a → v_i, b – v_i (0.5)" in said["g"]


def test_white_codes_nothing_outside_its_own_grid(tmp_path):
    faint = {"id": "w", "kind": "cells", "box": [40, 200, 90, 30], "rows": ["xo"], "colors": {"x": "#cfe8ef", "o": "#ffffff"}, "stroke": "#5b7ba3"}
    solid = {"id": "z", "kind": "solid", "box": [40, 300, 80, 40], "fill": "#cfe8ef", "stroke": "#cfe8ef"}
    blank = {"id": "b", "kind": "solid", "box": [200, 300, 80, 40], "fill": "#ffffff", "stroke": "#cfcfcf"}
    assert not [m for c, m in build(tmp_path, [solid, blank])[1] if c == "cvd-confusable"]
    assert [m for c, m in build(tmp_path, [faint])[1] if c == "cvd-confusable"]


def test_two_blocks_with_words_of_their_own_are_not_told_apart_by_colour_alone(tmp_path):
    blocks = [{"id": i, "kind": "solid", "box": [x, 300, 80, 40], "fill": f, "stroke": f} for i, x, f in (("p", 40, "#bcd5f8"), ("q", 300, "#d5c5ef"))]
    words = [{"id": f"{i}_t", "kind": "text", "box": [x, 350, 80, 30], "text": t} for i, x, t in (("p", 40, "query"), ("q", 300, "key"))]
    assert [m for c, m in build(tmp_path, blocks)[1] if c == "cvd-confusable"]
    assert not [m for c, m in build(tmp_path, blocks + words)[1] if c == "cvd-confusable"]


def test_tiles_and_unseen_wrappers_do_not_touch_anything(tmp_path):
    card = lambda i, x, **k: {"id": i, "kind": "box", "box": [x, 40, 60, 60], "fill": "#eef4fb", "stroke": "#193d66", "snap": False, "align": False, **k}  # noqa: E731
    dot = lambda i, x, p: {"id": i, "kind": "box", "box": [x, 60, 20, 20], "fill": "#d0dff1", "stroke": "#193d66", "in": p, "snap": False}  # noqa: E731
    tiles = [card("a", 40), dot("a1", 60, "a"), card("b", 101), dot("b1", 121, "b")]
    assert not [m for c, m in build(tmp_path, tiles)[1] if c == "near"]
    wide = [card("a", 40), dot("a1", 60, "a"), {**card("b", 101), "box": [101, 40, 160, 60]}, dot("b1", 121, "b")]
    assert [m for c, m in build(tmp_path, wide)[1] if c == "near"]
    unseen = [wide[0], wide[1], {**wide[2], "fill": "none", "stroke": "none"}, {**wide[3], "box": [180, 60, 20, 20]}]
    assert not [m for c, m in build(tmp_path, unseen)[1] if c == "near"]


def test_a_structure_kept_as_a_picture_is_pointed_out(tmp_path):
    (tmp_path / "m.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><rect width="5" height="5"/></svg>')
    _, lint = build(tmp_path, [{"id": "p", "kind": "picture", "box": [40, 40, 60, 60], "src": "m.svg", "depicts": "glyph"}])
    assert [m for c, m in lint if c == "glyph-picture" and "cells" in m]


def test_a_hand_edit_inside_a_structure_is_reported(tmp_path):
    from paperfig.recheck import recheck
    build(tmp_path, [MASK, GRAPH])
    d, scene = tmp_path / "b" / "fig.drawio", tmp_path / "b" / "fig.scene.json"
    assert recheck(d, scene)["changes"] == []
    xml = re.sub(r'<mxCell id="g\.e0".*?</mxCell>', "", d.read_text(), flags=re.S)
    d.write_text(re.sub(r'(id="mask\.c0_0"[^>]*fillColor=)#a9c7ea', r"\1#ffffff", xml))
    said = " ".join(recheck(d, scene)["changes"])
    assert "inside 'mask': 1 part(s) recoloured (c0_0)" in said and "inside 'g': 1 part(s) deleted (e0)" in said
