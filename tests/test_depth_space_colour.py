"""Overview depth, balanced space and colour inside a module (user, 2026-11-28): name a proposed module in the
overview and open it in an inset or a figure of its own — one zoom level; no large blank region; a module whose
parts are all one strong colour has no hierarchy."""
import copy
import json
import shutil
from pathlib import Path

from paperfig import artifacts, pipeline as P
from paperfig.blueprint import load
from paperfig.geometry import Box
from paperfig.lint import largest_hole

from test_plan import FACTS, _bp_with_panel, brief_v2, write

CORPUS = Path(__file__).resolve().parents[1] / "bench/corpus"
PROV = {"ref": "Sec. 3", "quote": "a quote of twelve letters"}


def _analysis(tmp_path, inner=4, parent=None, extra=()):
    comps = [{"id": "csfm", "name": "Cross-Scale Fusion Module", "role": "proposed", "what": "fuses", "parent": parent,
              "inner_parts": inner, "provenance": PROV},
             *extra,
             {"id": "msa", "name": "Multi-Scale Attention", "role": "proposed", "what": "x", "parent": "csfm",
              "provenance": PROV}]
    return write(tmp_path, "an.json", {"components": comps, "equations": []})


def _depth_probs(tmp_path, bp, depth, inner=4, **an):
    p = brief_v2() if depth is None else brief_v2(depth=depth)
    return artifacts.validate("figure-plan", write(tmp_path, "p.json", p), blueprint=write(tmp_path, "bp.json", bp),
                              analysis=_analysis(tmp_path, inner, **an), facts=write(tmp_path, "f.json", {"facts": FACTS}))


def test_every_outer_proposed_module_needs_a_depth(tmp_path, mini_bp):
    probs = _depth_probs(tmp_path, _bp_with_panel(mini_bp), None)
    assert any("'csfm'" in p and "has no depth" in p for p in probs), probs
    assert not any("'msa'" in p and "has no depth" in p for p in probs)  # a part inside a proposed module is not asked


def test_inset_needs_its_panel_and_box_needs_none(tmp_path, mini_bp):
    bp = _bp_with_panel(mini_bp)  # 'zoom' is detail_of csfm, csfm drawn as an open group
    inset = [{"id": "csfm", "as": "inset", "why": "the mechanism the reader needs", "panel": "zoom"}]
    probs = _depth_probs(tmp_path, bp, inset)
    assert any("open group" in p for p in probs), probs  # opened in place AND zoomed: drawn twice
    boxed = copy.deepcopy(bp)
    boxed["root"]["children"][2] = {"id": "csfm", "label": "<b>CSFM</b><br><small>fuses scales</small>", "role": "proposed",
                                    "full_name": "Cross-Scale Fusion Module", "abbrev": "CSFM",
                                    "provenance": [{"source": "draft", "ref": "Sec. 3"}]}
    boxed["root"]["children"][-1]["children"] += [{"id": "msa", "label": "Multi-Scale Attention", "role": "proposed",
                                                   "provenance": [{"source": "draft", "ref": "Sec. 3"}]},
                                                  {"id": "gf", "label": "Gated Fusion", "role": "proposed",
                                                   "provenance": [{"source": "draft", "ref": "Sec. 3"}]}]
    ok = _depth_probs(tmp_path, boxed, inset)
    assert not any(p.startswith("depth") for p in ok), ok
    no_panel = copy.deepcopy(bp)
    no_panel["root"]["children"] = [c for c in no_panel["root"]["children"] if c["id"] != "zoom"]
    probs = _depth_probs(tmp_path, no_panel, [{"id": "csfm", "as": "inset", "why": "the mechanism the reader needs"}])
    assert any("no group has detail_of 'csfm'" in p for p in probs), probs
    probs = _depth_probs(tmp_path, bp, [{"id": "csfm", "as": "box", "why": "named only, details in the text"}])
    assert any("zooms into it" in p for p in probs) and any("open group" in p for p in probs), probs


