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


def _with_image(d, name):
    f = d / name
    f.write_text(json.dumps({"type": "response_item", "payload": {"type": "image_generation_call", "result": "A" * 4000}}) + "\n")
    return f


def test_an_image_made_after_the_limit_means_the_limit_is_over(tmp_path):
    """Signing in with another plan ends a limit before its reset time: the log of the old plan still names January
    (2026-12-25: renders had worked for a day, and only the age of the log kept doctor from refusing them)."""
    import os
    day = tmp_path / "2026" / "12" / "16"
    old = _rollout(day)
    new = _with_image(day, "rollout-2026-12-24T17-00-00-def.jsonl")
    now = dt.datetime(2026, 12, 25, 9, 0)
    os.utime(old, (1000, 1000))
    os.utime(new, (2000, 2000))
    r = codex_quota(tmp_path, now=now)
    assert r and r[0]["ok"] is True and "image" in r[0]["detail"]
    os.utime(old, (3000, 3000))  # the limit came after the last image
    r = codex_quota(tmp_path, now=now)
    assert r[0]["ok"] is False


def test_a_limit_is_found_however_many_sessions_followed(tmp_path):
    """Sessions that asked for no image say nothing about the quota: twenty of them must not hide a limit in force."""
    import os
    day = tmp_path / "2026" / "12" / "16"
    os.utime(_rollout(day), (1000, 1000))
    for i in range(30):
        f = day / f"rollout-2026-12-17T00-00-{i:02d}-x.jsonl"
        f.write_text('{"type": "event_msg"}\n')
        os.utime(f, (2000 + i, 2000 + i))
    r = codex_quota(tmp_path, now=dt.datetime(2026, 12, 18, 0, 0))
    assert r and r[0]["ok"] is False


def _gic():
    spec = importlib.util.spec_from_file_location("gic", ROOT / "scripts" / "generate_images_codex.py")
    gic = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gic)
    return gic


def test_a_jobs_own_image_is_read_from_either_log_format(tmp_path):
    """codex-cli 0.154 records the image as an `Extension` item, not an `image_generation_call`: the script no longer
    found a job's own picture, and with it went the guard against saving a parallel job's (2026-12-25)."""
    import base64
    gic = _gic()
    png = b"\x89PNG" + b"0" * 3000
    b64 = base64.b64encode(png).decode()
    old = {"type": "response_item", "payload": {"type": "image_generation_call", "result": b64}}
    new = {"type": "event_msg", "payload": {"type": "item_completed", "item": {
        "type": "Extension", "kind": "image_gen.generation", "status": "completed", "result": b64, "failure": None,
        "savedPath": "/x/y.png"}}}
    for i, rec in enumerate((old, new)):
        f = tmp_path / f"r{i}.jsonl"
        f.write_text(json.dumps({"type": "session_meta"}) + "\n" + json.dumps(rec) + "\n")
        out = tmp_path / f"o{i}.png"
        assert gic._extract_from_rollout(f, out) and out.read_bytes() == png, i


def test_the_new_log_format_counts_as_an_image_for_doctor(tmp_path):
    import os
    day = tmp_path / "2026" / "12" / "16"
    os.utime(_rollout(day), (1000, 1000))
    f = day / "rollout-2026-12-24T17-00-00-def.jsonl"
    f.write_text(json.dumps({"type": "event_msg", "payload": {"type": "item_completed", "item": {
        "type": "Extension", "kind": "image_gen.generation", "result": "A" * 4000}}}) + "\n")
    assert codex_quota(tmp_path, now=dt.datetime(2026, 12, 25, 9, 0))[0]["ok"] is True


def _refused(tmp_path):
    """What codex-cli 0.154 wrote on 2026-12-29 when the account no longer had the configured model."""
    inner = json.dumps({"type": "error", "status": 400, "error": {"type": "invalid_request_error", "code": "model_not_found",
                        "message": "The 'gpt-x' model is not supported when using Codex with a ChatGPT account."}}, separators=(",", ":"))
    f = tmp_path / "rollout-2026-12-29T20-14-02-x.jsonl"
    f.write_text(json.dumps({"type": "event_msg", "payload": {"type": "task_complete", "turn_id": "t", "last_agent_message": None,
                             "error": {"message": inner, "codex_error_info": "other"}}}, separators=(",", ":")) + "\n")
    return f


