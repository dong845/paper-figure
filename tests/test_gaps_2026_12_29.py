"""The weak points the check of 2026-12-29 left: a long line nobody replaced, invented data pictures, a name lost in a merge, reading cost."""
import json
import re
from pathlib import Path

import pytest
from PIL import Image

from paperfig import color, openpics, rules, run
from paperfig.__main__ import main
from paperfig.errors import PaperFigError
from paperfig.rebuild import Rebuild, _name_problems
from paperfig.tags import tag_line

ROOT = Path(__file__).resolve().parents[1]


def scene(tmp_path, elements, edges, **more):
    Image.new("RGB", (1200, 500), "white").save(tmp_path / "r.png")
    f = tmp_path / "scene.json"
    f.write_text(json.dumps({"render": "r.png", "print_width_in": 7, "elements": elements, "edges": edges, **more}))
    return f


def warns(f, out):
    Rebuild(f).build(out, formats=())
    return {x["code"] for x in json.loads((out / "fig.lint.json").read_text())["findings"] if x["severity"] != "info"}


def crossed():
    els = [{"id": "top", "kind": "box", "box": [540, 10, 120, 40], "text": "Clip"}, {"id": "low", "kind": "box", "box": [540, 440, 120, 40], "text": "Windows"}]
    edges = [{"from": "top", "to": "low", "line": "dash"}]
    for k in range(3):
        els += [{"id": f"l{k}", "kind": "box", "box": [60, 90 + 110 * k, 160, 60], "text": f"In {k}"}, {"id": f"r{k}", "kind": "box", "box": [980, 90 + 110 * k, 160, 60], "text": f"Out {k}"}]
        edges.append({"from": f"l{k}", "to": f"r{k}"})
    return els, edges


def test_a_crossing_line_becomes_two_tags_in_free_places(tmp_path):
    f = scene(tmp_path, *crossed())
    before = warns(f, tmp_path / "a")
    assert "line-crossings" in before
    done = tag_line(f, "e0", "Clip")
    s = json.loads(f.read_text())
    a, b = (next(e for e in s["elements"] if e["id"] == t) for t in done["tags"])
    assert a["joins"] == b["id"] and b["joins"] == a["id"] and a["text"] == b["text"] == "Clip"
    assert [(e["from"], e["to"], e.get("line")) for e in s["edges"][:2]] == [("top", a["id"], "dash"), (b["id"], "low", "dash")]
    after = warns(f, tmp_path / "b")
    assert "line-crossings" not in after and after - before <= {"legend-missing"}  # nothing too near, no text shrunk, no line at a corner


def test_a_tag_in_a_panel_stays_in_it_and_a_full_place_is_named(tmp_path):
    els, edges = crossed()
    panel = {"id": "p", "kind": "panel", "box": [400, 340, 400, 150], "text": "Stream", "band": 0}
    f = scene(tmp_path, [*[dict(e, **({"in": "p"} if e["id"] == "low" else {})) for e in els if e["id"] not in ("l2", "r2")], panel], edges[:3])
    done = tag_line(f, "e0", "Clip")
    tag = next(e for e in json.loads(f.read_text())["elements"] if e["id"] == done["tags"][1])
    assert tag["in"] == "p" and 400 <= tag["box"][0] and tag["box"][0] + tag["box"][2] <= 800
    wall = [{"id": f"w{i}", "kind": "box", "box": b, "text": "x"} for i, b in enumerate(([380, 380, 150, 110], [670, 380, 150, 110], [540, 370, 120, 60]))]
    g = scene(tmp_path, [*els[:2], *wall], edges[:1])
    before = g.read_text()
    with pytest.raises(PaperFigError, match=r"beside 'low' the nearest is .* 'w\d' \(\d+ px in the way\)"):
        tag_line(g, "e0", "Clip")
    assert g.read_text() == before  # nothing half done
    with pytest.raises(PaperFigError, match="give --name"):
        tag_line(g, "e0")
    with pytest.raises(PaperFigError, match="no line 'e9'"):
        tag_line(g, "e9", "Clip")


def test_the_skill_and_the_code_name_the_same_warnings_as_never_kept():
    said = re.search(r"Look as a designer \((.*?)warnings are", (ROOT / "SKILL.md").read_text(encoding="utf-8"), re.S).group(1)
    assert set(re.findall(r"`([\w-]+)`", said)) == rules.NEVER_KEPT


