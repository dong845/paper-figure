"""What the run understood and what the figure says, as statements an independent reader judges against the paper
(2026-12-22, user: a good-looking figure whose content does not match the method is the worst failure).

The facts gate proves that lines join the right parts. It cannot read: a box that averages where the equation sums, a tag
that hands over a quantity its receiver never takes, a panel that groups what the paper separates. And it trusts the
analysis, whose quotes are only checked to exist. So both are written out as plain statements — each part with its words,
its state and **everything** it receives — and `agents/claim-checker.md`, who sees the paper but neither the analysis' quotes nor
the drawing agent's reasons, gives each a verdict with the paper's words. A statement's id carries a hash of its text:
change the figure and only what changed is judged again.

    RUN/critic/<understanding|figure>.claims.json   the statements still to judge (written here)
    RUN/critic/<understanding|figure>-N.json        verdicts (the checker)
    RUN/critic/answers.json                         {statement id: why it stays} for unstated / missing / disputed ones
"""
from __future__ import annotations

import hashlib
import html
import json
import re
from pathlib import Path

from .errors import PaperFigError

KINDS = ("understanding", "figure")
VERDICTS = ("supported", "wrong", "unstated")
STATE = {"frozen": "frozen", "tuned": "partly tuned", "trainable": "trained", "none": "parameter-free"}
SHAPE = {"solid": "block", "stack": "stack", "bars": "row of bars", "picture": "picture", "box": "box", "cells": "grid of cells", "graph": "graph", "curve": "curve"}
ROLE = {"proposed": "new in this paper", "reused": "not claimed as new", "io": "input or output", "op": "operation"}
NEAR = 40.0  # render px between a picture and the label that names it
MEASURE = re.compile(r"\S*\s?×\s?\S*|x\s?\d+")  # "×4", "T×F×6": how often or how large, not what


def words(t) -> str:
    """A label as a reader says it: A<sub>t</sub> → A_t, x<sup>t+1</sup> → x^{t+1}, line breaks → spaces."""
    t = re.sub(r"<br\s*/?>", " ", str(t or ""))
    for _ in range(3):  # an index has its own index: the innermost first
        t = re.sub(r"<(sub|sup)>((?:(?!<su[bp]>).)*?)</\1>", lambda m: "_^"[m[1] == "sup"] + (
            m[2] if re.sub(r"<[^>]+>", "", m[2]).isalnum() else "{" + m[2] + "}"), t)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", t)).split())


def shown(e: dict) -> str:
    """What a drawn structure says by its cells, nodes or bars: a mask with the wrong triangle is a wrong statement."""
    kind = e.get("kind")
    if kind == "bars":
        v = e.get("values") or []
        return f"drawn as {len(v)} bars of relative height " + ", ".join(f"{x:g}" for x in v)
    if kind == "cells":
        from .solids import grid_of
        t = grid_of(e, "#000000")
        size = f"drawn as {len(t)} row{'s' * (len(t) > 1)} × {len(t[0])} column{'s' * (len(t[0]) > 1)} of cells"
        if e.get("rows"):
            means, used = e.get("means") or {}, dict.fromkeys(c[0] for r in t for c in r if c)
            size += ", " + ", ".join(f"{x} = {words(means[x])}" if x in means else f"{x} = a colour of its own" for x in used) if len(used) > 1 else ""
            row = ["".join(c[0] if c else "_" for c in r) for r in t]
        else:
            row = [" ".join(f"{c[0]:g}" if c else "_" for c in r) for r in t]
        most = 144 if e.get("rows") else 0 if e.get("illustrative") else 24  # a pattern is read whole; of many numbers only that they are drawn
        shown_ = len(t) * len(t[0]) <= most and len({c[0] for r in t for c in r if c}) > 1
        if shown_ and e.get("values") and len(t[0]) > 1:  # a softmax whose rows summed to 1.42 passed every check until its author added them up (2026-12-29)
            row = [f"{x} (sum {sum(c[0] for c in r if c):.2f})" for x, r in zip(row, t)]
        return size + (": " + " / ".join(row) if shown_ else "")
    if kind == "graph":
        from .solids import graph_of
        nodes, edges = graph_of(e)
        call = lambda n: words(nodes[n].get("text")) or n  # noqa: E731
        return f"drawn as a graph of {len(nodes)} nodes with the edges " + ", ".join(
            f"{call(x['from'])} {'→' if x['directed'] else '–'} {call(x['to'])}" + (f" ({x['weight']:g})" if "weight" in x else "") for x in edges[:24])
    return ""


