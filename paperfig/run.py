"""Run directory: one figure job's inputs, artifacts, decisions and rounds (spec §4, plan: reproducible runs).

``check`` is the gate before delivery: every artifact present and validated against its sources, every
confirmation point decided, the last build lint-clean and reviewed by a critic that looked at the PNG."""
from __future__ import annotations

import datetime as _dt
import json
import re
from pathlib import Path

from .errors import PaperFigError
from .words import count as word_count

# the user confirmation points (spec §4); `references` (user, 2026-11-25): the user picks the figures to follow before
# the plan, so the costly steps follow a look they chose, not one guessed for them
POINTS = ("references", "blueprint", "assets", "style", "delivery")
# the render-led path (user, 2026-12-11): a Codex concept render is the design, rebuilt as editable draw.io; the user
# picks the render (`concept`) instead of approving a blueprint, assets and a style sample one by one
POINTS_RENDER = ("references", "concept", "delivery")
PATHS = ("render", "engine", "survey")
# 2026-12-15: a survey's taxonomy or timeline is laid out from a checked spec (paperfig/survey.py), never rendered; a
# graphical abstract is a render-path teaser with a publisher's profile (paperfig/ga.py)
FIGURE_TYPES = ("overview", "teaser", "module-detail", "graphical-abstract", "taxonomy", "timeline")
SURVEY_TYPES = ("taxonomy", "timeline")
POINTS_SURVEY = ("delivery",)
# 2026-12-13: a routine module or architecture figure does not need the whole apparatus. `fast` keeps every check on
# the figure itself (facts gate, equation forms, paper vs code, the build's checks) and drops what costs agent tokens:
# the reference scout (knowledge-base references only), the concept critic, the third render and the independent
# review (the drawing agent's own audit stands in; the report says the figure was not independently reviewed).
TIERS = ("full", "fast")


def points(rec: dict) -> tuple:
    if rec.get("path") == "survey":
        return POINTS_SURVEY
    return POINTS_RENDER if rec.get("path") == "render" else POINTS  # runs from before the field: engine
REPORT_SECTIONS = ("## Figure", "## References", "## Rounds", "## Open issues", "## Placeholders")
DELIVER_FILES = ("fig.drawio", "fig.png", "fig.pdf", "fig.lint.md")
DELIVER_OPTIONAL = ("fig.svg", "fig.blueprint.json", "fig.scene.json")  # delivered when the round built it (the blueprint: rebuild or
# absorb hand edits without the run cache)
SUBDIRS = ("inputs", "assets", "refs", "samples", "build", "critic")


def _now() -> str:
    return _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds")


def _read(d: Path) -> dict:
    p = Path(d) / "run.json"
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise PaperFigError(f"{d} is not a run directory (no run.json) — start with `paperfig run init`") from None
    except ValueError as e:
        raise PaperFigError(f"{p}: unreadable ({e})") from e