def _run(tmp_path, code, **last):
    build = tmp_path / "build" / "r2"
    build.mkdir(parents=True)
    (build / "fig.lint.json").write_text(json.dumps({"findings": [{"severity": "warn", "code": code, "message": "m"}, {"severity": "info", "code": "void", "message": "m"}]}))
    return {"path": "render", "rounds": [{"n": 2, "lint_file": str(build / "fig.lint.json"), **last}]}


def test_a_warning_that_is_never_kept_stops_the_delivery(tmp_path):
    rec = _run(tmp_path, "line-crossings")
    assert len(run._kept(rec)) == 1 and "line-crossings" in run._kept(rec)[0]
    (tmp_path / "run.json").write_text(json.dumps({"inputs": {}, "decisions": [], **rec}))
    with pytest.raises(PaperFigError, match="line-crossings"):
        run.deliver(tmp_path, tmp_path / "out")
    assert not (tmp_path / "out").exists()
    assert run._kept({**rec, "rounds": [{**rec["rounds"][0], "by_user": True}]}) == []  # the user's own wish


def test_an_ordinary_warning_does_not_stop_it(tmp_path):
    assert run._kept(_run(tmp_path, "density")) == []


def test_the_short_name_of_a_merged_new_part_must_be_in_the_figure(tmp_path):
    a = tmp_path / "a.json"
    a.write_text(json.dumps({"components": [{"id": "tgm", "role": "proposed", "name": "Temporal Gradient Magnitude", "abbrev": "TGM"},
                                            {"id": "ema", "role": "reused", "name": "Moving Average", "abbrev": "EMA"}, {"id": "z", "role": "proposed", "name": "Z"}]}))
    s = {"elements": [{"id": "z", "kind": "curve"}, {"id": "t", "kind": "text", "text": "motion z-score"}],
         "facts": {"drawn_as": [{"ids": ["tgm", "ema"], "into": ["z"]}]}}
    assert [(c, "'tgm'" in m, "TGM" in m) for _, c, m in _name_problems(s, a)] == [("name-lost", True, True)]
    for text in ("motion (<b>TGM</b>) z-score", "Temporal gradient<br>magnitude"):
        s["elements"][1]["text"] = text
        assert _name_problems(s, a) == []
    s["elements"][1]["text"] = "ATGMX"
    assert _name_problems(s, a)  # inside another word it is not the name


PAGE = {"title": "File:Cars on a road.webm", "index": 1, "imageinfo": [{"thumburl": "u", "mime": "video/webm", "width": 1280, "height": 720, "duration": 40.0, "descriptionurl": "https://x/y",
        "extmetadata": {"LicenseShortName": {"value": "CC BY-SA 4.0"}, "Artist": {"value": "<a href='z'>A. Person</a>"}}}]}


def _page(**meta):
    p = json.loads(json.dumps(PAGE))
    p["imageinfo"][0]["extmetadata"].update({k: {"value": v} for k, v in meta.items()})
    return p


def test_only_pictures_anyone_may_print_are_offered_the_freest_first(monkeypatch):
    pages = [PAGE, _page(LicenseShortName="CC BY-NC 4.0"), _page(LicenseShortName="GFDL"), _page(LicenseShortName="CC0"), _page(LicenseShortName="CC BY 3.0")]
    asked = []
    monkeypatch.setattr(openpics, "_api", lambda **q: asked.append(q) or {"query": {"pages": pages}})
    got = openpics.search("cars on a road", video=True)
    assert [c["licence"] for c in got] == ["CC0", "CC BY 3.0", "CC BY-SA 4.0"] and got[2]["author"] == "A. Person"
    assert asked[0]["gsrsearch"] == "cars on a road filetype:video"
    assert openpics.credit(got[2]) == "Cars on a road, A. Person, Wikimedia Commons, CC BY-SA 4.0"