def _claim(eid: str, text: str) -> dict:
    return {"id": f"{eid}#{hashlib.sha1(text.encode()).hexdigest()[:6]}", "text": text}


def _gap(a, b) -> float:
    dx = max(b[0] - (a[0] + a[2]), a[0] - (b[0] + b[2]), 0)
    dy = max(b[1] - (a[1] + a[3]), a[1] - (b[1] + b[3]), 0)
    return max(dx, dy)


def labels(scene: dict, legend=()) -> dict[str, str]:
    """{part: the text that names it}, for parts without words of their own: the pairing that puts every label beside its part, best
    over all parts at once (taken one by one, a part gets its neighbour's)."""
    els = {e["id"]: e for e in scene.get("elements", [])}
    import numpy as np
    from scipy.optimize import linear_sum_assignment
    ends = {x for e in scene.get("edges", []) for x in (e["from"], e["to"]) if isinstance(x, str)}  # a text with a line is a part itself
    texts = [e for e in els.values() if e.get("kind") == "text" and e.get("box") and e["id"] not in legend and e["id"] not in ends
             and not MEASURE.fullmatch(words(e.get("text")))]
    boxed = {i for i, e in els.items() if words(e.get("text")) and e.get("kind") not in ("panel", "lane")}
    bare = [e for e in els.values() if e.get("box") and not words(e.get("text")) and not e.get("called") and e.get("kind") not in ("text", "key", "port", "panel", "lane", "dots")
            and not (e.get("depicts") == "icon" and e.get("in") in boxed)]  # an icon in a named box is its mark
    if not texts or not bare:
        return {}
    count = lambda es, p: sum(e.get("in") == p for e in es)  # noqa: E731
    titled = {e["id"] for e in bare if 0 < count(texts, e["id"]) < count(bare, e["id"])}  # fewer labels than parts: they title the group
    level = lambda a, b: a.get("in") == b.get("in") and abs(a["box"][1] - b["box"][1]) < 4 and abs(a["box"][3] - b["box"][3]) < 4  # noqa: E731

    def row(t):  # words that run along several parts of a row are about the row, or name the group that holds it: never one part
        tx, _, tw, _ = t["box"]
        under = [b for b in bare if b["id"] != t.get("in") and _gap(b["box"], t["box"]) <= NEAR and tx <= b["box"][0] + b["box"][2] / 2 <= tx + tw]
        return {b["id"] for a in under if sum(level(a, x) for x in under) > 1 for b in bare if level(a, b)}

    def cell(e, t):  # words as wide as one part of a group's row and in line with it name that part, not the group, from outside too
        (x, _, w, _), (tx, _, tw, _) = e["box"], t["box"]
        return (e.get("in") in els and els[e["in"]].get("in") == t.get("in") and tw <= 1.2 * w and x <= tx + tw / 2 <= x + w
                and _gap(e["box"], t["box"]) <= NEAR and sum(level(e, b) for b in bare) > 1)
    rows = [row(t) for t in texts]
    far = 1e4
    cost = np.full((len(bare), len(texts) + len(bare)), far)
    cost[:, len(texts):] = 2 * NEAR  # a part may stay unlabelled
    for r, e in enumerate(bare):
        x, y, w, h = e["box"]
        for c, t in enumerate(texts):
            if (t.get("in") not in (None, e["id"], e.get("in")) and not cell(e, t) or t.get("in") in titled - {e["id"]} or e["id"] in rows[c]
                    or any(cell(b, t) for b in bare if b.get("in") == e["id"])):
                continue
            tx, ty, tw, th = t["box"]
            gap, dx, dy = _gap(e["box"], t["box"]), abs(x + w / 2 - tx - tw / 2), abs(y + h / 2 - ty - th / 2)
            if t.get("in") == e["id"]:  # a title inside its box, unless it names something in there
                cost[r, c] = NEAR / 2 + (ty - y) / 100  # of two, the upper one
            elif gap <= NEAR:  # beside it and in line with it: above or below, centred; left or right, level
                cost[r, c] = gap + min(dx, dy) + (0 if t.get("in") == e.get("in") else 4)
    return {bare[r]["id"]: texts[c]["id"] for r, c in zip(*linear_sum_assignment(cost)) if c < len(texts) and cost[r, c] < far}


