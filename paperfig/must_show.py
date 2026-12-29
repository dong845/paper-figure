"""What a reader must be able to take from the figure, listed by someone who has read only the paper (agents/must-show.md, 2026-12-25).

Every other gate compares the figure with this run's own analysis and spec, so a point the run never thought of passes them
all: beside the authors' figure two blind figures turned out to lack an encoder's levels, the times a claim of speed rests
on, a real example. A reader given nothing but the method text named seven of those eight in half a minute. And a point can
leave with a mistake: the times were drawn, from the wrong benchmark, and the fix build deleted them.

    RUN/must_show.json          the claim, the points with their quotes, two forms, what to ask the authors (the agent)
    RUN/must_show.answers.json  {point: {"in": [element ids], "words": "as drawn"} or {"left": why}, question: what came of it}

Each essential point stays drawn in every build, or is left out on purpose; a useful one may go, but not in silence."""
from __future__ import annotations

import json
import re
from pathlib import Path

from .errors import PaperFigError

FILE, ANSWERS = "must_show.json", "must_show.answers.json"
KINDS = ("mechanism", "hand-over", "count", "condition", "number", "example")
READ = ("number", "condition")  # a reader takes these from words, never from a shape
FORMS = {"one-plane": "one main line, the new part opened in its place", "axis": "everything at its place on one axis (time, space, frequency)",
         "on-data": "one real example followed through the steps", "loop": "a cycle that comes back to itself",
         "lanes": "parallel streams side by side", "stages": "one band per stage", "compare": "before and after, or theirs and ours",
         "two-level": "an overview, and a panel for each part it opens"}
ESSENTIAL, POINTS, ASK = (4, 8), 12, 5


def applies(rec: dict) -> bool:
    """Runs since 2026-12-25 that draw from a text; the fast tier leaves the agent out."""
    return bool(rec.get("must_show") and rec.get("path") == "render" and rec.get("tier") != "fast" and (rec.get("inputs") or {}).get("draft"))


def essential(ms: dict) -> list[dict]:
    return [x for x in ms.get("items") or [] if x.get("need") == "essential"]


def forms(ms: dict) -> list[str]:
    return [f.get("form") for f in ms.get("forms") or [] if isinstance(f, dict)]


def faults(ms: dict, text: str) -> list[str]:
    from .artifacts import normalise, quote_fault, quote_in
    paper, out = normalise(text), []
    items, n = ms.get("items") or [], len(essential(ms))
    if not str(ms.get("claim") or "").strip():
        out.append("no `claim`: the one sentence the figure has to prove")
    if not ESSENTIAL[0] <= n <= ESSENTIAL[1] or len(items) > POINTS:
        out.append(f"{n} essential of {len(items)} points — {ESSENTIAL[0]} to {ESSENTIAL[1]} essential ones, at most {POINTS} in all: "
                   "a figure teaches a few things, choose them")
    ids = [x.get("id") for x in items + (ms.get("ask") or [])]
    if len(set(ids)) != len(ids) or not all(ids):
        out.append("every point and question needs an id of its own")
    for x in items:
        q = str(x.get("quote") or "")
        if x.get("kind") not in KINDS or x.get("need") not in ("essential", "useful") or not str(x.get("text") or "").strip():
            out.append(f"{x.get('id')}: needs `text`, `need` (essential | useful) and `kind` ({', '.join(KINDS)})")
        if not quote_in(q, paper):
            out.append(f"{x.get('id')}: its quote is {quote_fault(q, paper)}")
        elif x.get("kind") == "number" and not re.search(r"\d", q):
            out.append(f"{x.get('id')}: a number whose quote holds none")
    fs = forms(ms)
    if len(fs) != 2 or len(set(fs)) != 2:
        out.append("`forms` names two different forms, the better one first")
    out += [f"form {f!r} is not one of {', '.join(FORMS)}" for f in fs if f not in FORMS]
    if len(ms.get("ask") or []) > ASK:
        out.append(f"at most {ASK} questions to the authors")
    return out


def _said(scene: dict, ids: list[str]) -> str:
    """The words on these parts, on what they hold and on the lines that touch them."""
    from .claims import words
    els, inside = {e["id"]: e for e in scene.get("elements", [])}, set(ids)
    for _ in els:
        more = {i for i, e in els.items() if e.get("in") in inside} - inside
        if not more:
            break
        inside |= more
    said = [e.get("text") for i, e in els.items() if i in inside]
    said += [e.get("label") for e in scene.get("edges", []) if {str(e.get("from")), str(e.get("to"))} & inside]
    return " ".join(words(t) for t in said)