def test_inline_module_with_many_parts_is_a_design_default(tmp_path, mini_bp):
    """A module opened in place inside a block crowds it past three parts; a top-level module on the spine (the
    main line itself) is exempt."""
    bp = copy.deepcopy(mini_bp)
    blk = {"id": "blk", "name": "Block", "role": "reused", "what": "w", "parent": None, "provenance": PROV}
    inline = [{"id": "csfm", "as": "inline", "why": "two parts on the main line"}]
    probs = _depth_probs(tmp_path, bp, inline, inner=6, parent="blk", extra=[blk])
    assert any("describes 6 parts" in p for p in probs), probs
    assert not any("describes 6 parts" in p for p in _depth_probs(tmp_path, bp, inline, inner=6))
    dev = {"rule": "plan:depth-inline", "why": "the author's own figure draws all six parts in place",
           "evidence": {"kind": "user-draft", "ref": "user-draft"}}
    p = brief_v2(depth=inline, deviations=[dev])
    probs = artifacts.validate("figure-plan", write(tmp_path, "p.json", p), blueprint=write(tmp_path, "bp.json", bp),
                               analysis=_analysis(tmp_path, 6, parent="blk", extra=[blk]),
                               facts=write(tmp_path, "f.json", {"facts": FACTS}))
    assert not any("describes 6 parts" in x for x in probs)


def test_sibling_modules_share_one_depth_and_a_standard_sibling_is_not_opened(tmp_path, mini_bp):
    """MDTA and GDFN halves of one block: one inset beside one split-off figure is refused; a zoom into the standard
    half of a block whose other half is new is refused too."""
    bp = _bp_with_panel(mini_bp)
    blk = {"id": "blk", "name": "Block", "role": "proposed", "what": "w", "parent": None, "provenance": PROV}
    gf = {"id": "gfx", "name": "Gated FFN", "role": "proposed", "what": "w", "parent": "blk", "inner_parts": 5,
          "provenance": PROV}
    mixed = [{"id": "blk", "as": "inline", "why": "the block opened in place"},
             {"id": "csfm", "as": "inset", "why": "the mechanism", "panel": "zoom"},
             {"id": "gfx", "as": "own-figure", "why": "too big"}]
    probs = _depth_probs(tmp_path, bp, mixed, parent="blk", extra=[blk, gf])
    assert any("siblings in 'blk'" in p for p in probs), probs
    comps = [{"id": "csfm", "name": "C", "role": "proposed", "what": "w", "parent": None, "provenance": PROV},
             {"id": "pair", "name": "Pair", "role": "reused", "what": "w", "parent": None, "provenance": PROV},
             {"id": "msa", "name": "M", "role": "reused", "what": "w", "parent": "pair", "provenance": PROV},
             {"id": "gf", "name": "G", "role": "proposed", "what": "w", "parent": "pair", "provenance": PROV}]
    bp2 = copy.deepcopy(bp)
    bp2["root"]["children"][-1]["detail_of"] = "msa"  # the zoom opens the standard half
    probs = artifacts.validate("figure-plan", write(tmp_path, "p.json", brief_v2(depth=[
        {"id": "csfm", "as": "inline", "why": "on the spine"}])), blueprint=write(tmp_path, "bp.json", bp2),
        analysis=write(tmp_path, "an.json", {"components": comps, "equations": []}),
        facts=write(tmp_path, "f.json", {"facts": FACTS}))
    assert any("opens 'msa', a standard part beside the authors' new gf" in p for p in probs), probs


def test_split_moves_only_the_own_figure_modules(tmp_path):
    for f in ("blueprint.json", "facts.json"):
        shutil.copy(CORPUS / "restormer" / f, tmp_path / f)
    (tmp_path / "figure_plan.json").write_text(json.dumps({"depth": [
        {"id": "mdta", "as": "inset", "why": "the 2-minute mechanism", "panel": "mp"},
        {"id": "gdfn", "as": "own-figure", "why": "its own subsection", "panel": "gp", "section": "Sec. 3.2"}]}))
    from paperfig.split import split
    res = split(tmp_path / "blueprint.json", tmp_path / "parts")
    assert [Path(m).parent.name for m in res["modules"]] == ["module-gp"]
    ov = json.dumps(json.loads(Path(res["overview"]).read_text()))
    assert '"detail_of": "mdta"' in ov and '"detail_of": "gdfn"' not in ov and "(Fig. 2)" in ov