def of_scene(scene: dict) -> list[dict]:
    els = {e["id"]: e for e in scene.get("elements", [])}
    up = {i: e.get("in") for i, e in els.items()}

    def above(i):
        out = []
        while up.get(i) in els:
            i = up[i]
            out.append(i)
        return out
    texts = [e for e in els.values() if e.get("kind") == "text" and e.get("box")]
    codes, legend = {}, set()  # what the legend says a line pattern means
    for k in els.values():
        if k.get("kind") != "key" or not k.get("box"):
            continue
        x, y, w, h = k["box"]
        row = [t for t in texts if t["box"][1] < y + h and t["box"][1] + t["box"][3] > y and -4 <= t["box"][0] - (x + w) <= NEAR]
        if row:
            t = min(row, key=lambda t: t["box"][0])
            legend.add(t["id"])
            if k.get("line"):
                codes[k["line"]] = words(t["text"])
    named = labels(scene, legend)

    def name(i):
        """What a reader calls a part, never its internal id."""
        e = els[i]
        label = words(e.get("text")) or (words(els[named[i]]["text"]) if i in named else "")
        if e.get("kind") == "op":
            return f"operator {e.get('symbol', '+')}" + (f" ({label})" if label else "")
        if label:
            return f"“{label}”"
        if e.get("called"):  # the drawing side's word for a glyph: said to be meant, since nothing on the figure says it
            return f"a part without words, meant as “{words(e['called'])}”"
        if up.get(i) in els and called(up[i]) and els[up[i]].get("kind") not in ("panel", "lane"):
            return f"a part of {name(up[i])}"
        held = [name(c) for c in els if up[c] == i and called(c)]
        return ", ".join(held) or ("“…”" if e.get("kind") == "dots" else f"an unlabelled {SHAPE.get(e.get('kind'), 'part')}")

    def called(i) -> bool:
        return bool(i in named or els[i].get("called") or els[i].get("kind") not in ("text", "key", "port") and words(els[i].get("text")))
    into: dict[str, list] = {}
    out_of = set()
    for e in scene.get("edges", []):
        of = e.get("of") or [None, None]
        a = e["from"] if isinstance(e["from"], str) else of[0]
        b = e["to"] if isinstance(e["to"], str) else of[1]
        if a in els and b in els and a != b:
            into.setdefault(b, []).append((a, words(e.get("label")), e.get("line", "solid"), bool(e.get("each"))))
            out_of.add(a)

    def inputs(i) -> list[str]:
        got = []
        for a, label, line, each in into.get(i, []):
            behind = into.get(els[a].get("joins"), []) if els[a].get("kind") == "port" else None
            s = name(a)
            if behind:  # a pair of tags is one connection: the tag's words, from the part that enters its twin
                s += " from " + " and ".join(name(b) for b, *_ in behind)
            elif behind is None and up.get(a) in els and up[a] not in [i, *above(i)] and called(up[a]) and (called(a) or els[a].get("kind") == "op"):
                s += f" of {name(up[a])}"
            notes = ([label] if label else []) + (["one line per level"] if each else []) + ([f"dashed: {codes[line]}" if line == "dash" else f"{line} line: {codes[line]}"]
                                                  if line in codes else [])
            got.append(s + (f" ({'; '.join(notes)})" if notes else ""))
        return got
    out = []
    for i, e in els.items():
        kind = e.get("kind")
        if kind in ("text", "key", "dots", "port"):
            continue
        if e.get("depicts") == "icon" and i not in named:
            continue
        kids = [c for c in els if up[c] == i]
        got = inputs(i)
        parts = dict.fromkeys(name(c) for c in kids if (called(c) or els[c].get("kind") == "op") and els[c].get("depicts") != "icon")
        group = kind in ("panel", "lane") or (parts and called(i))
        if not (called(i) or got or kind == "op"):
            continue
        s = name(i) + (f", in {name(up[i])}" if up.get(i) in els and called(up[i]) and (called(i) or kind == "op") else "")
        s += f", {shown(e)}" if shown(e) else ""
        if e.get("state") in STATE:
            s += f", drawn as {STATE[e['state']]}"
        if e.get("shape") == "trapezoid":  # the shape says it: an encoder or projector narrows, a decoder widens
            s += ", drawn as " + ("widening (more values out than in)" if e.get("taper") == "out" else "narrowing (fewer values out than in)")
        if got:
            s += ("; enters it as a whole: " if group else "; receives exactly: ") + "; ".join(got)
        elif i in out_of and not group and not any(x in into for x in [*kids, *above(i)]):
            s += "; nothing enters it: the figure shows it as given"
        if parts and group:
            s += ("; groups: " if kind in ("panel", "lane") else "; drawn inside it, as its own parts: ") + ", ".join(parts)
        out.append(_claim(i, s + "."))
    used = set(named.values()) | legend
    for t in texts:
        if t["id"] not in used and words(t["text"]):
            where = name(up[t["id"]]) if up.get(t["id"]) in els else ""  # an unnamed block is named by what it holds
            out.append(_claim(t["id"], f"The figure says “{words(t['text'])}”" + (f" in {where}." if where and not where.startswith("an unlabelled") else ".")))
    if str(scene.get("computed_with") or "").strip():
        out.append(_claim("computed_with", f"The drawn example is computed with {words(scene['computed_with'])}: what is fixed there is the method's own setting, and what is drawn follows from these values."))
    return out


