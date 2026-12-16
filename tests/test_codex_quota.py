"""A Codex usage limit is named, stops the batch, and shows in `paperfig doctor` (2026-12-16)."""
import datetime as dt
import importlib.util
import json
from pathlib import Path

from paperfig.doctor import codex_quota

ROOT = Path(__file__).resolve().parent.parent
LINE = {"type": "event_msg", "payload": {"type": "task_complete", "error": {
    "message": "You've hit your usage limit. Upgrade to Plus to continue using Codex "
               "(https://chatgpt.com/explore/plus), or try again at Jan 11th, 2027 9:14 AM.",
    "codex_error_info": "usage_limit_exceeded"}}}


def _rollout(d):
    d.mkdir(parents=True, exist_ok=True)
    f = d / "rollout-2026-12-16T11-00-00-abc.jsonl"
    f.write_text(json.dumps(LINE) + "\n")
    return f


def test_doctor_reports_a_limit_in_force_and_one_that_lapsed(tmp_path):
    _rollout(tmp_path / "2026" / "12" / "16")
    r = codex_quota(tmp_path, now=dt.datetime(2026, 12, 16, 12, 0))
    assert r and r[0]["ok"] is False and "2027-01-11 09:14" in r[0]["detail"]
    r2 = codex_quota(tmp_path, now=dt.datetime(2027, 1, 12, 0, 0))
    assert r2 and r2[0]["ok"] is True
    assert codex_quota(tmp_path / "none") == []


def test_the_render_script_names_the_limit(tmp_path):
    spec = importlib.util.spec_from_file_location("gic", ROOT / "scripts" / "generate_images_codex.py")
    gic = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gic)
    why = gic._why_no_image(_rollout(tmp_path))
    assert why and "usage limit" in why and "Jan 11th, 2027 9:14 AM" in why
