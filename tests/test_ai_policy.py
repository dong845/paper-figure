"""AI-image policies (2026-12-22): the skill drafts figures with an image model, and publishers have rules about that. Each
rule kept here is a quoted sentence with its page and the day it was read; a page nobody read says so."""
import json
import re

import pytest
from PIL import Image

from paperfig import policy as P
from paperfig import rebuild as RB
from paperfig import run
from paperfig.errors import PaperFigError
from paperfig.pipeline import KB_DIR


def _scene(tmp_path, venue, **pic):
    Image.effect_noise((1000, 400), 60).convert("RGB").save(tmp_path / "r.png")
    Image.effect_noise((200, 200), 60).convert("RGB").save(tmp_path / "real.png")
    s = {"render": "r.png", "venue": venue, "width": "double", "elements": [
        {"id": "a", "kind": "picture", "box": [60, 150, 100, 100], "depicts": "data", **pic},
        {"id": "b", "kind": "box", "box": [620, 150, 300, 100], "text": "Our method", "fill": "#fde68a", "stroke": "#b45309"}],
        "edges": [{"from": "a", "to": "b"}]}
    (tmp_path / "scene.json").write_text(json.dumps(s))
    return tmp_path / "scene.json"


def _run(tmp_path, **over):
    (tmp_path / "p.pdf").write_bytes(b"%PDF-1.4")
    a = {"mode": "auto", "figure_type": "overview", "venue": "cvpr", "draft": str(tmp_path / "p.pdf"), "path": "render", **over}
    return run.init(tmp_path / "run", a.pop("mode"), a.pop("figure_type"), **a)


def test_every_rule_is_quoted_with_its_page_and_date_and_every_venue_has_an_entry():
    data = json.loads((KB_DIR / "ai_policy.json").read_text())
    for name, p in data["policies"].items():
        assert p["figure"] in P.STATUS and p["pictures"] in P.STATUS, name
        if p["figure"] == "unread" and p["pictures"] == "unread":
            assert p["note"], name
        else:
            assert p["quotes"] and p["source"].startswith("https://") and re.fullmatch(r"\d{4}-\d\d-\d\d", p["read"]), name
        assert p["figure"] not in ("disclose",) or p["where"], name
    venues = json.loads((KB_DIR / "formats.json").read_text())["venues"]
    assert set(venues) <= set(data["venues"]) and set(data["venues"].values()) <= set(data["policies"])


def test_an_unread_or_unknown_policy_is_said_not_guessed():
    for figure in ({"venue": "iccv"}, {"venue": "some-workshop"}, {}):
        text = " ".join(P.notice(figure))
        assert "read the venue's own page" in text and "allowed" not in text.lower()


def test_a_publisher_that_bans_ai_tools_for_graphical_abstracts_stops_the_run(tmp_path):
    with pytest.raises(PaperFigError, match="must not be used to create graphical abstracts"):
        _run(tmp_path, figure_type="graphical-abstract", ga="elsevier", venue=None)
    d = _run(tmp_path, figure_type="graphical-abstract", ga="elsevier", venue=None,
             ai_permission="editor's e-mail of 2027-01-05 allows it with a caption note")
    assert "2027-01-05" in json.loads((d / "run.json").read_text())["figure"]["ai_permission"]


def test_generated_pictures_block_a_venue_that_does_not_publish_them(tmp_path):
    def codes(venue, **pic):
        return {(s, c) for s, c, _ in RB.check_scene(json.loads(_scene(tmp_path, venue, **pic).read_text()))}
    assert ("error", "ai-picture") in codes("nature", illustrative=True)
    assert ("error", "ai-picture") not in codes("nature", src="real.png")  # a real picture is fine
    assert ("error", "ai-picture") not in codes("cvpr", illustrative=True)  # allowed there with a disclosure


def test_delivery_writes_the_disclosure_into_the_report_and_the_latex(tmp_path):
    d = _run(tmp_path)
    Image.new("RGB", (40, 40)).save(tmp_path / "x.png")
    sc = {"render": str(tmp_path / "x.png"), "width": "double", "elements": [{"id": "mri", "kind": "picture", "illustrative": True, "depicts": "data"},
                                          {"id": "real", "kind": "picture", "src": str(tmp_path / "x.png"), "depicts": "data"}]}
    text = P.section(json.loads((d / "run.json").read_text()), sc)
    assert text.startswith("## AI use") and "LLM Usage Statement" in text and "mri" in text and "real" not in text.split("mri")[1]
    assert "image" in text and "redrawn" in text
    (d / "report.md").write_text("## Figure\nx\n\n## Caption draft\nOverview.\n")
    b = d / "build" / "r1"
    b.mkdir(parents=True)
    for n in run.DELIVER_FILES:
        (b / n).write_bytes(b"x")
    (b / "fig.scene.json").write_text(json.dumps(sc))
    rec = json.loads((d / "run.json").read_text())
    rec["rounds"] = [{"n": 1, "lint": {"ok": True, "error": 0}, "lint_file": str(b / "fig.lint.json")}]
    (d / "run.json").write_text(json.dumps(rec))
    run.deliver(d, tmp_path / "out")
    run.deliver(d, tmp_path / "out")  # a second delivery replaces the section, it does not add another
    rep = (tmp_path / "out" / "report.md").read_text()
    assert rep.count("## AI use") == 1 and "Overview." in rep
    tex = (tmp_path / "out" / "figure.tex").read_text()
    assert "% AI use" in tex and "LLM Usage Statement" in tex
    assert all(line.startswith("%") for line in tex.split("\\begin{figure")[0].splitlines())


def test_the_survey_path_uses_no_image_model_and_its_statement_says_so(tmp_path):
    d = _run(tmp_path, figure_type="taxonomy")
    text = P.section(json.loads((d / "run.json").read_text()), {})
    assert "no image-generation model" in text


def test_a_schematic_computed_by_a_script_is_not_called_ai_generated():
    """A blind run's spectrograms were computed from a synthetic signal; the statement to adapt said "AI-generated"."""
    from paperfig import policy
    scene = {"elements": [{"id": "spec", "kind": "picture", "depicts": "data", "src": "spec.png", "illustrative": "computed"},
                          {"id": "photo", "kind": "picture", "depicts": "data", "src": "photo.png", "illustrative": True},
                          {"id": "crop", "kind": "picture", "depicts": "data", "illustrative": "computed"}]}  # cut from the render all the same
    assert policy.generated_pictures(scene) == ["photo", "crop"]