def guessed(scene: dict) -> list[str]:
    """Parts the statements name by the words nearest to them: `called` in the scene settles it where the guess is wrong."""
    els = {e["id"]: e for e in scene.get("elements", [])}
    return [f"{i} → “{words(els[t]['text'])}”" for i, t in labels(scene).items() if els[t].get("in") != i]


def of_analysis(a: dict) -> list[dict]:
    comps = {c["id"]: c for c in a.get("components", [])}
    name = lambda i: comps[i]["name"] if i in comps else str(i)  # noqa: E731
    out = []
    for i, c in comps.items():
        s = f"“{c['name']}” ({ROLE.get(c.get('role'), c.get('role', 'part'))}"
        s += f", part of “{name(c['parent'])}”" if c.get("parent") else ""
        s += f", parameters: {STATE.get(c['params'], c['params'])}" if c.get("params") else ""
        s += f", {c['repeat']['n']} {c['repeat']['of']}" if c.get("repeat") else ""
        s += f"): {c.get('what', '')}"
        flows = [f"“{name(e['from'])}”" + (f" ({e['label']})" if e.get("label") else "") + ("" if e.get("kind", "data") == "data" else f" [{e['kind']}]") + (" [once per level]" if e.get("repeat") else "")
                 for e in a.get("data_flow", []) if e.get("to") == i]
        s += "; receives exactly: " + "; ".join(flows) if flows else ""
        det = [d["text"] for d in c.get("details") or [] if d.get("text")]
        s += "; details: " + "; ".join(det) if det else ""
        out.append(_claim(i, s + "."))
    for x in a.get("losses", []):
        pos = x.get("positives")
        out.append(_claim(f"loss:{x['name']}", f"The loss {x['name']} reads exactly: " + "; ".join(f"“{name(i)}”" for i in x.get("inputs", []))
                          + (f"; positive pairs: {pos}" if pos and pos != "none" else "") + "."))
    for x in a.get("equations", []):
        f = x.get("form") or {}
        terms = "; ".join(f"“{name(t['from'])}”" + (f" × {t['weight']}" if t.get("weight") else "") + (" (detached)" if t.get("detached") else "")
                          for t in f.get("terms", []))
        out.append(_claim(x["id"], f"Equation: {x['text']}" + (f" — a {f['op'].replace('_', ' ')} of {terms}, giving “{name(f['output'])}”"
                                                              if f.get("op", "other") != "other" and f.get("output") else "") + "."))
    for x in a.get("stages", []):
        out.append(_claim(f"stage:{x.get('id', x.get('name'))}", f"{x.get('kind', 'stage')} “{x.get('name')}” holds "
                          + ", ".join(f"“{name(m)}”" for m in x.get("members", []))
                          + ("; optimises " + ", ".join(f"“{name(m)}”" for m in x["losses"]) if x.get("losses") else "") + "."))
    for n, x in enumerate(a.get("train_vs_infer", [])):
        out.append(_claim(f"train:{n}", f"{x['what']}."))
    for n, x in enumerate(a.get("contributions", [])):
        out.append(_claim(f"new:{n}", f"The authors claim as new: {x['text']}."))
    return out


