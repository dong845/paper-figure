"""Every statement of the understanding and of the figure is judged against the paper by someone who has not seen the
analysis (2026-12-22). The facts gate checks lines; what a box or a tag says went unread: delivered figures averaged over
queries where the paper sums, and fed a head a quantity it does not take. And the analysis was only checked for
quotes that exist: a misreading passed every later gate."""
import json

import pytest

from paperfig import claims as C
from paperfig import run
from paperfig.errors import PaperFigError

TEXT = ("We average the attention over heads and sum it over the query positions. The head receives the strength and the "
        "offset embedding. The loss compares the warped image with the target image.")

SCENE = {"render": "r.png", "elements": [
    {"id": "p", "kind": "panel", "box": [0, 0, 900, 400], "band": 40, "text": "(a) Guidance"},
    {"id": "attn_l", "kind": "text", "box": [20, 60, 120, 24], "in": "p", "text": "attention <i>A</i><sub>t</sub>"},
    {"id": "attn", "kind": "picture", "box": [30, 90, 100, 60], "in": "p", "depicts": "data", "src": "a.png"},
    {"id": "agg", "kind": "box", "box": [200, 90, 160, 60], "in": "p", "text": "Mean over heads,<br>queries", "state": "none"},
    {"id": "tag_a", "kind": "port", "box": [400, 100, 90, 34], "in": "p", "text": "τ<sub>e</sub>, δ", "joins": "tag_b"},
    {"id": "tag_b", "kind": "port", "box": [520, 100, 90, 34], "in": "p", "text": "τ<sub>e</sub>, δ", "joins": "tag_a"},
    {"id": "head", "kind": "box", "box": [680, 90, 120, 60], "in": "p", "text": "Head", "state": "frozen"},
    {"id": "sum", "kind": "op", "box": [720, 220, 30, 30], "in": "p", "symbol": "+"},
    {"id": "note", "kind": "text", "box": [500, 330, 250, 24], "in": "p", "text": "656,621 parameters"},
    {"id": "k", "kind": "key", "line": "dash", "box": [30, 330, 40, 12], "in": "p"},
    {"id": "k_t", "kind": "text", "box": [76, 324, 120, 24], "in": "p", "text": "no gradient"}],
    "edges": [{"from": "attn", "to": "agg"}, {"from": "agg", "to": "tag_a"}, {"from": "tag_b", "to": "head"},
              {"from": "head", "to": "sum", "label": "× <i>w</i>"}, {"from": "agg", "to": "sum", "line": "dash"}]}


def _by(claims):
    return {c["id"].split("#")[0]: c["text"] for c in claims}


def test_a_figure_states_what_each_part_says_and_takes():
    got = _by(C.of_scene(SCENE))
    assert "“Mean over heads, queries”" in got["agg"] and "parameter-free" in got["agg"]
    assert "receives exactly: “attention A_t”" in got["agg"]  # a picture goes by the label beside it
    # a pair of tags is one connection: the reader sees what the tag names arrive from the part behind it
    assert "“τ_e, δ” from “Mean over heads, queries”" in got["head"] and "frozen" in got["head"]
    assert "“Head” (× w)" in got["sum"] and "dashed: no gradient" in got["sum"]
    assert "656,621 parameters" in got["note"]
    assert "Mean over heads, queries" in got["p"]  # what a panel groups under its title is a statement too
    assert not {"k", "k_t", "attn_l", "tag_a"} & set(got)


def test_a_statement_names_parts_as_the_reader_sees_them():
    sc = {"render": "r.png", "elements": [
        {"id": "lane", "kind": "panel", "box": [0, 0, 600, 300], "band": 30, "text": "Solve"},
        {"id": "pic_a", "kind": "picture", "box": [20, 60, 60, 60], "in": "lane", "depicts": "data", "src": "a.png"},
        {"id": "lab_a", "kind": "text", "box": [20, 122, 60, 20], "in": "lane", "text": "x"},
        {"id": "pic_b", "kind": "picture", "box": [20, 150, 60, 60], "in": "lane", "depicts": "data", "src": "b.png"},
        {"id": "lab_b", "kind": "text", "box": [84, 170, 60, 20], "in": "lane", "text": "y"},
        {"id": "stem", "kind": "solid", "box": [400, 200, 40, 40], "in": "lane"},
        {"id": "op", "kind": "op", "box": [220, 100, 30, 30], "in": "lane", "symbol": "+"},
        {"id": "op_l", "kind": "text", "box": [205, 134, 60, 20], "in": "lane", "text": "weighted sum"},
        {"id": "lam", "kind": "text", "box": [700, 60, 40, 20], "text": "λ"}],
        "edges": [{"from": "pic_a", "to": "op"}, {"from": "pic_b", "to": "op"}, {"from": "stem", "to": "op"}, {"from": "lam", "to": "lane"}]}
    got = _by(C.of_scene(sc))
    # a label names one part, the nearest; a part with none is unlabelled, never called by its internal id
    assert "operator + (weighted sum)" in got["op"] and "“x”; “y”; an unlabelled block" in got["op"]
    assert not any("stem" in t or "pic" in t for t in got.values()) and "op_l" not in got
    # a line into a group enters the group as a whole: its parts' own inputs are their own statements
    assert "enters it as a whole: “λ”" in got["lane"] and "receives exactly" not in got["lane"]


