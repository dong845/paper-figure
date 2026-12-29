"""Render-led rebuild (user, 2026-12-11): a concept render's composition and palette, rebuilt as editable draw.io."""
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path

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


@pytest.mark.parametrize("name", ["map", "filter", "sort", "every", "values", "length", "constructor"])
def test_an_id_drawio_cannot_load_is_refused_by_name(tmp_path, name):
    # draw.io keeps cells under their ids in a JavaScript array: such an id breaks every export with "Export failed" alone
    p = _scene(tmp_path)
    s = json.loads(p.read_text())
    s["elements"].append({"id": name, "kind": "box", "box": [80, 260, 100, 60], "in": "panel", "text": "x"})
    p.write_text(json.dumps(s))
    with pytest.raises(PaperFigError, match=f"'{name}'.*draw.io"):
        RB.Rebuild(p)


def test_a_label_is_measured_at_the_size_it_is_drawn(tmp_path):
    """Type is raised to 7 pt at the print width, a title to 1.15 of its labels; the boxes were measured before that, so two titles ran into
    each other on a delivered-looking page and the lint said nothing (2026-12-25)."""
    from paperfig.measure import measure
    two = [{"id": "l", "kind": "text", "box": [20, 20, 200, 30], "text": "Fine-grained encoding", "role": "title"},
           {"id": "r", "kind": "text", "box": [230, 20, 330, 30], "text": "Complementary alignment (stage 1)", "role": "title"}]
    p = _scene(tmp_path, elements=two, edges=[], print_width_in=3.3, type={"title": 18, "label": 16, "small": 16})
    rb = RB.Rebuild(p)
    assert rb.t["title"] > 24  # raised: 16 px would print 4.8 pt
    for e in rb.els.values():
        assert e.box[2] == pytest.approx(measure(e.spec["text"], rb.t["title"], True, rb.t["title_family"])[0] + 4)
    res = rb.build(tmp_path / "o", formats=())
    assert any(f["code"] == "overlap" for f in json.loads((tmp_path / "o" / "fig.lint.json").read_text())["findings"]), res


def test_a_low_lane_still_has_a_tint(tmp_path):
    p = _scene(tmp_path)
    s = json.loads(p.read_text())
    s["elements"].append({"id": "low", "kind": "lane", "box": [90, 170, 20, 14], "snap": False})
    p.write_text(json.dumps(s))
    assert RB.Rebuild(p).els["low"].fill.lower() == "#e8e9ec"


def test_a_flat_grid_needs_no_layers():
    from paperfig.solids import solid_cells
    k = {"fill": "#ffffff", "stroke": "#000000"}
    assert solid_cells(80, 40, 0, (4, 2), **k) == solid_cells(80, 40, 0, (4, 2, 0), **k)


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


# ---- the render path in the run directory (paperfig run) ----

def _render_run(tmp_path):
    from paperfig import run
    (tmp_path / "p.pdf").write_bytes(b"%PDF-1.4")
    return run.init(tmp_path / "r", mode="auto", figure_type="overview", venue="cvpr", draft=str(tmp_path / "p.pdf"),
                    path="render")


def test_render_path_has_its_own_confirmation_points(tmp_path):
    from paperfig import run
    d = _render_run(tmp_path)
    run.decide(d, "concept", "B", "auto", "fewest structural errors")
    with pytest.raises(PaperFigError, match="render path"):
        run.decide(d, "blueprint", "continue", "auto", "x")
    e = run.init(tmp_path / "e", mode="auto", figure_type="overview", venue="cvpr", draft=str(tmp_path / "p.pdf"))
    run.decide(e, "blueprint", "continue", "auto", "the engine path is the API default (older callers)")