def test_the_busy_search_service_is_asked_again(monkeypatch):
    from paperfig import refs
    busy = b'{"error": {"code": "cirrussearch-too-busy-error", "info": "busy"}}'
    answers = [busy, b'{"query": {}}', busy, busy]
    waits = []
    monkeypatch.setattr(refs, "_get_retry", lambda url, **k: answers.pop(0))
    monkeypatch.setattr(refs, "_sleep", waits.append)
    assert openpics._api(list="search") == {"query": {}} and len(waits) == 1
    with pytest.raises(openpics.Busy):
        openpics._api(list="search")
    monkeypatch.setattr(refs, "_get_retry", lambda url, **k: b'{"error": {"code": "bad", "info": "no such thing"}}')
    with pytest.raises(PaperFigError, match="no such thing"):
        openpics._api(list="search")


def test_the_skills_own_set_of_member_colours_passes_the_check(tmp_path):
    pairs = re.findall(r"`(#[0-9a-f]{6})`/\s*`(#[0-9a-f]{6})`", (ROOT / "SKILL.md").read_text(encoding="utf-8"))
    assert len(pairs) == 5
    boxes = [{"id": f"b{i}", "kind": "solid", "box": [40 + 180 * i, 100, 140, 200], "fill": f, "stroke": o} for i, (f, o) in enumerate(pairs)]
    assert "cvd-confusable" not in warns(scene(tmp_path, boxes, []), tmp_path / "a")


def test_a_search_that_is_turned_away_goes_by_category_and_the_other_catalogue(monkeypatch):
    from paperfig import refs

    def api(**q):
        if q.get("generator") == "search":
            raise openpics.Busy("busy")
        return {"query": {"pages": [dict(_page(), title=f"File:{q['gcmtitle']}.webm"), dict(PAGE, imageinfo=[dict(PAGE["imageinfo"][0], mime="image/png")])]}}
    monkeypatch.setattr(openpics, "_api", api)
    free = {"title": "A car.jpg", "url": "https://f/1.jpg", "thumbnail": "https://f/t", "width": 1024, "height": 700, "license": "by", "license_version": "2.0",
            "creator": "B. Person", "provider": "flickr", "foreign_landing_url": "https://f/1"}
    cats = {"Videos of road traffic": ["Category:Videos of road traffic"], "a car": []}

    def get(url, **k):
        if url.startswith(openpics.OPENVERSE):
            return json.dumps({"results": [free, dict(free, width=300), dict(free, mature=True)]}).encode()
        name = refs.urllib.parse.parse_qs(url.split("?")[1])["search"][0]
        return json.dumps([name, cats.get(name, [])]).encode()
    monkeypatch.setattr(refs, "_get_retry", get)
    assert [c["title"] for c in openpics.search("road traffic", video=True)] == ["File:Category:Videos of road traffic.webm"]  # no photograph among clips
    got = openpics.search("a car")
    assert [openpics.credit(c) for c in got] == ["A car, B. Person, Flickr, CC BY 2.0"]
    with pytest.raises(PaperFigError, match="name one of its categories"):
        openpics.search("nothing like it", video=True)


def test_frames_are_spread_over_the_clip_and_their_credit_is_asked_for(tmp_path, monkeypatch):
    d = tmp_path / "inputs" / "data" / "open"
    d.mkdir(parents=True)
    c = {"title": "File:Cars on a road.webm", "seconds": 40.0, "width": 1280, "licence": "CC BY 4.0", "author": "A. Person", "page": "p"}
    (d / "candidates.json").write_text(json.dumps([c]))
    cuts = []
    monkeypatch.setattr(openpics, "_clip", lambda c, w, f: f)
    monkeypatch.setattr(openpics, "_cut", lambda clip, t, w, f: (cuts.append(round(t, 1)), Image.new("RGB", (8, 8)).save(f)))
    files = openpics.take(d, 1, "clip", frames=3, start=10)
    assert cuts == [10, 24.9, 39.8] and [Path(f).name for f in files] == ["clip-1.png", "clip-2.png", "clip-3.png"]
    s = {"elements": [{"id": "v", "kind": "stack", "frames": files}]}
    assert "Cars on a road, A. Person" in openpics.uncredited(tmp_path, s, "## Caption draft\nThe method.")[0] and len(openpics.uncredited(tmp_path, s, "")) == 1
    assert openpics.uncredited(tmp_path, s, "Example picture: *Cars on a road*, A. Person, Wikimedia Commons, CC BY 4.0.") == []
    assert openpics.uncredited(tmp_path, {"elements": [{"id": "v", "src": str(tmp_path / "own.png")}]}, "") == []
    for bad in ({"k": 2}, {"k": 0}, {"k": 1, "start": 50}):
        with pytest.raises(PaperFigError):
            openpics.take(d, name="x", **bad)


