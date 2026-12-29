"""What the figure must teach is written by someone who has read only the paper (2026-12-25). Every gate checked the figure
against the run's own analysis, so what the run never thought of passed them all, and the authors' figure was the first
independent opinion. A fix could also take the point out with the mistake: a figure whose claim was speed drew the times
of another benchmark, the review said so, and the fix build deleted the times."""
import json

import pytest

from paperfig import must_show as B
from paperfig import run
from paperfig.errors import PaperFigError

TEXT = ("The planner keeps eight near slots and three far slots. Only the near slots reach the controller. Half of the training samples "
        "use one shared noise level. The synchronous mode takes 92.5 ms and the asynchronous mode 73.1 ms per decision. The cached plan is "
        "shifted by one frame and refined in one step.")


def _item(i, kind, quote, need="essential"):
    return {"id": i, "text": f"what {i} says", "need": need, "kind": kind, "quote": quote}


MUST = {"claim": "One cached plan, refined by one step per decision, makes planning fast.",
         "items": [_item("m1", "mechanism", "The cached plan is shifted by one frame and refined in one step"),
                   _item("m2", "hand-over", "Only the near slots reach the controller"),
                   _item("m3", "number", "The synchronous mode takes 92.5 ms and the asynchronous mode 73.1 ms"),
                   _item("m4", "condition", "Half of the training samples use one shared noise level"),
                   _item("m5", "count", "eight near slots and three far slots", need="useful")],
         "forms": [{"form": "axis", "why": "slot choice and noise both read from the place in time"},
                   {"form": "loop", "why": "the plan is written back at every decision"}],
         "ask": [{"id": "q1", "text": "one real episode: frames at every slot"}]}
SCENE = {"render": "r.png", "lead": ["p", "plan", "ctl"], "elements": [
    {"id": "p", "kind": "panel", "box": [0, 0, 900, 400], "text": "One step per decision"},
    {"id": "plan", "kind": "box", "box": [20, 60, 200, 40], "in": "p", "text": "Plan"},
    {"id": "ctl", "kind": "box", "box": [300, 60, 200, 40], "in": "p", "text": "Controller"},
    {"id": "t_sync", "kind": "text", "box": [20, 200, 200, 24], "in": "p", "text": "every decision: <b>92.5 ms</b>"},
    {"id": "noise", "kind": "text", "box": [20, 240, 200, 24], "in": "p", "text": "one level (half of the samples)"}],
    "edges": [{"from": "plan", "to": "ctl", "label": "near slots"}]}
ANSWERS = {"m1": {"in": ["plan"]}, "m2": {"in": ["ctl"], "words": "near slots"}, "m3": {"in": ["t_sync"], "words": "92.5 ms"},
           "m4": {"in": ["noise"], "words": "half of the samples"}, "m5": {"left": "caption"}, "q1": "auto: nobody to ask; stand-ins, listed under Placeholders"}


def _run(tmp_path, must=MUST, answers=ANSWERS, **kw):
    (tmp_path / "p.pdf").write_bytes(b"%PDF-1.4")
    d = run.init(tmp_path / "r", mode="auto", figure_type="overview", venue="cvpr", draft=str(tmp_path / "p.pdf"), path="render", **kw)
    (d / "inputs" / "method.txt").write_text(TEXT)
    if must is not None:
        (d / "must_show.json").write_text(json.dumps(must))
    if answers is not None:
        (d / "must_show.answers.json").write_text(json.dumps(answers))
    return d


def _build(d, n, scene):
    b = d / "build" / f"r{n}"
    b.mkdir(parents=True)
    (b / "fig.scene.json").write_text(json.dumps(scene))
    (b / "fig.lint.json").write_text(json.dumps({"ok": True, "counts": {"error": 0}}))
    return b / "fig.lint.json"


def _without(scene, **text):
    return dict(scene, elements=[dict(e, text=text.get(e["id"], e["text"])) for e in scene["elements"]])


def test_a_brief_is_short_sourced_and_names_two_forms():
    assert B.faults(MUST, TEXT) == []
    bad = json.loads(json.dumps(MUST))
    bad["items"][0]["quote"] = "the plan is refined in ten steps"
    bad["items"][2]["quote"] = "The cached plan is shifted by one frame"  # a number whose quote has none
    bad["forms"][1]["form"] = "axis"
    probs = "\n".join(B.faults(bad, TEXT))
    assert "m1" in probs and "not found" in probs and "m3" in probs and "two different forms" in probs
    many = dict(MUST, items=[_item(f"x{k}", "mechanism", "Only the near slots reach the controller") for k in range(12)])
    assert any("essential" in p for p in B.faults(many, TEXT))  # everything essential is nothing essential
    assert any("one of" in p for p in B.faults(dict(MUST, forms=[{"form": "poster", "why": "x"}, MUST["forms"][0]]), TEXT))


