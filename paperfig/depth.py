"""What a figure leaves out of the paper's own modules, judged on the built scene and the analyses: a new module drawn as
a large box of words (`module-bare`), and levels or repeated blocks the text counts drawn as one (`repeat-lost`).

Two blind figures beside the authors' own (2026-12-25): one drew the paper's two new modules as its two emptiest boxes
while their layers stood in the code, the other a many-level encoder-decoder as two shapes and one skip line; no check
could say so, because the count was a phrase in the analysis."""
from __future__ import annotations

import json
import re
from pathlib import Path

BARE_SHARE = 0.04  # of the figure. Of 180 published full-width overviews (2026-12-25) 15 % have a box of words over 5 %,
# mostly empty; 9 % one over 7 %
NEAR = 40.0  # render px between a part and a word about it


def _analyses(path) -> list[dict]:
    out = []
    for p in (Path(path), Path(path).with_name("analysis.code.json")) if path else ():
        try:
            out.append(json.loads(p.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    return out


def _gap(a, b) -> float:
    return max(b[0] - a[0] - a[2], a[0] - b[0] - b[2], b[1] - a[1] - a[3], a[1] - b[1] - b[3], 0)


def _within(rb, eid) -> list:
    out, todo = [], list(rb.els[eid].children)
    while todo:
        c = rb.els[todo.pop()]
        out.append(c)
        todo += c.children
    return out


def problems(rb, analysis) -> list[tuple[str, str, str]]:
    found = _analyses(analysis)
    if not found or rb.ga or rb.s.get("figure_type") in ("taxonomy", "timeline"):
        return []
    comps: dict = {}
    for a in found:  # the draft's word on a part comes first
        for c in a.get("components") or []:
            comps.setdefault(c.get("id"), c)
    into: dict = {i: [i] for i in rb.els}
    for m in (rb.s.get("facts") or {}).get("drawn_as") or []:
        to = m["into"] if isinstance(m.get("into"), list) else [m.get("into")]
        for i in m.get("ids", []):
            into.setdefault(i, []).extend(x for x in to if x in rb.els and x not in into.get(i, []))
    return _bare(rb, comps, into) + _repeats(rb, comps, into, found[0].get("data_flow") or [])


def _bare(rb, comps, into):
    out = []
    w, h = rb.extent()
    for i, c in comps.items():
        for el in (rb.els[x] for x in into.get(i, []) if c.get("role") == "proposed"):
            x, y, bw, bh = el.box
            if el.kind not in ("box", "chip", "panel") or bw * bh < BARE_SHARE * w * h:
                continue
            on = [e for e in rb.els.values() if e.id != el.id and e.kind not in ("lane", "key") and not rb._related(e.id, el.id)
                  and x <= e.box[0] + e.box[2] / 2 <= x + bw and y <= e.box[1] + e.box[3] / 2 <= y + bh] + _within(rb, el.id)
            if any(e.kind != "text" for e in on):
                continue
            parts = [k for k, v in comps.items() if v.get("parent") == i and not into.get(k)]
            out.append(("warn", "module-bare", f"'{el.id}' is new in this paper and takes {bw * bh / (w * h):.0%} of the figure with words "
                        "alone: a reader sees where it sits, not how it works — draw one level of its inside (what enters where, the "
                        "layers in order, what repeats)" + (f"; the analyses have {', '.join(parts[:6])}, drawn nowhere" if parts else
                        "; the analyses record no part of it: look in the method text and the code") + "; or make it as small as its words"))
    return out


def _says(n, words) -> bool:
    return bool(re.search(rf"(?<![\w.]){re.escape(str(n))}(?![\w.]*\w)", re.sub(r"<[^>]+>|[×x*](?=\s?[\dA-Z])|(?<=[\dA-Z])\s?[×x*]|[$\\]", " ", words)))


def _repeats(rb, comps, into, flows):
    out = []
    edges = rb.s.get("edges", [])

    def ends(e):
        of = e.get("of") or [None, None]
        return [x if isinstance(x, str) else of[k] for k, x in enumerate((e["from"], e["to"]))]

    def family(i):
        return {i, *(c.id for c in _within(rb, i))} if i in rb.els else {i}

    def shown(el, n):
        inside = _within(rb, el.id)
        if any(e.kind in ("bars", "stack", "dots") for e in (el, *inside)) or any(
                e.kind == "cells" and str(n) in {str(len(t)), str(len(t[0]))} for e in (el, *inside) for t in [e.spec.get("rows") or e.spec.get("values")]
                ) or str(n).isdigit() and sum(
                e.kind in ("box", "chip", "solid") for e in inside) >= int(n):
            return True
        texts = [e.spec.get("text") for e in (el, *inside)]
        texts += [e.spec.get("text") for e in rb.els.values() if e.kind in ("text", "chip") and _gap(e.box, el.box) <= NEAR]
        texts += [e.get("label") for e in edges if family(el.id) & set(ends(e))]
        return any(_says(n, str(t)) for t in texts if t)

    for i, c in comps.items():
        r = c.get("repeat") or {}
        drawn = [rb.els[x] for x in into.get(i, [])]
        if not r or not drawn or c.get("params") == "frozen" or any(shown(e, r["n"]) for e in drawn) or str(r["n"]).isdigit() and len(drawn) >= int(r["n"]):
            continue
        how = ("draw its levels (kind \"bars\", one value per level) or " if r.get("of") == "levels" else "") + f"write ×{r['n']} on it"
        out.append(("warn", "repeat-lost", f"'{drawn[0].id}' has {r['n']} {r.get('of', 'blocks')} in the paper (“{str(r.get('quote', ''))[:80]}”) "
                    f"and is drawn as one: {how} (its number is looked for on the part, on its lines and within {NEAR:.0f} px of it)"))
    for f in flows:
        if not f.get("repeat"):
            continue
        a, b = (set().union(*(family(x) for x in into.get(f[k], []))) for k in ("from", "to"))
        lines = [e for e in edges if ends(e)[0] in a and ends(e)[1] in b]
        if len(lines) == 1 and not lines[0].get("each") and not re.search(r"\d|×|\b(each|every|per)\b|每", str(lines[0].get("label") or "")):
            out.append(("warn", "repeat-lost", f"{f['from']} → {f['to']} runs once per level in the paper and is drawn as one unmarked line — "
                        "`\"each\": true` between two `bars` draws one per level; between boxes, say how many in its label"))
    return out
