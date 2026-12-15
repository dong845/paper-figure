"""Survey figures (2026-12-15): a taxonomy and a timeline laid out from a spec checked against the draft and .bib."""
import json

import pytest

from paperfig import survey as S
from paperfig.errors import PaperFigError

DRAFT = ("We group agents by planning, memory and tool use. Planning covers single-path reasoning such as "
         "Chain-of-Thought and ReAct. Tool use covers API calling. Reflexion builds on ReAct by adding verbal "
         "self-reflection to its trajectory.")
BIB = """@inproceedings{yao2023react,
  title = {ReAct: Synergizing Reasoning and Acting in Language Models},
  year = {2023},
}
@article{shinn2023reflexion,
  title = "Reflexion: language agents with verbal reinforcement learning",
  year = 2023
}
@article{wei2022cot,
  title = {Chain-of-Thought Prompting Elicits Reasoning},
  year = {2022}
}"""


def _spec(tmp_path, spec, name="s.json"):
    p = tmp_path / name
    p.write_text(json.dumps(spec))
    return p


def _tax(n_methods=4, label="Single-path reasoning", extra=()):
    nodes = [{"id": "root", "label": "LLM agents"}, {"id": "plan", "label": "Planning", "parent": "root"},
             {"id": "single", "label": label, "parent": "plan"}, {"id": "tool", "label": "Tool use", "parent": "root"},
             {"id": "api", "label": "API calling", "parent": "tool"}]
    nodes += [{"id": f"m{i}", "label": f"Method {i}", "parent": "single" if i % 2 else "api"} for i in range(n_methods)]
    return {"kind": "taxonomy", "nodes": nodes + list(extra)}


def _overlaps(els):
    boxes = [(e["id"], e["box"]) for e in els if e["kind"] in ("box",)]
    bad = []
    for i, (a, A) in enumerate(boxes):
        for b, B in boxes[i + 1:]:
            if A[0] < B[0] + B[2] - 0.5 and B[0] < A[0] + A[2] - 0.5 and A[1] < B[1] + B[3] - 0.5 and B[1] < A[1] + A[3] - 0.5:
                bad.append((a, b))
    return bad


def test_load_reports_every_structural_problem(tmp_path):
    bad = {"kind": "taxonomy", "nodes": [{"id": "a", "label": "A"}, {"id": "b", "label": "B"},
                                         {"id": "c", "label": "", "parent": "zz"}, {"id": "a", "label": "dup"}],
           "links": [{"from": "a", "to": "a"}]}
    with pytest.raises(PaperFigError) as e:
        S.load(_spec(tmp_path, bad))
    msg = str(e.value)
    for want in ("exactly one root", "parent 'zz' does not exist", "needs a label", "duplicate id", "link 0"):
        assert want in msg, msg
    cyc = {"kind": "taxonomy", "nodes": [{"id": "r", "label": "R"}, {"id": "x", "label": "X", "parent": "y"},
                                         {"id": "y", "label": "Y", "parent": "x"}]}
    with pytest.raises(PaperFigError, match="cycle"):
        S.load(_spec(tmp_path, cyc))
    with pytest.raises(PaperFigError, match="integer year"):
        S.load(_spec(tmp_path, {"kind": "timeline", "nodes": [{"id": "a", "label": "A", "year": "2023"}]}))
    with pytest.raises(PaperFigError, match="kind"):
        S.load(_spec(tmp_path, {"kind": "mindmap", "nodes": [{"id": "a", "label": "A"}]}))


def test_bib_parsing_handles_braces_quotes_and_bare_years():
    b = S.parse_bib(BIB)
    assert b["yao2023react"]["year"] == 2023 and b["shinn2023reflexion"]["year"] == 2023 and b["wei2022cot"]["year"] == 2022
    assert "ReAct" in b["yao2023react"]["title"]


def test_evidence_checks_names_categories_years_and_links(tmp_path):
    (tmp_path / "d.txt").write_text(DRAFT)
    (tmp_path / "r.bib").write_text(BIB)
    spec = {"kind": "timeline", "nodes": [
        {"id": "cot", "label": "Chain-of-Thought", "year": 2022, "cite": "wei2022cot"},
        {"id": "react", "label": "ReAct", "year": 2022, "cite": "yao2023react"},  # .bib says 2023
        {"id": "x", "label": "Ghost", "year": 2023, "cite": "nobody2023"},
        {"id": "y", "label": "Unwritten", "year": 2023}],
        "links": [{"from": "react", "to": "cot", "quote": "Reflexion builds on ReAct"},
                  {"from": "cot", "to": "x"}]}
    found = S.evidence(spec, tmp_path / "d.txt", tmp_path / "r.bib")
    codes = [(s, c) for s, c, _ in found]
    assert ("error", "survey-year") in codes and ("error", "survey-cite") in codes
    assert ("warn", "survey-label") in codes  # 'Unwritten': not in the draft, no citation
    assert sum(1 for s, c in codes if c == "survey-link") == 1  # the link without a quote
    tax = _tax(label="Made-up branch")
    found = S.evidence(tax, tmp_path / "d.txt")
    cats = [m for s, c, m in found if c == "survey-category"]
    assert len(cats) == 1 and "Made-up branch" in cats[0]  # Planning, Tool use, API calling are named in the draft