def test_a_zoom_inside_a_zoom_is_reported(tmp_path):
    """Restormer's corpus figure: the MDTA panel zooms into a box inside the 'Transformer Block' explainer panel,
    which no line ties to the overview — two zoom levels."""
    for f in ("blueprint.json", "facts.json"):
        shutil.copy(CORPUS / "restormer" / f, tmp_path / f)
    r = P.build(tmp_path / "blueprint.json", "soft-pastel", out_dir=tmp_path / "o", formats=())
    found = [f for f in r.report.findings if f.code == "zoom-nested"]
    assert found and "tbx" in found[0].ids, [f.code for f in r.report.findings]
    (tmp_path / "pn").mkdir()
    for f in ("blueprint.json", "facts.json"):  # PointNet opens its panel straight from the overview: no finding
        shutil.copy(CORPUS / "pointnet" / f, tmp_path / "pn" / f)
    d = json.loads((tmp_path / "pn/blueprint.json").read_text())
    for a in d["root"]["children"]:
        if a.get("asset", {}).get("path"):
            a["asset"]["path"] = str(CORPUS / "pointnet" / a["asset"]["path"])
    (tmp_path / "pn/blueprint.json").write_text(json.dumps(d))
    r = P.build(tmp_path / "pn/blueprint.json", "soft-pastel", out_dir=tmp_path / "o2", formats=())
    assert not [f for f in r.report.findings if f.code == "zoom-nested"]


def test_largest_hole_finds_the_blank_quadrant():
    fig = Box(0, 0, 400, 200)
    boxes = [Box(0, 0, 400, 90), Box(0, 100, 180, 100)]  # the bottom-right 220x100 is empty
    h = largest_hole(boxes, [], fig)
    assert 200 <= h.w <= 225 and 95 <= h.h <= 115 and h.x >= 175
    h2 = largest_hole(boxes, [[(300, 120), (300, 190)]], fig)  # a line through the region splits it
    assert h2.area < h.area * 0.7


def test_hole_is_measured_on_a_built_figure(tmp_path):
    for f in ("blueprint.json", "facts.json"):
        shutil.copy(CORPUS / "restormer" / f, tmp_path / f)
    r = P.build(tmp_path / "blueprint.json", "soft-pastel", out_dir=tmp_path / "o", formats=())
    assert 0 < r.report.stats["hole"] < 1 and len(r.report.stats["hole_box"]) == 4


def test_build_makes_the_own_figure_modules_beside_the_overview(tmp_path):
    for f in ("blueprint.json", "facts.json"):
        shutil.copy(CORPUS / "restormer" / f, tmp_path / f)
    (tmp_path / "figure_plan.json").write_text(json.dumps({"depth": [
        {"id": "mdta", "as": "inset", "why": "the 2-minute mechanism", "panel": "mp"},
        {"id": "gdfn", "as": "own-figure", "why": "its own subsection", "panel": "gp", "section": "Sec. 3.2",
         "figure": 4}]}))
    r = P.build_figures(tmp_path / "blueprint.json", "soft-pastel", out_dir=tmp_path / "o", formats=("png",), name="fig")
    assert (tmp_path / "o/fig.png").is_file() and (tmp_path / "o/fig-gp.png").is_file()
    assert r.report.stats["module_figures"] == ["fig-gp"]
    assert (tmp_path / "o/fig.blueprint.json").read_text() == (tmp_path / "blueprint.json").read_text()
    ov = (tmp_path / "o/parts/overview/blueprint.json").read_text()
    assert "(Fig. 4)" in ov and '"detail_of": "gdfn"' not in ov
    assert not [f for f in r.report.findings if f.severity == "error"], [f.message for f in r.report.findings if f.severity == "error"]


def test_split_without_own_figure_depth_still_splits_every_panel(tmp_path):
    """The split-size estimate (and a hand split) of a plan whose modules are all insets takes every panel."""
    for f in ("blueprint.json", "facts.json"):
        shutil.copy(CORPUS / "restormer" / f, tmp_path / f)
    (tmp_path / "figure_plan.json").write_text(json.dumps({"depth": [
        {"id": "mdta", "as": "inset", "why": "the 2-minute mechanism", "panel": "mp"}]}))
    from paperfig.split import split
    assert len(split(tmp_path / "blueprint.json", tmp_path / "parts")["modules"]) == 2


