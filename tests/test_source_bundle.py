"""What a delivered figure is built from travels with it (2026-12-22): runs live in a cache folder, one cleanup removed
62 of them, and no delivered figure could be rebuilt or re-checked."""
import json
import shutil

from PIL import Image

from paperfig import rebuild as RB
from paperfig import run


def _run(tmp_path):
    (tmp_path / "p.pdf").write_bytes(b"%PDF-1.4")
    d = run.init(tmp_path / "run", "auto", "overview", draft=str(tmp_path / "p.pdf"), path="render", venue="cvpr")
    Image.effect_noise((1000, 400), 60).convert("RGB").save(d / "render.png")
    Image.effect_noise((90, 90), 60).convert("RGB").save(d / "inputs" / "real.png")
    (tmp_path / "elsewhere").mkdir()
    Image.effect_noise((90, 90), 50).convert("RGB").save(tmp_path / "elsewhere" / "real.png")  # same name, other file
    s = {"render": "render.png", "venue": "cvpr", "width": "double", "elements": [
        {"id": "inp", "kind": "picture", "box": [20, 150, 100, 100], "depicts": "data", "src": "inputs/real.png"},
        {"id": "ref", "kind": "picture", "box": [150, 150, 100, 100], "depicts": "data",
         "src": str(tmp_path / "elsewhere" / "real.png")},
        {"id": "st", "kind": "stack", "box": [260, 150, 100, 100], "depicts": "data", "n": 2,
         "frames": ["inputs/real.png", "inputs/real.png"]},
        {"id": "net", "kind": "box", "box": [400, 150, 200, 100], "text": "Network", "fill": "#dbeafe", "stroke": "#1e40af"},
        {"id": "out", "kind": "box", "box": [20, 290, 580, 90], "text": "Output", "fill": "#f3f4f6", "stroke": "#374151"}],
        "edges": [{"from": "st", "to": "net"}, {"from": "net", "to": "out"}]}
    (d / "scene.json").write_text(json.dumps(s))
    (d / "facts.json").write_text(json.dumps({"facts": []}))
    (d / "analysis.draft.json").write_text(json.dumps({"components": [], "data_flow": []}))
    (d / "inputs" / "method.txt").write_text("a method")
    b = d / "build" / "r1"
    RB.Rebuild(d / "scene.json").build(b, formats=())
    for n in ("fig.png", "fig.pdf"):
        (b / n).write_bytes(b"x")
    rec = json.loads((d / "run.json").read_text())
    rec["rounds"] = [{"n": 1, "lint": {"ok": True, "error": 0}, "lint_file": str(b / "fig.lint.json")}]
    (d / "run.json").write_text(json.dumps(rec))
    return d


def test_the_delivery_can_be_rebuilt_after_the_run_is_gone(tmp_path):
    d = _run(tmp_path)
    before = (d / "build" / "r1" / "fig.drawio").read_text()
    run.deliver(d, tmp_path / "out")
    shutil.rmtree(d)
    shutil.rmtree(tmp_path / "elsewhere")
    moved = shutil.move(tmp_path / "out", tmp_path / "paper")
    src = tmp_path / "paper" / "source"
    assert str(tmp_path) not in (src / "scene.json").read_text() and moved
    assert {"facts.json", "analysis.draft.json", "method.txt"} <= {p.name for p in src.iterdir()}
    RB.Rebuild(src / "scene.json").build(tmp_path / "again", formats=())
    assert (tmp_path / "again" / "fig.drawio").read_text() == before