def of_caption(report: str) -> list[dict]:
    m = re.search(r"^## Caption draft\s*\n(.*?)(?=^## |\Z)", report, re.S | re.M)
    para = " ".join((m.group(1).strip().split("\n\n")[0] if m else "").split())
    sentences = re.split(r"(?<=[.!?])(?<!Eq\.)(?<!Fig\.)(?<!Sec\.)(?<!e\.g\.)(?<!i\.e\.)\s+(?=[A-Z(“$\\*])|(?<=[。！？])", para)
    return [_claim("caption", f"The caption says: “{s.strip()}”") for s in sentences if s.strip()]


CAPTION_LINES, CHARS_PER_IN = 6, 18.5  # two delivered captions set by LaTeX: 18.2 and 18.6 characters of draft per inch of line


def caption_note(report: str, width_in: float) -> str:
    """Said while the caption can still be cut for nothing: after the check, each cut is another round of the checker."""
    n = sum(len(c["text"]) - len("The caption says: “”") + 1 for c in of_caption(report)) / (CHARS_PER_IN * width_in)
    return (f"the caption draft is about {n:.0f} lines at {width_in:g} in (aim: {CAPTION_LINES}): cut it before the checker reads it"
            if round(n) > CAPTION_LINES + 1 else "")


def _judged(files: list[dict]) -> dict:
    return {v.get("id"): v for f in files for v in f.get("verdicts") or [] if isinstance(v, dict)}  # a later file wins


def unjudged(claims: list[dict], files: list[dict], text: str | None = None) -> list[dict]:
    """No verdict yet, or (given the paper's text) one whose quote the paper does not contain."""
    from .artifacts import normalise, quote_in
    done, paper = _judged(files), normalise(text or "")

    def judged(v):
        return v.get("verdict") in VERDICTS and (text is None or v["verdict"] == "unstated" or quote_in(str(v.get("quote", "")), paper))
    return [c for c in claims if not judged(done.get(c["id"]) or {})]