def test_the_mechanism_is_drawn_not_boxed(tmp_path, mini_bp):
    """I-FP-INR run: the plan named the interaction modules as the 2-minute mechanism and then drew them as boxes."""
    boxed = brief_v2(depth=[{"id": "csfm", "as": "box", "why": "named only"}],
                     mechanism=[{"explains": "how attention mixes scales", "ids": ["csfm"]}])
    probs = artifacts.validate("figure-plan", write(tmp_path, "p.json", boxed), analysis=_analysis(tmp_path, 4),
                               facts=write(tmp_path, "f.json", {"facts": FACTS}))
    assert any("2-minute mechanism" in p and "csfm" in p for p in probs), probs


def test_the_plan_records_what_kb_forms_returned(tmp_path):
    p = brief_v2()
    p["structure"].pop("calibration")
    probs = artifacts.validate("figure-plan", write(tmp_path, "p.json", p))
    assert any("structure.calibration" in x and "kb forms" in x for x in probs), probs


def test_deck_and_mlp_glyphs():
    """Cine series and multi-coil data as decks; a network drawn as a network (I-FP-INR run). A deck of 1 is the
    single glyph exactly, so figures that never ask for a deck are unchanged."""
    from paperfig.glyphs import glyph_svg
    one = glyph_svg("mr-image", 60, 60, "#fff", "#333", "#f60")
    assert glyph_svg("mr-image", 60, 60, "#fff", "#333", "#f60", deck=1) == one
    deck = glyph_svg("kspace", 60, 60, "#fff", "#333", "#f60", deck=3)
    assert deck.count("<g transform=") == 3 and deck.count("#1a1d22") == 2  # front card + two backs
    net = glyph_svg("mlp", 64, 48, "#fde", "#c60", "#f60", grid=(4, 5))
    assert net.count("<circle") == 4 + 5 + 5 + 4 and net.count("<line") == 4 * 5 + 5 * 5 + 5 * 4


def test_bracket_labels_over_each_other_are_an_overlap(tmp_path, mini_bp):
    """I-FP-INR run: 'first interaction module' and 'second interaction module' brackets over two narrow neighbours
    printed into each other and no check said so."""
    d = copy.deepcopy(mini_bp)
    d["annotations"] = [{"id": "b1", "kind": "bracket", "covers": ["inp"], "label": "a rather long first bracket label", "side": "top", "placement": "inner"},
                        {"id": "b2", "kind": "bracket", "covers": ["enc"], "label": "another long second bracket label", "side": "top", "placement": "inner"}]
    r = P.build(write(tmp_path, "bp.json", d), "soft-pastel", out_dir=tmp_path / "o", formats=())
    assert any(f.code == "overlap" and {"b1", "b2"} <= set(f.ids) for f in r.report.findings), \
        [(f.code, f.ids) for f in r.report.findings if f.severity == "error"]


def test_an_element_on_a_container_title_is_an_overlap(tmp_path):
    """I-FP-INR run: ⊕ ops aligned to their lanes slid onto a band's three-line title; nothing reported it."""
    pv = [{"source": "draft", "ref": "x"}]
    d = {"schema_version": 1, "figure": {"type": "overview", "venue": "ieee-journal", "width": "double"},
         "root": {"id": "root", "layout": {"type": "grid", "gap": "normal"}, "children": [
             {"id": "a", "label": "A", "cell": [0, 0], "provenance": pv},
             {"id": "b", "label": "B", "cell": [2, 0], "provenance": pv},
             {"id": "band", "title": "first<br>interaction<br>module", "frame": "dashed", "cell": [0, 1], "span": [3, 1],
              "provenance": pv, "layout": {"type": "column", "gap": "loose"},
              "children": [{"id": "o1", "label": "", "visual": "op", "op": "add", "align_y": "a", "provenance": pv},
                           {"id": "o2", "label": "", "visual": "op", "op": "add", "align_y": "b", "provenance": pv}]}]},
         "edges": [{"src": "a", "dst": "o1", "provenance": pv}, {"src": "b", "dst": "o2", "provenance": pv}]}
    r = P.build(write(tmp_path, "bp.json", d), "soft-pastel", out_dir=tmp_path / "o", formats=())
    assert any(f.code == "overlap" and set(f.ids) == {"o1", "band"} for f in r.report.findings), \
        [(f.code, f.ids) for f in r.report.findings if f.severity == "error"]


def test_a_size_mix_keeps_the_styles_own_faces():
    """typography=compact changes sizes only: friendly keeps Comic Sans (it came out Helvetica in the samples)."""
    from paperfig.styles import compose
    ty = compose("friendly", {"typography": "compact"})["typography"]
    assert ty["family"] == "Comic Sans MS" and ty["size"] == compose("compact")["typography"]["size"]
    assert "sizes_only" not in ty