def _write(d: Path, rec: dict) -> None:
    p = Path(d) / "run.json"
    tmp = p.with_suffix(".part")
    tmp.write_text(json.dumps(rec, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def init(run_dir, mode: str, figure_type: str, venue: str | None = None, draft: str | None = None, code: str | None = None,
         paper_title: str | None = None, arxiv_id: str | None = None, focus: str | None = None, model: str | None = None,
         page_share: float | None = None, path: str = "engine", tier: str = "full", ga: str | None = None,
         ai_permission: str | None = None) -> Path:
    from . import policy
    from .kb import REPO_KB, kb_version

    if path not in PATHS:
        raise PaperFigError(f"path must be one of {', '.join(PATHS)}, got {path!r}")
    if tier not in TIERS:
        raise PaperFigError(f"tier must be one of {', '.join(TIERS)}, got {tier!r}")
    if tier == "fast" and path != "render":
        raise PaperFigError("the fast tier is a render-path tier (the engine path has its own rounds)")
    if mode not in ("interactive", "auto"):
        raise PaperFigError(f"mode must be interactive or auto, got {mode!r}")
    if figure_type not in FIGURE_TYPES:
        raise PaperFigError(f"figure type must be one of {', '.join(FIGURE_TYPES)}, got {figure_type!r}")
    if figure_type in SURVEY_TYPES:
        path = "survey"  # laid out from a checked spec, never rendered
    elif path == "survey":
        raise PaperFigError(f"the survey path draws {' and '.join(SURVEY_TYPES)} figures, not {figure_type}")
    if figure_type == "graphical-abstract":
        from .ga import profile
        if path != "render":
            raise PaperFigError("a graphical abstract is drawn on the render path")
        if ga is None:
            raise PaperFigError("a graphical abstract needs the publisher's profile: --ga elsevier | cell | jcb")
        profile(ga)
    elif ga is not None:
        raise PaperFigError("--ga is for a graphical abstract (--type graphical-abstract)")
    if page_share is not None and not 0.1 <= page_share <= 1.0:
        raise PaperFigError(f"page share is the fraction of the page height the figure may take (0.1-1), got {page_share}")
    d = Path(run_dir)
    if (d / "run.json").exists():
        raise PaperFigError(f"{d} already holds a run (run.json exists) — use a new directory")
    if not draft and not code:
        raise PaperFigError("a run needs a draft or code (or both)")
    policy.require({"venue": venue, "ga": ga, "ai_permission": ai_permission})
    for s in SUBDIRS:
        (d / s).mkdir(parents=True, exist_ok=True)
    ab = lambda p: str(Path(p).expanduser().resolve()) if p else None  # noqa: E731
    _write(d, {"created": _now(), "mode": mode, "model": model, "kb_version": kb_version(REPO_KB), "path": path, "tier": tier,
               "paper": {"title": paper_title, "arxiv_id": arxiv_id},
               "figure": {"type": figure_type, "venue": venue, "focus": focus, "page_share": page_share,
                          **({"ga": ga} if ga else {}), **({"ai_permission": ai_permission} if ai_permission else {})},
               "inputs": {"draft": ab(draft), "code": ab(code)}, "claims": True, "must_show": True, "decisions": [], "rounds": []})
    return d


def decide(run_dir, point: str, decision: str, by: str, why: str) -> None:
    rec = _read(run_dir)  # in auto mode nobody is asked, but the user may still step in (--by user)
    if point not in points(rec):
        raise PaperFigError(f"unknown confirmation point {point!r} for the {rec.get('path', 'engine')} path "
                            f"(one of: {', '.join(points(rec))})")
    if by not in ("user", "auto"):
        raise PaperFigError(f"by must be user or auto, got {by!r}")
    if not decision.strip() or not why.strip():
        raise PaperFigError("a decision needs both the decision and the reason")
    from . import claims, must_show
    if point == "references" and claims.applies(rec, "understanding") and (Path(run_dir) / "analysis.draft.json").is_file():
        # nothing is designed on a misread method (a missing analysis is `run check`'s to report)
        bad = claims.check(run_dir, "understanding")
        if bad:
            raise PaperFigError(f"the understanding of the method is not settled ({len(bad)}; `paperfig claims RUN understanding`, "
                                "then agents/claim-checker.md):\n  " + "\n  ".join(bad[:12]))
    if point == "references" and must_show.applies(rec):  # nor before someone else has said what it must teach
        bad = must_show.check(run_dir)
        if bad:
            raise PaperFigError("what the figure must show is not settled:\n  " + "\n  ".join(bad))
    rec["decisions"].append({"point": point, "decision": decision, "by": by, "why": why, "at": _now()})
    _write(run_dir, rec)


def record_cost(run_dir, what: str, tokens: int | None, seconds: float | None) -> None:
    """One agent's cost, as the harness reported it when the agent finished (2026-12-15: the field reports $0.06–0.32
    per figure; this skill had never measured its own). The drawing agent's own tokens are not visible to it, so
    the total is the subagents' plus the renders' wall clock, and the report says so."""
    if not str(what).strip():
        raise PaperFigError("say what the cost is for (draft-analyst, reference-scout, renders, …)")
    if tokens is not None and tokens < 0 or seconds is not None and seconds < 0:
        raise PaperFigError("tokens and seconds are counts, not negative")
    if tokens is None and seconds is None:
        raise PaperFigError("give --tokens, --seconds or both")
    rec = _read(run_dir)
    rec.setdefault("costs", []).append({"what": what, "tokens": tokens, "seconds": seconds, "at": _now()})
    _write(run_dir, rec)


def cost_summary(run_dir) -> dict:
    """Subagent tokens by kind, their total, and wall clock from `run init` to the last delivery (or now)."""
    rec = _read(run_dir)
    by: dict = {}
    for c in rec.get("costs", []):
        b = by.setdefault(c["what"], {"tokens": 0, "seconds": 0.0, "n": 0})
        b["tokens"] += c.get("tokens") or 0
        b["seconds"] += c.get("seconds") or 0.0
        b["n"] += 1
    start = _dt.datetime.fromisoformat(rec["created"])
    end_s = (rec.get("delivered") or {}).get("at")
    end = _dt.datetime.fromisoformat(end_s) if end_s else _dt.datetime.now(_dt.timezone.utc)
    return {"by": by, "subagent_tokens": sum(b["tokens"] for b in by.values()),
            "wall_minutes": round((end - start).total_seconds() / 60, 1), "delivered": bool(end_s),
            "tier": rec.get("tier", "full"), "path": rec.get("path")}


def record_round(run_dir, n: int, lint_json, critic_json, note: str = "", critic_of: int | None = None,
                 by_user: bool = False) -> None:
    """One build round. A critic reviews a build once; the next build may apply that review's issues without a
    second critic (`critic_of` = the reviewed round) — the user asked for fewer critic rounds (2026-11-13). A user's
    revision (`by_user`) is recorded after any round without a critic; the note says what the user asked."""
    if critic_json is None and by_user:
        return _record_user_round(run_dir, n, lint_json, note)
    if critic_json is None:
        return _record_fix_round(run_dir, n, lint_json, note, critic_of)
    try:
        lint = json.loads(Path(lint_json).read_text(encoding="utf-8"))
        crit = json.loads(Path(critic_json).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise PaperFigError(f"cannot read round {n} files: {e}") from e
    if crit.get("viewed_png") is not True:
        raise PaperFigError(f"critic report {critic_json} does not confirm it viewed the PNG — rerun the critic")
    reader = crit.get("reader")
    if isinstance(reader, dict) and "caption_free" not in reader and isinstance(reader.get("levels"), dict) \
            and "caption_free" in reader["levels"]:  # critics also nest it under levels; read it where they put it
        reader = dict(reader, caption_free=reader["levels"]["caption_free"])
    plan_file = Path(run_dir) / "figure_plan.json"
    if plan_file.is_file():  # a planned figure is judged by what a reader gets from it
        if not isinstance(reader, dict) or not str(reader.get("takeaway_from_png", "")).strip() \
                or not isinstance(reader.get("top_level_units"), int):
            raise PaperFigError(f"critic report {critic_json} has no reader test (reader.takeaway_from_png, "
                                "reader.top_level_units) — rerun the reviewer (STAGE=figure) with the current agents/reviewer.md")
        try:
            v2 = json.loads(plan_file.read_text(encoding="utf-8")).get("brief_version") == 2
        except (OSError, ValueError):
            v2 = False
        lv = reader.get("levels")
        if v2 and (not isinstance(lv, dict) or not all(str(lv.get(k, "")).strip() for k in ("glance", "contribution", "mechanism"))
                   or not isinstance(reader.get("caption_free"), bool)):
            raise PaperFigError(f"critic report {critic_json} lacks the three reading levels (reader.levels.glance / "
                                ".contribution / .mechanism) or reader.caption_free — a v2 brief is judged at 5 s, "
                                "30 s and 2 min")
        if v2:
            stale = _design_review_problems(Path(run_dir))
            if stale:
                raise PaperFigError("the design review does not cover this concept: " + "; ".join(stale))
            arch = crit.get("architecture")
            if not isinstance(arch, dict) or word_count(arch.get("own_design")) < 12 \
                    or arch.get("verdict") not in ("keep", "rethink") or not str(arch.get("why", "")).strip():
                raise PaperFigError(f"critic report {critic_json} has no architecture verdict (architecture.own_design: "
                                    "how the reviewer would compose this figure, architecture.verdict keep|rethink, "
                                    "architecture.why) — the final review judges the design, not only its details")
            if arch["verdict"] == "rethink" and not any(
                    i.get("severity") == "high" and i.get("criterion") == "design_quality"
                    for i in crit.get("issues", []) if isinstance(i, dict)):
                raise PaperFigError(f"critic report {critic_json}: architecture verdict 'rethink' needs a high "
                                    "design_quality issue whose concrete_fix describes the alternative")
    ids = [str(i.get("id") or "").strip() for i in crit.get("issues", []) if isinstance(i, dict)]
    if any(not x for x in ids) or len(set(ids)) != len(ids):
        raise PaperFigError(f"critic report {critic_json}: every issue needs a unique `id` (i1, i2, …) — the fix "
                            "build's --note names them as applied or open")
    _pictures_compared(crit, (lint.get("stats") or {}).get("data_pictures") or [], critic_json, ids)
    rec = _read(run_dir)
    _must_show(run_dir, rec, lint_json, crit, Path(critic_json).name)
    sev = {"high": 0, "medium": 0, "low": 0}
    for i in crit.get("issues", []):
        sev[i.get("severity", "low")] = sev.get(i.get("severity", "low"), 0) + 1
    lint_json, critic_json = Path(lint_json).resolve(), Path(critic_json).resolve()  # check --final may run elsewhere
    rec["rounds"].append({"n": int(n), "lint": dict(lint.get("counts", {}), ok=bool(lint.get("ok"))), "lint_file": str(lint_json),
                          "critic": crit.get("scores", {}), "critic_issues": sev, "critic_file": str(critic_json),
                          "reader": reader, "note": note, "at": _now()})
    _write(run_dir, rec)


def _must_show(run_dir, rec: dict, lint_json, crit: dict | None = None, name: str = "") -> None:
    """Every build still teaches the points it must (paperfig/must_show.py): a fix once took the point out with the mistake."""
    from . import must_show
    built = Path(lint_json).parent / "fig.scene.json"
    if not must_show.applies(rec) or not (Path(run_dir) / must_show.FILE).is_file() or not built.is_file():
        return  # a missing list is `run check`'s to report
    scene = json.loads(built.read_text(encoding="utf-8"))
    bad = must_show.check(run_dir, scene)
    bad += must_show.reviewed(run_dir, crit, name, scene) if crit is not None else []
    if bad:
        raise PaperFigError("this build is not a round yet:\n  " + "\n  ".join(bad))


def _pictures_compared(crit: dict, pictures: list, critic_json, issues: list) -> None:
    """The figure's data pictures, compared with each other on the build's sheet. Judged one by one at their places,
    a lesion on the left in one and on the right in another passed two reviews (2026-12-22)."""
    if not pictures:
        return
    got = [g for g in crit.get("pictures") or [] if isinstance(g, dict)]
    seen = {i for g in got for i in g.get("ids") or []}
    left = [p for p in pictures if p not in seen]
    if left:
        raise PaperFigError(f"critic report {critic_json}: `pictures` leaves out {', '.join(left)} — open the build's "
                            "fig.pictures.png and group every data picture by its subject: {subject, ids, agree, compared}")
    if any(g.get("agree") is not True for g in got) and not issues:
        raise PaperFigError(f"critic report {critic_json}: pictures of one subject disagree, but no issue says so")


def _record_user_round(run_dir, n: int, lint_json, note: str) -> None:
    if not str(note).strip():
        raise PaperFigError("a user revision round needs --note with what the user asked for")
    rec = _read(run_dir)
    reviewed = [r for r in rec["rounds"] if r.get("critic") is not None or r.get("self_review")]
    if not reviewed:
        raise PaperFigError("record the critic's round (or, on the fast tier, your audited round) before a user revision")
    if rec["rounds"] and int(n) <= rec["rounds"][-1]["n"]:
        raise PaperFigError(f"round {n} must come after round {rec['rounds'][-1]['n']}")
    try:
        lint = json.loads(Path(lint_json).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise PaperFigError(f"cannot read round {n} lint: {e}") from e
    last = reviewed[-1]
    rec["rounds"].append({"n": int(n), "lint": dict(lint.get("counts", {}), ok=bool(lint.get("ok"))),
                          "lint_file": str(Path(lint_json).resolve()), "critic": None, "by_user": True,
                          "critic_of": last["n"], "critic_issues": last.get("critic_issues"),
                          "critic_file": last.get("critic_file"), "reader": last.get("reader"), "note": note, "at": _now()})
    _write(run_dir, rec)


def _record_self_round(run_dir, rec: dict, n: int, lint_json, note: str) -> None:
    """A fast-tier round: no independent critic; the note records the drawing agent's own audit (⑥5)."""
    if rec["rounds"] and int(n) <= rec["rounds"][-1]["n"]:
        raise PaperFigError(f"round {n} must come after round {rec['rounds'][-1]['n']}")
    if word_count(note) < 4:
        raise PaperFigError("a fast-tier round's --note records your own audit: what you checked and what you fixed")
    try:
        lint = json.loads(Path(lint_json).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise PaperFigError(f"cannot read round {n} lint: {e}") from e
    rec["rounds"].append({"n": int(n), "lint": dict(lint.get("counts", {}), ok=bool(lint.get("ok"))),
                          "lint_file": str(Path(lint_json).resolve()), "critic": None, "self_review": True,
                          "note": note, "at": _now()})
    _write(run_dir, rec)


def _record_fix_round(run_dir, n: int, lint_json, note: str, critic_of: int | None) -> None:
    rec = _read(run_dir)
    if critic_of is None and (rec.get("tier") == "fast" or rec.get("path") == "survey"):
        return _record_self_round(run_dir, rec, n, lint_json, note)
    if critic_of is None:
        raise PaperFigError("a round needs --critic, or --critic-of K for the fix build right after the reviewed round K")
    rounds = rec["rounds"]
    reviewed = [r for r in rounds if r["n"] == critic_of and r.get("critic") is not None]
    if not reviewed:
        raise PaperFigError(f"--critic-of {critic_of}: no round {critic_of} reviewed by a critic is recorded")
    if not rounds or rounds[-1]["n"] != critic_of or int(n) != critic_of + 1:
        raise PaperFigError(f"a fix build without a critic must directly follow its reviewed round ({critic_of} → "
                            f"{critic_of + 1}); round {n} would drift from the review — run the critic on it instead")
    if not str(note).strip():
        raise PaperFigError("a fix build's --note must say which of the critic's issues it applied")
    try:
        crit = json.loads(Path(reviewed[0].get("critic_file") or "").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        crit = {}
    need = [str(i.get("id")) for i in crit.get("issues", []) if isinstance(i, dict) and i.get("id")
            and i.get("severity") in ("high", "medium")]
    missing = [x for x in need if not re.search(rf"(?<![\w-]){re.escape(x)}(?![\w-])", note)]
    if missing:
        raise PaperFigError(f"the fix build's --note does not mention the critic's high/medium issue(s) "
                            f"{', '.join(missing)} — write 'applied: i1, i2; open: i3 (why)'")
    try:
        lint = json.loads(Path(lint_json).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise PaperFigError(f"cannot read round {n} lint: {e}") from e
    _must_show(run_dir, rec, lint_json)
    _pays(rounds[-1], lint, Path(lint_json).parent / "fig.scene.json", crit)
    rounds.append({"n": int(n), "lint": dict(lint.get("counts", {}), ok=bool(lint.get("ok"))),
                   "lint_file": str(Path(lint_json).resolve()), "critic": None, "critic_of": int(critic_of),
                   "critic_issues": reviewed[0].get("critic_issues"), "critic_file": reviewed[0].get("critic_file"),
                   "reader": reviewed[0].get("reader"), "note": note, "at": _now()})
    _write(run_dir, rec)


def _pays(before: dict, lint: dict, scene: Path, crit: dict) -> None:
    """A fix build says no more than the build it fixes, once past the field's median: in four of four blind runs (2026-12-25) the
    review listed what the figure could lose, nobody took it out, and every fix build had grown."""
    try:
        old = json.loads(Path(before.get("lint_file") or "").read_text(encoding="utf-8")).get("stats") or {}
        asked = scene.is_file() and json.loads(scene.read_text(encoding="utf-8")).get("dense")
    except (OSError, ValueError):
        return
    new = lint.get("stats") or {}
    n, m, median = new.get("text_lines"), old.get("text_lines"), new.get("published_lines")
    if None in (n, m, median) or asked or n <= max(m, median):
        return
    lose = [str(x) for x in crit.get("remove") or [] if str(x).strip()]
    raise PaperFigError(f"the fix build has {n:.0f} text lines, the reviewed one had {m:.0f} (published figures of this kind: a median of {median:.0f}): "
                        "what a fix adds is paid for by what it takes out"
                        + (" — the review's `remove`:\n  - " + "\n  - ".join(lose) if lose else "; say it shorter, or leave a detail to the caption"))


def _sha(p: Path) -> str:
    import hashlib

    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def _last_build(rec: dict) -> Path | None:
    rounds = rec.get("rounds") or []
    return Path(rounds[-1]["lint_file"]).parent if rounds and rounds[-1].get("lint_file") else None


def _kept(rec: dict) -> list[str]:
    """Warnings of the last build that are fixed, never kept (rules.NEVER_KEPT), unless the user asked for that build."""
    from .rules import NEVER_KEPT
    build = _last_build(rec)
    if rec.get("path") != "render" or build is None or rec["rounds"][-1].get("by_user") or not (build / "fig.lint.json").is_file():
        return []
    found = json.loads((build / "fig.lint.json").read_text(encoding="utf-8")).get("findings") or []
    return [f"build/{build.name} still has `{f['code']}`, which is fixed, not listed as open: {f['message']}" for f in found
            if f.get("severity") == "warn" and f.get("code") in NEVER_KEPT]


def deliver(run_dir, out) -> list[Path]:
    """Copy the last round's figure files and the report to ``out`` and record their hashes, so the final
    check can prove the delivered files are the reviewed build."""
    import shutil

    d, out = Path(run_dir), Path(out)
    rec = _read(d)
    build = _last_build(rec)
    if build is None:
        raise PaperFigError("no build round recorded — `paperfig run round` before delivering")
    if kept := _kept(rec):
        raise PaperFigError("; ".join(kept) + " — change the scene, build, record it (`run round --critic-of`), then deliver")
    out.mkdir(parents=True, exist_ok=True)
    copied, files = [], {}
    for name in DELIVER_FILES:
        src = build / name
        if not src.is_file():
            raise PaperFigError(f"last round's {src} is missing")
        shutil.copyfile(src, out / name)
        files[name] = _sha(src)
        copied.append(out / name)
    lint = json.loads((build / "fig.lint.json").read_text(encoding="utf-8")) if (build / "fig.lint.json").is_file() else {}
    for fig in (lint.get("stats") or {}).get("module_figures") or []:  # the plan's own-figure modules (build_figures)
        for ext in ("drawio", "png", "pdf", "lint.md"):
            if not (build / f"{fig}.{ext}").is_file():
                raise PaperFigError(f"last round's module figure {build / f'{fig}.{ext}'} is missing")
    extra = [f"{fig}.{ext}" for fig in (lint.get("stats") or {}).get("module_figures") or []
             for ext in ("drawio", "png", "pdf", "lint.md", "svg")]
    for name in DELIVER_OPTIONAL + tuple(extra):
        src = build / name
        if src.is_file():
            shutil.copyfile(src, out / name)
            files[name] = _sha(src)
            copied.append(out / name)
    _write_ai_use(d / "report.md" if (d / "report.md").is_file() else out / "report.md", rec, out)
    for extra in ("report.md", "compare.png"):
        for src in (d / extra, out / extra):
            if src.is_file():
                if src.parent != out:
                    shutil.copyfile(src, out / extra)
                copied.append(out / extra)
                break
    if (build / "fig.scene.json").is_file():  # RUN is a cache: what the figure is built from goes with the figure
        from .rebuild import bundle
        copied.append(bundle(build / "fig.scene.json", out / "source", [
            d / "facts.json", d / "analysis.draft.json", d / "analysis.code.json", d / "inputs" / "method.txt",
            d / "inputs" / "notation.json"]))
    tex = figure_tex(out, rec)
    if tex is not None:
        copied.append(tex)
    rec["delivered"] = {"dir": str(out.resolve()), "round": rec["rounds"][-1]["n"], "files": files, "at": _now()}
    _write(d, rec)
    return copied


def _write_ai_use(report: Path, rec: dict, out: Path) -> None:
    """The report's `## AI use`, written from the run's own record so it is never forgotten; a second delivery renews it."""
    from . import policy
    if not report.is_file():
        return
    scene = out / "fig.scene.json"
    text = re.sub(r"\n*^## AI use\s*\n.*?(?=^## |\Z)", "\n\n", report.read_text(encoding="utf-8"), flags=re.S | re.M)
    report.write_text(text.rstrip() + "\n\n" + policy.section(rec, json.loads(scene.read_text(encoding="utf-8"))
                                                             if scene.is_file() else {}), encoding="utf-8")


def _latex(text: str) -> str:
    from .page import latex
    return latex(text)


def _plain(tex: str) -> str:
    """The caption for a screen reader (acmart's \\Description): no markup commands."""
    return re.sub(r"\\(?:textit|textbf|textsubscript|textsuperscript)\{([^{}]*)\}", r"\1", tex)


def _ai_use(report: Path) -> str:
    text = report.read_text(encoding="utf-8")
    return "AI use" + text.split("\n## AI use", 1)[1].split("\n## ", 1)[0] if "\n## AI use" in text else ""


def figure_tex(out, rec) -> Path | None:
    """`figure.tex` beside the delivered figure: the LaTeX float with the PDF at its column width, the report's caption
    draft and a label, ready to \\input (user, 2026-12-12)."""
    out = Path(out)
    report, scene = out / "report.md", out / "fig.scene.json"
    if not report.is_file() or not (out / "fig.pdf").is_file():
        return None
    m = re.search(r"^## Caption draft\s*\n(.*?)(?=^## |\Z)", report.read_text(encoding="utf-8"), re.S | re.M)
    para = m.group(1).strip().split("\n\n")[0] if m else ""  # the caption paragraph, not the notes after it
    caption = _latex(" ".join(para.split())) if para else "(the report has no caption draft)"
    width = None
    if scene.is_file():
        sc = json.loads(scene.read_text(encoding="utf-8"))
        width = sc.get("width") or ("double" if float(sc.get("print_width_in") or 0) >= 5.5 else None)
    double = width == "double"
    title = ((rec.get("paper") or {}).get("title") or "method").split(":")[0]
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:30] or "method"
    kind = (rec.get("figure") or {}).get("type") or "overview"
    formats = json.loads((Path(__file__).resolve().parent.parent / "kb" / "formats.json").read_text(encoding="utf-8"))["venues"]
    page = 1 if (formats.get(str((rec.get("figure") or {}).get("venue"))) or {}).get("columns") == 1 else 2
    env, column = ("figure*" if page == 2 else "figure", "\\textwidth") if double else ("figure", "\\linewidth")
    body = (f"% paper-figure: the {kind} figure, sized for {'the full text width' if double else 'one column'}.\n"
            "% The caption's symbols are math ($\\delta$, needs amssymb): replace them with your paper's macros.\n"
            + "".join(f"% {line}\n" for line in _ai_use(report).splitlines() if line.strip())
            + f"\\begin{{{env}}}[t]\n  \\centering\n"
            f"  \\includegraphics[width={column}]{{fig.pdf}}\n"
            + (f"  \\Description{{{_plain(caption)}}}\n" if str((rec.get("figure") or {}).get("venue")).startswith("acm") else "")
            + f"  \\caption{{{caption}}}\n  \\label{{fig:{slug}-{kind}}}\n\\end{{{env}}}\n")
    (out / "figure.tex").write_text(body, encoding="utf-8")
    return out / "figure.tex"


REVIEW_SCORES = ("design_quality", "originality", "function", "faithfulness")


def concept_digest(plan: dict) -> str:
    """What the design review judged: the chosen form, every module's depth and the structure's forms. A redraw that
    changes any of them is a new concept and needs its own review (user, 2026-11-29: two I-FP-INR redraws were
    built on v1's design review, and the architecture problem of the first went unnamed)."""
    import hashlib
    key = {"chosen": plan.get("chosen"),
           "depth": sorted([str(x.get("id")), str(x.get("as"))] for x in plan.get("depth") or []),
           "forms": sorted([str(r.get("type")), str(r.get("form", ""))]
                           for r in (plan.get("structure") or {}).get("relations") or [])}
    return hashlib.sha1(json.dumps(key, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]


def _design_review_problems(d: Path) -> list[str]:
    """A v2 run is reviewed once at the design stage (agents/reviewer.md, STAGE=design) and answers every high /
    medium issue in it (user, 2026-11-28: an independent reviewer that shares everything and gives feedback)."""
    try:
        plan = json.loads((d / "figure_plan.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if plan.get("brief_version") != 2:
        return []
    f = d / "critic" / "design.json"
    if not f.is_file():
        return ["missing critic/design.json — dispatch the reviewer with STAGE=design before the blueprint"]
    try:
        r = json.loads(f.read_text(encoding="utf-8"))
    except ValueError as e:
        return [f"critic/design.json: unreadable ({e})"]
    out = []
    if r.get("stage") != "design":
        out.append("critic/design.json: stage is not 'design'")
    now = concept_digest(plan)
    if r.get("concept") != now and now not in (r.get("acked") or []):
        out.append(f"critic/design.json reviewed concept {r.get('concept') or '(none recorded)'}, the plan is now "
                   f"{now}: dispatch the reviewer with STAGE=design on this concept (CONCEPT={now}); if the change only "
                   "applies that review's resolutions, add the digest to its `acked` list")
    miss = [k for k in REVIEW_SCORES if not isinstance((r.get("scores") or {}).get(k), (int, float))]
    if miss:
        out.append(f"critic/design.json: scores lack {', '.join(miss)}")
    for i in r.get("issues") or []:
        if i.get("severity") in ("high", "medium") and word_count(i.get("resolution")) < 2:
            out.append(f"critic/design.json: issue {i.get('id')} ({i.get('severity')}) has no resolution — "
                       "write 'applied: …' or 'declined: why'")
    return out


CONCEPT_SCORES = ("contribution", "clarity", "craft")


def chosen_render(rec: dict) -> str | None:
    """The letter of the render the last `concept` decision picked: 'B (concept-b.png)' -> 'b'."""
    dec = [x for x in rec.get("decisions", []) if x.get("point") == "concept"]
    if not dec:
        return None
    t = str(dec[-1].get("decision") or "")
    named = {x.lower() for x in re.findall(r"concept-([a-z])\b", t, re.I)}
    named |= {x.lower() for x in re.findall(r"\b(?:concept|option|render)\s+([A-Za-z])\b", t, re.I)}
    m = re.match(r"\s*([A-Za-z])\b", t)
    if m and not re.match(r"\s*a\s+[a-z]{2,}", t, re.I):  # "B (concept-b.png)", not "a mix of…"
        named.add(m.group(1).lower())
    return named.pop() if len(named) == 1 else None  # none, or two that disagree: the gate asks for a clear one


def _concept_review_problems(d: Path, rec: dict, letters: list[str]) -> list[str]:
    """The three renders are compared cold before the pick (agents/concept-critic.md): which composition makes the
    contribution readable and what each would need — and the picked one's changes are each applied or declined
    (2026-12-13: a figure can pass every faithfulness check and still be an ordinary pipeline that buries the idea)."""
    f = d / "concepts" / "review.json"
    if not f.is_file():
        return ["missing concepts/review.json — dispatch concept-critic on the renders before the user picks (④3)"]
    try:
        r = json.loads(f.read_text(encoding="utf-8"))
    except ValueError as e:
        return [f"concepts/review.json: unreadable ({e})"]
    from . import must_show
    ms = must_show.of_run(d)[0] if must_show.applies(rec) else None
    points = [x["id"] for x in must_show.essential(ms or {})]
    out = []
    rs = r.get("renders") if isinstance(r.get("renders"), dict) else {}
    for k in letters:
        x = rs.get(k)
        if not isinstance(x, dict):
            out.append(f"concepts/review.json: render '{k}' was not reviewed")
            continue
        sc = x.get("scores") or {}
        bad = [n for n in CONCEPT_SCORES if not (isinstance(sc.get(n), (int, float)) and 1 <= sc[n] <= 5)]
        if bad:
            out.append(f"concepts/review.json: render '{k}' lacks a 1–5 score for {', '.join(bad)}")
        if points:
            out += must_show.first_look(x.get("first_look"), f"concepts/review.json: render '{k}'")
            left = [i for i in points if (x.get("must_show") or {}).get(i) not in ("yes", "partly", "no")]
            if left:
                out.append(f"concepts/review.json: render '{k}': `must_show` lacks {', '.join(left)} (yes | partly | no)")
    if sorted(r.get("ranking") or []) != sorted(letters):
        out.append(f"concepts/review.json: ranking must order every render once ({', '.join(letters)})")
    if not any(x.get("point") == "concept" for x in rec.get("decisions", [])):
        return out
    pick = chosen_render(rec)
    if pick is None or pick not in letters:
        out.append("the concept decision names no render — record it as 'B (concept-b.png)'")
        return out
    for i, c in enumerate((rs.get(pick) or {}).get("changes") or []):
        if word_count((c or {}).get("resolution")) < 2:
            out.append(f"concepts/review.json: change {i + 1} for the picked render '{pick}' ("
                       f"{str((c or {}).get('change'))[:70]}) has no resolution — write 'applied: …' or 'declined: why'")
    return out


def _survey_problems(d: Path, rec: dict, final: bool) -> list[str]:
    """A survey figure: its spec loads, every name, year, category and link has its evidence in the draft and .bib
    (errors block, as the build's do), and the last build is of this spec."""
    from .survey import evidence, load

    out = []
    spec_p = d / "survey.json"
    if not spec_p.is_file():
        return ["missing survey.json — the taxonomy or timeline spec (SKILL: survey figures)"]
    try:
        spec = load(spec_p)
    except PaperFigError as e:
        return [str(e)]
    if spec["kind"] != (rec.get("figure") or {}).get("type"):
        out.append(f"survey.json is a {spec['kind']}, the run draws a {(rec.get('figure') or {}).get('type')}")
    text = d / "inputs" / "draft.txt"
    if not text.is_file():
        out.append("missing inputs/draft.txt — the survey's full text (extract without --method-only)")
        text = None
    bib = d / "inputs" / "refs.bib"
    for sev, code, msg in evidence(spec, text, bib if bib.is_file() else None):
        if sev == "error":
            out.append(f"survey.json: {code}: {msg}")
    build = _last_build(rec)
    if build is not None and final:
        built = build / "survey.json"
        if not built.is_file() or _sha(built) != _sha(spec_p):
            out.append("survey.json changed after the last build round — build it again before delivery")
    return out


def _two_level(manifest: Path) -> bool:
    try:
        items = json.loads(manifest.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False  # check_concepts reports an unreadable manifest
    return isinstance(items, list) and any(isinstance(it, dict) and it.get("form") == "two-level" for it in items)


def _detail_rows(content: str) -> list[str]:
    """content.md's Detail panels rows: lines under a 'Detail panels' heading (or bold lead) up to the next heading,
    each a chain with at least two arrows."""
    m = re.search(r"^(?:#+\s*|[-*]\s*\*\*|\*\*)detail panels\b(.*?)(?=^#+\s|\Z)", content, re.I | re.M | re.S)
    return [ln for ln in (m.group(1).splitlines() if m else []) if len(re.findall(r"→|->", ln)) >= 2]


def _render_problems(d: Path, rec: dict, final: bool) -> list[str]:
    """The render path's artifacts, and the scene gate run again on the last build's own scene — a lint file is not
    trusted on its word."""
    out = []
    for rel in ("content.md", "render_check.md", "scene.json"):
        if not (d / rel).is_file():
            out.append(f"missing {rel}")
    cm = d / "content.md"
    if cm.is_file() and "carried sets" not in cm.read_text(encoding="utf-8", errors="replace").lower():
        out.append("content.md: no **Carried sets** section — list each set of parallel items the figure follows "
                   "through stages (count, stages, one hue per member) or write `none` (SKILL ③4)")
    man = d / "concepts" / "manifest.json"
    if man.is_file() and cm.is_file() and _two_level(man) and not _detail_rows(cm.read_text(encoding="utf-8", errors="replace")):
        out.append("content.md: a render is two-level but there is no **Detail panels** section — per opened module, rows "
                   "`what the step acts on → the step → what it produces`, the process the overview does not hold (SKILL ③4)")
    if man.is_file():
        from .rebuild import check_concepts
        st = d / "refs" / "style" / "style.json"
        out.extend(f"concepts/manifest.json: {p}" for p in check_concepts(man, st if st.is_file() else None,
                                                                          renders=2 if rec.get("tier") == "fast" else 3))
    else:
        out.append("missing concepts/manifest.json — the prompts the renders were made from")
    renders = list((d / "concepts").glob("concept-*.png")) if (d / "concepts").is_dir() else []
    if not renders:
        out.append("missing concepts/*.png — the concept renders the user chose from")
    elif len(renders) > 1 and rec.get("tier") != "fast":
        out.extend(_concept_review_problems(d, rec, sorted(p.stem.split("-", 1)[1] for p in renders
                                                           if re.fullmatch(r"concept-[a-z]", p.stem))))
    import hashlib  # a parallel render job can hand back a sibling's picture (2026-12-15): the choice was not real
    by_hash: dict = {}
    for r in renders:
        if re.fullmatch(r"concept-[a-z]", r.stem):
            by_hash.setdefault(hashlib.md5(r.read_bytes()).hexdigest(), []).append(r.name)
    for names in by_hash.values():
        if len(names) > 1:
            out.append(f"concepts: {', '.join(sorted(names))} are the same picture — re-render each alone "
                       "(generate_images_codex.py … --only NAME --overwrite)")
    build = _last_build(rec)
    if build is None:
        return out
    built = build / "fig.scene.json"
    if not built.is_file():
        out.append(f"last round's {built} is missing — build it with `paperfig rebuild build`")
        return out
    newer = [p.parent for p in (d / "build").glob("*/fig.scene.json") if p.parent.resolve() != build.resolve() and p.stat().st_mtime > built.stat().st_mtime]
    out += [f"build/{b.name} was built after the last round's build/{build.name}, and none of these checks reads it: record it (`paperfig run round`) "
            "before anyone is shown it, or delete it" for b in newer]
    from .rebuild import check_scene
    try:
        scene_built = json.loads(built.read_text(encoding="utf-8"))
        want_ga = (rec.get("figure") or {}).get("ga")
        if want_ga and scene_built.get("ga") != want_ga:
            out.append(f"the scene must carry \"ga\": \"{want_ga}\" (the run's graphical-abstract profile) so the "
                       "build enforces the publisher's size, type and font rules")
        facts = d / "facts.json"
        text = d / "inputs" / "method.txt"
        ana = d / "analysis.draft.json"
        for sev, code, msg in check_scene(scene_built, facts if facts.is_file() else None, text if text.is_file() else None,
                                          ana if ana.is_file() else None):
            if sev == "error":
                out.append(f"{built.name}: {code}: {msg}")
    except (OSError, ValueError, PaperFigError) as e:
        out.append(f"{built}: unreadable ({e})")
        return out
    if final:
        from .openpics import uncredited
        out += _kept(rec) + uncredited(d, scene_built, (d / "report.md").read_text(encoding="utf-8") if (d / "report.md").is_file() else "")
    if final and (d / "scene.json").is_file():
        try:
            now = json.loads((d / "scene.json").read_text(encoding="utf-8"))
        except ValueError as e:
            out.append(f"scene.json: unreadable ({e})")
        else:
            if not _same_but_paths(now, scene_built):
                out.append("scene.json changed after the last build round — build and look at it again before delivery")
    return out


def _same_but_paths(a, b) -> bool:
    """The same scene, whatever way a file is written: the copy a build keeps names its render, pictures, stack frames
    and earlier figure by absolute paths, and records its own `built`."""
    if isinstance(a, dict) and isinstance(b, dict):
        keys = (a.keys() | b.keys()) - {"render", "built"}
        return all(k in a and k in b and _same_but_paths(a[k], b[k]) for k in keys)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(map(_same_but_paths, a, b))
    if isinstance(a, str) and isinstance(b, str) and (Path(a).is_absolute() or Path(b).is_absolute()):
        return Path(a).name == Path(b).name
    return a == b


def check(run_dir, final: bool = False) -> list[str]:
    from .artifacts import validate

    d = Path(run_dir)
    rec = _read(d)
    probs = [f"run.json has no '{k}' — was it written by `paperfig run init`?" for k in ("inputs", "decisions", "rounds")
             if not isinstance(rec.get(k), (dict, list))]
    rec.setdefault("inputs", {})
    rec["inputs"] = rec["inputs"] if isinstance(rec["inputs"], dict) else {}
    rec["decisions"] = rec.get("decisions") if isinstance(rec.get("decisions"), list) else []
    rec["rounds"] = rec.get("rounds") if isinstance(rec.get("rounds"), list) else []

    def need(rel):
        if not (d / rel).is_file():
            probs.append(f"missing {rel}")
            return False
        return True

    def val(kind, rel, **kw):
        if need(rel):
            probs.extend(f"{rel}: {p}" for p in validate(kind, d / rel, **kw))

    survey = rec.get("path") == "survey"
    if rec["inputs"].get("draft") and not survey:
        if need("inputs/method.txt"):
            val("draft-analysis", "analysis.draft.json", text=d / "inputs" / "method.txt")
            val("facts", "facts.json", text=d / "inputs" / "method.txt",
                analysis=[d / n for n in ("analysis.draft.json", "analysis.code.json") if (d / n).is_file()],
                repo=rec["inputs"].get("code") or None)  # a mixed run: a fact cites the paper or a file:line
    if not survey and rec["inputs"].get("code"):  # with code, always: the paper-vs-code check needs it (2026-12-15)
        val("code-analysis", "analysis.code.json", repo=rec["inputs"]["code"])
        if not rec["inputs"].get("draft"):  # code-only: facts cite file:line and were never re-checked here
            val("facts", "facts.json", analysis=[d / "analysis.code.json"], repo=rec["inputs"]["code"])
    if rec["inputs"].get("draft") and (d / "analysis.draft.json").is_file() and (d / "analysis.code.json").is_file():
        from .paper_code import resolve_problems  # paper vs code: each difference settled, with its evidence
        try:
            probs.extend(resolve_problems(d, d / "inputs" / "method.txt", rec["inputs"].get("code")))
        except PaperFigError as e:
            probs.append(str(e))
    from . import claims
    for which in claims.KINDS:  # what was understood, and what the last build says, each statement judged against the paper
        build = _last_build(rec)
        scene = build / "fig.scene.json" if build else None
        if claims.applies(rec, which) and (d / "inputs" / "method.txt").is_file() and (
                (d / "analysis.draft.json").is_file() if which == "understanding" else scene is not None and scene.is_file()):
            probs.extend(f"{which}: {p}" for p in claims.check(d, which, scene))
    from . import must_show
    if must_show.applies(rec):
        build = _last_build(rec)
        scene = build / "fig.scene.json" if build else None
        probs.extend(must_show.check(d, json.loads(scene.read_text(encoding="utf-8")) if scene is not None and scene.is_file() else None))
    render = rec.get("path") == "render"
    engine = not render and not survey
    if render:
        probs.extend(_render_problems(d, rec, final))
    elif survey:
        probs.extend(_survey_problems(d, rec, final))
    else:
        val("blueprint", "blueprint.json")
    if engine and (d / "blueprint.json").is_file() and '"generated"' in (d / "blueprint.json").read_text(encoding="utf-8"):
        from .illustrate import check_grounds  # a generated scene must be one the paper or code describes
        try:
            text = d / "inputs" / "method.txt"
            bad = check_grounds(d / "blueprint.json", text if text.is_file() else None, rec["inputs"].get("code"))
        except PaperFigError:
            bad = {}  # an invalid blueprint is reported by its own validation above
        probs.extend(f"blueprint.json: illustration '{k}': {v}" for k, v in bad.items())
    if engine and (rec["inputs"].get("draft") or rec["inputs"].get("code")):
        val("figure-plan", "figure_plan.json", facts=d / "facts.json" if (d / "facts.json").is_file() else None,
            refs=d / "refs" / "refs.json" if (d / "refs" / "refs.json").is_file() else None,
            blueprint=d / "blueprint.json" if (d / "blueprint.json").is_file() else None,
            analysis=[d / n for n in ("analysis.draft.json", "analysis.code.json") if (d / n).is_file()] or None)
    if engine:
        probs.extend(_design_review_problems(d))
    if engine and need("brief.json"):
        try:
            json.loads((d / "brief.json").read_text(encoding="utf-8"))
        except ValueError as e:
            probs.append(f"brief.json: unreadable ({e})")
    if not survey and need("refs/refs.json"):
        probs.extend(f"refs/refs.json: {p}" for p in validate("refs", d / "refs" / "refs.json"))
        try:
            r = json.loads((d / "refs" / "refs.json").read_text(encoding="utf-8"))
            if not r.get("selected") and not r.get("notes"):
                probs.append("refs/refs.json: no reference selected and no note saying why")
        except ValueError:
            pass
    if engine and need("samples/samples.json"):
        try:
            if not json.loads((d / "samples" / "samples.json").read_text(encoding="utf-8")).get("shown"):
                probs.append("samples/samples.json: no style sample was shown")
        except ValueError as e:
            probs.append(f"samples/samples.json: unreadable ({e})")
    if not rec["rounds"]:
        probs.append("no build round recorded (paperfig run round)")
    else:
        last = rec["rounds"][-1]
        if last["lint"].get("error", 1) or not last["lint"].get("ok"):
            probs.append(f"final round {last['n']} still has lint errors — errors block delivery")
    if engine:
        need("brief.md")
    if need("report.md"):
        rep = (d / "report.md").read_text(encoding="utf-8", errors="replace")
        plan_v2 = False
        if (d / "figure_plan.json").is_file():
            try:
                plan_v2 = json.loads((d / "figure_plan.json").read_text(encoding="utf-8")).get("brief_version") == 2
            except (OSError, ValueError):
                pass
        want = REPORT_SECTIONS + (("## Omitted",) if (d / "figure_plan.json").is_file() or render else ()) + \
            (("## Caption draft",) if plan_v2 or render or survey else ())
        miss = [h for h in want if h.lower() not in rep.lower()]
        if miss:
            probs.append(f"report.md lacks section(s): {', '.join(miss)}")
        if rec.get("tier") == "fast" and "fast tier" not in rep.lower():
            probs.append("report.md must say the figure was made on the fast tier (no independent review)")
    have = {x["point"] for x in rec["decisions"]}
    for p in points(rec) if final else points(rec)[:-1]:
        if p not in have:
            probs.append(f"no decision 'paperfig run decide --point {p}' recorded (decision '{p}')")
    if final:
        dl = rec.get("delivered")
        build = _last_build(rec)
        if not dl:
            probs.append("nothing delivered — `paperfig run deliver RUN --out OUT`")
        elif build is not None:
            if dl.get("round") != rec["rounds"][-1]["n"]:
                probs.append(f"delivered round {dl.get('round')} is not the last round {rec['rounds'][-1]['n']}")
            for name, h in dl.get("files", {}).items():
                copy = Path(dl["dir"]) / name
                if not copy.is_file() or _sha(copy) != h or not (build / name).is_file() or _sha(build / name) != h:
                    probs.append(f"delivered {name} is not the last round's build (missing or changed)")
        bp_now, bp_built = d / "blueprint.json", (build / "fig.blueprint.json") if build is not None else None
        if bp_now.is_file() and bp_built is not None and bp_built.is_file() and _sha(bp_now) != _sha(bp_built):
            probs.append("blueprint.json changed after the last build round — build and review it again before delivery")
        pdf = Path(dl["dir"]) / "fig.pdf" if dl and dl.get("dir") else None
        if pdf is not None and pdf.is_file():
            try:
                from pypdf import PdfReader
                n = len(PdfReader(str(pdf)).pages)
            except Exception as e:  # noqa: BLE001 — any unreadable PDF is a delivery problem
                probs.append(f"delivered fig.pdf cannot be read: {e}")
            else:
                if n != 1:
                    probs.append(f"delivered fig.pdf has {n} pages — a figure is one page (rebuild the round)")
    return probs