def test_a_label_keeps_its_indices_apart_from_its_text():
    assert C.words("x<sup>t+1</sup>") == "x^{t+1}" and C.words("z<sub>t<sub>λ</sub></sub>") == "z_{t_λ}" and C.words("c<sub>null</sub> y") == "c_null y"


def test_a_part_without_words_is_a_part_of_its_named_group_and_states_nothing_alone():
    sc = {"render": "r.png", "elements": [
        {"id": "maps", "kind": "box", "box": [0, 0, 200, 100], "text": "marginal π"},
        {"id": "m1", "kind": "picture", "box": [10, 40, 50, 50], "in": "maps", "depicts": "data", "src": "a.png"},
        {"id": "fuse", "kind": "box", "box": [300, 20, 100, 50], "text": "Fusion"}], "edges": [{"from": "m1", "to": "fuse"}]}
    got = _by(C.of_scene(sc))
    assert "receives exactly: a part of “marginal π”." in got["fuse"] and "m1" not in got


def test_a_part_without_words_may_say_what_it_is_meant_as():
    # all four blind runs of 2026-12-25 had a glyph go by the words beside it ("if mixed", "rewritten from all cases")
    els = [{"id": "gen", "kind": "box", "box": [0, 0, 600, 200], "text": "Skill generation"},
           {"id": "card", "kind": "box", "box": [10, 60, 80, 80], "in": "gen", "called": "the skill before the update"},
           {"id": "note", "kind": "text", "box": [100, 80, 200, 40], "in": "gen", "text": "rewritten from all cases"},
           {"id": "lib", "kind": "box", "box": [700, 0, 200, 200], "text": "Library"}]
    got = _by(C.of_scene({"render": "r.png", "elements": els, "edges": [{"from": "card", "to": "lib"}]}))
    assert got["card"].startswith("a part without words, meant as “the skill before the update”, in “Skill generation”")
    assert "receives exactly: a part without words, meant as “the skill before the update”" in got["lib"]
    assert got["note"].startswith("The figure says “rewritten from all cases”")


def test_the_values_of_a_computed_example_are_a_statement():
    pic = {"id": "groups", "kind": "picture", "depicts": "data", "illustrative": "computed", "src": "g.png", "box": [0, 0, 90, 90]}
    scene = {"render": "r.png", "elements": [pic], "edges": [], "computed_with": "r = 50%, γ = 2, so S_max = 4"}
    assert _by(C.of_scene(scene))["computed_with"] == "The drawn example is computed with r = 50%, γ = 2, so S_max = 4: what is fixed there is the method's own setting, and what is drawn follows from these values."
    assert "computed_with" not in _by(C.of_scene({**scene, "computed_with": None}))


def test_a_group_titled_by_a_text_still_places_its_parts():
    sc = {"render": "r.png", "elements": [
        {"id": "dec", "kind": "box", "box": [0, 0, 400, 200]},
        {"id": "dec_t", "kind": "text", "box": [200, 6, 190, 40], "in": "dec", "text": "Decoder D"},
        {"id": "fuse", "kind": "box", "box": [20, 80, 100, 50], "in": "dec", "text": "Fusion"},
        {"id": "draw", "kind": "box", "box": [250, 80, 100, 50], "in": "dec", "text": "Sample v"}],
        "edges": [{"from": "fuse", "to": "draw", "label": "μ, b"}]}
    got = _by(C.of_scene(sc))
    assert got["draw"].startswith("“Sample v”, in “Decoder D”") and "drawn inside it, as its own parts: “Fusion”, “Sample v”" in got["dec"]