def problems(claims: list[dict], files: list[dict], answers: dict, text: str) -> list[str]:
    from .artifacts import normalise, quote_fault, quote_in
    paper, done, out = normalise(text), _judged(files), []
    cut = lambda q: " ".join(str(q or "").split())[:160]  # noqa: E731
    said = lambda i: len(normalise(str(answers.get(i) or ""))) >= 6  # noqa: E731 — a reason in any language, not "ok"
    for c in claims:
        v, i = done.get(c["id"]) or {}, c["id"]
        if v.get("verdict") not in VERDICTS:
            out.append(f"{i}: no verdict — {c['text']}")
        elif v["verdict"] == "unstated":
            if not said(i):
                out.append(f"{i}: the paper does not state it — {c['text']} Take it out, or say in critic/answers.json why it stays")
        elif not quote_in(str(v.get("quote", "")), paper):
            out.append(f"{i}: the verdict's quote is {quote_fault(str(v.get('quote', '')), paper)}: “{cut(v.get('quote'))}”")
        elif v["verdict"] == "wrong":
            a = answers.get(i)
            if not (isinstance(a, dict) and str(a.get("why", "")).strip() and quote_in(str(a.get("quote", "")), paper)):
                out.append(f"{i}: wrong — {c['text']} The paper: {v.get('says', '')} (“{cut(v['quote'])}”). Correct it, or dispute it in "
                           "critic/answers.json with {why, quote}"
                           + (f" — its quote is {quote_fault(str(a['quote']), paper)}" if isinstance(a, dict) and a.get("quote") else ""))
    part = lambda x: str(x).split("#")[0]  # noqa: E731
    listed = {part(c["id"]) for c in claims}
    for n, f in enumerate(files):
        gone = {part(v.get("id")) for g in files[:n + 1] for v in g.get("verdicts") or []} - listed  # the fix took the part out: nothing lacks it
        later = {part(v.get("id")) for g in files[n + 1:] for v in g.get("verdicts") or []}  # judged again: it says what is still missing
        for m in f.get("missing") or []:
            i = _claim("missing", str(m.get("text")))["id"]
            if not said(i) and part(m.get("part")) not in later | gone:
                out.append(f"{i}: left out at “{m.get('part', '')}” — {m.get('text')} (“{cut(m.get('quote'))}”). Put it in, or say in "
                           "critic/answers.json where the reader finds it or why it is not needed")
    return out


def applies(rec: dict, which: str) -> bool:
    """Runs since 2026-12-22 that read a draft; the fast tier checks the figure only."""
    if not rec.get("claims") or not (rec.get("inputs") or {}).get("draft"):
        return False
    return rec.get("path") == "render" if which == "figure" else rec.get("path") != "survey" and rec.get("tier") != "fast"


def _load(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except ValueError as e:
        raise PaperFigError(f"{p}: unreadable ({e})") from e


def _of_run(d: Path, which: str, scene: Path | None = None) -> list[dict]:
    if which == "understanding":
        return of_analysis(_load(d / "analysis.draft.json"))
    from .run import _last_build, _read
    if scene is None:
        build = _last_build(_read(d))
        scene = d / "scene.json" if (d / "scene.json").is_file() else build / "fig.scene.json" if build else None
    if scene is None or not Path(scene).is_file():
        raise PaperFigError(f"{d}: no scene.json and no build yet — nothing to state")
    report = d / "report.md"
    return of_scene(_load(Path(scene))) + (of_caption(report.read_text(encoding="utf-8")) if report.is_file() else [])


def _text(d: Path) -> str:
    from .artifacts import source_text
    return source_text(d / "inputs" / "method.txt")


def _files(d: Path, which: str) -> list[dict]:
    fs = sorted((d / "critic").glob(f"{which}-*.json"), key=lambda p: [int(n) for n in re.findall(r"\d+", p.stem)])
    return [_load(p) for p in fs]


def write(run_dir, which: str) -> list[dict]:
    """All statements; the ones without a verdict go to critic/<which>.claims.json for the checker."""
    d = Path(run_dir)
    claims = _of_run(d, which)
    (d / "critic").mkdir(exist_ok=True)
    (d / "critic" / f"{which}.claims.json").write_text(
        json.dumps({"of": which, "claims": unjudged(claims, _files(d, which), _text(d))}, indent=1, ensure_ascii=False), encoding="utf-8")
    return claims


def check(run_dir, which: str, scene: Path | None = None) -> list[str]:
    d = Path(run_dir)
    answers = _load(d / "critic" / "answers.json") if (d / "critic" / "answers.json").is_file() else {}
    return problems(_of_run(d, which, scene), _files(d, which), answers, _text(d))