def test_a_section_is_read_without_the_rest_of_its_file(capsys):
    assert main(["guide", "design", "Drawing vocab"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("## Drawing vocabulary") and out.count("\n## ") == 0
    main(["guide", "design", "No such"])
    assert "no section 'No such'" in capsys.readouterr().err
    for f, wanted in re.findall(r"PAPERFIG guide (\w+) ((?:\"[^\"]+\" ?)+)", (ROOT / "SKILL.md").read_text(encoding="utf-8")):
        if f != "NAME":
            assert main(["guide", f, *re.findall(r'"([^"]+)"', wanted)]) == 0


# ---- turns a blind run spent on the tool instead of the figure (2026-12-29) ----

@pytest.mark.parametrize("n", [3, 5, 6])
def test_hues_that_stay_apart_pass_the_check_they_are_for(tmp_path, n, capsys):
    got, least = color.separable(n)
    assert len(got) == n and least >= 10
    boxes = [{"id": f"b{i}", "kind": "solid", "box": [40 + 180 * i, 100, 140, 200], "fill": f, "stroke": o} for i, (f, o) in enumerate(got)]
    assert "cvd-confusable" not in warns(scene(tmp_path, boxes, []), tmp_path / "a")
    merged = [dict(b, fill=f, stroke=f) for b, f in zip(boxes, ("#74c988", "#f3b373", "#f2aa62"))]
    assert "cvd-confusable" in warns(scene(tmp_path, merged, []), tmp_path / "b")
    main(["rebuild", "hues", str(n), "--keep", "#F0A050"])
    out = capsys.readouterr().out
    assert out.startswith("fill #f0a050") and out.count("fill #") == n and "smallest difference" in out


def test_more_codes_than_colours_can_carry_is_said(capsys):
    main(["rebuild", "hues", "9"])
    assert "colour alone does not carry so many" in capsys.readouterr().out


def test_a_schema_fault_names_the_limit():
    import jsonschema

    from paperfig.errors import schema_fault
    s = {"properties": {"t": {"maxLength": 4}, "d": {"maxItems": 1}, "n": {"type": "integer"}}}
    said = {str(e.absolute_path[0]): schema_fault(e) for e in jsonschema.Draft202012Validator(s).iter_errors({"t": "abcdef", "d": [1, 2, 3], "n": "x"})}
    assert said == {"t": "'abcdef' has 6 characters, at most 4", "d": "3 entries, at most 1", "n": "'x' is not of type 'integer'"}


def test_the_limits_every_prompt_shares_are_no_placement(tmp_path):
    from paperfig.rebuild import check_concepts
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    limits = " ".join(skill[(i := skill.index("*\"A method figure for")) + 2:skill.index("\"*", i)].split())
    assert "right-angle" in limits
    man = tmp_path / "concepts" / "manifest.json"
    man.parent.mkdir()

    def said(shared):
        man.write_text(json.dumps([{"filename": f"concept-{k}.png", "prompt": f"COMPOSITION: form {k}.\n\n{shared}"} for k in "abc"]))
        return [p for p in check_concepts(man) if "places things" in p]
    assert not said("LIMITS: " + limits) and not said(limits)
    assert said("CONTENT: the encoder stands left of the decoder.")


def test_several_searches_make_one_list(monkeypatch):
    found = {"a": ["x", "y"], "b": ["y", "z", "w"]}
    monkeypatch.setattr(openpics, "search", lambda q, video, n: [{"title": t} for t in found[q]])
    assert [c["title"] for c in openpics.search_all(["a", "b"])] == ["x", "y", "z", "w"]


def test_the_fields_of_a_scene_are_printed(capsys):
    assert main(["guide", "scene"]) == 0
    assert '"elements"' in capsys.readouterr().out


def test_the_checker_sees_what_the_rows_of_a_table_sum_to():
    from paperfig.claims import shown
    e = {"id": "p", "kind": "cells", "values": [[0.9, 0.42, 0.1], [0.2, 0.3, 0.5]]}
    assert "0.9 0.42 0.1 (sum 1.42) / 0.2 0.3 0.5 (sum 1.00)" in shown(e)