def test_what_a_shape_and_a_place_say_are_statements():
    """Two redrawn figures, every written statement supported: a layer that widens was drawn narrowing, and a search the system runs stood inside the model."""
    els = [{"id": "up", "kind": "box", "box": [0, 0, 40, 60], "shape": "trapezoid", "taper": "out", "called": "linear layer to the decoder"},
           {"id": "down", "kind": "box", "box": [60, 0, 40, 60], "shape": "trapezoid", "called": "projector"},
           {"id": "p", "kind": "panel", "box": [200, 0, 400, 300], "band": 40, "text": "Deployment"},
           {"id": "llm", "kind": "box", "box": [210, 50, 300, 200], "in": "p", "text": "Language model", "valign": "top"},
           {"id": "find", "kind": "box", "box": [220, 120, 200, 50], "in": "llm", "text": "Retrieval"}]
    got = _by(C.of_scene({"render": "r.png", "elements": els, "edges": []}))
    assert "drawn as widening (more values out than in)" in got["up"] and "drawn as narrowing (fewer values out than in)" in got["down"]
    assert "drawn inside it, as its own parts: “Retrieval”" in got["llm"]
    assert "groups: “Language model”" in got["p"]  # a panel is a heading, not something that acts


def test_an_unnamed_group_goes_by_what_it_holds():
    sc = {"render": "r.png", "elements": [
        {"id": "out", "kind": "box", "box": [0, 0, 80, 220]},
        {"id": "g", "kind": "picture", "box": [10, 40, 60, 60], "in": "out", "depicts": "data", "src": "g.png"},
        {"id": "g_l", "kind": "text", "box": [10, 10, 60, 26], "in": "out", "text": "φ"},
        {"id": "w", "kind": "picture", "box": [10, 140, 60, 60], "in": "out", "depicts": "data", "src": "w.png"},
        {"id": "w_l", "kind": "text", "box": [10, 110, 60, 26], "in": "out", "text": "X ∘ φ"},
        {"id": "loss", "kind": "box", "box": [300, 20, 100, 50], "text": "Loss"}], "edges": [{"from": "out", "to": "loss"}]}
    assert "receives exactly: “φ”, “X ∘ φ”." in _by(C.of_scene(sc))["loss"]


def test_labels_go_to_their_own_parts():
    """Packed parts: the nearest label of one part may be its neighbour's (a checker found six misnamed, 2026-12-22)."""
    from pathlib import Path
    scene = lambda n: json.loads((Path(__file__).parent.parent / "bench" / "scenes" / n / "scene.json").read_text())  # noqa: E731
    els = {e["id"]: e for e in scene("instantprotect")["elements"]}
    own = {i[:-2]: i for i, e in els.items() if e.get("kind") == "text" and i.endswith("_l") and i[:-2] in els and not els[i[:-2]].get("text")}
    got = C.labels(scene("instantprotect"))
    assert len(own) > 20 and {i: got.get(i) for i in own} == own
    # one label over two pictures titles their group; a text with a line of its own is a part, never a label
    got = C.labels(json.loads((Path(__file__).parent / "data" / "packed-labels.scene.json").read_text()))
    assert {i: got.get(i) for i in ("app_dec", "pi_grp", "pip_grp", "def_dec", "xt")} == {
        "app_dec": "app_t", "pi_grp": "pi_l", "pip_grp": "pip_l", "def_dec": "def_t", "xt": "xt_l"}
    assert "ref_mask" not in got.values()


def test_an_analysis_states_what_it_understood():
    a = {"components": [{"id": "enc", "name": "Encoder", "role": "reused", "params": "frozen", "what": "encodes the image"},
                        {"id": "head", "name": "Pointwise head", "role": "proposed", "what": "predicts weights", "parent": "enc"}],
         "data_flow": [{"from": "enc", "to": "head", "label": "f", "kind": "data"}],
         "losses": [{"name": "L_def", "inputs": ["head"], "positives": "none"}],
         "equations": [{"id": "eq1", "text": "S = (1/N) Σ_h Σ_q A", "relates": ["head"]}],
         "stages": [], "train_vs_infer": [{"what": "the loss is used in training only"}],
         "contributions": [{"text": "a pointwise head"}]}
    got = _by(C.of_analysis(a))
    assert "new in this paper" in got["head"] and "not claimed as new" in got["enc"] and "receives exactly: “Encoder” (f)" in got["head"] and "frozen" in got["enc"]
    assert "reads exactly: “Pointwise head”" in got["loss:L_def"] and "Σ_q" in got["eq1"]
    assert any("training only" in t for t in got.values()) and any("a pointwise head" in t for t in got.values())


