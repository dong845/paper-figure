"""Graphical abstracts (2026-12-15): each publisher's stated rules, enforced by the rebuild."""
import json

import pytest
from PIL import Image

from paperfig import ga as GA
from paperfig import rebuild as RB
from paperfig import run
from paperfig.errors import PaperFigError


def _scene(tmp_path, ga, **over):
    Image.new("RGB", (1000, 400), "white").save(tmp_path / "r.png")
    s = {"render": "r.png", "ga": ga, "elements": [
        {"id": "a", "kind": "box", "box": [60, 150, 300, 100], "text": "Input", "fill": "#dbeafe", "stroke": "#1d4ed8"},
        {"id": "b", "kind": "box", "box": [620, 150, 300, 100], "text": "Our method", "fill": "#fde68a",
         "stroke": "#b45309"}], "edges": [{"from": "a", "to": "b"}]}
    s.update(over)
    (tmp_path / "scene.json").write_text(json.dumps(s))
    return tmp_path / "scene.json"


def test_profiles_set_width_type_floor_and_font(tmp_path):
    rb = RB.Rebuild(_scene(tmp_path, "cell"))
    assert rb.pw == pytest.approx(4.0) and rb.goal == 12.0 and rb.t["family"] == "Arial"
    rb.build(tmp_path / "o", formats=())
    assert min(pt for pt, _ in rb.min_pt) >= 12.0 - 0.05  # raised to the publisher's 12 pt by construction
    el = RB.Rebuild(_scene(tmp_path, "elsevier"))
    assert el.pw == pytest.approx(1328 / 300) and el.goal == 7.0 and el.t["family"] == "Arial"
    with pytest.raises(PaperFigError, match="print_width_in"):  # JCB states no size: the scene must give one
        RB.Rebuild(_scene(tmp_path, "jcb"))
    assert RB.Rebuild(_scene(tmp_path, "jcb", print_width_in=3.0)).goal == 8.0
    with pytest.raises(PaperFigError, match="unknown graphical-abstract profile"):
        RB.Rebuild(_scene(tmp_path, "nature"))


def test_heading_font_and_data_rules(tmp_path):
    p = _scene(tmp_path, "elsevier", type={"family": "Helvetica"})
    s = json.loads(p.read_text())
    s["elements"].append({"id": "h", "kind": "text", "box": [10, 10, 400, 40], "text": "Graphical Abstract"})
    p.write_text(json.dumps(s))
    rb = RB.Rebuild(p)
    rb.build(tmp_path / "o", formats=())
    codes = {c for _, c, _ in rb._ga_checks({})}
    assert {"ga-font", "ga-heading"} <= codes
    p2 = _scene(tmp_path, "jcb", print_width_in=3.0)  # JCB asks for the label: missing is an error
    rb2 = RB.Rebuild(p2)
    rb2.build(tmp_path / "o2", formats=())
    assert any(c == "ga-heading" and "Label the graphic" in m or c == "ga-heading" for _, c, m in rb2._ga_checks({}))
    assert GA.text_problems("cell", ["A method"], ["xray"])[0][1] == "ga-data"


def test_fit_pads_to_the_ratio_without_scaling_up(tmp_path):
    f = tmp_path / "x.png"
    Image.new("RGB", (1328, 400), "black").save(f)
    w, h, pad = GA.fit(f, "elsevier")
    assert (w, h) == (1328, 531) and 0 < pad < 0.3 and Image.open(f).getpixel((0, 0)) == (255, 255, 255)
    Image.new("RGB", (1200, 1500), "black").save(f)  # taller than square: widened, never shrunk or scaled
    assert GA.fit(f, "cell")[:2] == (1500, 1500)
    Image.new("RGB", (900, 300), "black").save(f)
    with pytest.raises(PaperFigError, match="below elsevier's minimum"):
        GA.fit(f, "elsevier")


def test_run_init_requires_a_profile_for_a_graphical_abstract(tmp_path):
    (tmp_path / "p.pdf").write_bytes(b"%PDF-1.4")
    with pytest.raises(PaperFigError, match="--ga"):
        run.init(tmp_path / "a", "auto", "graphical-abstract", draft=str(tmp_path / "p.pdf"), path="render")
    with pytest.raises(PaperFigError, match="render path"):
        run.init(tmp_path / "b", "auto", "graphical-abstract", draft=str(tmp_path / "p.pdf"), path="engine", ga="cell")
    with pytest.raises(PaperFigError, match="graphical abstract"):
        run.init(tmp_path / "c", "auto", "overview", draft=str(tmp_path / "p.pdf"), path="render", ga="cell")
    d = run.init(tmp_path / "d", "auto", "graphical-abstract", draft=str(tmp_path / "p.pdf"), path="render", ga="cell",
                 ai_permission="the editor's e-mail")  # Elsevier's titles forbid AI tools here (tests/test_ai_policy.py)
    assert json.loads((d / "run.json").read_text())["figure"]["ga"] == "cell"
    t = run.init(tmp_path / "t", "auto", "taxonomy", draft=str(tmp_path / "p.pdf"))
    assert json.loads((t / "run.json").read_text())["path"] == "survey" and run.points(json.loads((t / "run.json").read_text())) == ("delivery",)