def test_taxonomy_layout_has_no_overlaps_and_lists_leaf_methods(tmp_path):
    sp = S.scene(_tax(9), tmp_path / "t")
    sc = json.loads(sp.read_text())
    assert _overlaps(sc["elements"]) == []
    lists = [e for e in sc["elements"] if e["id"].endswith("_list")]
    assert len(lists) == 2 and "Method 1" in lists[0]["text"] + lists[1]["text"]
    W = 7.0 * 72 / S.K
    assert all(e["box"][0] + e["box"][2] <= W + 0.5 for e in sc["elements"])
    assert len(sc["edges"]) == 2 + 2 + 2  # root → 2 branches, branch → sub, sub → list


def test_taxonomy_too_deep_for_the_width_fails_loudly(tmp_path):
    long = "a category name long enough to need a whole column of its own " * 2
    nodes = [{"id": "r", "label": long}]
    for i in range(6):
        nodes.append({"id": f"c{i}", "label": long, "parent": "r" if i == 0 else f"c{i - 1}"})
    nodes.append({"id": "m", "label": "Method", "parent": "c5"})
    with pytest.raises(PaperFigError, match="levels deep"):
        S.scene({"kind": "taxonomy", "nodes": nodes}, tmp_path / "deep", print_width_in=3.3)


def test_unspaced_labels_wrap(tmp_path):
    spec = _tax(2, label="基于单一路径推理的规划方法与其在复杂任务中的应用研究综述类别")
    sc = json.loads(S.scene(spec, tmp_path / "zh", print_width_in=3.3).read_text())
    single = next(e for e in sc["elements"] if e["id"] == "single")
    assert "<br>" in single["text"] and _overlaps(sc["elements"]) == []


@pytest.mark.parametrize("years", [(2023, 2023), (1990, 2024), (1925, 2025)])
def test_timeline_rows_never_overlap_and_ticks_fit(tmp_path, years):
    nodes = [{"id": f"n{i}", "label": f"Method number {i}", "year": years[0] + (i % (years[1] - years[0] + 1)),
              "category": ("Reasoning", "Tools", "Memory")[i % 3]} for i in range(40)]
    nodes += [{"id": f"same{i}", "label": f"Same-year {i}", "year": years[1], "month": 6, "category": "Tools"}
              for i in range(20)]  # twenty in one month of one lane
    sc = json.loads(S.scene({"kind": "timeline", "nodes": nodes}, tmp_path / f"tl{years[0]}").read_text())
    assert _overlaps(sc["elements"]) == []
    ticks = sorted(e["box"] for e in sc["elements"] if e["id"].startswith("year_"))
    assert ticks and all(a[0] + a[2] <= b[0] + 0.5 for a, b in zip(ticks, ticks[1:]))  # labels side by side
    lanes = [e for e in sc["elements"] if e["kind"] == "lane"]
    assert len(lanes) == 3 and all(e.get("positions") == "data" for e in lanes)


def test_a_single_node_timeline_builds(tmp_path):
    sc = json.loads(S.scene({"kind": "timeline", "nodes": [{"id": "a", "label": "Only", "year": 2024}]},
                            tmp_path / "one").read_text())
    assert any(e["id"] == "a" for e in sc["elements"])


def test_build_runs_the_rebuild_checks_with_the_evidence(tmp_path):
    (tmp_path / "d.txt").write_text(DRAFT)
    sp = _spec(tmp_path, _tax(4))
    res = S.build(sp, tmp_path / "out", 7.0, text=tmp_path / "d.txt", formats=())
    lint = json.loads((tmp_path / "out" / "fig.lint.json").read_text())
    assert res["ok"], [f for f in lint["findings"] if f["severity"] == "error"]
    assert (tmp_path / "out" / "fig.drawio").is_file() and res["min_text_pt"] >= 7.0


def test_the_cli_checks_and_builds(tmp_path):
    import subprocess
    import sys
    (tmp_path / "d.txt").write_text(DRAFT)
    sp = _spec(tmp_path, _tax(4))
    r = subprocess.run([sys.executable, "-m", "paperfig", "survey", "check", str(sp), "--text", str(tmp_path / "d.txt")],
                       capture_output=True, text=True)
    assert r.returncode == 0 and "ok:" in r.stdout, r.stdout + r.stderr
    r = subprocess.run([sys.executable, "-m", "paperfig", "survey", "build", str(sp), "--out", str(tmp_path / "o"),
                        "--text", str(tmp_path / "d.txt")], capture_output=True, text=True)
    assert r.returncode == 0 and "built" in r.stdout, r.stdout + r.stderr