def _verdicts(claims, wrong=(), **more):
    q = "We average the attention over heads and sum it over the query positions"
    return {"verdicts": [{"id": c["id"], "verdict": "wrong" if c["id"].split("#")[0] in wrong else "supported", "quote": q,
                          **({"says": "sum over queries"} if c["id"].split("#")[0] in wrong else {})} for c in claims], **more}


def test_every_statement_needs_a_sourced_verdict_and_none_may_be_wrong():
    claims = C.of_scene(SCENE)
    probs = lambda v, a=None: C.problems(claims, [v] if v else [], a or {}, TEXT)  # noqa: E731
    assert len(probs(None)) == len(claims)  # nothing judged yet
    assert probs(_verdicts(claims)) == []
    (p,) = probs(_verdicts(claims, wrong={"agg"}))
    assert "agg" in p and "sum over queries" in p
    invented = _verdicts(claims)
    invented["verdicts"][0]["quote"] = "a sentence that the paper never contains"
    assert any("not found in the method text" in p for p in probs(invented))


def test_a_changed_statement_is_judged_again_and_the_others_are_not():
    before = _verdicts(C.of_scene(SCENE), wrong={"agg"})
    s = json.loads(json.dumps(SCENE))
    s["elements"][3]["text"] = "Mean over heads,<br>sum over queries"
    now = C.of_scene(s)
    todo = {c["id"].split("#")[0] for c in C.unjudged(now, [before])}
    assert "agg" in todo and "note" not in todo and len(todo) < len(now)


def test_an_unstated_or_missing_statement_needs_an_answer_and_a_dispute_needs_a_quote():
    claims = C.of_scene(SCENE)
    v = _verdicts(claims, missing=[{"part": "head", "text": "the head also takes the offset embedding",
                                    "quote": "The head receives the strength and the offset embedding"}])
    v["verdicts"][0].update(verdict="unstated", quote="")
    probs = C.problems(claims, [v], {}, TEXT)
    assert len(probs) == 2 and any("offset embedding" in p for p in probs)
    ids = [p.split(":")[0] for p in probs]
    assert C.problems(claims, [v], {i: "named in the caption instead" for i in ids}, TEXT) == []
    # the checker can err too: a wrong verdict is only set aside with the paper's own words
    w = _verdicts(claims, wrong={"agg"})
    aid = next(c["id"] for c in claims if c["id"].startswith("agg#"))
    assert C.problems(claims, [w], {aid: "it is right"}, TEXT) != []
    assert C.problems(claims, [w], {aid: {"why": "the figure means the first step", "quote": "We average the attention over heads"}}, TEXT) == []


def test_an_answer_may_be_in_any_language():
    claims = C.of_scene(SCENE)[:1]
    v = {"verdicts": [{"id": claims[0]["id"], "verdict": "unstated", "quote": ""}]}
    assert C.problems(claims, [v], {claims[0]["id"]: "图注里已经说明"}, TEXT) == []
    assert C.problems(claims, [v], {claims[0]["id"]: "ok"}, TEXT) != []


def test_a_verdict_with_an_invented_quote_is_asked_for_again(tmp_path):
    d = _run(tmp_path)
    claims = C.write(d, "understanding")
    v = _verdicts(claims)
    v["verdicts"][0]["quote"] = "a sentence that the paper never contains"
    (d / "critic" / "understanding-1.json").write_text(json.dumps(v))
    C.write(d, "understanding")
    assert [c["id"] for c in json.loads((d / "critic" / "understanding.claims.json").read_text())["claims"]] == [claims[0]["id"]]


def test_a_part_judged_again_drops_what_it_lacked_before():
    claims = C.of_scene(SCENE)
    lack = {"part": "head", "text": "the offset embedding is an input", "quote": "The head receives the strength and the offset embedding"}
    first = _verdicts(claims, missing=[lack])
    assert len(C.problems(claims, [first], {}, TEXT)) == 1
    again = _verdicts([c for c in claims if c["id"].startswith("head#")])
    assert C.problems(claims, [first, again], {}, TEXT) == []  # corrected; what is still missing is said again, and counts once
    assert len(C.problems(claims, [first, dict(again, missing=[lack])], {}, TEXT)) == 1