def test_every_essential_is_drawn_or_left_out_with_a_reason():
    assert B.open_points(MUST, ANSWERS, SCENE) == []
    assert any(p.startswith("m1:") for p in B.open_points(MUST, {k: v for k, v in ANSWERS.items() if k != "m1"}, SCENE))
    assert B.open_points(MUST, dict(ANSWERS, m1={"left": "the caption's last sentence says it; no room at 3.3 in"}), SCENE) == []
    assert any("why" in p for p in B.open_points(MUST, dict(ANSWERS, m1={"left": "no"}), SCENE))
    assert any("words" in p for p in B.open_points(MUST, dict(ANSWERS, m3={"in": ["t_sync"]}), SCENE))  # a number is read, not implied


def test_a_useful_point_does_not_leave_in_silence():
    # one of the two points four blind figures lacked (2026-12-25) was on the list as `useful`: nobody drew it and nothing said so
    p = B.open_points(MUST, {k: v for k, v in ANSWERS.items() if k != "m5"}, SCENE)
    assert len(p) == 1 and p[0].startswith("m5:") and "useful" in p[0] and "left" in p[0]
    assert "m5" in B.table(MUST, ANSWERS) and "caption" in B.table(MUST, ANSWERS)


def test_words_that_stand_in_two_labels_are_told_apart_from_words_that_left():
    split = dict(ANSWERS, m3={"in": ["p"], "words": "92.5 ms (half of the samples)"})
    p = B.open_points(MUST, split, SCENE)
    assert len(p) == 1 and "one label" in p[0] and "no longer" not in p[0]


def test_a_fix_that_takes_the_point_out_with_the_mistake_is_seen():
    gone = _without(SCENE, t_sync="every decision")
    assert any(p.startswith("m3:") and "92.5 ms" in p for p in B.open_points(MUST, ANSWERS, gone))
    less = dict(SCENE, elements=[e for e in SCENE["elements"] if e["id"] != "plan"])
    assert any(p.startswith("m1:") and "plan" in p for p in B.open_points(MUST, ANSWERS, less))
    # the label may be written with sub- and superscripts, on a line, or on a part inside the one named
    assert B.open_points(MUST, dict(ANSWERS, m3={"in": ["p"], "words": "92.5 ms"}), SCENE) == []


def test_the_design_waits_for_the_brief_and_its_questions(tmp_path):
    d = _run(tmp_path, must=None)
    with pytest.raises(PaperFigError, match="must_show"):
        run.decide(d, "references", "cards 1, 2", "auto", "closest")
    (d / "must_show.json").write_text(json.dumps(MUST))
    (d / "must_show.answers.json").write_text("{}")
    with pytest.raises(PaperFigError, match="q1"):
        run.decide(d, "references", "cards 1, 2", "auto", "closest")
    (d / "must_show.answers.json").write_text(json.dumps({"q1": "auto: nobody to ask"}))  # what is drawn is not decided yet
    run.decide(d, "references", "cards 1, 2", "auto", "closest")


def _critic(d, n, **over):
    c = {"viewed_png": True, "scores": {}, "issues": [], "first_look": {"lands_on": "the plan", "worst": ["small type", "no focal point"]},
         "glance": {"told": "a cached plan is refined once per decision", "read": "yes"},
         "must_show": [{"id": f"m{k}", "read": "yes", "where": "x"} for k in (1, 2, 3, 4)], **over}
    (d / "critic" / f"r{n}.json").write_text(json.dumps(c))
    return d / "critic" / f"r{n}.json"


