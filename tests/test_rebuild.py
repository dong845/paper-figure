"""Render-led rebuild (user, 2026-12-11): a concept render's composition and palette, rebuilt as editable draw.io."""
import json
import xml.etree.ElementTree as ET

import pytest
from PIL import Image, ImageDraw

from paperfig import rebuild as RB
from paperfig.errors import PaperFigError


def _render(path):
    """A flat 'render': a tinted panel with a header band, two boxes, a photo-like picture on white."""
    im = Image.new("RGB", (800, 400), "white")
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((20, 20, 780, 380), 14, fill="#f3ebfd", outline="#8b6fd6", width=3)
    d.rectangle((22, 22, 778, 80), fill="#cbaaf0")
    d.rounded_rectangle((80, 160, 260, 240), 10, fill="#e8e9ec", outline="#6b7280", width=2)
    d.rounded_rectangle((480, 160, 660, 240), 10, fill="#f3aa7b", outline="#e8782a", width=2)
    for i in range(40):  # a textured picture
        d.line((300, 150 + i * 2, 420, 150 + i * 2), fill=(i * 6, 40, 200 - i * 4), width=2)
    im.save(path)
    return path


def test_detect_finds_the_drawn_boxes(tmp_path):
    regs = RB.detect(_render(tmp_path / "r.png"))
    boxes = [(r["x"], r["y"], r["w"], r["h"]) for r in regs]
    assert any(abs(x - 82) <= 3 and abs(y - 162) <= 3 and abs(w - 177) <= 4 for x, y, w, h in boxes), boxes
    assert any(abs(x - 482) <= 3 and abs(w - 177) <= 4 for x, y, w, h in boxes), boxes


def test_an_estimated_box_snaps_to_the_drawn_edges():
    import numpy as np
    from PIL import Image as I
    im = I.new("RGB", (300, 200), "white")
    ImageDraw.Draw(im).rectangle((50, 40, 210, 150), fill="#e8e9ec", outline="#374151", width=2)
    a = np.asarray(im).astype(int)
    x, y, w, h = RB._snap(a, [58, 33, 145, 124])  # off by 5-8 px on every side
    assert abs(x - 50) <= 2 and abs(y - 40) <= 2 and abs(x + w - 211) <= 2 and abs(y + h - 151) <= 2


def _scene(tmp_path, **over):
    s = {"render": "r.png", "print_width_in": 7.0,
         "elements": [
             {"id": "panel", "kind": "panel", "box": [20, 20, 761, 361], "band": 60, "text": "Stage"},
             {"id": "a", "kind": "box", "box": [80, 160, 181, 81], "in": "panel", "text": "encoder"},
             {"id": "b", "kind": "box", "box": [480, 160, 181, 81], "in": "panel", "text": "decoder"},
             {"id": "pic", "kind": "picture", "box": [300, 148, 121, 82], "in": "panel", "snap": False},
         ],
         "edges": [{"from": "a", "to": "pic"}, {"from": "pic", "to": "b"}]}
    s.update(over)
    _render(tmp_path / "r.png")
    p = tmp_path / "scene.json"
    p.write_text(json.dumps(s))
    return p


def test_colours_come_from_the_render(tmp_path):
    rb = RB.Rebuild(_scene(tmp_path))
    assert rb.els["b"].fill.lower() == "#f3aa7b"
    assert rb.els["a"].stroke != "none"


def test_build_writes_editable_drawio_with_attached_lines(tmp_path):
    res = RB.Rebuild(_scene(tmp_path)).build(tmp_path / "out", formats=("png",))
    root = ET.parse(res["drawio"]).getroot()
    cells = {c.get("id"): c for c in root.iter("mxCell")}
    assert "page" not in cells  # the delivered file is cropped to its content
    assert cells["a"].get("parent") == "panel"  # children move with their panel in draw.io
    edges = [c for c in cells.values() if c.get("edge") == "1"]
    assert {(e.get("source"), e.get("target")) for e in edges} == {("a", "pic"), ("pic", "b")}
    assert "swimlane" in cells["panel"].get("style")
    assert res["min_text_pt"] > 5.5
    assert (tmp_path / "out" / "fig.compare.png").is_file()


def test_unknown_parent_is_refused(tmp_path):
    p = _scene(tmp_path)
    s = json.loads(p.read_text())
    s["elements"][1]["in"] = "nowhere"
    p.write_text(json.dumps(s))
    with pytest.raises(PaperFigError, match="unknown"):
        RB.Rebuild(p)