def test_a_caption_states_things_too():
    got = [c["text"] for c in C.of_caption("## Caption draft\nThe head is frozen. Pictures are schematic.\n\n## Rounds\nx")]
    assert got == ["The caption says: “The head is frozen.”", "The caption says: “Pictures are schematic.”"]


def _run(tmp_path, **kw):
    (tmp_path / "p.pdf").write_bytes(b"%PDF-1.4")
    d = run.init(tmp_path / "run", "auto", "overview", draft=str(tmp_path / "p.pdf"), path="render", venue="cvpr", **kw)
    (d / "inputs" / "method.txt").write_text(TEXT)
    (d / "analysis.draft.json").write_text(json.dumps({"components": [
        {"id": "head", "name": "Head", "role": "proposed", "what": "predicts weights"}], "data_flow": []}))
    return d


def test_the_design_starts_only_from_a_checked_understanding(tmp_path):
    d = _run(tmp_path)
    with pytest.raises(PaperFigError, match="understanding"):
        run.decide(d, "references", "cards 1, 2", "auto", "closest")
    claims = C.write(d, "understanding")
    (d / "critic" / "understanding-1.json").write_text(json.dumps(_verdicts(claims)))
    q = "The head receives the strength and the offset embedding"
    (d / "must_show.json").write_text(json.dumps({"claim": "x", "ask": [], "forms": [{"form": "axis"}, {"form": "loop"}], "items": [
        {"id": f"m{k}", "text": "x", "need": "essential", "kind": "mechanism", "quote": q} for k in range(4)]}))
    run.decide(d, "references", "cards 1, 2", "auto", "closest")


def test_the_run_check_asks_for_the_figures_statements(tmp_path):
    d = _run(tmp_path, tier="fast")
    b = d / "build" / "r1"
    b.mkdir(parents=True)
    (b / "fig.scene.json").write_text(json.dumps(SCENE))
    (b / "fig.lint.json").write_text(json.dumps({"ok": True, "counts": {"error": 0}}))
    run.record_round(d, 1, b / "fig.lint.json", None, note="audited every line against the text")
    assert any("agg" in p and "no verdict" in p for p in run.check(d))
    (d / "critic" / "figure-1.json").write_text(json.dumps(_verdicts(C.write(d, "figure"))))
    assert not any("no verdict" in p for p in run.check(d))
    (d / "report.md").write_text("## Caption draft\nThe head has three layers.\n\n## Rounds\n")
    assert any("three layers" in p for p in run.check(d))


def test_the_claims_command_says_what_to_judge(tmp_path, capsys):
    from paperfig.__main__ import main
    d = _run(tmp_path)
    assert main(["claims", str(d), "understanding"]) == 0
    assert "statement(s) to judge" in capsys.readouterr().out


def test_the_final_check_ignores_only_how_a_path_is_written():
    """The build writes the files it names as absolute paths; a stack's `frames` and a set's `family` were not among those
    the final check forgave, so a right run failed (2026-12-25)."""
    a = {"render": "concepts/a.png", "family": "../first/fig.drawio", "elements": [
        {"id": "s", "kind": "stack", "frames": ["assets/f1.png", "assets/f2.png"]}, {"id": "p", "src": "assets/x.png", "text": "x"}]}
    b = json.loads(json.dumps(a))
    b["render"], b["family"], b["built"] = "/r/concepts/a.png", "/first/fig.drawio", {"k": 1}
    b["elements"][0]["frames"] = ["/r/assets/f1.png", "/r/assets/f2.png"]
    b["elements"][1]["src"] = "/r/assets/x.png"
    assert run._same_but_paths(a, b)
    for change in (lambda s: s["elements"][0]["frames"].reverse(), lambda s: s["elements"][1].update(text="y"),
                   lambda s: s["elements"][1].update(src="assets/y.png"), lambda s: s["elements"].pop()):
        c = json.loads(json.dumps(a))
        change(c)
        assert not run._same_but_paths(c, b)


