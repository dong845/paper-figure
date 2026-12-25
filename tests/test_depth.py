"""A figure a reader takes in: not crowded, its new modules opened, its levels shown (two blind figures set beside the
authors' own, 2026-12-25: one held 89 lines of text and was delivered over its own warning, one drew the paper's two new
modules as its two emptiest boxes, one drew a five-level encoder-decoder as two trapezoids and a single skip)."""
import json

import pytest
from PIL import Image

from paperfig import rebuild as RB

B = {"kind": "box", "snap": False, "fill": "#dbe7f7", "stroke": "#2f5597"}


def scene(tmp_path, elements, edges=(), analysis=None, code=None, size=(1600, 800), **over):
    Image.new("RGB", size, "white").save(tmp_path / "r.png")
    s = {"render": "r.png", "print_width_in": 7.0, "elements": elements, "edges": list(edges), **over}
    (tmp_path / "scene.json").write_text(json.dumps(s))
    for name, a in (("analysis.draft.json", analysis), ("analysis.code.json", code)):
        if a:
            (tmp_path / name).write_text(json.dumps(a))
    return RB.Rebuild(tmp_path / "scene.json")


def lint(tmp_path, *a, **k):
    rb = scene(tmp_path, *a, **k)
    an = tmp_path / "analysis.draft.json"
    rb.build(tmp_path / "o", formats=(), analysis=str(an) if an.is_file() else None)
    return json.loads((tmp_path / "o" / "fig.lint.json").read_text())


def of(res, code):
    return [f for f in res["findings"] if f["code"] == code]