def test_a_refused_model_is_named_with_the_way_out(tmp_path, monkeypatch):
    gic = _gic()
    monkeypatch.setattr(gic, "usable_models", lambda: ["gpt-y", "gpt-z"])
    why = gic._why_no_image(_refused(tmp_path))
    assert why.startswith("Codex refused its model: The 'gpt-x' model is not supported when using Codex with a ChatGPT account. Run again") and "--model NAME (this account's: gpt-y, gpt-z)" in why
    other = tmp_path / "o.jsonl"
    other.write_text('{"type":"event_msg","payload":{"type":"task_complete","error":{"message":"stream disconnected"}}}\n')
    assert gic._why_no_image(other) == "Codex ended the session with an error: stream disconnected"


def test_doctor_names_a_configured_model_the_account_does_not_list(tmp_path):
    from paperfig.doctor import codex_model
    (tmp_path / "models_cache.json").write_text(json.dumps({"models": [{"slug": "gpt-y", "visibility": "list"}, {"slug": "in", "visibility": "hide"}]}))
    (tmp_path / "config.toml").write_text('model = "gpt-x"\n[projects."/a"]\nmodel = "gpt-y"\n')
    r = codex_model(tmp_path)
    assert r[0]["ok"] is True and "'gpt-x'" in r[0]["detail"] and "another it lists (gpt-y)" in r[0]["detail"]  # a note: renders go on
    (tmp_path / "config.toml").write_text('model = "gpt-y"\n')
    assert codex_model(tmp_path) == [] and codex_model(tmp_path / "none") == []


def test_a_batch_goes_on_with_a_model_the_account_has(tmp_path, monkeypatch, capsys):
    gic = _gic()
    man = tmp_path / "m.json"
    man.write_text(json.dumps([{"id": f"concept-{i}", "filename": f"concept-{i}.png", "prompt": "A wide method diagram with three panels in a row"} for i in "abc"]))
    monkeypatch.setattr(gic, "usable_models", lambda: ["big", "mid", "small"])
    monkeypatch.setattr(gic, "_have_codex", lambda: True)
    monkeypatch.setattr(gic, "_unlisted_model", lambda: None)
    monkeypatch.setattr(gic, "BUSY_WAIT", 0)

    def batch(has, *flags, busy=0):
        asked = []

        def job(prompt, out_path, *, model=None, **kw):
            asked.append(model)
            if len(asked) <= busy:
                return "busy"
            if model in has:
                out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_bytes(out_path.name.encode())
                return True
            return None
        monkeypatch.setattr(gic, "_generate_one", job)
        gic._REFUSED.clear()
        gic._QUOTA_HIT.clear()
        code = gic.main([str(man), "--out-dir", str(tmp_path / "out"), "--overwrite", "--allow-generic", *flags])
        return code, capsys.readouterr().err, asked
    for n in ("1", "3"):
        code, err, asked = batch({"mid"}, "--concurrency", n)
        assert code == 0 and asked.count("mid") == 3 and err.count("going on with --model mid") == 1
    code, _, asked = batch(set(), "--concurrency", "1")
    assert code == 1 and asked == [None, "small", "mid", "big"]  # each once, and the other pictures are not tried
    code, _, asked = batch({"small"}, "--concurrency", "1", "--model", "gone")
    assert code == 1 and asked == ["gone"]  # a model that was asked for is never swapped
    code, err, asked = batch({None}, "--concurrency", "1", busy=1)
    assert code == 0 and len(asked) == 4 and "retry 1" in err  # 429: tried again, after a wait
    monkeypatch.setattr(gic, "_unlisted_model", lambda: "gone")
    code, err, asked = batch({"small"}, "--concurrency", "3")
    assert code == 0 and asked == ["small"] * 3 and "does not list gone" in err  # known before the first job: no job is spent on it