def test_a_group_does_not_take_the_name_of_one_of_its_parts():
    """Four past frames in a frameless group were called "z_{t−3}", a row's note named one slot and "×4" named a block: false
    statements made by the program, not by the figure (blind runs 2026-12-25)."""
    cell = lambda i, x, p: {"id": i, "kind": "solid", "box": [x, 100, 50, 50], "in": p}  # noqa: E731
    text = lambda i, x, w, t, p, y=152: {"id": i, "kind": "text", "box": [x, y, w, 24], "text": t, "in": p}  # noqa: E731
    s = {"elements": [
        {"id": "p", "kind": "panel", "box": [0, 0, 900, 400], "text": "(a)"},
        {"id": "hist", "kind": "box", "box": [98, 98, 224, 54], "in": "p"},
        *[cell(f"h{k}", 100 + 57 * k, "hist") for k in range(4)],
        text("l0", 98, 54, "z<sub>t−3</sub>", "p"), text("l3", 269, 54, "z<sub>t</sub>", "p"),
        *[cell(f"n{k}", 400 + 57 * k, "p") for k in range(8)],
        text("m0", 398, 54, "+1", "p"), text("mid", 500, 224, "frames ahead", "p"), text("m7", 797, 54, "+8", "p"),
        {"id": "blk", "kind": "box", "box": [100, 220, 300, 120], "in": "p"},
        {"id": "conv", "kind": "box", "box": [120, 250, 100, 40], "in": "blk", "text": "Conv"},
        {"id": "rep", "kind": "text", "box": [350, 310, 40, 24], "in": "blk", "text": "×4"},
        {"id": "size", "kind": "text", "box": [200, 194, 100, 24], "in": "p", "text": "C<sub>m</sub>×T"}],
        "edges": [{"from": "hist", "to": "conv"}]}
    assert C.labels(s) == {"h0": "l0", "h3": "l3", "n0": "m0", "n7": "m7"}
    said = {c["id"].split("#")[0]: c["text"] for c in C.of_scene(s)}
    assert "“z_{t−3}”, “z_t”" in said["conv"] and "frames ahead" in said["mid"]
    assert "×4" in said["rep"] and "Conv" in said["rep"]  # which part it repeats


def test_a_quote_too_short_to_look_up_says_so():
    from paperfig.artifacts import quote_fault, quote_in
    text = "xt=atx0+(1-at)eandtherestofthepaper"
    assert "12" in quote_fault("x_t = a") and "12" in quote_fault("the rest of the paper … x_t")
    assert "not found" in quote_fault("a phrase the paper never uses") and not quote_in("x_t = a", text)


def test_a_quote_whose_pieces_stand_in_another_order_says_so():
    from paperfig.artifacts import normalise, quote_fault, quote_in
    text = normalise("The encoder reads the mixture first. The decoder then restores the full resolution.")
    q = "decoder then restores the full … encoder reads the mixture"
    assert not quote_in(q, text) and "order" in quote_fault(q, text)
    assert "not found" in quote_fault("a sentence that is not there at all", text)


def test_a_long_caption_is_reported_before_it_is_judged():
    """Two runs learnt at delivery that the caption was too long; each cut cost another round of the checker."""
    long = "## Caption draft\n" + "The head reads the plan and writes the action. " * 20 + "\n"
    note = C.caption_note(long, 5.5)
    assert "9 lines" in note and "6" in note
    assert C.caption_note(long, 11.0) == ""  # the same words are short on a page twice as wide
    assert C.caption_note("## Caption draft\nThe head is frozen.\n", 5.5) == "" and C.caption_note("", 5.5) == ""


def test_a_quote_may_come_from_any_chapter_of_the_paper(tmp_path):
    """The method text is an extract; what it leaves out lies beside it as paper.txt (2026-12-25)."""
    from paperfig import artifacts, must_show
    d, q = _run(tmp_path), "The temperature of the contrastive loss is set to 0.07"
    claims = C.write(d, "understanding")
    v = {"verdicts": [{"id": c["id"], "verdict": "supported", "quote": q} for c in claims]}
    (d / "critic" / "understanding-1.json").write_text(json.dumps(v))
    facts = d / "facts.json"
    facts.write_text(json.dumps({"facts": [{"id": "f1", "from": "a", "to": "b", "ref": "Sec. 4", "quote": q}]}))
    item = {"items": [{"id": "m1", "text": "x", "need": "useful", "kind": "mechanism", "quote": q}]}
    (d / "must_show.json").write_text(json.dumps(item))
    text = d / "inputs" / "method.txt"

    def found():
        return [not C.check(d, "understanding"), not any("quote" in p for p in artifacts.validate("facts", facts, text=text)),
                not any("quote" in p for p in must_show.check(d))]
    assert found() == [False] * 3
    (d / "inputs" / "paper.txt").write_text("4 Experiments\n" + q + ".")
    assert found() == [True] * 3