def test_cli_starts_render_runs_by_default(tmp_path):
    import subprocess
    import sys
    (tmp_path / "p.pdf").write_bytes(b"%PDF-1.4")
    r = subprocess.run([sys.executable, "-m", "paperfig", "run", "init", str(tmp_path / "r"), "--mode", "auto",
                        "--type", "overview", "--venue", "cvpr", "--draft", str(tmp_path / "p.pdf")],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert json.loads((tmp_path / "r" / "run.json").read_text())["path"] == "render"


def test_check_reruns_the_scene_gate_on_the_last_build(tmp_path):
    from paperfig import run
    d = _render_run(tmp_path)
    s = json.loads(_scene(tmp_path).read_text())
    s["render"] = str(tmp_path / "r.png")
    (d / "scene.json").write_text(json.dumps(s))
    res = RB.Rebuild(d / "scene.json").build(d / "build" / "r1", formats=("png",))
    assert not res["ok"]  # the picture does not say what it depicts
    lint = d / "build" / "r1" / "fig.lint.json"
    crit = d / "critic" / "r1.json"
    crit.write_text(json.dumps({"viewed_png": True, "scores": {}, "issues": []}))
    run.record_round(d, 1, lint, crit)
    probs = run.check(d, final=True)
    assert any("picture-depicts" in p for p in probs), probs
    assert any("missing content.md" in p for p in probs) and any("concepts/*.png" in p for p in probs)
    assert not any("blueprint" in p or "figure_plan" in p or "samples" in p for p in probs), probs
    s["elements"][-1]["depicts"] = "icon"
    (d / "scene.json").write_text(json.dumps(s))
    probs = run.check(d, final=True)
    assert any("scene.json changed after the last build" in p for p in probs), probs


def test_a_build_nobody_recorded_is_not_the_figure(tmp_path):
    """Two redrawn figures were handed over from build/r3 and r4 while every check still read r2 (2026-12-25)."""
    import os

    from paperfig import run
    d = _render_run(tmp_path)
    s = dict(json.loads(_scene(tmp_path).read_text()), render=str(tmp_path / "r.png"))
    for n in (1, 2):
        b = d / "build" / f"r{n}"
        b.mkdir(parents=True)
        (b / "fig.scene.json").write_text(json.dumps(s))
        (b / "fig.lint.json").write_text(json.dumps({"ok": True, "counts": {"error": 0}}))
    os.utime(d / "build" / "r1" / "fig.scene.json", (1, 1))
    crit = d / "critic" / "r1.json"
    crit.write_text(json.dumps({"viewed_png": True, "scores": {}, "issues": []}))
    run.record_round(d, 1, d / "build" / "r1" / "fig.lint.json", crit)
    said = lambda: [p for p in run.check(d) if "build/r2" in p]  # noqa: E731
    assert len(said()) == 1 and "run round" in said()[0]
    run.record_round(d, 2, d / "build" / "r2" / "fig.lint.json", None, "the user asked for another colour", by_user=True)
    assert not said()


# ---- what the first blind run (ISTA-Net, 2026-12-11) ran into ----

def test_a_transparent_render_is_read_on_white_not_as_its_hidden_noise(tmp_path):
    import numpy as np
    a = np.zeros((40, 60, 4), np.uint8)
    a[..., :3] = np.random.default_rng(0).integers(0, 255, (40, 60, 3))  # noise under alpha 0
    a[10:30, 20:40] = (200, 40, 40, 255)  # one opaque red box
    p = tmp_path / "r.png"
    Image.fromarray(a, "RGBA").save(p)
    rgb = np.asarray(RB._open_rgb(p))
    assert (rgb[0, 0] == 255).all() and tuple(rgb[20, 30]) == (200, 40, 40)
    assert RB.flatten(p) and Image.open(p).mode == "RGB" and (tmp_path / "r.rgba.png").is_file()
    assert not RB.flatten(p)


def test_print_width_from_the_venue(tmp_path):
    p = _scene(tmp_path)
    s = json.loads(p.read_text())
    del s["print_width_in"]
    s.update(venue="cvpr", width="single")
    p.write_text(json.dumps(s))
    from paperfig.pipeline import load_formats
    rb = RB.Rebuild(p)
    assert rb.pw == load_formats()["cvpr"]["columnwidth_in"]
    assert "print_width_in" not in rb.s  # the build's copy stays the scene as written (run check compares them)


def test_small_text_takes_the_element_colour(tmp_path):
    p = _scene(tmp_path)
    s = json.loads(p.read_text())
    s["elements"][1].update(text="encoder<br><small>conv</small>", color="#ffffff")
    p.write_text(json.dumps(s))
    res = RB.Rebuild(p).build(tmp_path / "out", formats=())
    from paperfig.markup import SMALL_COLOR
    cell = [c for c in ET.parse(res["drawio"]).getroot().iter("mxCell") if c.get("id") == "a"][0]
    assert SMALL_COLOR not in cell.get("value") and "#ffffff" in cell.get("value")


def test_overlapping_elements_are_flagged(tmp_path):
    p = _scene(tmp_path)
    s = json.loads(p.read_text())
    s["elements"].append({"id": "t", "kind": "text", "box": [90, 170, 150, 40], "in": "panel", "text": "a long label"})
    p.write_text(json.dumps(s))
    res = RB.Rebuild(p).build(tmp_path / "out", formats=())
    lint = json.loads((tmp_path / "out" / "fig.lint.json").read_text())
    assert any(f["code"] == "overlap" for f in lint["findings"]), lint["findings"]


# ---- style references (render path, user 2026-12-11) ----

def test_style_refs_rank_the_field_by_design_quality():
    from paperfig import kb
    hits = kb.style_refs("mri-reconstruction", "overview", "cvpr", n=6)
    assert hits and all(h["quality"] >= 4 for h in hits)
    assert "domain mri-reconstruction" in hits[0]["why"]  # the field's own well-made figure first
    assert all(h["palette"] for h in hits[:3])
    assert len({h["id"].rsplit("-fig", 1)[0] for h in hits}) == len(hits)  # one figure per paper


LIMITS = "A method figure for CVPR, white background, wide (aspect about 2.4 : 1); the smallest text at least 1/70 of the image width tall."


def _manifest(tmp_path, style_paras, refs, content="CONTENT: draw the encoder and the decoder.", picked_refs=True):
    items = [{"slide": i + 1, "filename": f"concept-{c}.png", "style_ref": r,
              "prompt": f"COMPOSITION: arrangement {c}.\n\n{content}\n\n{para}\n\n{LIMITS}"}
             for i, (c, para, r) in enumerate(zip("abc", style_paras, refs))]
    (tmp_path / "m.json").write_text(json.dumps(items))
    st = {"candidates": [{"n": 1, "palette": ["#e48967", "#c22120", "#536c39"]},
                         {"n": 2, "palette": ["#5b8def", "#f3a66a", "#ded5f3"]}], "picked": [1, 2]}
    (tmp_path / "style").mkdir(exist_ok=True)  # RUN/refs/style/style.json beside RUN/refs/refs.json
    (tmp_path / "style" / "s.json").write_text(json.dumps(st))
    (tmp_path / "refs.json").write_text(json.dumps({"picked": ["2010.11929"] if picked_refs else []}))
    return tmp_path / "m.json", tmp_path / "style" / "s.json"


def test_concept_prompts_must_carry_a_picked_references_look(tmp_path):
    generic = "A polished method figure, rounded panels with tinted fills."
    m, s = _manifest(tmp_path, [generic] * 3, [1, 2, 1])
    probs = RB.check_concepts(m, s)
    assert sum("no 'STYLE:'" in p for p in probs) == 3
    good = ["STYLE: salmon panels #e48967, red rules #c22120, serif type.",
            "STYLE: blue boxes #5b8def with orange #f3a66a highlights, sans.",
            "STYLE: olive #536c39 frames and #c22120 accents, neuron glyphs."]
    m, s = _manifest(tmp_path, good, [1, 2, 1])
    assert RB.check_concepts(m, s) == []
    m, s = _manifest(tmp_path, [good[0]] * 3, [1, 1, 1])
    assert any("same STYLE paragraph" in p for p in RB.check_concepts(m, s))
    m, s = _manifest(tmp_path, ["STYLE: blue #000000 and #111111."] + good[1:], [1, 2, 1])
    assert any("measured colours" in p for p in RB.check_concepts(m, s))


def test_slanted_lines_and_lines_through_elements_are_flagged(tmp_path):
    """User, 2026-12-11: the zoom lines to an opened phase ran slanted across the figure."""
    p = _scene(tmp_path)
    s = json.loads(p.read_text())
    s["edges"].append({"from": "a", "to": "b", "via": [[170, 300], [570, 120]]})  # a diagonal leg
    s["edges"].append({"from": [60, 200], "to": [700, 200], "arrow": "none"})  # straight through a, pic and b
    p.write_text(json.dumps(s))
    RB.Rebuild(p).build(tmp_path / "out", formats=())
    codes = [f["code"] for f in json.loads((tmp_path / "out" / "fig.lint.json").read_text())["findings"]]
    assert "line-slanted" in codes and "line-through" in codes
    p2 = _scene(tmp_path / "clean") if (tmp_path / "clean").mkdir() is None else None
    RB.Rebuild(p2).build(tmp_path / "clean" / "out", formats=())
    codes = [f["code"] for f in json.loads((tmp_path / "clean" / "out" / "fig.lint.json").read_text())["findings"]]
    assert "line-slanted" not in codes and "line-through" not in codes


def test_trapezoids_keep_their_lines_on_the_facing_side(tmp_path):
    """draw.io turns a shape's connection points with its direction: an encoder's exit at its right edge must be
    written as the turned point, or the line leaves from the bottom (measured, 2026-12-11)."""
    p = _scene(tmp_path)
    s = json.loads(p.read_text())
    s["elements"][1].update(shape="trapezoid", taper="in")
    s["edges"] = [{"id": "x", "from": "a", "to": "b"}]
    p.write_text(json.dumps(s))
    res = RB.Rebuild(p).build(tmp_path / "out", formats=())
    edge = [c for c in ET.parse(res["drawio"]).getroot().iter("mxCell") if c.get("id") == "x"][0]
    st = edge.get("style")
    assert "exitX=0.5000" in st and "exitY=0.0000" in st, st


def test_a_stub_is_not_a_drawn_fact(tmp_path):
    """ReMemSplat blind run: inputs drawn as labelled stubs (`from: [x, y]` + `of`) counted as drawn from their source."""
    p = _scene(tmp_path)
    s = json.loads(p.read_text())
    s["edges"].append({"id": "stub", "from": [300, 330], "to": "b", "of": ["a", "b"]})  # starts nowhere near 'a'
    s["edges"].append({"id": "branch", "from": [280, 195], "to": "b", "via": [[280, 300], [570, 300]], "of": ["a", "b"]})
    p.write_text(json.dumps(s))
    RB.Rebuild(p).build(tmp_path / "out", formats=())
    found = json.loads((tmp_path / "out" / "fig.lint.json").read_text())["findings"]
    stubs = [f["message"] for f in found if f["code"] == "line-stub"]
    assert len(stubs) == 1 and "line stub " in stubs[0], stubs  # the branch off the a→pic line is fine


def test_a_line_that_leaves_another_part_than_it_names_says_so(tmp_path):
    p = _scene(tmp_path)
    s = json.loads(p.read_text())
    s["elements"].append({"id": "sum", "kind": "op", "symbol": "+", "box": [420, 330, 28, 28]})
    s["edges"].append({"id": "x", "from": "sum", "to": "b", "of": ["a", "b"]})
    p.write_text(json.dumps(s))
    rb = RB.Rebuild(p)
    rb.build(tmp_path / "out", formats=())
    said = [m for _, c, m in rb._line_problems() if c == "line-stub"]
    assert len(said) == 1 and "leaves 'sum'" in said[0] and "bare point" not in said[0]


def test_colours_of_a_sliver_are_read_without_a_warning():
    import warnings

    import numpy as np
    a = np.full((60, 60, 3), 255, np.uint8)
    a[20:21, 10:50] = (30, 60, 120)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        RB._colors(a, (10, 20, 40, 1))
        RB._colors(a, (10, 5, 1, 40))


# ---- leaving out (user, 2026-12-11: "学会取舍") ----

def _fact_scene(tmp_path, must):
    p = _scene(tmp_path)
    s = json.loads(p.read_text())
    s["elements"][-1]["depicts"] = "icon"
    s["facts"] = {"must_draw": must}
    p.write_text(json.dumps(s))
    (tmp_path / "facts.json").write_text(json.dumps({"facts": [
        {"id": "f1", "from": "a", "to": "b", "quote": "q", "ref": "r"},        # both drawn: must be a path
        {"id": "f2", "from": "a", "to": "hidden_op", "quote": "q", "ref": "r"},  # a detail left out
        {"id": "f3", "from": "b", "to": "a", "quote": "q", "ref": "r"}]}))      # drawn but wired the other way
    return json.loads(p.read_text()), tmp_path / "facts.json"


def test_drawn_facts_must_be_right_and_details_may_be_left_out(tmp_path):
    s, facts = _fact_scene(tmp_path, ["a", "b"])
    found = RB.check_scene(s, facts)
    codes = [c for _, c, _ in found]
    assert "fact-reversed" in codes or "fact-missing" in codes  # f3: both ends drawn, wrong direction
    assert not any("hidden_op" in m for sev, _, m in found if sev == "error")  # f2: a detail, not an error
    assert any("1 details left out (f2 a→hidden_op)" in m for _, c, m in found if c == "facts-covered")
    s["facts"]["must_draw"] = ["a", "b", "hidden_op"]
    assert any(c == "must-draw-missing" for _, c, _ in RB.check_scene(s, facts))


def test_density_is_judged_against_published_figures(tmp_path):
    p = _scene(tmp_path)
    s = json.loads(p.read_text())
    for i in range(70):  # far above any published overview's p75
        s["elements"].append({"id": f"t{i}", "kind": "text", "box": [30 + 10 * (i % 70), 300, 8, 8], "in": "panel",
                              "text": "x", "size": 6})
    p.write_text(json.dumps(s))
    RB.Rebuild(p).build(tmp_path / "out", formats=())
    lint = json.loads((tmp_path / "out" / "fig.lint.json").read_text())
    assert lint["stats"]["text_lines"] >= 70
    # 2026-12-16: crowding is text per area. At 7 in wide these 70 lines are ~2.9 / sq in (below p75): reported as
    # reading effort; the same text in a single column is crowded and refused (a warning was delivered over, 2026-12-25).
    assert any(f["code"] == "density" and f["severity"] == "info" for f in lint["findings"])
    s["print_width_in"] = 3.3
    p.write_text(json.dumps(s))
    RB.Rebuild(p).build(tmp_path / "out2", formats=())
    lint2 = json.loads((tmp_path / "out2" / "fig.lint.json").read_text())
    assert any(f["code"] == "density" and f["severity"] == "error" for f in lint2["findings"])


def test_the_leak_check_finds_a_paper_by_its_name(tmp_path):
    """A guidance line that described a benchmark paper's own figure by name ("ReMemSplat's authors: …") passed the
    id-only check and leaked into a blind run (2026-12-11)."""
    from paperfig.bench import guidance_citing
    (tmp_path / "SKILL.md").write_text("one token shape, coloured by source (ToyNet's authors: grey, blue)\n")
    assert guidance_citing("2699.00001", root=tmp_path, name="toynet")
    assert not guidance_citing("2699.00001", root=tmp_path, name="othernet")
    # whole words only (2026-12-12: "eado" matched "instead of" and "readout", "ct-navigator" matched across words)
    (tmp_path / "SKILL.md").write_text("draw it instead of a readout; CT-Navigator's tool calls\n")
    assert not guidance_citing("2699.00001", root=tmp_path, name="eado")
    assert guidance_citing("2699.00001", root=tmp_path, name="ct-navigator")


# ---- space and loops (user, 2026-12-12: "处理空间分配，消除面板空白、缩短回环长线") ----

def _codes(tmp_path, s):
    p = tmp_path / "scene.json"
    p.write_text(json.dumps(s))
    RB.Rebuild(p).build(tmp_path / "out", formats=())
    return [f["code"] for f in json.loads((tmp_path / "out" / "fig.lint.json").read_text())["findings"]]


def test_an_empty_panel_is_flagged_and_fit_closes_it(tmp_path):
    s = json.loads(_scene(tmp_path).read_text())
    s["elements"] = [e for e in s["elements"] if e["id"] not in ("b", "pic")]  # the panel keeps one box of three
    s["edges"] = []
    assert "panel-empty" in _codes(tmp_path, s)
    s["elements"][0]["fit"] = True
    assert "panel-empty" not in _codes(tmp_path, s)
    rb = RB.Rebuild(tmp_path / "scene.json")
    panel, a = rb.els["panel"], rb.els["a"]
    assert panel.box[2] < 300 and panel.box[0] < a.box[0] and panel.src[2] > 700  # fitted, colours from the render box


def test_a_loop_around_the_figure_is_flagged_and_a_port_pair_is_a_connection(tmp_path):
    s = json.loads(_scene(tmp_path).read_text())
    s["elements"][-1]["depicts"] = "icon"
    s["edges"].append({"id": "loop", "from": "b", "to": "a", "via": [[570, 370], [170, 370]]})
    s["edges"].append({"id": "loop2", "from": "b", "to": "a", "via": [[570, 140], [170, 140]], "line": "dash"})
    codes = _codes(tmp_path, s)
    assert "line-detour" in codes or "line-parallel" in codes
    s["edges"] = s["edges"][:2]
    s["elements"] += [{"id": "p_out", "kind": "port", "box": [600, 260, 120, 30], "in": "panel", "text": "→ next",
                       "joins": "p_in", "snap": False},
                      {"id": "p_in", "kind": "port", "box": [40, 100, 120, 30], "in": "panel", "text": "next →",
                       "joins": "p_out", "snap": False}]
    s["edges"] += [{"from": "b", "to": "p_out"}, {"from": "p_in", "to": "a"}]
    (tmp_path / "f.json").write_text(json.dumps({"facts": [{"id": "f", "from": "b", "to": "a", "quote": "q", "ref": "r"}]}))
    found = RB.check_scene(s, tmp_path / "f.json")
    assert not any(sev == "error" for sev, _, _ in found), found  # b reaches a through the port pair
    s["elements"][-1]["joins"] = "nowhere"
    assert any(c == "port-unpaired" for _, c, _ in RB.check_scene(s, None))


def test_a_line_through_a_panel_title_is_flagged(tmp_path):
    s = json.loads(_scene(tmp_path).read_text())
    s["elements"][0]["text"] = "Stage one title"
    s["edges"].append({"id": "x", "from": [40, 10], "to": "a", "via": [[40, 50], [60, 50], [60, 200]]})
    s["edges"][-1]["of"] = ["a", "a"]
    s["elements"][0]["indent"] = 20
    assert "line-through" in _codes(tmp_path, s)


# ---- what the MARS blind run (arXiv 2611.12508, 2026-12-12) ran into ----

def test_concept_prompts_put_the_composition_first_size_the_type_and_wait_for_the_references(tmp_path):
    good = ["STYLE: salmon panels #e48967, red rules #c22120, serif type.",
            "STYLE: blue boxes #5b8def with orange #f3a66a highlights, sans.",
            "STYLE: olive #536c39 frames and #c22120 accents, neuron glyphs."]
    m, s = _manifest(tmp_path, good, [1, 2, 1])
    assert RB.check_concepts(m, s) == []
    items = json.loads(m.read_text())
    for it in items:  # the content first, no type size: what the MARS prompts did
        comp, content, style, limits = it["prompt"].split("\n\n")
        it["prompt"] = "\n\n".join([content, comp, style, "A method figure for CVPR, white background."])
    m.write_text(json.dumps(items))
    probs = RB.check_concepts(m, s)
    assert sum("'COMPOSITION:'" in p for p in probs) == 3 and sum("1/N of the image" in p for p in probs) == 3
    m, s = _manifest(tmp_path, good, [1, 2, 1], content="CONTENT: the input on the left, the gate at the right.")
    assert any("places things (left, right" in p for p in RB.check_concepts(m, s))
    m, s = _manifest(tmp_path, good, [1, 2, 1], picked_refs=False)
    assert any("record the references point" in p for p in RB.check_concepts(m, s))


def test_an_operator_quotes_the_equation_that_defines_it(tmp_path):
    s = json.loads(_scene(tmp_path).read_text())
    s["elements"][-1]["depicts"] = "icon"
    s["elements"].append({"id": "mix", "kind": "op", "box": [400, 280, 36, 36], "in": "panel", "symbol": "+"})
    text = tmp_path / "method.txt"
    text.write_text("The fused margin is δ = w sg( δ̃ sem ) + (1 − w) sg( δ̃ res ) where sg stops gradients.")
    found = RB.check_scene(s, None, text)
    assert [c for sev, c, _ in found if sev == "error"] == ["op-grounds"]
    s["elements"][-1]["grounds"] = {"ref": "Eq. (14)", "quote": "δ = w sg( δ̃ res ) + (1 − w) sg( δ̃ sem )"}
    assert any(c == "op-grounds" and "not in the method text" in m for _, c, m in RB.check_scene(s, None, text))
    s["elements"][-1]["grounds"]["quote"] = "δ = w sg( δ̃ sem ) + (1 − w) sg( δ̃ res )"
    assert not any(c == "op-grounds" for _, c, _ in RB.check_scene(s, None, text))


def test_parameter_states_follow_the_analysis(tmp_path):
    """Unmarked means trained (user, 2026-12-12): frozen, tuned and parameter-free parts are marked once the parts mix."""
    s = json.loads(_scene(tmp_path).read_text())
    s["elements"][-1]["depicts"] = "icon"
    ana = tmp_path / "analysis.json"
    ana.write_text(json.dumps({"components": [{"id": "a", "params": "frozen"}, {"id": "b", "params": "trainable"}]}))
    codes = lambda: [(sev, c) for sev, c, _ in RB.check_scene(s, None, None, ana) if c.startswith("state")]  # noqa: E731
    assert codes() == [("warn", "state-unmarked")]  # only the frozen part: a trained one stays unmarked
    s["elements"][1]["state"] = "frozen"
    s["elements"][2]["state"] = "tuned"
    assert codes() == [("error", "state-wrong")]
    s["elements"][2]["state"] = "trainable"  # draws nothing, contradicts nothing
    assert codes() == []
    ana.write_text(json.dumps({"components": [{"id": "a", "params": "none"}, {"id": "b", "params": "trainable"}]}))
    s["elements"][1].pop("state")
    assert codes() == [("warn", "state-unmarked")]  # a parameter-free part unmarked would read as trained


def test_every_code_in_the_figure_has_a_legend_entry(tmp_path):
    """User, 2026-12-12: the circled − and Σ belong in the legend, not only the snowflake and the flame."""
    s = json.loads(_scene(tmp_path).read_text())
    s["elements"][-1]["depicts"] = "icon"
    s["elements"][1]["state"] = "frozen"
    s["elements"][2]["state"] = "none"
    s["elements"].append({"id": "d", "kind": "op", "box": [400, 300, 30, 30], "in": "panel", "symbol": "−"})
    s["edges"].append({"from": "a", "to": "b", "line": "dash"})
    msgs = [m for _, c, m in RB.check_scene(s) if c == "legend-missing"]
    assert len(msgs) == 4 and any("'−'" in m for m in msgs) and any("dash lines" in m for m in msgs)
    assert any("snowflake" in m for m in msgs) and any("dashed border" in m for m in msgs)
    s["elements"] += [{"id": "k1", "kind": "key", "symbol": "−", "box": [30, 330, 24, 24]},
                      {"id": "k2", "kind": "key", "line": "dash", "box": [60, 330, 40, 24]},
                      {"id": "k3", "kind": "key", "state": "frozen", "box": [110, 330, 24, 24]},
                      {"id": "k4", "kind": "key", "state": "none", "box": [140, 330, 30, 24]}]
    assert not any(c == "legend-missing" for _, c, _ in RB.check_scene(s))
    p = tmp_path / "scene.json"
    p.write_text(json.dumps(s))
    RB.Rebuild(p).build(tmp_path / "out", formats=())
    cells = _cells(tmp_path / "out" / "fig.drawio")
    assert "dashed=1" in cells["b"].get("style")  # parameter-free: a dashed border
    assert cells["k1.op"].get("value") == "−" and cells["k2.line"].get("edge") == "1" and "k3.state0" in cells


def test_a_legend_line_is_drawn_like_the_lines_it_names(tmp_path):
    # a finely dotted sample beside coarse dashes: the reader looks for a line the figure does not have
    s = json.loads(_scene(tmp_path).read_text())
    s["edges"].append({"id": "t", "from": "a", "to": "b", "line": "dot", "width": 3})
    s["elements"].append({"id": "k", "kind": "key", "line": "dot", "box": [60, 330, 40, 24]})
    p = tmp_path / "scene.json"
    p.write_text(json.dumps(s))
    RB.Rebuild(p).build(tmp_path / "out", formats=())
    cells = _cells(tmp_path / "out" / "fig.drawio")
    look = [{k: v for k, v in (x.split("=") for x in cells[c].get("style").split(";") if "=" in x)
             if k in ("dashPattern", "strokeWidth")} for c in ("k.line", "t")]
    assert look[0]["dashPattern"] == look[1]["dashPattern"] and float(look[0]["strokeWidth"]) == float(look[1]["strokeWidth"]) == 3


def _cells(path):
    return {c.get("id"): c for c in ET.parse(path).getroot().iter("mxCell")}


def _geo(c):
    g = c.find("mxGeometry")
    return [float(g.get(k)) for k in ("x", "y", "width", "height")]


def test_state_icons_sit_inside_their_block_as_native_shapes(tmp_path):
    s = json.loads(_scene(tmp_path).read_text())
    s["elements"][-1]["depicts"] = "icon"
    s["elements"][1].update(state="tuned", box=[80, 120, 181, 160], snap=False)  # tall: icons above the label
    s["elements"][2].update(state="frozen", box=[480, 180, 181, 44], snap=False)  # short: left of the label
    s["elements"].append({"id": "lg", "kind": "key", "state": "tuned", "box": [30, 330, 24, 24]})
    p = tmp_path / "scene.json"
    p.write_text(json.dumps(s))
    RB.Rebuild(p).build(tmp_path / "out", formats=())
    cells = _cells(tmp_path / "out" / "fig.drawio")
    for box_id, n in (("a", 2), ("b", 1)):
        bx, by, bw, bh = _geo(cells[box_id])
        for k in range(n):
            c = cells[f"{box_id}.state{k}"]
            assert "shape=stencil(" in c.get("style") and "shape=image" not in c.get("style")
            x, y, w, h = _geo(c)
            assert bx <= x and x + w <= bx + bw and by <= y and y + h <= by + bh, (box_id, k)
    assert "spacingTop" in cells["a"].get("style") and "spacingLeft" in cells["b"].get("style")
    assert "lg.state0" in cells and "lg.state1" not in cells  # a legend entry shows the state's one icon


def test_structures_are_drawn_natively_cell_by_cell_and_render_crops_of_them_are_refused(tmp_path):
    """User, 2026-12-12: the DoG blocks cut from the render did not line up; every component, down to each small
    cell of a block, must be editable."""
    s = json.loads(_scene(tmp_path).read_text())
    s["elements"][-1]["depicts"] = "glyph"
    assert any(c == "glyph-raster" for _, c, _ in RB.check_scene(s))
    s["elements"][-1]["src"] = "cube.png"  # a crop saved as a file is still a raster
    assert any(c == "glyph-raster" for _, c, _ in RB.check_scene(s))
    s["elements"][-1] = {"id": "pic", "kind": "solid", "box": [300, 140, 120, 100], "in": "panel", "depth": 20,
                         "grid": [5, 4, 3], "marks": 0.3, "fill": "#7fb2ea", "stroke": "#1f3a5f"}
    s["elements"] += [{"id": "frames", "kind": "stack", "box": [90, 280, 120, 80], "in": "panel", "n": 4,
                       "toward": "left"},
                      {"id": "more", "kind": "dots", "box": [230, 310, 30, 6], "in": "panel"}]
    assert not any(c == "glyph-raster" for _, c, _ in RB.check_scene(s))
    p = tmp_path / "scene.json"
    p.write_text(json.dumps(s))
    RB.Rebuild(p).build(tmp_path / "out", formats=())
    cells = _cells(tmp_path / "out" / "fig.drawio")
    kids = lambda pid: [c for c in cells.values() if c.get("parent") == pid]  # noqa: E731
    assert len(kids("pic")) == 5 * 4 + 5 * 3 + 3 * 4 + 3  # every front, top and side cell + three outlines
    assert len(kids("frames")) == 4 and len(kids("more")) == 3
    assert not any("shape=image" in (c.get("style") or "") for c in cells.values())
    assert sum("fillColor=#7fb2ea" in c.get("style") for c in kids("pic")) >= 5 * 4 * 0.6  # recolourable cells


def test_a_blocks_cells_tile_its_faces_exactly():
    from paperfig.solids import solid_cells, stack_front
    cells = solid_cells(120, 100, 20, (4, 5, 2), fill="#7fb2ea", stroke="#1f3a5f")
    front = [c for c in cells if c["id"].startswith("f") and "_" in c["id"]]
    assert len(front) == 20 and abs(sum(c["geo"][2] * c["geo"][3] for c in front) - 100 * 80) < 1e-6
    assert max(c["geo"][0] + c["geo"][2] for c in cells) <= 120 + 1e-6 and min(c["geo"][1] for c in cells) >= -1e-6
    assert stack_front([0, 0, 100, 80], 3, 10, "left") == [20, 20, 80, 60]
    assert stack_front([0, 0, 100, 80], 3, 10) == [0, 20, 80, 60]


def test_a_run_with_code_always_needs_a_code_analysis(tmp_path):
    """With code the analyst always runs, in verify mode when the draft carries the architecture (SKILL ① step 2):
    a blind run (2026-12-15) skipped it and never compared paper and code."""
    from paperfig import run
    (tmp_path / "p.pdf").write_bytes(b"%PDF-1.4")
    (tmp_path / "repo").mkdir()
    d = run.init(tmp_path / "r", mode="auto", figure_type="overview", venue="cvpr", draft=str(tmp_path / "p.pdf"),
                 code=str(tmp_path / "repo"), path="render")
    assert any("missing analysis.code.json" in p for p in run.check(d))
    e = run.init(tmp_path / "e", mode="auto", figure_type="overview", venue="cvpr", draft=str(tmp_path / "p.pdf"),
                 path="render")
    assert not any("analysis.code.json" in p for p in run.check(e))  # no code: nothing to compare
    c = run.init(tmp_path / "c", mode="auto", figure_type="overview", venue="cvpr", code=str(tmp_path / "repo"),
                 path="render")
    assert any("missing analysis.code.json" in p for p in run.check(c))


def test_a_box_too_small_for_its_state_icons_says_so_instead_of_squashing_its_label(tmp_path):
    s = json.loads(_scene(tmp_path).read_text())
    s["elements"][-1]["depicts"] = "icon"
    s["elements"][1].update(state="tuned", box=[80, 180, 70, 30], snap=False, text="encoder")
    s["elements"].append({"id": "lg", "kind": "key", "state": "tuned", "box": [30, 330, 24, 24]})
    s["elements"].append({"id": "lg2", "kind": "key", "state": "frozen", "box": [60, 330, 24, 24]})
    codes = _codes(tmp_path, s)
    assert "state-room" in codes
    cells = _cells(tmp_path / "out" / "fig.drawio")
    assert "a.state0" not in cells and "spacingLeft=0" in cells["a"].get("style")


def test_a_stack_of_frames_shows_a_frame_on_every_sheet(tmp_path):
    """User, 2026-12-12: only the front frame showed the face, the sheets behind were blank."""
    s = json.loads(_scene(tmp_path).read_text())
    s["elements"][-1]["depicts"] = "icon"
    s["elements"] += [{"id": "clip_stack", "kind": "stack", "box": [60, 250, 130, 110], "in": "panel", "n": 4,
                       "offset": 8, "toward": "left", "depicts": "data"}]
    assert any(c == "stack-blank" for _, c, _ in RB.check_scene(s))
    s["elements"].append({"id": "clip", "kind": "picture", "box": [84, 274, 106, 86], "in": "clip_stack", "snap": False,
                          "depicts": "data", "illustrative": True})
    assert not any(c == "stack-blank" for _, c, _ in RB.check_scene(s))
    p = tmp_path / "scene.json"
    p.write_text(json.dumps(s))
    RB.Rebuild(p).build(tmp_path / "out", formats=())
    cells = _cells(tmp_path / "out" / "fig.drawio")
    frames = sorted(k for k in cells if k.startswith("clip_stack.frame"))
    assert frames == ["clip_stack.frame1", "clip_stack.frame2", "clip_stack.frame3"]  # the front is the picture
    order = list(cells)  # each frame right after its own sheet: nearer sheets cover farther frames
    assert order.index("clip_stack.frame3") < order.index("clip_stack.sheet2") < order.index("clip_stack.frame2")


def test_a_quoted_label_is_not_a_position(tmp_path):
    """CT-Navigator run, 2026-12-12: the label "top-3 annotated slices" was read as a placement word."""
    good = ["STYLE: salmon panels #e48967, red rules #c22120, serif type.",
            "STYLE: blue boxes #5b8def with orange #f3a66a highlights, sans.",
            "STYLE: olive #536c39 frames and #c22120 accents, neuron glyphs."]
    m, s = _manifest(tmp_path, good, [1, 2, 1], content='CONTENT: the retrieval card reads "top-3 annotated slices".')
    assert RB.check_concepts(m, s) == []


def test_a_bend_on_the_targets_edge_enters_that_side_and_the_last_leg_stays_straight(tmp_path):
    """EADO run, 2026-12-12: a bend exactly on a box's top edge sent the line to the far side, through the box; pulling
    the last bend onto the target's axis left the leg before it slanted."""
    s = json.loads(_scene(tmp_path).read_text())
    s["elements"][-1]["depicts"] = "icon"
    bx, by, bw, bh = 480, 160, 181, 81  # box b, kept exactly where it is given
    s["elements"][2]["snap"] = False
    s["edges"] = [{"id": "top", "from": "a", "to": "b", "via": [[170, 120], [560, 120], [560, by]]},
                  {"id": "near", "from": "a", "to": "b", "via": [[170, 100], [565, 100]]}]
    p = tmp_path / "scene.json"
    p.write_text(json.dumps(s))
    rb = RB.Rebuild(p)
    rb.build(tmp_path / "out", formats=())
    lines = {lid: pts for lid, pts, _ in rb.lines}
    end, top = lines["top"][-1], rb.els["b"].box[1]
    assert end[1] == pytest.approx(top, abs=0.5)  # entered from the top, not through the box from below
    for lid in ("top", "near"):
        pts = lines[lid]
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            assert abs(x0 - x1) < 0.5 or abs(y0 - y1) < 0.5, (lid, pts)  # every leg axis-aligned


def test_an_svg_picture_is_embedded_as_svg(tmp_path):
    from paperfig.rebuild import _data_uri
    f = tmp_path / "g.svg"
    f.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><rect width="10" height="10"/></svg>')
    assert _data_uri(f).startswith("data:image/svg+xml,")


def test_panel_subtitle_moved_colours_and_readable_tags(tmp_path):
    """EADO run, 2026-12-12: a <br><small> subtitle overlapped the title, a moved panel sampled white, port tags printed
    below the 7 pt goal."""
    s = json.loads(_scene(tmp_path).read_text())
    s["elements"][-1]["depicts"] = "icon"
    s["elements"][0].update(subtitle="(parameter-free, built once)", band=30)
    s["elements"] += [{"id": "p1", "kind": "port", "box": [600, 300, 120, 30], "in": "panel", "text": "→ next",
                       "joins": "p2", "snap": False},
                      {"id": "p2", "kind": "port", "box": [40, 300, 120, 30], "in": "panel", "text": "next →",
                       "joins": "p1", "snap": False}]
    codes = _codes(tmp_path, s)
    assert "band-short" in codes
    cells = _cells(tmp_path / "out" / "fig.drawio")
    assert "parameter-free, built once" in cells["panel"].get("value")
    s["elements"][1].update(box=[80, 290, 181, 60], snap=False)  # moved down onto white
    plain = RB.Rebuild(_write(tmp_path, s)).els["a"].fill
    s["elements"][1]["sample_at"] = [80, 160, 181, 81]
    kept = RB.Rebuild(_write(tmp_path, s)).els["a"].fill
    assert kept != plain


def _write(tmp_path, s):
    p = tmp_path / "scene.json"
    p.write_text(json.dumps(s))
    return p


def test_port_tags_default_to_the_reading_size(tmp_path):
    s = json.loads(_scene(tmp_path).read_text())
    s["elements"][-1]["depicts"] = "icon"
    s["elements"] += [{"id": "p1", "kind": "port", "box": [600, 300, 160, 40], "in": "panel", "text": "→ next",
                       "joins": "p2", "snap": False},
                      {"id": "p2", "kind": "port", "box": [40, 300, 160, 40], "in": "panel", "text": "next →",
                       "joins": "p1", "snap": False}]
    rb = RB.Rebuild(_write(tmp_path, s))
    rb.build(tmp_path / "out", formats=())
    assert all(pt >= RB.GOAL_PT - 0.01 for pt, who in rb.min_pt if who in ("p1", "p2"))


def test_an_ellipse_box_is_a_circle_not_a_capped_rounded_square(tmp_path):
    s = json.loads(_scene(tmp_path).read_text())
    s["elements"][-1]["depicts"] = "icon"
    s["elements"].append({"id": "n1", "kind": "chip", "box": [40, 40, 40, 40], "in": "panel", "text": "<b>1</b>",
                          "shape": "ellipse", "snap": False})
    p = _write(tmp_path, s)
    RB.Rebuild(p).build(tmp_path / "out", formats=())
    assert "shape=ellipse" in _cells(tmp_path / "out" / "fig.drawio")["n1"].get("style")


def test_print_checks_colour_codes_contrast_and_line_weights(tmp_path):
    """User, 2026-12-12: the render path had lost the engine's colour-blind, greyscale and contrast checks."""
    s = json.loads(_scene(tmp_path).read_text())
    s["elements"][-1]["depicts"] = "icon"
    s["elements"][1].update(fill="#9ca3af", text="encoder<br><small>frozen</small>", color="#6b7280", snap=False)
    s["edges"] = [{"from": "a", "to": "pic", "color": "#d62728"}, {"from": "pic", "to": "b", "color": "#2ca02c",
                                                                    "width": 0.2}]
    rb = RB.Rebuild(_write(tmp_path, s))
    rb.build(tmp_path / "out", formats=())
    codes = {f["code"]: f for f in json.loads((tmp_path / "out" / "fig.lint.json").read_text())["findings"]}
    assert "cvd-confusable" in codes  # red/green lines merge for deuteranopes
    assert codes["text-contrast"]["severity"] in ("warn", "error")
    assert "thin-line" in codes
    # by construction: type at least 7 pt and lines at least 0.6 pt at the print width
    assert rb.t["label"] * rb.k >= RB.GOAL_PT - 0.05
    cells = _cells(tmp_path / "out" / "fig.drawio")
    e0 = next(c for k, c in cells.items() if c.get("edge") == "1" and "#d62728" in (c.get("style") or ""))
    w = float(re.search(r"strokeWidth=([0-9.]+)", e0.get("style")).group(1))
    assert w * rb.k >= RB.LINE_PT - 0.01


def test_an_operator_is_checked_against_its_equations_form(tmp_path):
    """MARS r1 drew δ = w·sg(δ̃_sem) + (1 − w)·sg(δ̃_res) as '+' fed by w with solid lines; the facts gate passed it."""
    ana = tmp_path / "analysis.json"
    ana.write_text(json.dumps({"components": [{"id": "na"}, {"id": "nb"}, {"id": "g"}, {"id": "mix"}],
                               "equations": [{"id": "eq_mix", "text": "d = w sg(a) + (1 - w) sg(b)", "relates": ["mix"],
                                              "form": {"op": "weighted_sum", "output": "mix", "terms": [
                                                  {"from": "na", "weight": "w", "detached": True},
                                                  {"from": "nb", "weight": "1 − w", "detached": True}]}}]}))
    def scene(symbol="Σ", lines="dash", labels=True):
        els = [{"id": "na", "kind": "box", "box": [0, 0, 80, 40]}, {"id": "nb", "kind": "box", "box": [0, 200, 80, 40]},
               {"id": "g", "kind": "box", "box": [200, 100, 60, 40]},
               {"id": "mix", "kind": "op", "box": [120, 105, 30, 30], "symbol": symbol, "eq": "eq_mix"}]
        if labels:
            els += [{"id": "l1", "kind": "text", "box": [140, 60, 20, 20], "text": "<i>w</i>"},
                    {"id": "l2", "kind": "text", "box": [140, 160, 40, 20], "text": "1 − <i>w</i>"}]
        edges = [{"from": "na", "to": "mix", "via": [[135, 20]], "line": lines},
                 {"from": "nb", "to": "mix", "via": [[135, 220]], "line": lines}, {"from": "g", "to": "mix"}]
        return {"elements": els, "edges": edges, "codes": {"stop_gradient": "dash"}}
    form = lambda s: [m for sev, c, m in RB.check_scene(s, None, None, ana) if c == "op-form"]  # noqa: E731
    assert form(scene()) == []
    assert any("draws '×'" in m for m in form(scene(symbol="×")))
    assert sum("label its line" in m for m in form(scene(labels=False))) == 2
    assert sum("not the stop-gradient" in m for m in form(scene(lines="solid"))) == 2
    assert not any(c == "op-grounds" for _, c, _ in RB.check_scene(scene(), None, None, ana))  # eq grounds it
    assert RB._weight_on("LN<sub>j</sub> W<sub>j</sub>", "W_j") and not RB._weight_on("1 − w", "w")


def test_a_weight_may_multiply_its_term_in_an_operator_of_its_own(tmp_path):
    """F = αX + (1 − α)Y drawn the textbook way — each term through a ⊗ that its weight enters, then the ⊕ — failed as
    "no line into it", and the run passed only by calling the ⊗ a drawing of X's encoder (blind run 2026-12-25)."""
    ana, facts = tmp_path / "analysis.json", tmp_path / "facts.json"
    ana.write_text(json.dumps({"components": [{"id": "na"}, {"id": "nb"}, {"id": "g"}, {"id": "mix"}],
                               "equations": [{"id": "eq_mix", "text": "d = w a + (1 - w) b", "relates": ["mix"],
                                              "form": {"op": "weighted_sum", "output": "mix", "terms": [
                                                  {"from": "na", "weight": "w"}, {"from": "nb", "weight": "1 − w"}]}}]}))
    facts.write_text(json.dumps({"facts": [{"id": f"{a}->mix", "from": a, "to": "mix", "direct": True, "quote": "q", "ref": "Eq. 1"}
                                           for a in ("na", "nb", "g")]}))

    def scene(mid="op", labels=("w", "1 − w")):
        els = [{"id": "na", "kind": "box", "box": [0, 0, 80, 40]}, {"id": "nb", "kind": "box", "box": [0, 200, 80, 40]},
               {"id": "g", "kind": "box", "box": [200, 100, 60, 40]},
               {"id": "m1", "kind": mid, "box": [120, 5, 30, 30], "symbol": "×"},
               {"id": "m2", "kind": mid, "box": [120, 205, 30, 30], "symbol": "×"},
               {"id": "mix", "kind": "op", "box": [320, 105, 30, 30], "symbol": "+", "eq": "eq_mix"}]
        edges = [{"from": "na", "to": "m1"}, {"from": "nb", "to": "m2"}, {"from": "g", "to": "m1", "label": labels[0]},
                 {"from": "g", "to": "m2", "label": labels[1]}, {"from": "m1", "to": "mix"}, {"from": "m2", "to": "mix"}]
        return {"elements": els, "edges": edges, "facts": {"must_draw": ["na", "nb", "g", "mix"]}}

    def found(s):
        return [(c, m) for sev, c, m in RB.check_scene(s, facts, None, ana) if sev == "error" and c in ("op-form", "fact-missing")]
    assert found(scene()) == []
    assert sum("label its line" in m for _, m in found(scene(labels=("", "")))) == 2
    assert sum("label its line" in m for _, m in found(scene(labels=("1 − w", "w")))) == 2  # the weights swapped
    assert {c for c, _ in found(scene(mid="box"))} == {"op-form", "fact-missing"}  # a module between them is not one step


def test_a_papers_second_figure_keeps_the_first_ones_components(tmp_path):
    """A paper's figures read as one set (user, 2026-12-12)."""
    s = json.loads(_scene(tmp_path).read_text())
    s["elements"][-1]["depicts"] = "icon"
    RB.Rebuild(_write(tmp_path, s)).build(tmp_path / "first", formats=())
    second = tmp_path / "second"
    second.mkdir()
    _render(second / "r.png")
    s2 = json.loads(json.dumps(s))
    s2["family"] = str(tmp_path / "first" / "fig.drawio")
    s2["elements"][1].update(fill="#f59e0b", text="enc.")  # same component, another colour and name
    (second / "scene.json").write_text(json.dumps(s2))
    RB.Rebuild(second / "scene.json").build(second / "out", formats=())
    msgs = [f["message"] for f in json.loads((second / "out" / "fig.lint.json").read_text())["findings"]
            if f["code"] == "family-mismatch"]
    assert msgs and "'a' is filled" in msgs[0] and "'a' reads" in msgs[0]
    assert any("fill #" in r for r in RB.palette(tmp_path / "first" / "fig.drawio"))


def test_a_family_render_describes_the_earlier_figure(tmp_path):
    good = ["STYLE: the earlier figure: blue panels #d6e9fc, grey blocks #e1e2e1, serif type.",
            "STYLE: the earlier figure: blue panels #d6e9fc, grey blocks #e1e2e1, serif type, wider.",
            "STYLE: the earlier figure: blue panels #d6e9fc, grey blocks #e1e2e1, serif type, taller."]
    m, s = _manifest(tmp_path, good, ["family", "family", "family"])
    assert RB.check_concepts(m, s) == []
    m, s = _manifest(tmp_path, ["STYLE: like the earlier figure."] * 3, ["family"] * 3)
    assert sum("family render" in p for p in RB.check_concepts(m, s)) == 3


def test_delivery_writes_a_latex_float_with_the_caption(tmp_path):
    from paperfig.run import figure_tex
    out = tmp_path / "deliver"
    out.mkdir()
    (out / "fig.pdf").write_bytes(b"%PDF-1.4")
    (out / "fig.scene.json").write_text(json.dumps({"width": "double"}))
    (out / "report.md").write_text("## Figure\nx\n\n## Caption draft\nOverview of *ToyNet*: a 50% cut of ℓ<sub>res</sub>"
                                   " & more.\n\nEdit: open `fig.drawio` in draw.io.\n")
    tex = figure_tex(out, {"paper": {"title": "ToyNet: a test"}, "figure": {"type": "overview"}}).read_text()
    assert "\\begin{figure*}" in tex and "width=\\textwidth" in tex and "\\label{fig:toynet-overview}" in tex
    assert "\\textit{ToyNet}" in tex and "50\\%" in tex and "$\\ell_{\\mathrm{res}}$" in tex and "\\&" in tex
    assert "Edit:" not in tex


def test_blind_pairs_are_scored_against_the_authors_and_a_baseline(tmp_path):
    """The preference is a vote of readers who are given no criteria, half of them with the figures in the other order (2026-12-25): one judge with a
    rubric preferred ours where four free readers were split, and praised the flaw all four named."""
    from paperfig import bench
    assert bench._order("x", "s") == bench._order("x", "s")  # the hidden order is reproducible
    (tmp_path / "judgments").mkdir()
    (tmp_path / "key.json").write_text(json.dumps({"p1": {"A": "ours", "B": "authors"}, "p2": {"A": "authors", "B": "ours"}}))

    def read(p, name, pref, worst=("flat",)):
        (tmp_path / "judgments" / f"{p}.{name}.json").write_text(json.dumps({
            "preferred": pref, "sure": 60, "A": {"strong": [], "weak": list(worst), "remember": "a"}, "B": {"strong": [], "weak": ["dense"], "remember": "b"}}))

    def facts(p, **sides):
        (tmp_path / "judgments" / f"{p}.facts.json").write_text(json.dumps({
            "scores": {s: {"faithfulness": 4, "information": 4} for s in "AB"},
            "differences": [{"in": s, "class": c, "what": "x", "quote": "q"} for s, cs in sides.items() for c in cs]}))
    for name, pref in (("pair-1", "A"), ("pair-2", "A"), ("swapped-1", "B"), ("swapped-2", "A")):  # swapped: ours is B there
        read("p1", name, pref)
    for name, pref in (("pair-1", "A"), ("swapped-1", "A")):  # the upper one each time: that is the place, not the figure
        read("p2", name, pref)
    facts("p1", A=["choice"], B=["error", "error"])
    facts("p2", B=["error", "missing", "authors-only"])
    r = bench.score(tmp_path)
    p1, p2 = r["papers"]["p1"], r["papers"]["p2"]
    assert p1["votes"] == {"ours": 3, "authors": 1, "tie": 0} and p1["outcome"] == "win"
    assert p2["votes"] == {"ours": 1, "authors": 1, "tie": 0} and p2["outcome"] == "tie"
    assert p1["errors_authors"] == 2 and p1["errors_ours"] == 0 and p2["errors_ours"] == 1
    assert p2["differences_ours"] == {"error": 1, "missing": 1, "authors-only": 1}  # a missing real photo is not a mistake
    assert "flat" in p1["weak_ours"] and "dense" in p1["weak_ours"]  # what the readers said of ours, whichever place it had
    assert r["summary"]["wins"] == 1 and r["summary"]["ties"] == 1 and r["summary"]["votes_ours"] == 4
    base = tmp_path / "base.json"
    base.write_text(json.dumps(r))
    for name, pref in (("pair-1", "B"), ("pair-2", "B"), ("swapped-1", "A")):
        read("p1", name, pref)
    facts("p1", A=["error"], B=["error", "error"])
    r2 = bench.score(tmp_path, base)
    assert any("WORSE p1: win → loss" in w for w in r2["vs_baseline"]["worse"])
    assert any("WORSE p1: faithfulness errors 0 → 1" in w for w in r2["vs_baseline"]["worse"])
    old = json.loads(base.read_text())
    del old["papers"]["p1"]["votes"]  # a baseline judged with the old rubric: its preference is not comparable
    base.write_text(json.dumps(old))
    r3 = bench.score(tmp_path, base)
    assert not any("win → loss" in w for w in r3["vs_baseline"]["worse"]) and any("another judge" in n for n in r3["notes"])


def test_a_preference_read_in_one_order_only_is_refused(tmp_path):
    from paperfig import bench
    from paperfig.errors import PaperFigError
    (tmp_path / "judgments").mkdir()
    (tmp_path / "key.json").write_text(json.dumps({"p1": {"A": "ours", "B": "authors"}}))
    (tmp_path / "judgments" / "p1.pair-1.json").write_text(json.dumps({"preferred": "A"}))
    with pytest.raises(PaperFigError, match="swapped"):
        bench.score(tmp_path)


def test_field_conventions_and_compositions_from_published_arrangements(tmp_path):
    from paperfig.kb import conventions
    c = conventions(None, "overview")
    assert c["n"] > 100 and 0 < c["losses_drawn"] < 1 and c["aspect"]["p25"] < c["aspect"]["p75"]
    assert conventions("no-such-field", "overview")["n"] == 0
    good = ["STYLE: salmon panels #e48967, red rules #c22120, serif type.",
            "STYLE: blue boxes #5b8def with orange #f3a66a highlights, sans.",
            "STYLE: olive #536c39 frames and #c22120 accents, neuron glyphs."]
    m, s = _manifest(tmp_path, good, [1, 2, 1])
    (tmp_path / "arrangements.json").write_text("[]")  # the run asked kb arrangements: compositions must cite it
    assert any("composition_ref" in p for p in RB.check_concepts(m, s))
    from paperfig.kb import load_kb
    a, b, c3 = list(load_kb().cards)[:3]
    items = json.loads(m.read_text())
    for it, ref in zip(items, (a, b, a)):
        it["composition_ref"] = ref
    m.write_text(json.dumps(items))
    assert any("same arrangement" in p for p in RB.check_concepts(m, s))
    items[2]["composition_ref"] = c3
    m.write_text(json.dumps(items))
    assert RB.check_concepts(m, s) == []
    items[2]["composition_ref"] = "no-such-paper-2024-fig3"
    m.write_text(json.dumps(items))
    assert any("no-such-paper-2024-fig3" in p for p in RB.check_concepts(m, s))
    (tmp_path / "cards").mkdir()
    (tmp_path / "cards" / "no-such-paper-2024-fig3.json").write_text("{}")  # a card the scout made in this run
    assert RB.check_concepts(m, s) == []


def test_too_many_colours_against_published_figures(tmp_path):
    s = json.loads(_scene(tmp_path).read_text())
    s["elements"][-1]["depicts"] = "icon"
    hues = ["#e6194b", "#3cb44b", "#ffe119", "#4363d8", "#f58231", "#911eb4", "#46f0f0", "#f032e6", "#bcf60c", "#008080"]
    for k, h in enumerate(hues):
        s["elements"].append({"id": f"c{k}", "kind": "box", "box": [40 + 70 * k, 300, 60, 40], "in": "panel", "fill": h,
                              "snap": False})
    assert "palette-busy" in _codes(tmp_path, s)


# ---- next stage (2026-12-13): the renders compared before the pick; type hierarchy ----
def test_three_renders_need_a_cold_comparison_and_the_picked_ones_changes_answered(tmp_path):
    from paperfig import run
    d = _render_run(tmp_path)
    (d / "concepts").mkdir(exist_ok=True)
    for k in "abc":
        Image.new("RGB", (40, 20), "white").save(d / "concepts" / f"concept-{k}.png")
    probs = lambda: [p for p in run.check(d) if "review.json" in p or "names no render" in p]  # noqa: E731
    assert any("missing concepts/review.json" in p for p in probs())
    sc = {"contribution": 4, "clarity": 3, "craft": 4}
    rev = {"renders": {k: {"scores": sc, "changes": [{"change": f"move {k}"}]} for k in "ab"}, "ranking": ["a", "b"]}
    (d / "concepts" / "review.json").write_text(json.dumps(rev))
    got = probs()
    assert any("render 'c' was not reviewed" in p for p in got) and any("ranking" in p for p in got)
    rev["renders"]["c"] = {"scores": {**sc, "craft": 9}, "changes": []}
    rev["ranking"] = ["b", "a", "c"]
    (d / "concepts" / "review.json").write_text(json.dumps(rev))
    assert [p for p in probs() if "craft" in p]  # a score outside 1–5
    rev["renders"]["c"]["scores"] = sc
    (d / "concepts" / "review.json").write_text(json.dumps(rev))
    assert probs() == []  # before the pick, nothing to answer yet
    run.decide(d, "concept", "B (concept-b.png); level: clean overview", "auto", "best shows the gate")
    assert run.chosen_render(json.loads((d / "run.json").read_text())) == "b"
    assert any("change 1 for the picked render 'b'" in p for p in probs())
    rev["renders"]["b"]["changes"][0]["resolution"] = "applied: the gate has its own row"
    (d / "concepts" / "review.json").write_text(json.dumps(rev))
    assert probs() == []
    run.decide(d, "concept", "the second one", "user", "liked it")
    assert any("names no render" in p for p in probs())


def test_one_render_needs_no_comparison(tmp_path):
    from paperfig import run
    d = _render_run(tmp_path)
    (d / "concepts").mkdir(exist_ok=True)
    Image.new("RGB", (40, 20), "white").save(d / "concepts" / "concept-a.png")
    assert not any("review.json" in p for p in run.check(d))


def test_peers_print_at_one_size_and_titles_lead(tmp_path):
    long = "a much longer label that has to shrink to fit"
    p = _scene(tmp_path, elements=[
        {"id": "panel", "kind": "panel", "box": [20, 20, 761, 361], "band": 60, "text": "Stage"},
        {"id": "a", "kind": "box", "box": [80, 160, 181, 81], "in": "panel", "text": "encoder"},
        {"id": "b", "kind": "box", "box": [480, 160, 181, 81], "in": "panel", "text": long},
    ], edges=[{"from": "a", "to": "b"}])
    rb = RB.Rebuild(p)
    rb.build(tmp_path / "o", formats=())
    codes = [c for _, c, _ in rb._type_checks()]
    assert "type-peers" in codes
    p2 = _scene(tmp_path, elements=[
        {"id": "panel", "kind": "panel", "box": [20, 20, 761, 361], "band": 60, "text": "Stage", "size": 20},
        {"id": "a", "kind": "box", "box": [80, 160, 181, 81], "in": "panel", "text": "enc"},
        {"id": "b", "kind": "box", "box": [480, 160, 181, 81], "in": "panel", "text": "dec"},
    ], edges=[{"from": "a", "to": "b"}])
    rb2 = RB.Rebuild(p2)
    rb2.build(tmp_path / "o2", formats=())
    found = [c for _, c, _ in rb2._type_checks()]
    assert found == ["type-title"], found
    p3 = _scene(tmp_path, elements=[  # alike labels, title larger: quiet
        {"id": "panel", "kind": "panel", "box": [20, 20, 761, 361], "band": 60, "text": "Stage"},
        {"id": "a", "kind": "box", "box": [80, 160, 181, 81], "in": "panel", "text": "enc"},
        {"id": "b", "kind": "box", "box": [480, 160, 181, 81], "in": "panel", "text": "dec"},
    ], edges=[{"from": "a", "to": "b"}])
    rb3 = RB.Rebuild(p3)
    rb3.build(tmp_path / "o3", formats=())
    assert rb3._type_checks() == []


def test_fast_tier_drops_the_agent_steps_but_not_the_checks(tmp_path):
    from paperfig import run
    (tmp_path / "p.pdf").write_bytes(b"%PDF-1.4")
    with pytest.raises(PaperFigError, match="render-path"):
        run.init(tmp_path / "e", mode="auto", figure_type="overview", venue="cvpr", draft=str(tmp_path / "p.pdf"),
                 path="engine", tier="fast")
    d = run.init(tmp_path / "r", mode="auto", figure_type="overview", venue="cvpr", draft=str(tmp_path / "p.pdf"),
                 path="render", tier="fast")
    (d / "concepts").mkdir(exist_ok=True)
    for k in "ab":
        Image.new("RGB", (40, 20), "white").save(d / "concepts" / f"concept-{k}.png")
    (d / "concepts" / "manifest.json").write_text(json.dumps(
        [{"slide": i, "filename": f"concept-{k}.png", "prompt": "COMPOSITION: x"} for i, k in enumerate("ab", 1)]))
    probs = run.check(d)
    assert not any("review.json" in p for p in probs)  # no concept critic on the fast tier
    assert not any("render(s)" in p for p in probs)  # two renders are enough
    lint = tmp_path / "l.json"
    lint.write_text(json.dumps({"ok": True, "counts": {"error": 0, "warn": 0}}))
    with pytest.raises(PaperFigError, match="own audit"):
        run.record_round(d, 1, lint, None, note="ok")
    run.record_round(d, 1, lint, None, note="audit: each operator against its equation, legend complete; fixed e3 dash")
    (d / "report.md").write_text("## Figure\n## Omitted\n## References\n## Rounds\n## Open issues\n## Placeholders\n"
                                 "## Caption draft\n")
    assert any("fast tier" in p for p in run.check(d))
    (d / "report.md").write_text((d / "report.md").read_text() + "Made on the fast tier: not independently reviewed.\n")
    assert not any("fast tier" in p for p in run.check(d))
    full = run.init(tmp_path / "f", mode="auto", figure_type="overview", venue="cvpr", draft=str(tmp_path / "p.pdf"),
                    path="render")
    with pytest.raises(PaperFigError, match="--critic"):  # the full tier still needs its independent review
        run.record_round(full, 1, lint, None, note="audit: each operator against its equation, legend complete")


def test_concept_decisions_parse_only_when_unambiguous():
    from paperfig.run import chosen_render
    rec = lambda t: {"decisions": [{"point": "concept", "decision": t}]}  # noqa: E731
    assert chosen_render(rec("B (concept-b.png); level: clean overview")) == "b"
    assert chosen_render(rec("A (concept-a.png)")) == "a"
    assert chosen_render(rec("Concept C")) == "c" and chosen_render(rec("option b")) == "b"
    assert chosen_render(rec("B — but concept-a.png")) is None  # two renders named: ask for a clear one
    assert chosen_render(rec("A then B")) is None
    assert chosen_render(rec("the second one")) is None


def test_fast_tier_records_a_user_revision(tmp_path):
    from paperfig import run
    (tmp_path / "p.pdf").write_bytes(b"%PDF-1.4")
    d = run.init(tmp_path / "r", mode="interactive", figure_type="overview", venue="cvpr",
                 draft=str(tmp_path / "p.pdf"), path="render", tier="fast")
    lint = tmp_path / "l.json"
    lint.write_text(json.dumps({"ok": True, "counts": {"error": 0}}))
    run.record_round(d, 1, lint, None, note="audit: operators against equations, legend complete")
    run.record_round(d, 2, lint, None, note="make the gate larger", by_user=True)
    assert json.loads((d / "run.json").read_text())["rounds"][-1]["by_user"] is True


# ---- 2026-12-15: a drawn line must be a stated flow (the facts gate checks only the other direction) ----
def _unstated_case(tmp_path, edges, drawn_as=None, extra=()):
    an = {"components": [{"id": i} for i in ("enc", "dec", "head", "loss", "blk")] + [{"id": "part", "parent": "blk"}],
          "data_flow": [{"from": "enc", "to": "dec"}, {"from": "dec", "to": "head"}, {"from": "head", "to": "loss"},
                        {"from": "enc", "to": "part"}]}
    (tmp_path / "analysis.draft.json").write_text(json.dumps(an))
    els = [{"id": i, "kind": "box", "box": [0, 0, 10, 10]} for i in ("enc", "dec", "head", "loss")]
    els += [{"id": "op1", "kind": "op", "box": [0, 0, 5, 5]}, {"id": "blk", "kind": "panel", "box": [0, 0, 50, 50]},
            {"id": "part", "kind": "box", "box": [1, 1, 5, 5], "in": "blk"}, *extra]
    scene = {"elements": els, "edges": [{"from": a, "to": b, **kw} for a, b, kw in edges],
             "facts": {"drawn_as": drawn_as or []}}
    return RB._unstated_problems(scene, tmp_path / "analysis.draft.json", None, RB._norm("the head repeats this three times"))


def test_a_line_from_the_wrong_source_is_an_error(tmp_path):
    assert _unstated_case(tmp_path, [("enc", "dec", {}), ("dec", "head", {}), ("head", "loss", {})]) == []
    bad = _unstated_case(tmp_path, [("enc", "dec", {}), ("enc", "loss", {})])  # the loss drawn off the encoder
    assert [c for _, c, _ in bad] == ["edge-unstated"] and "enc → loss" in bad[0][2]


def test_skipping_an_undrawn_detail_is_fine_routing_around_a_drawn_part_is_not(tmp_path):
    an_ok = _unstated_case(tmp_path, [("enc", "dec", {}), ("dec", "loss", {})])  # head is drawn: dec → loss skips it
    assert [c for _, c, _ in an_ok] == ["edge-unstated"]
    # through an operator: enc → op → dec is enc → dec
    assert _unstated_case(tmp_path, [("enc", "op1", {}), ("op1", "dec", {})]) == []
    assert [c for _, c, _ in _unstated_case(tmp_path, [("enc", "op1", {}), ("op1", "head", {})])] == ["edge-unstated"]


def test_containment_copies_and_grounds_are_respected(tmp_path):
    assert _unstated_case(tmp_path, [("enc", "blk", {})]) == []  # into the block that holds the stated target
    # a copy stands for its component (drawn_as)
    extra = [{"id": "dec_copy", "kind": "box", "box": [0, 0, 5, 5]}]
    assert _unstated_case(tmp_path, [("dec_copy", "head", {})], [{"ids": ["dec"], "into": ["dec", "dec_copy"]}], extra) == []
    # a loop arrow that is right but unstated: grounds from the method text settle it
    loop = [("head", "dec", {"grounds": {"ref": "Sec. 3", "quote": "the head repeats this three times"}})]
    assert _unstated_case(tmp_path, loop) == []
    assert [c for _, c, _ in _unstated_case(tmp_path, [("head", "dec", {})])] == ["edge-unstated"]
    bogus = [("head", "dec", {"grounds": {"ref": "Sec. 3", "quote": "a sentence the paper never wrote"}})]
    assert [c for _, c, _ in _unstated_case(tmp_path, bogus)] == ["edge-unstated"]


def test_no_analysis_means_no_unstated_check(tmp_path):
    assert RB._unstated_problems({"elements": [], "edges": []}, None, None, None) == []
    assert RB._unstated_problems({"elements": [], "edges": []}, tmp_path / "missing.json", None, None) == []


def test_run_costs_are_recorded_and_summed(tmp_path):
    from paperfig import run
    (tmp_path / "p.pdf").write_bytes(b"%PDF-1.4")
    d = run.init(tmp_path / "r", mode="auto", figure_type="overview", venue="cvpr", draft=str(tmp_path / "p.pdf"),
                 path="render")
    run.record_cost(d, "draft-analyst", 120000, 300)
    run.record_cost(d, "reference-scout", 90000, None)
    run.record_cost(d, "draft-analyst", 10000, 30)
    c = run.cost_summary(d)
    assert c["subagent_tokens"] == 220000 and c["by"]["draft-analyst"] == {"tokens": 130000, "seconds": 330.0, "n": 2}
    assert c["wall_minutes"] >= 0 and not c["delivered"]
    for bad in (("", 1, None), ("x", None, None), ("x", -5, None)):
        with pytest.raises(PaperFigError):
            run.record_cost(d, *bad)


# ---- 2026-12-15 blind run (MambaSplat-4D) findings ----
def test_a_strip_figure_warns_aspect_off_and_a_normal_one_does_not(tmp_path):
    p = _scene(tmp_path, elements=[{"id": "a", "kind": "box", "box": [20, 180, 200, 40], "text": "enc"},
                                   {"id": "b", "kind": "box", "box": [560, 180, 200, 40], "text": "dec"}],
               edges=[{"from": "a", "to": "b"}])
    rb = RB.Rebuild(p)
    rb.build(tmp_path / "o", formats=())
    assert any(c == "aspect-off" and "taller" in m for _, c, m in rb._print_checks())
    p2 = _scene(tmp_path, elements=[{"id": "a", "kind": "box", "box": [20, 40, 300, 300], "text": "enc"},
                                    {"id": "b", "kind": "box", "box": [460, 40, 300, 300], "text": "dec"}],
                edges=[{"from": "a", "to": "b"}])
    rb2 = RB.Rebuild(p2)
    rb2.build(tmp_path / "o2", formats=())
    assert not any(c == "aspect-off" for _, c, _ in rb2._print_checks())


def test_panels_take_dashed_and_a_wire_is_not_empty_space(tmp_path):
    p = _scene(tmp_path, elements=[
        {"id": "panel", "kind": "panel", "box": [20, 20, 761, 361], "band": 60, "text": "Stage", "dashed": True},
        {"id": "a", "kind": "box", "box": [60, 90, 181, 61], "in": "panel", "text": "encoder"},
        {"id": "b", "kind": "box", "box": [560, 90, 181, 61], "in": "panel", "text": "decoder"}],
        edges=[{"from": "a", "to": "b", "via": [[150, 330], [650, 330]]}])
    rb = RB.Rebuild(p)
    rb.build(tmp_path / "o", formats=())
    assert "dashed=1" in (tmp_path / "o" / "fig.drawio").read_text().split('id="panel"')[1].split("</mxCell>")[0]
    empty = [m for _, c, m in rb._space() if c == "panel-empty"]
    assert not any("761" in m and "(" in m and "330" in m for m in empty)


def test_conventions_exclude_the_paper_and_arrangements_say_where_the_card_is():
    from paperfig import kb
    allc = kb.conventions(None, "overview")
    some = next(c for c in kb.load_kb().cards.values() if c.get("figure_type") == "overview"
                and (c.get("structure") or {}).get("quality", {}).get("score", 0) >= 3 and c.get("paper_url"))
    ex = kb.conventions(None, "overview", exclude_paper=some["paper_url"])
    assert ex["n"] == allc["n"] - sum(1 for c in kb.load_kb().cards.values() if c.get("paper_url") == some["paper_url"]
                                      and c.get("figure_type") == "overview"
                                      and (c.get("structure") or {}).get("quality", {}).get("score", 0) >= 3)
    assert "p10" in allc["aspect"] and "p90" in allc["aspect"]
    hits = kb.arrangements(relation="pipeline", n=3)
    assert hits and all(h.get("file") and Path(h["file"]).is_file() for h in hits)


def test_identical_concept_renders_are_caught(tmp_path):
    from paperfig import run
    d = _render_run(tmp_path)
    (d / "concepts").mkdir(exist_ok=True)
    Image.new("RGB", (40, 20), "white").save(d / "concepts" / "concept-a.png")
    Image.new("RGB", (40, 20), "white").save(d / "concepts" / "concept-b.png")
    Image.new("RGB", (40, 20), "black").save(d / "concepts" / "concept-c.png")
    probs = [p for p in run.check(d) if "same picture" in p]
    assert len(probs) == 1 and "concept-a.png, concept-b.png" in probs[0]


def test_a_stage_scope_must_hold_both_ends(tmp_path):
    from paperfig.artifacts import validate
    an = {"paper": {"title": "t"}, "components": [{"id": i, "name": i, "role": "proposed", "what": "x",
                                                   "provenance": {"quote": "the encoder feeds the decoder", "ref": "S"}}
                                                  for i in ("inp", "enc", "dec")],
          "data_flow": [{"from": "inp", "to": "enc", "provenance": {"quote": "the encoder feeds the decoder", "ref": "S"}},
                        {"from": "enc", "to": "dec", "provenance": {"quote": "the encoder feeds the decoder", "ref": "S"}}],
          "stages": [{"id": "part_a", "name": "A", "members": ["enc", "dec"],
                      "provenance": {"quote": "the encoder feeds the decoder", "ref": "S"}}]}
    (tmp_path / "a.json").write_text(json.dumps(an))
    facts = {"facts": [{"id": "f1", "from": "inp", "to": "enc", "quote": "the encoder feeds the decoder", "ref": "S",
                        "scope": "part_a"},
                       {"id": "f2", "from": "enc", "to": "dec", "quote": "the encoder feeds the decoder", "ref": "S",
                        "scope": "part_a"}]}
    (tmp_path / "f.json").write_text(json.dumps(facts))
    probs = [p for p in validate("facts", tmp_path / "f.json", analysis=tmp_path / "a.json") if "scope" in p]
    assert len(probs) == 1 and "f1" in probs[0] and "'inp' is not in that stage" in probs[0]


def test_combine_stacks_an_overview_and_a_detail_row_into_one_scene(tmp_path):
    (tmp_path / "t").mkdir()
    top = _scene(tmp_path / "t", elements=[
        {"id": "panel", "kind": "panel", "box": [20, 20, 761, 361], "band": 60, "text": "Stage"},
        {"id": "a", "kind": "box", "box": [80, 160, 181, 81], "in": "panel", "text": "encoder"},
        {"id": "b", "kind": "box", "box": [480, 160, 181, 81], "in": "panel", "text": "decoder"}],
        edges=[{"from": "a", "to": "b"}])
    (tmp_path / "b").mkdir()
    bot = _scene(tmp_path / "b", elements=[
        {"id": "b", "kind": "panel", "box": [10, 10, 380, 180], "band": 40, "text": "Inside the decoder", "size": 20},
        {"id": "b_up", "kind": "box", "box": [40, 80, 120, 60], "in": "b", "text": "upsample"},
        {"id": "b_out", "kind": "box", "box": [240, 80, 120, 60], "in": "b", "text": "head"}],
        edges=[{"from": "b_up", "to": "b_out", "via": [[200, 110]], "width": 2}],
        facts={"drawn_as": [{"ids": ["b_out"], "into": ["b_out"]}]}, computed_with="r = 75%")
    Image.new("RGB", (400, 200), "white").save(tmp_path / "b" / "r.png")  # a half-width render: scaled ×2
    sp = RB.combine(top, bot, tmp_path / "c", gap=40, title="Inside the decoder")
    sc = json.loads(sp.read_text())
    assert sc["computed_with"] == "r = 75%"  # the detail row's example keeps its values
    ids = [e["id"] for e in sc["elements"]]
    assert len(ids) == len(set(ids)) and "b_d" in ids and "b_up" in ids
    by = {e["id"]: e for e in sc["elements"]}
    from PIL import Image as _I
    W, H = _I.open(tmp_path / "c" / "render.png").size
    top_bottom = max(e["box"][1] + e["box"][3] for e in sc["elements"] if e["id"] in ("panel", "a", "b"))
    k = by["b_up"]["box"][2] / 120  # the detail row is scaled to the overview's (trimmed) width
    assert by["b_up"]["in"] == "b_d" and by["b_up"]["box"][1] > top_bottom + 40  # below the overview and the gap
    assert by["b_up"]["box"][3] == pytest.approx(60 * k) and by["b_d"]["size"] == pytest.approx(20 * k)
    e = sc["edges"][-1]
    assert e["from"] == "b_up" and e["width"] == pytest.approx(2 * k)
    assert {"ids": ["b"], "into": ["b", "b_d"]} in sc["facts"]["drawn_as"]
    assert H < 400 + 40 + 400 * k  # both renders trimmed to their content: no empty band
    res = RB.Rebuild(sp).build(tmp_path / "c" / "out", formats=())
    assert (tmp_path / "c" / "out" / "fig.drawio").is_file()
    with pytest.raises(PaperFigError, match="render not found"):
        bad = json.loads(bot.read_text()); bad["render"] = "missing.png"; bot.write_text(json.dumps(bad))
        RB.combine(top, bot, tmp_path / "x")


# ---- 2026-12-16: fine details at 100 % (user review) ----
def test_alignment_by_construction_and_its_limits(tmp_path):
    nos = {"snap": False}  # the fixture's render has its own boxes: keep these where the scene puts them
    p = _scene(tmp_path, elements=[
        {"id": "a", "kind": "box", "box": [40, 160, 150, 80], "text": "a", **nos},
        {"id": "b", "kind": "box", "box": [260, 164, 150, 77], "text": "b", **nos},   # 4 px low, 3 px short: snapped
        {"id": "c", "kind": "box", "box": [480, 180, 150, 80], "text": "c", **nos},   # 20 px low: a choice, kept
        {"id": "d", "kind": "box", "box": [262, 300, 150, 60], "text": "d", "align": False, **nos}],
        edges=[{"from": "a", "to": "b"}])
    rb = RB.Rebuild(p)
    a, b, c, d = (rb.els[i].box for i in "abcd")
    assert b[3] == a[3] and b[1] + b[3] / 2 == a[1] + a[3] / 2  # one height, one centre line
    assert c[1] == 180 and d[0] == 262 and {"a", "b"} & set(rb.aligned) and "c" not in rb.aligned
    p2 = _scene(tmp_path, elements=[  # a move that would collide is undone
        {"id": "a", "kind": "box", "box": [40, 160, 150, 80], "text": "a", **nos},
        {"id": "b", "kind": "box", "box": [200, 165, 150, 80], "text": "b", **nos},
        {"id": "lab", "kind": "text", "box": [205, 150, 140, 14], "text": "x"}],
        edges=[{"from": "a", "to": "b"}])
    rb2 = RB.Rebuild(p2)
    assert rb2.els["b"].box[1] == 165 and "b" not in rb2.aligned


def test_line_on_border_fork_stem_and_head_near_text(tmp_path):
    nos = {"snap": False}
    p = _scene(tmp_path, elements=[
        {"id": "src", "kind": "box", "box": [20, 60, 60, 60], "text": "in", **nos},      # its line runs 2 px off the panel
        {"id": "fork", "kind": "box", "box": [32, 200, 60, 80], "text": "in2", **nos},   # its lines split at once
        {"id": "panel", "kind": "panel", "box": [100, 40, 660, 340], "band": 50, "text": "Stage", **nos},
        {"id": "t1", "kind": "box", "box": [200, 100, 150, 60], "in": "panel", "text": "one", **nos},
        {"id": "t2", "kind": "box", "box": [200, 220, 150, 50], "in": "panel", "text": "two", **nos},
        {"id": "t4", "kind": "box", "box": [200, 300, 150, 50], "in": "panel", "text": "four", **nos},
        {"id": "t3", "kind": "box", "box": [560, 220, 150, 50], "in": "panel", "text": "three", **nos},
        {"id": "lab", "kind": "text", "box": [548, 228, 24, 12], "in": "panel", "text": "lab"}],  # past the tip
        edges=[{"from": "src", "to": "t1", "via": [[98, 90], [98, 130]]},
               {"from": "fork", "to": "t2", "via": [[96, 240], [96, 245]]},
               {"from": "fork", "to": "t4", "via": [[96, 240], [96, 325]]},
               {"from": "t2", "to": "t3"}])
    rb = RB.Rebuild(p)
    rb.build(tmp_path / "o", formats=())
    codes = [c for _, c, _ in rb._line_problems()]
    assert {"line-on-border", "fork-stem", "head-near-text"} <= set(codes), codes
    (tmp_path / "g").mkdir()
    good = _scene(tmp_path / "g", elements=[
        {"id": "src", "kind": "box", "box": [20, 160, 60, 80], "text": "in", **nos},
        {"id": "panel", "kind": "panel", "box": [200, 40, 560, 340], "band": 50, "text": "Stage", **nos},
        {"id": "t1", "kind": "box", "box": [300, 110, 150, 60], "in": "panel", "text": "one", **nos},
        {"id": "t2", "kind": "box", "box": [300, 250, 150, 60], "in": "panel", "text": "two", **nos}],
        edges=[{"from": "src", "to": "t1", "via": [[150, 200], [150, 140]]},
               {"from": "src", "to": "t2", "via": [[150, 200], [150, 280]]}])
    rb2 = RB.Rebuild(good)
    rb2.build(tmp_path / "o2", formats=())
    assert not {"line-on-border", "fork-stem"} & {c for _, c, _ in rb2._line_problems()}


def test_zoom_tiles_cover_the_figure_enlarged(tmp_path):
    from paperfig.contact import zoom
    Image.new("RGB", (2000, 450), "white").save(tmp_path / "f.png")
    tiles = zoom(tmp_path / "f.png", tmp_path / "z", tiles=3)
    sizes = [Image.open(t).size for t in tiles]
    assert len(tiles) == 3 and all(w == 1500 for w, _ in sizes) and all(h > 450 for _, h in sizes)
    Image.new("RGB", (400, 1600), "white").save(tmp_path / "tall.png")
    t2 = zoom(tmp_path / "tall.png", tmp_path / "z2", tiles=2)
    assert all(Image.open(t).size[1] >= Image.open(t).size[0] for t in t2)  # cut along the long side


# ---- 2026-12-16: GroupMedSAM blind run findings ----
def test_unstated_skips_an_undrawn_part_inside_a_drawn_panel(tmp_path):
    an = {"components": [{"id": "grp"}, {"id": "mem"}, {"id": "panel_m"}, {"id": "phi", "parent": "panel_m"}],
          "data_flow": [{"from": "grp", "to": "phi"}, {"from": "phi", "to": "mem"}]}
    (tmp_path / "a.json").write_text(json.dumps(an))
    scene = {"elements": [{"id": "panel_m", "kind": "panel", "box": [0, 0, 300, 200]},
                          {"id": "grp", "kind": "box", "box": [10, 10, 50, 30], "in": "panel_m"},
                          {"id": "mem", "kind": "box", "box": [200, 10, 50, 30], "in": "panel_m"}],
             "edges": [{"from": "grp", "to": "mem"}], "facts": {}}
    assert RB._unstated_problems(scene, tmp_path / "a.json", None, None) == []  # phi is not drawn: it may be skipped


def test_invisible_boxes_warn_and_pale_ones_do_not(tmp_path):
    from PIL import Image as _I
    _I.new("RGB", (800, 400), "white").save(tmp_path / "r.png")
    s = {"render": "r.png", "print_width_in": 7.0, "elements": [
        {"id": "ghost", "kind": "box", "box": [40, 100, 150, 80], "text": "ghost", "snap": False},
        {"id": "pale", "kind": "box", "box": [300, 100, 150, 80], "text": "pale", "fill": "#e8e8ea", "snap": False},
        {"id": "given", "kind": "box", "box": [560, 100, 150, 80], "text": "given", "stroke": "#1d4ed8", "snap": False}]}
    (tmp_path / "s.json").write_text(json.dumps(s))
    rb = RB.Rebuild(tmp_path / "s.json")
    hits = [m for _, c, m in rb._outline_checks()]
    assert len(hits) == 1 and "'ghost'" in hits[0]


def test_type_raise_never_rounds_under_the_goal(tmp_path):
    rb = RB.Rebuild(_scene(tmp_path, print_width_in=7.31))  # an awkward width: goal_px has a long fraction
    assert rb.t["label"] * rb.k >= 7.0 and rb.t["small"] * rb.k >= 7.0


def test_content_spec_must_say_what_sets_it_carries(tmp_path):
    from paperfig import run
    d = _render_run(tmp_path)
    (d / "content.md").write_text("## Takeaway\nx\n")
    assert any("Carried sets" in p for p in run.check(d))
    (d / "content.md").write_text("## Takeaway\nx\n## Carried sets\nnone\n")
    assert not any("Carried sets" in p for p in run.check(d))


# ---- 2026-12-16: user review of a redrawn figure — a hand-over tag that "is not connected" ----
def test_a_line_enters_a_tag_square_on_never_along_its_edge(tmp_path):
    nos = {"snap": False}
    p = _scene(tmp_path, elements=[
        {"id": "src", "kind": "box", "box": [40, 100, 120, 60], "text": "init", **nos},
        {"id": "tag", "kind": "port", "box": [300, 260, 110, 34], "text": "x0, b", "joins": "twin", **nos},
        {"id": "twin", "kind": "port", "box": [600, 60, 110, 34], "text": "x0, b", "joins": "tag", **nos}],
        edges=[{"from": "src", "to": "tag", "via": [[100, 302.6], [355, 302.6]]}])  # last bend 8.6 px below the tag
    rb = RB.Rebuild(p)
    rb.build(tmp_path / "o", formats=())
    pts = next(pts for eid, pts, _ in rb.lines if eid == "e0")
    assert pts[-2][1] > 294 and pts[-1] == (355.0, 294.0)  # a short entry up into the bottom's middle
    assert not [c for _, c, _ in rb._line_problems() if c == "line-end-corner"]
    style = (tmp_path / "o" / "fig.drawio").read_text().split('id="tag"')[1].split(">")[0]
    assert "dashed=1" not in style  # dashed already means parameter-free


def test_an_arrow_into_a_corner_warns(tmp_path):
    nos = {"snap": False}
    p = _scene(tmp_path, elements=[
        {"id": "a", "kind": "box", "box": [40, 100, 120, 60], "text": "a", **nos},
        {"id": "b", "kind": "box", "box": [400, 120, 150, 100], "text": "b", **nos}],
        edges=[{"from": "a", "to": "b", "via": [[300, 130], [300, 125]]}])
    rb = RB.Rebuild(p)
    rb.build(tmp_path / "o", formats=())
    assert any(c == "line-end-corner" for _, c, _ in rb._line_problems())


def test_density_refuses_crowding_not_size(tmp_path):
    words = [{"id": f"t{i}", "kind": "text", "box": [20 + (i % 6) * 125, 20 + (i // 6) * 30, 120, 24], "text": f"label {i}",
              "snap": False} for i in range(60)]
    rb = RB.Rebuild(_scene(tmp_path, elements=words, edges=[], print_width_in=7.0))
    rb.build(tmp_path / "o", formats=())
    sev = [s for s, c, _ in rb._density()]
    assert sev and (sev[0] == "error") == ((rb.density["per_in2"] or 0) > 3.5)


def test_a_line_into_an_invisible_group_far_from_its_parts_warns(tmp_path):
    nos = {"snap": False}
    p = _scene(tmp_path, elements=[
        {"id": "a", "kind": "box", "box": [20, 150, 100, 60], "text": "a", **nos},
        {"id": "grp", "kind": "box", "box": [300, 60, 400, 300], "fill": "none", "stroke": "none", **nos},
        {"id": "inner", "kind": "box", "box": [500, 150, 120, 60], "in": "grp", "text": "inner", **nos}],
        edges=[{"from": "a", "to": "grp"}])
    rb = RB.Rebuild(p)
    rb.build(tmp_path / "o", formats=())
    assert any(c == "line-end-invisible" for _, c, _ in rb._line_problems())


def test_a_line_into_an_invisible_group_of_separate_parts_warns(tmp_path):
    """The noisy actions stood beside the latents in one invisible group: the line met the latents only, the program took both as
    read (blind run 2026-12-25). An even row, or a group with an outline, is one thing."""
    nos = {"snap": False}

    def codes(xs, **grp):
        p = _scene(tmp_path, elements=[
            {"id": "a", "kind": "box", "box": [xs[0], 60, 100, 60], "text": "a", **nos},
            {"id": "grp", "kind": "box", "box": [xs[0], 200, xs[-1] + 100 - xs[0], 60], "fill": "none", "stroke": "none", **nos, **grp},
            *[{"id": f"p{n}", "kind": "solid", "box": [x, 200, 100, 60], "in": "grp", "fill": "#dbe7f7", **nos} for n, x in enumerate(xs)]],
            edges=[{"from": "a", "to": "grp", "x": xs[0] + 50}])
        rb = RB.Rebuild(p)
        rb.build(tmp_path / "o", formats=())
        return [m for _, c, m in rb._line_problems() if c == "line-end-group"]
    hit = codes([100, 230])
    assert len(hit) == 1 and "'p1'" in hit[0] and "outline" in hit[0]
    assert codes([100, 205, 310, 440]) and not codes([100, 205, 310]) and not codes([100, 230, 360])
    assert not codes([100, 230], stroke="#aab1bc")


# ---- 2026-12-16: a figure the user rejected for an empty side; a leak with no name in it ----
def test_the_void_check_finds_an_empty_side_and_passes_a_filled_figure(tmp_path):
    from PIL import Image, ImageDraw
    from paperfig.rebuild import VOID_P90, largest_void

    def fig(path, empty_left):
        im = Image.new("RGB", (1600, 600), "white")
        d = ImageDraw.Draw(im)
        for x in range(0, 1600, 100):
            for y in range(0, 600, 100):
                if empty_left and x < 600 and 100 <= y < 500:
                    continue
                d.rectangle((x + 10, y + 10, x + 80, y + 70), outline="black", width=3)
        im.save(path)
        return path
    full, holed = largest_void(fig(tmp_path / "a.png", False)), largest_void(fig(tmp_path / "b.png", True))
    assert full["share"] < VOID_P90 < holed["share"]
    assert holed["cx"] < 0.4  # it says where: the left
    assert largest_void(Image.new("RGB", (40, 40), "white").save(tmp_path / "w.png") or tmp_path / "w.png") is None


def test_the_leak_check_finds_a_papers_numbers_without_its_name(tmp_path):
    from paperfig.bench import guidance_citing
    (tmp_path / "SKILL.md").write_text("grouping as clusters merging (64 → 32 → 16 → 5 dots), 'Trainable: 4.6M'\n")
    hits = guidance_citing("2699.00001", root=tmp_path, name="toynet", signatures=["64→32→16", "4.6M"])
    assert len(hits) == 1
    assert not guidance_citing("2699.00001", root=tmp_path, name="toynet", signatures=["4.6"])  # whole tokens only


def test_near_black_fills_warn_and_a_deep_accent_does_not(tmp_path):
    nos = {"snap": False}
    p = _scene(tmp_path, elements=[
        {"id": "tok0", "kind": "box", "box": [40, 100, 30, 20], "fill": "#1f2937", **nos},
        {"id": "tok1", "kind": "box", "box": [80, 100, 30, 20], "fill": "#3a4556", **nos},
        {"id": "core", "kind": "box", "box": [300, 80, 200, 80], "text": "new module", "fill": "#1d5e9e",
         "color": "#ffffff", **nos}], edges=[])
    rb = RB.Rebuild(p)
    rb.build(tmp_path / "o", formats=())
    w = [m for s, c, m in rb._weight_checks() if c == "fill-dark"]
    # 2026-12-16 (user: "不要使用深色，都采用浅色"): a deep accent block warns too; fills stay light
    assert len(w) == 1 and "tok0" in w[0] and "tok1" in w[0] and "core" in w[0]


def test_a_step_titled_by_a_symbol_alone_is_noted(tmp_path):
    nos = {"snap": False}
    p = _scene(tmp_path, elements=[
        {"id": "proj", "kind": "box", "box": [40, 100, 100, 50], "text": "ϕ<sub>mem</sub>", **nos},
        {"id": "pool", "kind": "box", "box": [200, 100, 100, 50], "text": "Pooling", **nos},
        {"id": "x", "kind": "box", "box": [360, 100, 100, 50], "text": "x<sub>t</sub>", **nos}], edges=[])
    an = tmp_path / "analysis.json"
    an.write_text(json.dumps({"components": [{"id": "proj", "role": "reused"}, {"id": "pool", "role": "op"},
                                             {"id": "x", "role": "data"}]}))
    rb = RB.Rebuild(p)
    rb.build(tmp_path / "o", formats=())
    notes = [m for s, c, m in rb._weight_checks(an) if c == "op-symbol"]
    assert len(notes) == 1 and "proj" in notes[0] and "pool" not in notes[0] and " x" not in notes[0]


def test_a_dark_title_band_warns_and_a_light_one_does_not(tmp_path):
    nos = {"snap": False}
    p = _scene(tmp_path, elements=[
        {"id": "dk", "kind": "panel", "box": [20, 20, 300, 200], "band": 40, "band_fill": "#3b3f8f", "text": "(b) Experts", **nos},
        {"id": "lt", "kind": "panel", "box": [360, 20, 300, 200], "band": 40, "band_fill": "#dfe3f6", "text": "(c) Router", **nos}],
        edges=[])
    rb = RB.Rebuild(p)
    rb.build(tmp_path / "o", formats=())
    w = [m for s, c, m in rb._weight_checks() if c == "fill-dark"]
    assert len(w) == 1 and "dk" in w[0] and "lt" not in w[0]


def test_light_members_told_apart_by_their_outlines_pass_the_colour_blind_check(tmp_path):
    nos = {"snap": False}
    els = lambda strokes: [{"id": f"m{i}", "kind": "solid", "box": [40 + 60 * i, 100, 40, 40], "fill": f, "stroke": st, **nos}
                           for i, (f, st) in enumerate(zip(("#d0f1db", "#f1e0d0"), strokes))]  # light green / orange
    for strokes, want in ((("#d0f1db", "#f1e0d0"), True), (("#3bce6c", "#664019"), False)):  # SKILL's tested outlines
        rb = RB.Rebuild(_scene(tmp_path, elements=els(strokes), edges=[]))
        rb.build(tmp_path / "o", formats=())
        assert any(c == "cvd-confusable" for _, c, _ in rb._print_checks()) == want, strokes


def test_a_junction_line_into_an_operator_with_a_form_does_not_crash(tmp_path):
    from paperfig.rebuild import _form_problems
    an = tmp_path / "a.json"
    an.write_text(json.dumps({"equations": [{"id": "eq1", "form": {"op": "+", "terms": [{"from": "a"}, {"from": "b"}]}}]}))
    sc = {"elements": [{"id": "a", "kind": "box"}, {"id": "b", "kind": "box"}, {"id": "s", "kind": "op", "symbol": "+", "eq": "eq1"}],
          "edges": [{"from": [10, 10], "of": ["a"], "to": "s"}, {"from": "b", "to": "s"}]}
    _form_problems(sc, an)  # a line from a junction point ("from": [x, y]) once raised TypeError


def test_conventions_for_an_unknown_domain_names_the_known_ones():
    import subprocess
    import sys
    r = subprocess.run([sys.executable, "-m", "paperfig", "kb", "conventions", "--domain", "no-such-domain", "--type", "overview"],
                       capture_output=True, text=True)
    assert r.returncode == 1 and "use one of" in r.stderr and "Traceback" not in r.stderr


# ---- 2026-12-17: both blind losses gave the detail panels only the overview's content ----

def test_a_two_level_render_carries_detail_panels_of_its_own(tmp_path):
    good = ["STYLE: salmon panels #e48967, red rules #c22120, serif type.",
            "STYLE: blue boxes #5b8def with orange #f3a66a highlights, sans.",
            "STYLE: olive #536c39 frames and #c22120 accents, neuron glyphs."]
    m, s = _manifest(tmp_path, good, [1, 2, 1])
    items = json.loads(m.read_text())
    items[1]["prompt"] = items[1]["prompt"].replace("arrangement b.", "two-level: a compact overview and detail panels.")
    m.write_text(json.dumps(items))
    assert any("mark the item \"form\": \"two-level\"" in p for p in RB.check_concepts(m, s))
    items[1]["form"] = "two-level"
    m.write_text(json.dumps(items))
    assert any("'DETAIL PANELS:' paragraph" in p for p in RB.check_concepts(m, s))
    comp, rest = items[1]["prompt"].split("\n\n", 1)
    items[1]["prompt"] = comp + "\n\nDETAIL PANELS: (b) a graph of nodes → \"Prune edges\" → the kept edges → " \
                                "\"Aggregate\" → the updated nodes.\n\n" + rest
    m.write_text(json.dumps(items))
    assert RB.check_concepts(m, s) == []


def test_content_spec_holds_detail_rows_when_a_render_is_two_level(tmp_path):
    from paperfig import run
    d = _render_run(tmp_path)
    (d / "content.md").write_text("## Takeaway\nx\n## Carried sets\nnone\n")
    assert not any("no **Detail panels** section" in p for p in run.check(d))  # no two-level render: nothing required
    man = d / "concepts" / "manifest.json"
    man.parent.mkdir(exist_ok=True)
    man.write_text(json.dumps([{"filename": "concept-a.png", "prompt": "COMPOSITION: x", "form": "two-level"}]))
    assert any("no **Detail panels** section" in p for p in run.check(d))
    (d / "content.md").write_text("## Takeaway\nx\n## Carried sets\nnone\n## Detail panels\n"
                                  "same content, more room\n## Flows\na → b → c\n")
    assert any("no **Detail panels** section" in p for p in run.check(d))  # a row outside the section does not count
    (d / "content.md").write_text("## Takeaway\nx\n## Carried sets\nnone\n## Detail panels\n"
                                  "- (b) tokens → \"Select top-k\" → kept tokens → \"Attend\" → fused tokens\n")
    assert not any("no **Detail panels** section" in p for p in run.check(d))


# ---- 2026-12-17: the user's review of a blind AquaMamba figure and the two runs' reports ----

def test_hand_over_tags_share_a_name_and_the_legend_explains_them(tmp_path):
    s = json.loads(_scene(tmp_path).read_text())
    s["elements"] += [{"id": "p1", "kind": "port", "box": [100, 300, 90, 26], "in": "panel", "text": "→ UDCP", "joins": "p2"},
                      {"id": "p2", "kind": "port", "box": [500, 300, 90, 26], "in": "panel", "text": "<i>I</i><sub>in</sub> →",
                       "joins": "p1"}]
    codes = _codes(tmp_path, s)
    assert "port-mismatch" in codes and "legend-missing" in codes
    s["elements"][-2]["text"] = "<i>I</i><sub>in</sub> →"
    s["elements"][-1]["text"] = "→ <i>I</i><sub>in</sub>"
    s["elements"] += [{"id": "k", "kind": "key", "port": True, "box": [600, 330, 40, 20]},
                      {"id": "kt", "kind": "text", "box": [645, 330, 110, 20], "text": "continues at its twin"}]
    codes = _codes(tmp_path, s)
    assert "port-mismatch" not in codes and "legend-missing" not in codes


def test_a_part_touching_a_group_it_is_not_in_is_flagged(tmp_path):
    s = json.loads(_scene(tmp_path).read_text())
    s["elements"][0]["box"] = [20, 20, 761, 300]  # the panel ends at y = 320
    s["elements"].append({"id": "tag", "kind": "box", "box": [300, 322, 120, 30], "text": "outside"})  # 2 px below it
    assert "near" in _codes(tmp_path, s)
    s["elements"][-1]["box"] = [300, 340, 120, 30]
    assert "near" not in _codes(tmp_path, s)


def test_a_crop_given_as_two_corners_fails_loudly(tmp_path):
    s = json.loads(_scene(tmp_path).read_text())
    s["elements"][3]["crop"] = [300, 148, 721, 230]  # x0, y0, x1, y1: reaches past the 800-px render
    (tmp_path / "scene.json").write_text(json.dumps(s))
    rb = RB.Rebuild(tmp_path / "scene.json")
    (tmp_path / "assets").mkdir()
    with pytest.raises(PaperFigError, match=r"\[x, y, w, h\]"):
        rb._picture_file(rb.els["pic"], tmp_path / "assets")


def test_weight_labels_may_bracket_and_a_unit_weight_needs_none():
    assert RB._weight_on("× (1 − ω)", "1 − ω") and not RB._weight_on("× (1 − ω)", "ω")
    assert RB._weight_on("× ω", "ω") and not RB._weight_on("× 1−ω", "ω")


def test_an_unnamed_line_never_collides_with_a_scene_id(tmp_path):
    s = json.loads(_scene(tmp_path).read_text())
    s["elements"][3]["id"] = "e1"  # a picture named like an auto line id
    s["edges"] = [{"from": "a", "to": "e1"}, {"from": "e1", "to": "b"}]
    bp = RB.as_blueprint(s)
    ids = [e.id for e in bp.edges]
    assert "e1" not in ids and len(set(ids)) == len(ids)


# ---- 2026-12-21 audit: what a reader saw and no check reported ----

def _lines(tmp_path, edges):
    nos = {"snap": False, "fill": "#ffffff", "stroke": "#333333"}
    p = _scene(tmp_path, elements=[{"id": "src", "kind": "box", "box": [500, 30, 200, 50], **nos},
                                   {"id": "wt", "kind": "box", "box": [480, 200, 240, 120], **nos}], edges=edges)
    rb = RB.Rebuild(p)
    rb.build(tmp_path / "o", formats=())
    return {i: pts for i, pts, _ in rb.lines}, rb.els["wt"].box, rb.els["src"].box


@pytest.mark.parametrize("via", [[[640, 207]], [[650, 140], [650, 207]], [[640, 207], [640, 260]]])
def test_a_bend_inside_the_target_never_turns_the_arrowhead_round(tmp_path, via):
    """README's EADO figure: a last bend 7 px under the box's top edge made the last leg run back up and out."""
    lines, (bx, by, bw, bh), _ = _lines(tmp_path, [{"id": "e", "from": "src", "to": "wt", "via": via}])
    a, b = lines["e"][-2:]
    assert b[1] == pytest.approx(by) and a[1] < b[1], lines["e"]  # comes down onto the top edge
    assert b[0] == pytest.approx(via[-1][0])  # where the bend asked


def test_a_bend_inside_the_source_never_runs_back_into_it(tmp_path):
    lines, _, (bx, by, bw, bh) = _lines(tmp_path, [{"id": "e", "from": "src", "to": "wt", "via": [[560, 70], [560, 150]]}])
    a, b = lines["e"][:2]
    assert a == (560, by + bh) and b[1] > a[1], lines["e"]


def _titled(tmp_path, **panel):
    nos = {"snap": False}
    return _codes(tmp_path, json.loads(_scene(tmp_path, edges=[], elements=[
        {"id": "p", "kind": "panel", "box": [30, 60, 500, 260], "band": 50, "fill": "#ffffff", **nos, **panel},
        {"id": "k", "kind": "box", "box": [60, 130, 200, 60], "in": "p", "text": "encoder", **nos}]).read_text()))


def test_a_title_taller_than_its_band_is_flagged_without_a_subtitle_too(tmp_path):
    """README's InstantProtect figure: two-line titles in one-line bands crossed the border and the boxes below."""
    assert "band-short" in _titled(tmp_path, text="Identity-Anchored<br>Latent Initialization")
    assert "band-short" not in _titled(tmp_path, text="Latent Initialization")
    assert "band-short" not in _titled(tmp_path, text="Identity-Anchored<br>Latent Initialization", band=90)


def test_a_title_wider_than_its_panel_or_on_its_content_is_flagged(tmp_path):
    assert "title-room" in _titled(tmp_path, text="Identity-anchored latent initialization", box=[30, 60, 300, 260])
    # no band: the title is drawn at the top of the panel, over whatever the scene put there
    assert "title-room" in _titled(tmp_path, text="Latent<br>Initialization", band=0, align="left")
    assert "title-room" not in _titled(tmp_path, text="Latent Initialization", band=0, align="left")


def _group(tmp_path, inner, **outer):
    nos = {"snap": False, "stroke": "#333333"}
    els = [{"id": "g", "kind": "box", "box": [100, 60, 400, 260], "fill": "#eef3fb", "text": "Conditioning",
            "role": "title", "valign": "top", **nos, **outer},
           *[{"kind": "box", "fill": "#ffffff", "text": "", **nos, **e} for e in inner]]
    return _codes(tmp_path, json.loads(_scene(tmp_path, elements=els, edges=[]).read_text()))


def test_a_group_boxs_title_on_its_content_is_flagged_like_a_panels(tmp_path):
    kid = lambda y: [{"id": "k", "box": [140, y, 300, 60], "in": "g"}]  # noqa: E731
    assert "title-room" in _group(tmp_path, kid(80))
    assert "title-room" not in _group(tmp_path, kid(130))


def test_a_part_touching_the_border_of_the_group_it_is_in_is_flagged(tmp_path):
    kid = lambda x: [{"id": "k", "box": [x, 140, 200, 60], "in": "g"}]  # noqa: E731
    assert "near" in _group(tmp_path, kid(298))  # 2 px = 1.3 pt from the right border
    assert "near" not in _group(tmp_path, kid(250))
    # a frame drawn round its picture is meant to touch it: only groups with a title are held to padding
    assert "near" not in _group(tmp_path, [{"id": "k", "box": [102, 62, 396, 256], "in": "g"}], text="")


def test_a_label_over_the_corner_of_a_part_is_flagged(tmp_path):
    nos = {"snap": False, "stroke": "#333333"}
    def codes(x):
        return _codes(tmp_path, json.loads(_scene(tmp_path, edges=[], elements=[
            {"id": "dec", "kind": "box", "box": [100, 100, 300, 200], "fill": "#eeeeee", "text": "decoder", **nos},
            {"id": "lab", "kind": "text", "box": [x, 285, 200, 30], "text": "Protected image", "align": "left", "tight": False}]).read_text()))
    assert "overlap" in codes(380)  # 20 × 15 px of a 200 × 30 px label: 5 % of it, and plainly on the part
    assert "overlap" not in codes(410)


def test_a_drawn_loss_shows_or_omits_every_input(tmp_path):
    """With `must_draw`, a fact with an undrawn end is a detail left out — but a loss drawn without one of its inputs
    states a different objective."""
    s = json.loads(_scene(tmp_path).read_text())
    q = {"quote": "q", "ref": "Eq. 1"}
    facts = [{"id": "a->b", "from": "a", "to": "b", "kinds": ["loss"], **q}, {"id": "gt->b", "from": "gt", "to": "b", "kinds": ["loss"], **q},
             {"id": "side->a", "from": "side", "to": "a", **q}]
    fp = tmp_path / "facts.json"
    fp.write_text(json.dumps({"facts": facts}))
    s["elements"][3]["depicts"] = "icon"
    s["facts"] = {"must_draw": ["a"]}
    got = [(c, m) for sev, c, m in RB.check_scene(s, fp) if sev == "error"]
    assert [c for c, _ in got] == ["loss-input-missing"] and "gt" in got[0][1], got  # `side` stays a free choice
    s["facts"]["omitted"] = {"gt->b": {"reason": "named in the caption", "where": "caption"}}
    assert not [c for sev, c, m in RB.check_scene(s, fp) if sev == "error"]


def _picture_scene(tmp_path, **out):
    from PIL import Image as I
    I.effect_noise((1000, 400), 60).convert("RGB").save(tmp_path / "r.png")
    s = {"render": "r.png", "print_width_in": 6.875, "elements": [
        {"id": "inp", "kind": "picture", "box": [20, 150, 100, 100], "depicts": "data", "illustrative": True},
        {"id": "net", "kind": "box", "box": [300, 150, 200, 100], "text": "Network", "fill": "#dbeafe", "stroke": "#1d4ed8"},
        {"id": "res", "kind": "box", "box": [600, 130, 140, 140], "text": "", "fill": "#ffffff", "stroke": "#1d4ed8"},
        {"id": "res_pic", "kind": "picture", "in": "res", "box": [620, 150, 100, 100], "depicts": "data",
         "illustrative": True, **out},
        {"id": "l_rec", "kind": "box", "box": [820, 160, 120, 60], "text": "Loss", "fill": "#ffffff", "stroke": "#64748b"}],
        "edges": [{"from": "inp", "to": "net"}, {"from": "net", "to": "res"}, {"from": "res", "to": "l_rec"}]}
    a = {"components": [{"id": i} for i in ("inp", "net", "res", "l_rec")], "losses": [{"name": "L_rec", "inputs": ["res"]}],
         "data_flow": [{"from": "inp", "to": "net", "kind": "data"}, {"from": "net", "to": "res", "kind": "data"},
                       {"from": "res", "to": "l_rec", "kind": "loss"}]}
    (tmp_path / "a.json").write_text(json.dumps(a))
    (tmp_path / "s.json").write_text(json.dumps(s))
    return s, tmp_path / "a.json", tmp_path / "s.json"


def test_a_generated_picture_never_stands_for_what_the_method_produces(tmp_path):
    """README's InstantProtect figure showed a face from the image model as the protected output: a result no one ran."""
    def codes(**out):
        s, a, _ = _picture_scene(tmp_path, **out)
        return {c for _, c, _ in RB.check_scene(s, analysis_path=a)}
    assert "output-generated" in codes()  # only a loss reads it: it is what the method produces
    assert "output-generated" in codes(shows="output")
    Image.new("RGB", (100, 100), "gray").save(tmp_path / "real.png")
    assert "output-generated" not in codes(src=str(tmp_path / "real.png"), illustrative=False)
    s, a, _ = _picture_scene(tmp_path)
    s["elements"].append({"id": "dec", "kind": "box", "box": [820, 20, 120, 60], "text": "Decoder"})
    s["edges"].append({"from": "res", "to": "dec"})  # read on by the method: an intermediate — say which it is
    got = {(c, m.split("'")[1]) for _, c, m in RB.check_scene(s, analysis_path=a) if c in ("output-generated", "picture-role")}
    assert got == {("picture-role", "res_pic")}  # an input needs no word
    s["elements"][3]["shows"] = "intermediate"
    assert not {c for _, c, _ in RB.check_scene(s, analysis_path=a)} & {"output-generated", "picture-role"}
    s["edges"].pop()  # a loop's state redrawn at its end: said to be intermediate, the review still hears of it
    assert ("warn", "output-generated") in {(v, c) for v, c, _ in RB.check_scene(s, analysis_path=a)}


def test_a_computed_example_says_at_which_values(tmp_path):
    """A blind run computed its worked example at twice the paper's group size (2026-12-25): groups of one and of four, where the method gives
    pairs. The run's own notes said so; four checkers and a hand audit passed it, for the figure nowhere said which values it used."""
    s, a, _ = _picture_scene(tmp_path)
    s["elements"][3].update(illustrative="computed", shows="intermediate")
    said = lambda: [m for v, c, m in RB.check_scene(s, analysis_path=a) if (v, c) == ("error", "picture-settings")]  # noqa: E731
    assert len(said()) == 1 and "computed_with" in said()[0]
    s["computed_with"] = "r = 75%, γ = 1.0, so S_max = 4"
    assert not said()
    s["computed_with"] = "  "
    assert said()


def test_the_data_pictures_are_laid_side_by_side_and_the_review_compares_them(tmp_path):
    """README's UDeLA figure put one lesion on the right in the image and on the left in its map; the reviewer saw each
    picture only at its place in the figure."""
    from paperfig import run
    _, a, sp = _picture_scene(tmp_path, shows="intermediate")
    rb = RB.Rebuild(sp)
    out = tmp_path / "o"
    rb.build(out, formats=(), analysis=a)
    sheet = Image.open(out / "fig.pictures.png")
    assert sheet.width > 400 and json.loads((out / "fig.lint.json").read_text())["stats"]["data_pictures"] == ["inp", "res_pic"]
    (tmp_path / "p.pdf").write_bytes(b"%PDF-1.4")
    d = run.init(tmp_path / "run", "auto", "overview", draft=str(tmp_path / "p.pdf"), path="render")
    crit = {"viewed_png": True, "scores": {}, "issues": []}
    (tmp_path / "c.json").write_text(json.dumps(crit))
    with pytest.raises(PaperFigError, match="fig.pictures.png"):
        run.record_round(d, 1, out / "fig.lint.json", tmp_path / "c.json")
    crit["pictures"] = [{"subject": "one scan", "ids": ["inp"], "agree": True, "compared": "shape, side"}]
    (tmp_path / "c.json").write_text(json.dumps(crit))
    with pytest.raises(PaperFigError, match="res_pic"):
        run.record_round(d, 1, out / "fig.lint.json", tmp_path / "c.json")
    crit["pictures"][0].update(ids=["inp", "res_pic"], agree=False)
    (tmp_path / "c.json").write_text(json.dumps(crit))
    with pytest.raises(PaperFigError, match="disagree"):  # a disagreement is an issue, not a remark
        run.record_round(d, 1, out / "fig.lint.json", tmp_path / "c.json")
    crit["issues"] = [{"id": "i1", "severity": "high", "criterion": "faithfulness", "where": "res_pic"}]
    (tmp_path / "c.json").write_text(json.dumps(crit))
    run.record_round(d, 1, out / "fig.lint.json", tmp_path / "c.json")


def test_a_reader_answers_questions_from_one_figure(tmp_path):
    """The evaluation asked which figure looks better and what is drawn wrong, never what a reader learns from it."""
    from paperfig import bench
    (tmp_path / "judgments").mkdir()
    (tmp_path / "quiz").mkdir()
    (tmp_path / "key.json").write_text(json.dumps({"p1": {"A": "authors", "B": "ours"}}))
    for name, pref in (("pair-1", "B"), ("swapped-1", "A")):
        (tmp_path / "judgments" / f"p1.{name}.json").write_text(json.dumps({"preferred": pref}))
    q = [{"id": f"q{i}", "question": "?", "options": {"a": "1", "b": "2", "c": "3"}, "answer": "a", "quote": "x"} for i in range(1, 6)]
    (tmp_path / "quiz" / "p1.json").write_text(json.dumps({"paper": "p1", "questions": q}))

    def answers(who, *a):
        (tmp_path / "quiz" / f"p1.{who}.json").write_text(json.dumps({"answers": {f"q{i}": x for i, x in enumerate(a, 1)}}))
    answers("none", "a", "not shown", "b", "not shown", "not shown")  # q1 is guessed without a figure: it tests nothing
    answers("A", "a", "a", "a", "not shown", "b")
    answers("B", "a", "a", "a", "a", "not shown")
    r = bench.score(tmp_path)["papers"]["p1"]["quiz"]
    assert r == {"questions": 5, "unguessed": 4, "ours": {"right": 3, "misled": 0, "not_shown": 1},
                 "authors": {"right": 2, "misled": 1, "not_shown": 1}}
    s = json.loads((tmp_path / "results.json").read_text())["summary"]
    assert s["quiz_right_ours"] == 0.75 and s["quiz_misled_authors"] == 0.2
    base = tmp_path / "base.json"
    base.write_text((tmp_path / "results.json").read_text())
    answers("B", "a", "a", "c", "a", "not shown")  # a reader is now misled by ours
    assert any("WORSE p1: readers misled" in w for w in bench.score(tmp_path, base)["vs_baseline"]["worse"])
    # blind runs 2026-12-25: all sixteen questions were guessed without a figure, and the score printed nothing about it
    answers("none", "a", "a", "a", "a", "a")
    answers("B", "c", "a", "a", "a", "not shown")  # a reader whom the figure leads away from the obvious answer is misled
    r = bench.score(tmp_path)
    assert r["papers"]["p1"]["quiz"]["ours"] == {"right": 0, "misled": 1, "not_shown": 1}
    assert any("p1" in n and "0 of 5" in n for n in r["notes"]) and r["summary"]["quiz_right_ours"] is None
    (tmp_path / "quiz" / "p1.B.json").unlink()
    with pytest.raises(PaperFigError, match="p1.B.json"):  # half a quiz is no result
        bench.score(tmp_path)


def test_a_picture_takes_an_outline_and_a_stack_a_colour_per_sheet(tmp_path):
    """`stroke` on a picture did nothing, silently, and features joined from several sources could only be a PNG: both
    were painted into raster files by a blind run (2026-12-25)."""
    s = json.loads(_scene(tmp_path).read_text())
    pic = next(e for e in s["elements"] if e["kind"] == "picture")
    pic.update(stroke="#1d4ed8", depicts="icon")
    s["elements"].append({"id": "feat", "kind": "stack", "box": [300, 260, 120, 60], "n": 3, "offset": 8,
                          "fill": ["#111111", "#222222", "#333333"], "stroke": ["#aa0000", "#00aa00", "#0000aa"]})
    RB.Rebuild(_write(tmp_path, s)).build(tmp_path / "out", formats=())
    cells = _cells(tmp_path / "out" / "fig.drawio")
    assert "imageBorder=#1d4ed8" in cells[pic["id"]].get("style")
    # the first colour is the front sheet, like `frames`
    assert ["#111111" in cells["feat.sheet0"].get("style"), "#333333" in cells["feat.sheet2"].get("style")] == [True, True]
    assert "#aa0000" in cells["feat.sheet0"].get("style") and "#0000aa" in cells["feat.sheet2"].get("style")
    s["elements"][-1]["fill"] = ["#111111"]
    with pytest.raises(PaperFigError, match="feat.*3 sheets"):
        RB.Rebuild(_write(tmp_path, s)).build(tmp_path / "out2", formats=())


def test_another_line_pattern_settles_colours_that_merge(tmp_path):
    """The message offered a pattern as the cure, and the check never looked at it (blind runs 2026-12-25)."""
    def merged(second, **key):
        els = [{"id": n, "kind": "box", "box": [x, 100, 100, 60], "text": n, "snap": False} for n, x in (("a", 20), ("b", 300), ("c", 580))]
        p = _scene(tmp_path, elements=els + ([{"id": "k", "kind": "key", "box": [20, 300, 40, 20], **key}] if key else []), edges=[
            {"id": "x", "from": "a", "to": "b", "color": "#b91c1c"}, {"id": "y", "from": "b", "to": "c", "color": "#15803d", "line": second}])
        rb = RB.Rebuild(p)
        rb.build(tmp_path / "o", formats=())
        return {f["code"] for f in json.loads((tmp_path / "o" / "fig.lint.json").read_text())["findings"]} & {"gray-confusable", "cvd-confusable"}
    assert "gray-confusable" in merged("solid")
    assert not merged("dash") and not merged("dash", line="dash", color="#15803d")


def test_marked_cells_take_a_colour_of_their_own():
    """Grey noise in a green tile: a run had to build every tile from two blocks, because marks mixed fill and outline."""
    from paperfig.solids import solid_cells
    cells = solid_cells(40, 40, 0, (4, 4, 1), fill="#d0f1db", stroke="#2f9e58", marks=0.5, mark_fill="#a9afb9")
    assert sum("fillColor=#a9afb9" in c["style"] for c in cells) == 8
    assert sum("fillColor=#d0f1db" in c["style"] for c in cells) == 8


# ---- what a glance reads (2026-12-25): in four of four pairs the authors' main names stood 1.32-1.58 times above their small type and ours
# 1.03-1.18, with no more words on the figure; the 7 pt goal had lifted every label to one size
def _flat(tmp_path, n=36, **over):
    p = _scene(tmp_path, venue="cvpr", width="double", figure_type="overview", **over)
    s = json.loads(p.read_text())
    s["elements"] += [{"id": f"t{k}", "kind": "text", "box": [30 + 125 * (k % 6), 90 + 45 * (k // 6), 110, 30], "in": "panel", "text": f"detail {k}"} for k in range(n)]
    p.write_text(json.dumps(s))
    return p


def _found(p, out, code):
    RB.Rebuild(p).build(out, formats=())
    return [(f["severity"], f["message"]) for f in json.loads((out / "fig.lint.json").read_text())["findings"] if f["code"] == code]


def test_the_main_line_is_set_larger_than_the_details(tmp_path):
    p = _flat(tmp_path, lead=["panel", "a", "b"])
    rb = RB.Rebuild(p)
    rb.build(tmp_path / "o", formats=())
    pts = {who: pt for pt, who in rb.min_pt}
    assert min(pts[i] for i in ("panel", "a", "b")) >= 1.25 * pts["t0"] and pts["t0"] >= 6.99
    assert not _found(p, tmp_path / "o", "type-flat") and not _found(p, tmp_path / "o", "type-peers")
    told = _found(p, tmp_path / "o", "glance")
    assert told[0][0] == "info" and "Stage → encoder → decoder" in told[0][1]
    built = json.loads((tmp_path / "o" / "fig.scene.json").read_text())
    assert "size" not in built["elements"][1]  # the scene stays as written: `run check` compares the two


def test_much_text_in_one_size_is_named(tmp_path):
    (sev, msg), = _found(_flat(tmp_path), tmp_path / "o", "type-flat")
    assert sev == "warn" and "lead" in msg
    assert not _found(_flat(tmp_path, n=4), tmp_path / "o", "type-flat")  # few words need no order of reading


@pytest.mark.parametrize("lead, said", [(["a", "b"], "3 to 8"), (["panel", "a", "b", "nobody"], "nobody"), (["panel", "a", "b", "pic"], "pic")])
def test_a_main_line_that_cannot_be_read_is_refused(tmp_path, lead, said):
    (sev, msg), = [f for f in _found(_flat(tmp_path, lead=lead), tmp_path / "o", "glance") if f[0] == "error"]
    assert said in msg


def test_what_is_off_the_main_line_does_not_shout_beside_it(tmp_path):
    p = _flat(tmp_path, lead=["panel", "a", "b"])
    s = json.loads(p.read_text())
    s["elements"][-1]["size"] = 60
    p.write_text(json.dumps(s))
    assert [m for sev, m in _found(p, tmp_path / "o", "glance") if sev == "warn" and "t35" in m]


def test_the_glance_picture_keeps_the_main_line_only(tmp_path):
    rb = RB.Rebuild(_flat(tmp_path, lead=["panel", "a", "b"]))
    res = rb.build(tmp_path / "o", formats=("png",))
    assert Path(res["glance"]).name == "fig.glance.png" and Path(res["glance"]).is_file()
    root = ET.fromstring("<r>" + "".join(rb._glance_cells()) + "</r>")
    said = {c.get("id"): c.get("value") for c in root.iter("mxCell") if c.get("value")}
    assert set(said) == {"panel", "a", "b"}