def labels(n, w=1600, h=800):
    return [{"id": f"t{i}", "kind": "text", "box": [20 + (i % 10) * (w - 40) / 10, 10 + (i // 10) * (h - 20) / -(-n // 10), 90, 24],
             "text": f"label {i}", "snap": False} for i in range(n)]


# ---- crowding
def test_density_is_measured_on_the_figure_not_on_the_renders_canvas(tmp_path):
    # the parts fill the upper half of the render: 7 × 1.75 in, not 7 × 3.5
    corners = [dict(B, id="c1", box=[0, 0, 12, 12]), dict(B, id="c2", box=[1588, 388, 12, 12])]
    d = lint(tmp_path, labels(40, h=400) + corners)["stats"]
    assert d["per_in2"] == pytest.approx(40 / (7 * 7 * 0.25), rel=0.01)


def test_a_figure_more_crowded_than_three_in_four_published_ones_is_not_delivered(tmp_path):
    f = of(lint(tmp_path, labels(110)), "density")
    assert [x["severity"] for x in f] == ["error"] and "at most" in f[0]["message"]
    assert [x["severity"] for x in of(lint(tmp_path, labels(40)), "density")] == ["info"]


def test_the_user_may_ask_for_a_dense_figure(tmp_path):
    f = of(lint(tmp_path, labels(110), dense="the user asked for every operation in one figure"), "density")
    assert [x["severity"] for x in f] == ["warn"]


# ---- the paper's own modules
def comp(i, role="proposed", **k):
    return {"id": i, "name": i, "role": role, "what": "w", **k}


WM = [dict(B, id="wm", box=[20, 20, 900, 200], text="Rolling World Model"),
      dict(B, id="out", box=[1100, 60, 200, 100], text="plan"), dict(B, id="data", box=[20, 500, 1560, 280], text="data")]


def test_a_new_module_drawn_as_a_large_box_of_text_warns_and_names_its_parts(tmp_path):
    res = lint(tmp_path, WM, analysis={"components": [comp("wm"), comp("out", "data"), comp("dit", "reused", parent="wm")]},
               code={"components": [comp("wm"), comp("ctx", "reused", parent="wm")]})
    f = of(res, "module-bare")
    assert len(f) == 1 and f[0]["severity"] == "warn"
    assert "'wm'" in f[0]["message"] and "dit" in f[0]["message"] and "ctx" in f[0]["message"]
    told = [dict(WM[0], text="Rolling World Model<br>a transformer that denoises near and far slots at once,<br>"
                             "reads the history and the instruction, and hands over a plan"), *WM[1:]]
    assert of(lint(tmp_path, told, analysis={"components": [comp("wm")]}), "module-bare")  # described is not drawn


@pytest.mark.parametrize("change", ["held", "laid over it", "small", "not new"])
def test_a_module_that_shows_something_or_takes_little_room_is_fine(tmp_path, change):
    els = [dict(e) for e in WM]
    role = "proposed"
    if change == "held":
        els.append(dict(B, id="in1", box=[60, 100, 200, 80], text="Self-attention", **{"in": "wm"}))
    if change == "laid over it":
        els.append({"id": "s", "kind": "solid", "box": [600, 60, 100, 100], "grid": [4, 4, 0], "snap": False})
    if change == "small":
        els[0]["box"] = [20, 20, 240, 100]
    if change == "not new":
        role = "reused"
    assert not of(lint(tmp_path, els, analysis={"components": [comp("wm", role), comp("out", "data")]}), "module-bare")


# ---- bars: levels of an encoder, values of a schedule
UNET = [{"id": "enc", "kind": "bars", "box": [100, 200, 200, 200], "values": [1, .8, .6, .45, .3], "snap": False,
         "fill": "#e0d0f1", "stroke": "#5b3a94"},
        dict(B, id="mid", box=[420, 260, 200, 80], text="Bottleneck"),
        {"id": "dec", "kind": "bars", "box": [740, 200, 200, 200], "values": [.3, .45, .6, .8, 1], "snap": False,
         "fill": "#e0d0f1", "stroke": "#5b3a94"}]
SKIPS = [{"id": "skip", "from": "enc", "to": "dec", "each": True}]


def test_bars_are_native_cells_with_their_values_as_heights(tmp_path):
    import re
    lint(tmp_path, UNET)
    x = (tmp_path / "o" / "fig.drawio").read_text()
    h = [float(re.search(rf'id="enc\.b{k}".*?height="([\d.]+)"', x).group(1)) for k in range(5)]
    assert h == pytest.approx([200, 160, 120, 90, 60], abs=0.5)
    y = [float(re.search(rf'id="enc\.b{k}".*?<mxGeometry x="[\d.]+" y="([\d.]+)"', x).group(1)) for k in range(5)]
    assert y == pytest.approx([0, 20, 40, 55, 70], abs=0.5)  # centred: an encoder
    lint(tmp_path, [dict(UNET[0], align="bottom")])
    x = (tmp_path / "o" / "fig.drawio").read_text()
    assert float(re.search(r'id="enc\.b4".*?<mxGeometry x="[\d.]+" y="([\d.]+)"', x).group(1)) == pytest.approx(140, abs=0.5)


def test_one_skip_per_level_joins_each_bar_to_its_mirror(tmp_path):
    import re
    res = lint(tmp_path, UNET, SKIPS)
    x = (tmp_path / "o" / "fig.drawio").read_text()
    ends = re.findall(r'edge="1" parent="1" source="(enc\.b\d)" target="(dec\.b\d)"', x)
    assert ends == [(f"enc.b{k}", f"dec.b{4 - k}") for k in range(5)]
    assert not [f for f in res["findings"] if f["code"].startswith(("line-", "fork", "head"))], res["findings"]


def test_bars_need_values_and_each_needs_two_rows_of_them(tmp_path):
    from paperfig.errors import PaperFigError
    with pytest.raises(PaperFigError, match="values"):
        lint(tmp_path, [{"id": "enc", "kind": "bars", "box": [0, 0, 100, 100], "snap": False}])
    with pytest.raises(PaperFigError, match="values"):
        lint(tmp_path, [dict(UNET[0], values=[1, 1.4])])
    with pytest.raises(PaperFigError, match="each"):
        lint(tmp_path, UNET, [{"id": "k", "from": "enc", "to": "mid", "each": True}])


# ---- repeats the text states
def rep(n="5", kind="levels"):
    return {"n": n, "of": kind, "quote": "five stages"}


FLOW = {"from": "enc", "to": "dec", "kind": "skip", "repeat": True}


def boxes(**enc):
    return [dict(B, id="enc", box=[100, 200, 200, 200], **{"text": "Encoder", **enc}), dict(B, id="dec", box=[740, 200, 200, 200], text="Decoder ×5")]


def test_levels_drawn_as_one_block_and_their_skips_as_one_line_warn(tmp_path):
    an = {"components": [comp("enc", "reused", repeat=rep()), comp("dec", "reused", repeat=rep())], "data_flow": [FLOW]}
    f = of(lint(tmp_path, boxes(), [{"id": "s", "from": "enc", "to": "dec"}], analysis=an), "repeat-lost")
    assert any("within 40 px" in x["message"] for x in f)  # the number stood beside the part, just too far away (three of four runs)
    assert len(f) == 2 and any("'enc'" in x["message"] and "5" in x["message"] for x in f) and any("enc → dec" in x["message"] for x in f)


@pytest.mark.parametrize("els, edges", [
    (UNET, SKIPS),
    (boxes(text="Encoder ×5"), [{"id": "s", "from": "enc", "to": "dec", "label": "×5"}]),
    (boxes(text="Encoder<br>5 stages"), [{"id": "s", "from": "enc", "to": "dec", "label": "5 skips"}]),
])
def test_levels_shown_as_bars_or_by_their_count_are_fine(tmp_path, els, edges):
    an = {"components": [comp("enc", "reused", repeat=rep()), comp("dec", "reused", repeat=rep())], "data_flow": [FLOW]}
    assert not of(lint(tmp_path, els, edges, analysis=an), "repeat-lost")


def test_a_frozen_backbones_depth_is_not_asked_for(tmp_path):
    an = {"components": [comp("enc", "reused", params="frozen", repeat=rep("12", "blocks"))], "data_flow": []}
    assert not of(lint(tmp_path, boxes(), analysis=an), "repeat-lost")


def test_the_count_of_a_repeat_is_quoted_like_everything_else(tmp_path):
    from paperfig.artifacts import validate
    pv = {"ref": "Sec. 3", "quote": "an encoder with five stages of convolution"}
    a = {"paper": {"title": None, "task": "speech in, speech out"}, "components": [{"id": "enc", "name": "Encoder", "role": "reused", "what": "w", "provenance": pv,
         "repeat": {"n": "5", "of": "levels", "quote": "seven stages of convolution"}}], "data_flow": [], "stages": [], "losses": [],
         "train_vs_infer": [], "contributions": [], "assets": [], "unclear": []}
    (tmp_path / "a.json").write_text(json.dumps(a))
    (tmp_path / "m.txt").write_text("We use an encoder with five stages of convolution.")
    bad = [x for x in validate("draft-analysis", tmp_path / "a.json", text=tmp_path / "m.txt") if "repeat" in x]
    assert len(bad) == 1 and "quote" in bad[0]


def test_a_figure_edited_in_drawio_keeps_its_lines_per_level(tmp_path):
    from paperfig.recheck import recheck
    lint(tmp_path, UNET, SKIPS)
    assert recheck(tmp_path / "o" / "fig.drawio", tmp_path / "o" / "fig.scene.json")["changes"] == []


def test_the_checker_reads_what_the_bars_say():
    from paperfig.claims import of_analysis, of_scene
    said = " ".join(c["text"] for c in of_scene({"elements": [*UNET, {"id": "t", "kind": "text", "box": [740, 405, 200, 30], "text": "Decoder"}],
                                                 "edges": [dict(SKIPS[0], label="1×1 conv")]}))
    assert "“Decoder”, drawn as 5 bars of relative height 0.3, 0.45" in said and "1×1 conv; one line per level" in said
    a = of_analysis({"components": [comp("enc", repeat=rep()), comp("dec")], "data_flow": [FLOW]})
    assert "5 levels" in a[0]["text"] and "[once per level]" in a[1]["text"]