def test_dash_dot_key_sample_is_long_enough_to_show_its_dot(mini_bp):
    from paperfig.blueprint import load
    from paperfig.geometry import Box
    from paperfig.legend import build
    from paperfig.styles import compose
    d = copy.deepcopy(mini_bp)
    d["edges"][-1]["kind"] = "infer_only"
    leg = build(load(d), compose("soft-pastel"), Box(0, 0, 900, 300))
    w = {it.key: it.sample.w for it in leg.items if it.kind == "edge"}
    assert w["infer_only"] > 1.4 * w.get("skip", w["infer_only"] / 1.6)


def test_a_proposed_region_may_be_named_by_a_text_inside_it(tmp_path):
    """The name beside a module's parts leaves the frame's top and bottom free for the vertical lines of an exchange
    between lanes (I-FP-INR redraw); a region with no name anywhere still fails."""
    from paperfig.blueprint import BlueprintError, load

    def problems(d):
        try:
            load(d)
            return []
        except BlueprintError as e:
            return e.problems
    pv = [{"source": "draft", "ref": "x"}]
    def bp(name_text):
        kids = [{"id": "l1", "label": "linear", "provenance": pv}]
        if name_text:
            kids.append({"id": "nm", "label": f"<b>{name_text}</b>", "visual": "text", "provenance": pv})
        return {"schema_version": 1, "figure": {"type": "overview", "venue": "ieee-journal", "width": "single"},
                "root": {"id": "root", "layout": {"type": "row"}, "children": [
                    {"id": "g", "frame": "dashed", "role": "proposed", "full_name": "first interaction module",
                     "provenance": pv, "layout": {"type": "row"}, "children": kids}]}, "edges": []}
    assert not problems(bp("first interaction<br>module"))
    assert [p for p in problems(bp(None)) if "'g'" in p and "must contain its name" in p]
    r = P.build(write(tmp_path, "bp.json", bp("first interaction<br>module")), "soft-pastel", out_dir=tmp_path / "o",
                formats=())
    assert not [f for f in r.report.findings if f.code == "proposed-name-missing"]


def _inset_bp(callout=None):
    pv = [{"source": "draft", "ref": "x"}]
    n = lambda i, c: {"id": i, "label": i.upper(), "cell": c, "provenance": pv}  # noqa: E731
    panel = {"id": "det", "title": "A in detail", "detail_of": "a", "cell": [1, 3], "provenance": pv,
             "layout": {"type": "row"}, "children": [{"id": "a1", "label": "inner", "provenance": pv}]}
    if callout:
        panel["callout"] = callout
    return {"schema_version": 1, "figure": {"type": "overview", "venue": "ieee-journal", "width": "double"},
            "root": {"id": "root", "layout": {"type": "grid", "gap": "normal"},
                     "children": [n("a", [0, 0]), n("b", [0, 1]), n("c", [0, 2]), n("d", [0, 3]), panel]},
            "edges": [{"src": "a", "dst": "b", "provenance": pv}, {"src": "b", "dst": "c", "provenance": pv},
                      {"src": "c", "dst": "d", "provenance": pv}]}


def test_an_inset_below_and_beside_its_node_zooms_without_crossing_the_row(tmp_path):
    """The panel sits a row below and three columns right of its node: the centres alone chose a horizontal cone
    whose legs ran through b, c, d (I-FP-INR insets); both orientations now compete on crossings."""
    r = P.build(write(tmp_path, "bp.json", _inset_bp()), "soft-pastel", out_dir=tmp_path / "o", formats=())
    assert not [f for f in r.report.findings if f.code == "callout-crosses-node"]


def test_callout_none_draws_no_halo_or_legs(tmp_path):
    r = P.build(write(tmp_path, "bp.json", _inset_bp("none")), "soft-pastel", out_dir=tmp_path / "o", formats=())
    xml = (tmp_path / "o" / "fig.drawio").read_text() if (tmp_path / "o" / "fig.drawio").exists() else \
        next((tmp_path / "o").glob("*.drawio")).read_text()
    assert "pfdeco-callout" not in xml
    assert not [f for f in r.report.findings if f.code.startswith("callout-")]
