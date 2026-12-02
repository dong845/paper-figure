"""Drawing vocabulary (user, 2026-12-02): numbered steps, icons and roles chosen per component, a role cast."""
import json
import xml.etree.ElementTree as ET

import pytest

from paperfig import pipeline as P
from paperfig.blueprint import load
from paperfig.errors import BlueprintError

PV = [{"source": "draft", "ref": "x"}]


def _bp(nodes, edges, layout="row"):
    return {"schema_version": 1, "figure": {"type": "overview", "venue": "ieee-journal", "width": "single"},
            "root": {"id": "root", "layout": {"type": layout, "gap": "normal"}, "children": nodes}, "edges": edges}


def _n(i, label, **k):
    return dict({"id": i, "label": label, "provenance": PV}, **k)


def _e(a, b, **k):
    return dict({"src": a, "dst": b, "provenance": PV}, **k)


def _build(tmp_path, d):
    p = tmp_path / "bp.json"
    p.write_text(json.dumps(d))
    r = P.build(p, "soft-pastel", out_dir=tmp_path / "o", formats=())
    cells = {c.get("id"): c for c in ET.parse(next((tmp_path / "o").glob("*.drawio"))).iter("mxCell")}
    order = [c.get("id") for c in ET.parse(next((tmp_path / "o").glob("*.drawio"))).iter("mxCell")]
    return r, cells, order


def test_an_arrow_step_is_a_disc_drawn_over_its_line(tmp_path):
    d = _bp([_n("a", "Query"), _n("b", "Retriever"), _n("c", "Generator")],
            [_e("a", "b", step="1", label="query"), _e("b", "c", step="2")])
    r, cells, order = _build(tmp_path, d)
    for k in ("e0", "e1"):
        assert f"pfdeco-{k}-step" in cells
        assert order.index(f"pfdeco-{k}-step") > order.index(f"pf-{k}")  # the line never strikes through the number
    assert "1" in cells["pfdeco-e0-step"].get("value") and "2" in cells["pfdeco-e1-step"].get("value")


def test_a_marker_on_an_icon_node_is_drawn_not_dropped(tmp_path):
    """It vanished without a word before (probe, 2026-12-02)."""
    d = _bp([_n("a", "User", visual="icon", icon="user", marker="1"), _n("b", "Retriever", marker="2")],
            [_e("a", "b")])
    _, cells, _ = _build(tmp_path, d)
    assert "pfdeco-a-marker" in cells and "pfdeco-b-marker" in cells


def test_numbered_steps_must_read_one_to_n(tmp_path):
    d = _bp([_n("a", "A", marker="1"), _n("b", "B"), _n("c", "C")], [_e("a", "b", step="3"), _e("b", "c")])
    r, _, _ = _build(tmp_path, d)
    assert any(f.code == "step-sequence" for f in r.report.findings)
    d["edges"][0]["step"] = "2"
    r, _, _ = _build(tmp_path, d)
    assert not any(f.code == "step-sequence" for f in r.report.findings)


def test_a_wide_arrow_takes_no_step():
    d = _bp([_n("a", "A"), _n("b", "B")], [_e("a", "b", wide=True, step="1")])
    with pytest.raises(BlueprintError, match="step"):
        load(d)


def test_priors_tell_an_icon_field_from_a_data_field():
    from paperfig import kb
    agents, mri = kb.priors("llm-agents"), kb.priors("mri-reconstruction")
    assert agents["icons"] >= 0.5 > mri["icons"] and mri["data"] > 0.5
    assert kb.priors("no-such-field")["fallback"]


def _plan_with(vocab):
    from test_plan import brief_v2
    return brief_v2(vocabulary=vocab)


def test_an_icon_field_drawn_in_boxes_needs_a_reason(tmp_path, mini_bp):
    from paperfig import artifacts
    from test_plan import _bp_with_panel
    from test_plan import write
    bpp = write(tmp_path, "bp.json", _bp_with_panel(mini_bp))
    v = {"domain": "llm-agents", "priors": "llm-agents …", "choices": [{"ids": ["enc"], "as": "box", "why": "a block"}]}
    probs = artifacts.validate("figure-plan", write(tmp_path, "p.json", _plan_with(v)), blueprint=bpp)
    assert any("mostly pictures its actors" in p for p in probs), probs
    v["plain_because"] = "every part here is a learned network block; the paper names no actor, tool or environment"
    probs = artifacts.validate("figure-plan", write(tmp_path, "p.json", _plan_with(v)), blueprint=bpp)
    assert not any("vocabulary" in p for p in probs), probs


def test_the_blueprint_draws_what_the_vocabulary_says(tmp_path, mini_bp):
    from paperfig import artifacts
    from test_plan import _bp_with_panel
    from test_plan import write
    bpp = write(tmp_path, "bp.json", _bp_with_panel(mini_bp))
    v = {"domain": "image-restoration", "priors": "image-restoration (17 cards): …", "choices": [{"ids": ["enc"], "as": "icon", "why": "a tool"}]}
    probs = artifacts.validate("figure-plan", write(tmp_path, "p.json", _plan_with(v)), blueprint=bpp)
    assert any("does not draw enc as icon" in p for p in probs), probs


def test_a_cast_sheet_splits_into_exactly_its_roles(tmp_path):
    from PIL import Image, ImageDraw
    from paperfig.errors import PaperFigError
    from paperfig.illustrate import split_cast
    im = Image.new("RGB", (900, 300), "white")
    d = ImageDraw.Draw(im)
    for x in (60, 360, 660):  # three characters with wide gaps; the middle one holds an object with a gap inside
        d.ellipse((x, 40, x + 180, 260), fill="#7c9fd6")
    d.rectangle((560, 120, 575, 140), fill="#374151")  # a held object, close to the middle figure
    outs = [tmp_path / f"r{k}.png" for k in range(3)]
    im.save(tmp_path / "sheet.png")
    split_cast(tmp_path / "sheet.png", 3, outs)
    assert all(p.is_file() for p in outs)
    im2 = Image.new("RGB", (600, 300), "white")
    ImageDraw.Draw(im2).rectangle((50, 50, 550, 250), fill="#7c9fd6")  # two characters drawn touching: one blob
    im2.save(tmp_path / "touch.png")
    with pytest.raises(PaperFigError, match="found 1 separate figures"):
        split_cast(tmp_path / "touch.png", 2, outs[:2])


def test_a_cast_member_must_be_a_role_the_paper_names():
    node = _n("pm", "Product Manager", visual="image", illustrative=True,
              asset={"status": "generated", "cast": "c", "role": "Product Manager", "spec": "holds a clipboard",
                     "grounds": {"ref": "Sec. 3", "quote": "the Architect designs the system"}})
    with pytest.raises(BlueprintError, match="must name the role"):
        load(_bp([node, _n("b", "B")], [_e("pm", "b")]))
    node["asset"]["grounds"]["quote"] = "the Product Manager writes the PRD"
    load(_bp([node, _n("b", "B")], [_e("pm", "b")]))
