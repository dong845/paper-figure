"""Paper vs code (2026-12-13): each difference between the two analyses is listed with both sides' evidence, and
`run check` refuses while one is unsettled. The MARS blind run found such a difference only by chance."""
import json

from paperfig import paper_code as C
from paperfig import run as R

PROV_P = {"quote": "the encoder reads every frame of the clip", "ref": "Sec. 3"}


def _prov_c(line=2):
    return {"file": "model.py", "line": line, "excerpt": "x = self.enc(frames)"}


def _run(tmp_path, draft_flow, code_flow, code_parts=("enc", "head"), draft_parts=("enc", "head"), unclear=()):
    d = tmp_path / "run"
    repo = tmp_path / "repo"
    repo.mkdir(parents=True)
    (repo / "model.py").write_text("class M:\n    def forward(self, frames):\n        x = self.enc(frames)\n"
                                   "        if self.reencode:\n            x = self.enc2(x)\n        return self.head(x)\n" + "# pad\n" * 12)
    R.init(d, "auto", "overview", draft=str(tmp_path / "m.txt"), code=str(repo), path="render")
    (d / "inputs" / "method.txt").write_text("The encoder reads every frame of the clip and the head scores it. "
                                             "The semantic path re-encodes the chosen frames through all blocks.")
    comp = lambda ids, prov: [{"id": i, "role": "proposed", "name": i, "provenance": prov} for i in ids]  # noqa: E731
    (d / "analysis.draft.json").write_text(json.dumps({
        "components": comp(draft_parts, PROV_P),
        "data_flow": [{"from": a, "to": b, "provenance": PROV_P} for a, b in draft_flow]}))
    (d / "analysis.code.json").write_text(json.dumps({
        "components": comp(code_parts, _prov_c()),
        "data_flow": [{"from": a, "to": b, "label": lab, "provenance": _prov_c()} for a, b, lab in code_flow],
        "unclear": list(unclear)}))
    return d


def _warns(d):
    return [f for f in C.compare(d / "analysis.draft.json", d / "analysis.code.json") if f["severity"] == "warn"]


def test_agreeing_analyses_need_nothing_settled(tmp_path):
    d = _run(tmp_path, [("enc", "head")], [("enc", "head", "features")])
    assert _warns(d) == []
    assert C.resolve_problems(d, d / "inputs" / "method.txt", tmp_path / "repo") == []


def test_a_flag_both_ways_is_one_question_naming_both_branches(tmp_path):
    d = _run(tmp_path, [("enc", "head")],
             [("enc", "head", "if not reencode: tokens"), ("enc", "enc2", "if reencode: tokens"),
              ("enc2", "head", "if reencode: re-encoded")],
             code_parts=("enc", "enc2", "head"))
    w = [f for f in _warns(d) if f["kind"] == "conditional-in-code"]
    assert len(w) == 1 and w[0]["key"] == "conditional-in-code:reencode"
    assert "set" in w[0]["message"] and "unset" in w[0]["message"]


def test_a_flow_only_one_side_states_is_a_difference_but_containment_is_not(tmp_path):
    # the paper wires enc -> head; the code feeds enc into a part of head: the same flow at a finer grain
    d = _run(tmp_path, [("enc", "head")], [("enc", "head_mlp", "x")], code_parts=("enc", "head", "head_mlp"))
    code = json.loads((d / "analysis.code.json").read_text())
    code["components"][2]["parent"] = "head"
    (d / "analysis.code.json").write_text(json.dumps(code))
    assert not [f for f in _warns(d) if f["kind"].startswith("flow")]
    # two parts of one block are not connected merely by sharing it
    d2 = _run(tmp_path / "b", [("a", "b")], [], code_parts=("blk", "a", "b"), draft_parts=("a", "b"))
    code = json.loads((d2 / "analysis.code.json").read_text())
    for c in code["components"][1:]:
        c["parent"] = "blk"
    (d2 / "analysis.code.json").write_text(json.dumps(code))
    assert [f["kind"] for f in _warns(d2)] == ["flow-missing-in-code"]