def test_a_round_needs_a_review_of_what_the_reader_learns(tmp_path):
    d = _run(tmp_path)
    lint = _build(d, 1, SCENE)
    with pytest.raises(PaperFigError, match="m4"):
        run.record_round(d, 1, lint, _critic(d, 1, must_show=[{"id": f"m{k}", "read": "yes", "where": "x"} for k in (1, 2, 3)]))
    unread = [{"id": f"m{k}", "read": "no" if k == 2 else "yes", "where": "x"} for k in (1, 2, 3, 4)]
    with pytest.raises(PaperFigError, match="m2"):  # not read from the picture, and no issue says so
        run.record_round(d, 1, lint, _critic(d, 1, must_show=unread))
    with pytest.raises(PaperFigError, match="first_look"):
        run.record_round(d, 1, lint, _critic(d, 1, first_look=None))
    run.record_round(d, 1, lint, _critic(d, 1, must_show=unread, issues=[{"id": "i1", "severity": "high", "must_show": "m2"}]))
    with pytest.raises(PaperFigError, match="92.5 ms"):  # the fix build deleted the number with the mistake
        run.record_round(d, 2, _build(d, 2, _without(SCENE, t_sync="every decision")), None, "applied: i1", critic_of=1)
    run.record_round(d, 3 - 1, _build(d, 3, SCENE), None, "applied: i1", critic_of=1)
    assert not any("must_show" in p for p in run.check(d))


def test_a_fix_build_pays_for_what_it_adds(tmp_path):
    """Four blind runs of 2026-12-25: every review listed what the figure could lose, nobody was asked to take it out, and every
    fix build came back with more text than the build it fixed."""
    d = _run(tmp_path)

    def build(n, lines, **scene):
        f = _build(d, n, dict(SCENE, **scene))
        f.write_text(json.dumps({"ok": True, "counts": {"error": 0}, "stats": {"text_lines": lines, "published_lines": 31}}))
        return f
    run.record_round(d, 1, build(1, 49), _critic(d, 1, remove=["the step digits", "one of the two “512-d”"]))
    with pytest.raises(PaperFigError, match="(?s)50 text lines.*49.*the step digits"):
        run.record_round(d, 2, build(2, 50), None, "applied: none", critic_of=1)
    rec = json.loads((d / "run.json").read_text())
    assert len(rec["rounds"]) == 1
    run.record_round(d, 2, build(3, 49), None, "applied: none", critic_of=1)


@pytest.mark.parametrize("before,after,scene", [(20, 28, {}), (49, 60, {"dense": "the user asked for every step"})])
def test_a_fix_build_may_grow_up_to_the_fields_median_or_when_the_user_asked(tmp_path, before, after, scene):
    d = _run(tmp_path)
    for n, lines in ((1, before), (2, after)):
        f = _build(d, n, dict(SCENE, **scene))
        f.write_text(json.dumps({"ok": True, "counts": {"error": 0}, "stats": {"text_lines": lines, "published_lines": 31}}))
        run.record_round(d, n, f, _critic(d, 1) if n == 1 else None, "applied: none", critic_of=None if n == 1 else 1)


def test_only_runs_that_ask_for_a_brief_need_one(tmp_path):
    assert B.applies({"must_show": True, "path": "render", "tier": "full", "inputs": {"draft": "x"}})
    assert not B.applies({"path": "render", "tier": "full", "inputs": {"draft": "x"}})  # a run from before
    assert not B.applies({"must_show": True, "path": "render", "tier": "fast", "inputs": {"draft": "x"}})
    assert not B.applies({"must_show": True, "path": "render", "tier": "full", "inputs": {"code": "x"}})  # nothing to read but code
    d = _run(tmp_path, must=None, tier="fast")
    assert not any("must_show" in p for p in run.check(d))


def test_the_brief_is_checked_alone_before_anyone_has_answered(tmp_path, capsys):
    from paperfig.__main__ import main
    d = _run(tmp_path, answers=None)
    assert main(["must-show", str(d)]) == 0  # the agent that wrote it cannot answer it: three of four took the FAIL for its own
    assert "no answers yet" in capsys.readouterr().out
    (d / "must_show.json").write_text(json.dumps(dict(MUST, forms=[])))
    assert main(["must-show", str(d)]) == 1


def test_the_brief_command_says_where_each_point_is_drawn(tmp_path, capsys):
    from paperfig.__main__ import main
    d = _run(tmp_path)
    assert main(["must-show", str(d)]) == 0  # nothing is built yet: the brief itself, its questions
    (d / "scene.json").write_text(json.dumps(SCENE))
    assert main(["must-show", str(d)]) == 0
    out = capsys.readouterr().out
    assert "m3" in out and "t_sync" in out and "ok" in out
    (d / "scene.json").write_text(json.dumps(_without(SCENE, noise="one level")))
    assert main(["must-show", str(d)]) == 1
    assert "half of the samples" in capsys.readouterr().out


