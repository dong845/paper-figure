"""The README's figures stay correct: each is rebuilt from its kept scene with every check (no draw.io export, so it is
fast). An audit on 2026-12-22 found lesions on opposite sides, a loss without its input and generated outputs in them,
and no scene was left to re-check them with."""
import json
from pathlib import Path

import pytest

from paperfig import rebuild as RB

ROOT = Path(__file__).resolve().parents[1]
SCENES = sorted((ROOT / "bench" / "scenes").glob("*/scene.json"))


def errors(scene, out):
    RB.Rebuild(scene).build(out, "fig", formats=(), facts=scene.parent / "facts.json",
                            analysis=scene.parent / "analysis.draft.json")
    found = json.loads((out / "fig.lint.json").read_text(encoding="utf-8"))["findings"]
    return [f"{f['code']}: {f['message']}" for f in found if f["severity"] == "error"]


def test_every_gallery_figure_has_its_scene():
    assert {p.parent.name for p in SCENES} == {p.stem.removeprefix("gallery-")
                                              for p in (ROOT / "docs" / "readme").glob("gallery-*.png")}


@pytest.mark.parametrize("scene", SCENES, ids=lambda p: p.parent.name)
def test_the_scene_builds_without_errors(scene, tmp_path):
    assert errors(scene, tmp_path) == []
    a = json.loads(scene.read_text(encoding="utf-8"))
    kept = [a["render"]] + [f for e in a["elements"] for f in [e.get("src"), *e.get("frames", [])] if f]
    assert all((scene.parent / f).is_file() and "/" not in f for f in kept)  # builds anywhere