def test_run_check_refuses_until_each_difference_is_settled_with_checked_evidence(tmp_path):
    d = _run(tmp_path, [("enc", "head")],
             [("enc", "head", "if not reencode: x"), ("enc", "head", "if reencode: x")])
    text, repo = d / "inputs" / "method.txt", tmp_path / "repo"
    key = "conditional-in-code:reencode"
    assert any("missing" in p for p in C.resolve_problems(d, text, repo))
    assert any("missing" in p and "consistency" in p for p in R.check(d))

    def put(entry):
        (d / "consistency.resolved.json").write_text(json.dumps({key: entry} if entry is not None else {}))
        return C.resolve_problems(d, text, repo)

    assert any("unresolved" in p for p in put(None))
    assert put({"by": "paper", "decision": "draw the re-encoding",
                "quote": "The semantic path re-encodes the chosen frames through all blocks"}) == []
    assert any("not in the method text" in p for p in put({"by": "paper", "decision": "x", "quote": "the paper never said this sentence"}))
    assert put({"by": "code", "decision": "x", "quote": "if self.reencode:", "ref": "model.py:4"}) == []
    assert any("within" in p for p in put({"by": "code", "decision": "x", "quote": "if self.reencode:", "ref": "model.py:14"}))
    assert any("inside the repo" in p for p in put({"by": "code", "decision": "x", "quote": "y", "ref": "../etc:1"}))
    assert any("no decision" in p for p in put({"by": "user", "decision": " "}))
    assert any("by must be" in p for p in put({"by": "guess", "decision": "x"}))
    assert put({"by": "auto", "decision": "the paper's account: re-encoding drawn"}) == []
    assert not any("consistency" in p for p in R.check(d))
    # a key the analyses no longer produce: the resolutions are stale
    (d / "consistency.resolved.json").write_text(json.dumps({key: {"by": "auto", "decision": "x"},
                                                             "conditional-in-code:gone": {"by": "auto", "decision": "x"}}))
    assert any("stale" in p or "no current difference" in p for p in C.resolve_problems(d, text, repo))


def test_write_puts_differences_first_and_notes_after(tmp_path):
    d = _run(tmp_path, [("enc", "head")], [("enc", "head", "if reencode: x")], unclear=["no config in the repo"])
    r = C.write(d)
    md = (d / "consistency.md").read_text()
    assert r["counts"] == {"warn": 1, "info": 1}
    assert md.index("**warn**") < md.index("**info**")
    assert json.loads((d / "consistency.json").read_text())["counts"]["warn"] == 1


def test_review_fixes_labels_shapes_and_auto_only_in_auto_mode(tmp_path):
    # a mid-sentence "if" is not a flag; only "if <flag>: …" labels are (agents/code-analyst.md)
    d = _run(tmp_path, [("enc", "head")], [("enc", "head", "uses the cache if available")])
    assert not [f for f in _warns(d) if f["kind"] == "conditional-in-code"]
    # malformed analysis entries are skipped, never a traceback in run check
    code = json.loads((d / "analysis.code.json").read_text())
    code["components"].append({"role": "proposed"})
    code["data_flow"] += ["not a dict", {"from": ["a", "b"], "to": "head"}]
    code["unclear"] = "a string, not a list"
    (d / "analysis.code.json").write_text(json.dumps(code))
    C.compare(d / "analysis.draft.json", d / "analysis.code.json")
    # by: auto settles a difference only in an auto-mode run
    i = _run(tmp_path / "i", [("enc", "head")], [("enc", "head", "if x: y")])
    rec = json.loads((i / "run.json").read_text())
    rec["mode"] = "interactive"
    (i / "run.json").write_text(json.dumps(rec))
    (i / "consistency.resolved.json").write_text(json.dumps({"conditional-in-code:x": {"by": "auto", "decision": "z"}}))
    assert any("auto mode" in p for p in C.resolve_problems(i, i / "inputs" / "method.txt", tmp_path / "i" / "repo"))