# ---- the form follows the paper: three renders in three forms, the brief's two among them ----

def _items(*forms):
    return [{"slide": k + 1, "filename": f"concept-{c}.png", "form": f, "style_ref": 1,
             "prompt": f"COMPOSITION: arrangement {c}.\n\n" + ("DETAIL PANELS: a → \"b\" → c.\n\n" if f == "two-level" else "")
             + "wide (aspect about 2.4 : 1), the smallest text at least 1/70 of the image width tall\n\nSTYLE: #111111 #222222"}
            for k, (c, f) in enumerate(zip("abc", forms))]


def test_the_renders_take_three_forms_and_the_briefs_two_are_among_them(tmp_path):
    from paperfig.rebuild import check_concepts
    d = _run(tmp_path)
    (d / "concepts").mkdir()
    m = d / "concepts" / "manifest.json"
    probs = lambda *f: (m.write_text(json.dumps(_items(*f))), "\n".join(check_concepts(m)))[1]  # noqa: E731
    assert probs("axis", "loop", "two-level") == ""
    assert "loop" in probs("axis", "one-plane", "two-level")  # the brief's second form was not tried
    assert "same form" in probs("axis", "loop", "loop")
    assert "form" in probs("axis", "loop", None)
    (d / "must_show.json").unlink()  # the fast tier, and runs from before: no brief, no such rule
    assert probs(None, None, None) == ""


def test_the_concept_review_says_what_each_render_teaches(tmp_path):
    from PIL import Image
    d = _run(tmp_path)
    (d / "concepts").mkdir()
    for k, c in enumerate("abc"):
        Image.new("RGB", (30, 20), (k, 0, 0)).save(d / "concepts" / f"concept-{c}.png")
    (d / "concepts" / "manifest.json").write_text(json.dumps(_items("axis", "loop", "two-level")))
    one = {"scores": {"contribution": 4, "clarity": 4, "craft": 4}, "changes": [],
           "first_look": {"lands_on": "the plan", "worst": ["a", "b"]}, "must_show": {f"m{k}": "yes" for k in (1, 2, 3, 4)}}
    rev = {"renders": {c: json.loads(json.dumps(one)) for c in "abc"}, "ranking": ["a", "b", "c"]}
    probs = lambda: (  # noqa: E731
        (d / "concepts" / "review.json").write_text(json.dumps(rev)), [p for p in run.check(d) if "review.json" in p])[1]
    assert probs() == []
    del rev["renders"]["b"]["must_show"]["m3"]
    del rev["renders"]["c"]["first_look"]
    assert any("'b'" in p and "m3" in p for p in probs()) and any("'c'" in p and "first_look" in p for p in probs())


def test_published_arrangements_are_listed_form_by_form(tmp_path, capsys):
    from paperfig import kb
    from paperfig.__main__ import main
    assert set(kb.FORM_CARDS) == set(B.FORMS)  # a form nobody has published an example of could not be drawn after one
    for form in B.FORMS:
        hits = kb.arrangements(form=form, n=3)
        assert len(hits) == 3, form
    assert all(h["arrangement"]["partition"] == "single" for h in kb.arrangements(form="one-plane", n=20))
    assert all(h["core_relation"] == "sequence" for h in kb.arrangements(form="axis", n=20))
    out = tmp_path / "a.json"
    assert main(["kb", "arrangements", "--relation", "iteration", "--form", "axis", "--form", "loop", "--n", "2", "--out", str(out)]) == 0
    assert [h["form"] for h in json.loads(out.read_text())["hits"]] == ["axis", "axis", "loop", "loop"]
    assert "axis:" in capsys.readouterr().out


def test_a_round_says_what_a_glance_told(tmp_path):
    """Without its small type the figure still says what the method is about: the reviewer tells it before reading anything else."""
    d = _run(tmp_path)
    with pytest.raises(PaperFigError, match="`lead`"):
        run.record_round(d, 1, _build(d, 1, dict(SCENE, lead=[])), _critic(d, 1))
    lint = _build(d, 2, SCENE)
    with pytest.raises(PaperFigError, match="`glance`"):
        run.record_round(d, 1, lint, _critic(d, 1, glance=None))
    with pytest.raises(PaperFigError, match="no issue"):
        run.record_round(d, 1, lint, _critic(d, 1, glance={"told": "boxes in a row", "read": "no"}))
    run.record_round(d, 1, lint, _critic(d, 1, glance={"told": "a plan is refined at every step", "read": "yes"}))
