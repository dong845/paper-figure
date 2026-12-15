"""`paperfig recheck` (2026-12-15): a figure edited by hand in draw.io is checked again against the paper."""
import json
import re

import pytest
from PIL import Image, ImageDraw

from paperfig import rebuild as RB
from paperfig.errors import PaperFigError
from paperfig.recheck import recheck

TEXT = "The encoder feeds the decoder. The decoder feeds the head. The head repeats this until it converges."


@pytest.fixture()
def built(tmp_path):
    im = Image.new("RGB", (900, 300), "white")
    d = ImageDraw.Draw(im)
    for x in (60, 360, 660):
        d.rounded_rectangle((x, 110, x + 180, 190), 10, fill="#dbeafe", outline="#1d4ed8", width=2)
    im.save(tmp_path / "r.png")
    (tmp_path / "method.txt").write_text(TEXT)
    (tmp_path / "analysis.draft.json").write_text(json.dumps({
        "components": [{"id": "enc"}, {"id": "dec"}, {"id": "head"}],
        "data_flow": [{"from": "enc", "to": "dec"}, {"from": "dec", "to": "head"}]}))
    (tmp_path / "facts.json").write_text(json.dumps({"facts": [
        {"id": "f1", "from": "enc", "to": "dec", "quote": "The encoder feeds the decoder", "ref": "Sec. 3"},
        {"id": "f2", "from": "dec", "to": "head", "quote": "The decoder feeds the head", "ref": "Sec. 3"}]}))
    scene = {"render": str(tmp_path / "r.png"), "print_width_in": 7.0,
             "elements": [{"id": "enc", "kind": "box", "box": [60, 110, 181, 81], "text": "Encoder"},
                          {"id": "dec", "kind": "box", "box": [360, 110, 181, 81], "text": "Decoder"},
                          {"id": "head", "kind": "box", "box": [660, 110, 181, 81], "text": "Head"}],
             "edges": [{"from": "enc", "to": "dec"}, {"from": "dec", "to": "head"}],
             "facts": {"must_draw": ["enc", "dec", "head"]}}
    (tmp_path / "scene.json").write_text(json.dumps(scene))
    res = RB.Rebuild(tmp_path / "scene.json").build(tmp_path / "out", formats=(), facts=tmp_path / "facts.json",
                                                    text=tmp_path / "method.txt", analysis=tmp_path / "analysis.draft.json")
    assert res["ok"]
    return tmp_path


def _check(t, xml):
    f = t / "edited.drawio"
    f.write_text(xml)
    return recheck(f, t / "out" / "fig.scene.json", t / "facts.json", t / "method.txt", t / "analysis.draft.json")


def _xml(t):
    return (t / "out" / "fig.drawio").read_text()


def test_an_unedited_figure_has_no_changes_and_passes(built):
    r = _check(built, _xml(built))
    assert r["changes"] == [] and r["ok"], r


def test_a_line_moved_to_the_wrong_source_fails(built):
    xml = re.sub(r'(id="e1"[^>]*?)source="dec"', r'\1source="enc"', _xml(built))
    r = _check(built, xml)
    assert any("e1" in c and "enc → head" in c for c in r["changes"]), r["changes"]
    assert not r["ok"] and any(code in ("edge-unstated", "fact-missing") for _, code, _ in r["findings"])


def test_deleting_a_part_the_figure_must_draw_fails(built):
    xml = re.sub(r'<mxCell id="head"[^>]*>.*?</mxCell>', "", _xml(built), flags=re.S)
    r = _check(built, xml)
    assert "deleted 'head' (Head)" in r["changes"] and not r["ok"]
    assert any(code == "must-draw-missing" for _, code, _ in r["findings"])


def test_a_rename_is_listed_and_tiny_type_is_caught(built):
    xml = _xml(built).replace('value="Decoder"', 'value="Mamba decoder"')
    xml = re.sub(r'(id="enc" value="Encoder" style="[^"]*?fontSize=)[0-9.]+', r'\g<1>8', xml)
    r = _check(built, xml)
    assert any("Decoder" in c and "Mamba decoder" in c for c in r["changes"]), r["changes"]
    assert any(code == "min-font" and "'enc'" in m for _, code, m in r["findings"]), r["findings"]


def test_a_hand_drawn_box_on_a_line_is_followed_and_a_loose_line_is_reported(built):
    xml = _xml(built).replace(
        "</root>",
        '<mxCell id="mine" value="norm" style="rounded=1;" vertex="1" parent="1"><mxGeometry x="300" y="20" width="40" '
        'height="20" as="geometry"/></mxCell>'
        '<mxCell id="l1" value="" style="" edge="1" parent="1" source="enc" target="mine"><mxGeometry relative="1" '
        'as="geometry"/></mxCell>'
        '<mxCell id="l2" value="" style="" edge="1" parent="1" source="mine" target="dec"><mxGeometry relative="1" '
        'as="geometry"/></mxCell>'
        '<mxCell id="l3" value="" style="" edge="1" parent="1" source="head"><mxGeometry relative="1" as="geometry">'
        '<mxPoint x="5" y="5" as="targetPoint"/></mxGeometry></mxCell></root>')
    r = _check(built, xml)
    assert "added 'norm'" in r["changes"] and any("l3" in c and "not attached" in c for c in r["changes"])
    assert r["ok"], r["findings"]  # enc → norm → dec is the stated enc → dec
    bad = xml.replace('source="mine" target="dec"', 'source="mine" target="head"')
    assert not _check(built, bad)["ok"]  # enc → norm → head skips the drawn decoder


def test_files_it_cannot_match_fail_loudly(built, tmp_path):
    with pytest.raises(PaperFigError, match="shares no cell ids"):
        _check(built, '<mxfile><diagram><mxGraphModel><root><mxCell id="0"/><mxCell id="1" parent="0"/>'
                      '<mxCell id="zz" value="x" vertex="1" parent="1"><mxGeometry as="geometry"/></mxCell>'
                      "</root></mxGraphModel></diagram></mxfile>")
    with pytest.raises(PaperFigError, match="Compressed"):
        _check(built, '<mxfile><diagram id="a">7ZbBjpswEIafxsdK2IA5J5NsLz2s1G0rVb05MAG3xqbG</diagram></mxfile>')
    with pytest.raises(PaperFigError, match="no file"):
        recheck(tmp_path / "missing.drawio", built / "out" / "fig.scene.json")