def open_points(ms: dict, answers: dict, scene: dict) -> list[str]:
    from .artifacts import normalise
    have, out = {e["id"] for e in scene.get("elements", [])}, []
    for x in ms.get("items") or []:
        x = dict(x, text=str(x["text"]).rstrip(" .") + ".")
        i, a = x["id"], answers.get(x["id"])
        a = a if isinstance(a, dict) else {}
        if not a and x["need"] != "essential":
            out.append(f"{i}: useful, and nobody says where it went — {x['text']} In {ANSWERS}: {{\"in\": [ids]}} when it is drawn, {{\"left\": why}} "
                       "when it is not (\"caption\" is a reason)")
            continue
        if a.get("left") is not None:
            if len(normalise(str(a["left"]))) < 6:
                out.append(f"{i}: left out, but not why — {x['text']}")
            continue
        ids, w = a.get("in") or [], str(a.get("words") or "")
        gone = [k for k in ids if k not in have]
        if not ids or gone:
            out.append(f"{i}: {'its part(s) ' + ', '.join(gone) + ' left the figure' if gone else 'not drawn'} — {x['text']} Draw it, or say in "
                       f"{ANSWERS} which parts show it now ({{\"in\": [ids]}}) or why the figure does without it ({{\"left\": why}})")
        elif x["kind"] in READ and not w:
            out.append(f"{i}: a {x['kind']} is read from words: add the `words` that say it, as drawn — {x['text']}")
        elif w and normalise(w) not in normalise(said := _said(scene, ids)):
            if all(normalise(k) in normalise(said) for k in w.split()):
                out.append(f"{i}: “{w}” stands on {', '.join(ids)} in more than one label, or in another order: give as `words` one unbroken piece of one label")
                continue
            out.append(f"{i}: “{w}” is not among the words drawn on {', '.join(ids)} (`words` copies them from the label) — {x['text']} A wrong value is replaced by the right one, not taken out; "
                       f"a point the figure gives up needs its reason in {ANSWERS}")
    return out


def _load(p: Path) -> dict:
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
    except ValueError as e:
        raise PaperFigError(f"{p}: unreadable ({e})") from e
    if not isinstance(d, dict):
        raise PaperFigError(f"{p}: must hold one JSON object")
    return d


def of_run(run_dir) -> tuple[dict | None, dict]:
    d = Path(run_dir)
    return _load(d / FILE) if (d / FILE).is_file() else None, _load(d / ANSWERS) if (d / ANSWERS).is_file() else {}


def check(run_dir, scene: dict | None = None) -> list[str]:
    """The list itself and its questions; with a scene, every essential point too."""
    d = Path(run_dir)
    ms, answers = of_run(d)
    if ms is None:
        return [f"missing {FILE} — dispatch must-show with the method text alone (①2)"]
    from .artifacts import source_text
    text = d / "inputs" / "method.txt"
    out = [f"{FILE}: {p}" for p in faults(ms, source_text(text) if text.is_file() else "")]
    out += [f"{ANSWERS}: {q['id']} has no answer — {q.get('text')} (what the user gave, or that nobody could be asked)"
            for q in ms.get("ask") or [] if len(str(answers.get(q.get("id")) or "").strip()) < 4]
    return out + ([f"{FILE}: {p}" for p in open_points(ms, answers, scene)] if scene is not None and not out else [])


def reviewed(run_dir, crit: dict, name, scene: dict | None = None) -> list[str]:
    """The reviewer said what the picture alone teaches: every drawn essential point, and an issue for each it could not read."""
    ms, answers = of_run(run_dir)
    if ms is None:
        return []
    out = first_look(crit.get("first_look"), name)
    g = crit.get("glance")
    if not (scene or {}).get("lead"):
        out.append("the scene names no `lead`: the 3 to 8 parts whose words alone tell the method, in reading order (their type is set larger)")
    elif not (isinstance(g, dict) and str(g.get("told") or "").strip() and g.get("read") in ("yes", "partly", "no")):
        out.append(f"{name}: no `glance` (told: what fig.glance.png alone says the method does; read: is that the claim — yes | partly | no)")
    elif g["read"] == "no" and not any(isinstance(i, dict) and i.get("glance") for i in crit.get("issues") or []):
        out.append(f"{name}: the main line does not tell the method, but no issue names it (`\"glance\": true`)")
    got = {x.get("id"): x.get("read") for x in crit.get("must_show") or [] if isinstance(x, dict)}
    drawn = [x["id"] for x in essential(ms) if not (isinstance(answers.get(x["id"]), dict) and answers[x["id"]].get("left") is not None)]
    missing = [i for i in drawn if got.get(i) not in ("yes", "partly", "no")]
    if missing:
        out.append(f"{name}: `must_show` lacks {', '.join(missing)} — can a reader take the point from the picture (yes | partly | no), and where")
    raised = " ".join(str(i.get("must_show") or "") for i in crit.get("issues") or [] if isinstance(i, dict)).replace(",", " ").split()
    out += [f"{name}: {i} cannot be read from the picture, but no issue names it (`\"must_show\": \"{i}\"`)" for i in drawn if got.get(i) == "no" and i not in raised]
    return out


def first_look(x, name) -> list[str]:
    """Asked before any list of criteria is read: what nobody thought to ask for shows here first."""
    ok = isinstance(x, dict) and str(x.get("lands_on") or "").strip() and len([w for w in x.get("worst") or [] if str(w).strip()]) >= 2
    return [] if ok else [f"{name}: no `first_look` (lands_on: what the eye meets first; worst: the two worst weaknesses, in your own words)"]


def table(ms: dict, answers: dict) -> str:
    rows = []
    for x in ms.get("items") or []:
        a = answers.get(x["id"])
        a = a if isinstance(a, dict) else {}
        where = f"left out: {a['left']}" if a.get("left") is not None else ", ".join(a.get("in") or []) + (f" (“{a['words']}”)" if a.get("words") else "")
        rows.append(f"{x['id']:4} {'' if x.get('need') == 'essential' else '(useful) '}{x['text']}\n       -> {where or 'not answered'}")
    return "\n".join(rows)
