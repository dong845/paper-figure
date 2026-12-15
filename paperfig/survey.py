"""Survey figures, a taxonomy tree and a timeline, laid out from structured data (2026-12-15).

A survey's taxonomy or timeline is dense structured text: dozens of method names, years and categories. An image
model misspells exactly that, so these figures are not drawn from a render. The agent writes a spec from the draft
(`survey.json`): nodes with a label, a parent (taxonomy) or a year and category (timeline), a citation key, and
links for lineage. Every name, year, category and link is checked against the draft and its .bib. The layout is
computed here and written as a rebuild scene on a blank canvas, so the figure is native draw.io and every build
check applies.

Spec:
  {"kind": "taxonomy" | "timeline", "title": "…" (optional),
   "nodes": [{"id", "label", "parent" (taxonomy), "year", "month" (timeline), "category" (timeline), "cite",
              "quote", "ref"}],
   "links": [{"from", "to", "label", "quote", "ref"}]}
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .errors import PaperFigError

KINDS = ("taxonomy", "timeline")
K = 0.25  # pt per canvas px: type sizes below are in px (30 px = 7.5 pt at the print width)
LABEL, BOLD, TITLE = 30.0, 32.0, 36.0
PAD_X, PAD_Y, GAP_X, GAP_Y = 14.0, 8.0, 56.0, 14.0
INK, LINE = "#1f2937", "#4b5563"
# Okabe–Ito without black (kb/palettes.json): one colour per top-level branch or timeline category
HUES = ("#0072B2", "#E69F00", "#009E73", "#CC79A7", "#56B4E9", "#D55E00", "#F0E442")


def _tint(hex_, a):
    h = hex_.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return "#{:02x}{:02x}{:02x}".format(*(round(c * a + 255 * (1 - a)) for c in (r, g, b)))


def _dark(hex_, f=0.55):
    h = hex_.lstrip("#")
    return "#{:02x}{:02x}{:02x}".format(*(round(int(h[i:i + 2], 16) * f) for i in (0, 2, 4)))


# ---------------------------------------------------------------------------------------------------- the spec
def load(path) -> dict:
    """The spec, with every structural problem reported at once (unknown kind, duplicate or missing ids, a parent
    that does not exist, a cycle, more than one root, a timeline node without a year)."""
    try:
        spec = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        raise PaperFigError(f"cannot read {path}: {e}") from e
    probs = []
    if not isinstance(spec, dict) or spec.get("kind") not in KINDS:
        raise PaperFigError(f"{path}: 'kind' must be one of {', '.join(KINDS)}")
    nodes = spec.get("nodes")
    if not isinstance(nodes, list) or not nodes:
        raise PaperFigError(f"{path}: 'nodes' must be a non-empty list")
    ids = {}
    for i, n in enumerate(nodes):
        if not isinstance(n, dict) or not isinstance(n.get("id"), str) or not n["id"]:
            probs.append(f"node {i}: needs a string id")
            continue
        if n["id"] in ids:
            probs.append(f"node '{n['id']}': duplicate id")
        if not str(n.get("label") or "").strip():
            probs.append(f"node '{n['id']}': needs a label")
        ids[n["id"]] = n
    if spec["kind"] == "taxonomy":
        roots = [n for n in ids.values() if not n.get("parent")]
        if len(roots) != 1:
            probs.append(f"a taxonomy has exactly one root (a node without parent); found {len(roots)}: "
                         + ", ".join(r["id"] for r in roots[:5]))
        for n in ids.values():
            if n.get("parent") and n["parent"] not in ids:
                probs.append(f"node '{n['id']}': parent '{n['parent']}' does not exist")
        for n in ids.values():  # a cycle never reaches the root
            seen, x = set(), n
            while x is not None and x.get("parent"):
                if x["id"] in seen:
                    probs.append(f"node '{n['id']}': its parents form a cycle")
                    break
                seen.add(x["id"])
                x = ids.get(x["parent"])
    else:
        for n in ids.values():
            y = n.get("year")
            if not isinstance(y, int) or not 1800 <= y <= 2200:
                probs.append(f"node '{n['id']}': a timeline node needs an integer year, got {y!r}")
            m = n.get("month")
            if m is not None and (not isinstance(m, int) or not 1 <= m <= 12):
                probs.append(f"node '{n['id']}': month must be 1–12, got {m!r}")
    for j, ln in enumerate(spec.get("links") or []):
        if not isinstance(ln, dict) or ln.get("from") not in ids or ln.get("to") not in ids or ln.get("from") == ln.get("to"):
            probs.append(f"link {j}: 'from' and 'to' must name two different nodes")
    if probs:
        raise PaperFigError(f"{path}:\n  " + "\n  ".join(probs))
    return spec


def parse_bib(text: str) -> dict:
    """{key: {"year": int | None, "title": str}} from a .bib file (entries @type{key, field = {…} or "…" or 2023})."""
    out = {}
    for m in re.finditer(r"@\w+\s*\{\s*([^,\s]+)\s*,(.*?)(?=\n\s*@|\Z)", text, re.S):
        body = m.group(2)
        y = re.search(r"\byear\s*=\s*[{\"]?\s*(\d{4})", body, re.I)
        t = re.search(r"\btitle\s*=\s*[{\"](.+?)[}\"]\s*,?\s*\n", body, re.I | re.S)
        out[m.group(1)] = {"year": int(y.group(1)) if y else None, "title": re.sub(r"[{}\s]+", " ", t.group(1)).strip() if t else ""}
    return out


def evidence(spec: dict, text_path=None, bib_path=None) -> list[tuple[str, str, str]]:
    """Each node, year, category and link against the draft and its .bib. Errors: a citation key the .bib does not
    have, a year the .bib contradicts, a category or link with no evidence in the draft. Warnings: a name the draft
    never writes (often an abbreviation), years nothing could verify."""
    from .artifacts import normalise, quote_in

    text = normalise(Path(text_path).read_text(encoding="utf-8", errors="replace")) if text_path else None
    bib = parse_bib(Path(bib_path).read_text(encoding="utf-8", errors="replace")) if bib_path else None
    out = []
    if text is None:
        out.append(("warn", "survey-unchecked", "no draft text given: names, categories and links are not checked "
                    "against the draft"))
    nodes = {n["id"]: n for n in spec["nodes"]}
    kids = {}
    for n in nodes.values():
        if n.get("parent"):
            kids.setdefault(n["parent"], []).append(n["id"])
    unverified_years = []
    for n in nodes.values():
        lab = re.sub(r"<[^>]+>", "", str(n["label"]))
        q = str(n.get("quote") or "")
        if q and text is not None and not quote_in(q, text):
            out.append(("error", "survey-quote", f"'{n['id']}': the quote is not in the draft: “{q[:70]}”"))
        cite = n.get("cite")
        if cite:
            if bib is not None and cite not in bib:
                out.append(("error", "survey-cite", f"'{n['id']}' ({lab}): cite key '{cite}' is not in the .bib"))
            elif bib is not None and n.get("year") and bib[cite]["year"] and bib[cite]["year"] != n["year"]:
                out.append(("error", "survey-year", f"'{n['id']}' ({lab}): year {n['year']}, but the .bib says "
                            f"{bib[cite]['year']}"))
        if spec["kind"] == "timeline" and not (cite and bib is not None and bib.get(cite, {}).get("year")):
            unverified_years.append(n["id"])
        category = spec["kind"] == "taxonomy" and n["id"] in kids and n.get("parent")
        named = text is not None and normalise(lab) and normalise(lab) in text
        if text is None:
            pass  # reported once above
        elif category and not named and not (q and quote_in(q, text)):
            out.append(("error", "survey-category", f"category '{lab}' ({n['id']}) is not named in the draft — give "
                        "the sentence or heading that defines it as quote"))
        elif not category and n.get("parent", True) and text is not None and not named and not cite:
            out.append(("warn", "survey-label", f"'{lab}' ({n['id']}) is not written in the draft and has no citation"))
    for j, ln in enumerate(spec.get("links") or []):
        q = str(ln.get("quote") or "")
        if text is not None and (not q.strip() or not quote_in(q, text)):
            out.append(("error", "survey-link", f"link {ln['from']} → {ln['to']}: give the draft's sentence that "
                        "states it (quote)"))
    if unverified_years and spec["kind"] == "timeline":
        out.append(("warn", "survey-year", f"{len(unverified_years)} year(s) not checked against a .bib: "
                    + ", ".join(unverified_years[:6]) + (" …" if len(unverified_years) > 6 else "")
                    + " — give --bib and cite keys"))
    return out


# ---------------------------------------------------------------------------------------------------- layout
def _measure(text, size, bold=False):
    from .measure import measure
    return measure(text, size, bold, "Helvetica")


def _wrap(text: str, size: float, width: float, bold=False) -> str:
    """Break a label into lines no wider than `width` (words; characters for unspaced scripts such as Chinese)."""
    words = text.split(" ") if " " in text.strip() else list(text)
    sep = " " if " " in text.strip() else ""
    lines, cur = [], ""
    for w in words:
        trial = (cur + sep + w) if cur else w
        if cur and _measure(trial, size, bold)[0] > width:
            lines.append(cur)
            cur = w
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return "<br>".join(lines)


def _box(text, size, bold, maxw):
    t = _wrap(text, size, maxw - 2 * PAD_X, bold)
    w, h = _measure(t, size, bold)
    return t, min(maxw, w + 2 * PAD_X), h + 2 * PAD_Y


def _taxonomy(spec, W):
    nodes = {n["id"]: n for n in spec["nodes"]}
    kids: dict = {}
    for n in spec["nodes"]:
        if n.get("parent"):
            kids.setdefault(n["parent"], []).append(n["id"])
    root = next(n["id"] for n in spec["nodes"] if not n.get("parent"))
    lists = {p for p, ks in kids.items() if all(k not in kids for k in ks) and p != root}  # leaf methods → one list

    def depth(x):
        d, n = 0, nodes[x]
        while n.get("parent"):
            d, n = d + 1, nodes[n["parent"]]
        return d
    cols = 1 + max(depth(x) for x in nodes if x not in {k for p in lists for k in kids[p]})
    # internal columns share at most half the width; the list column takes the rest
    cap = max(180.0, (W * 0.5 - GAP_X * (cols - 1)) / max(cols, 1))
    colw = [0.0] * cols
    boxes = {}
    for x, n in nodes.items():
        if any(x in kids[p] for p in lists):
            continue
        d = depth(x)
        size, bold = (TITLE, True) if x == root else (BOLD if x in kids else LABEL, x in kids)
        t, w, h = _box(n["label"], size, bold, cap)
        boxes[x] = {"text": t, "w": w, "h": h, "size": size, "bold": bold, "d": d}
        colw[d] = max(colw[d], w)
    left = sum(colw) + GAP_X * cols
    listw = W - left
    if lists and listw < 0.25 * W:
        raise PaperFigError(f"the taxonomy is {cols} levels deep: its category columns leave {listw:.0f} of {W:.0f} px "
                            "for the method lists — shorten the category names, merge a level, or split the figure")
    for p in lists:
        names = [nodes[k]["label"] for k in kids[p]]
        t = _wrap(", ".join(names), LABEL, (listw if cols else W) - 2 * PAD_X)
        w, h = _measure(t, LABEL)
        boxes[p + ".list"] = {"text": t, "w": w + 2 * PAD_X, "h": h + 2 * PAD_Y, "size": LABEL, "bold": False, "d": cols}
    if lists:  # the lists share one width: the longest list's, never more than the room (user, 2026-12-15: short
        lw = min(listw, max(boxes[p + ".list"]["w"] for p in lists))  # lists stretched to the page edge read empty)
        for p in lists:
            boxes[p + ".list"]["w"] = lw
    xs = [sum(colw[:d]) + GAP_X * d for d in range(cols + 1)]
    hue = {}
    for i, k in enumerate(kids.get(root, [])):
        hue[k] = HUES[i % len(HUES)]

    def branch(x):
        while nodes[x].get("parent") and nodes[x]["parent"] != root:
            x = nodes[x]["parent"]
        return hue.get(x)
    els, edges = [], []
    y = [0.0]

    def place(x):  # children first, the parent centred on them (a leaf-list parent sits beside its list)
        b = boxes[x]
        ch = [] if x in lists else kids.get(x, [])
        if x in lists:
            lb = boxes[x + ".list"]
            top = y[0]
            hh = max(b["h"], lb["h"])
            b["y"], lb["y"] = top + (hh - b["h"]) / 2, top + (hh - lb["h"]) / 2
            y[0] += hh + GAP_Y
        elif ch:
            for c in ch:
                place(c)
            first, last = boxes[ch[0]], boxes[ch[-1]]
            b["y"] = (first["y"] + first["h"] / 2 + last["y"] + last["h"] / 2) / 2 - b["h"] / 2
        else:
            b["y"] = y[0]
            y[0] += b["h"] + GAP_Y
    place(root)
    for x, b in boxes.items():
        base = x[:-5] if x.endswith(".list") else x
        h = branch(base) if base != root else None
        fill = "#1f2937" if base == root else _tint(h, 0.16 if x.endswith(".list") else 0.3)
        w = b["w"] if x.endswith(".list") or base == root else colw[b["d"]]  # peers in a column: one width
        el = {"id": x.replace(".", "_"), "kind": "box", "box": [round(xs[b["d"]], 1), round(b["y"], 1),
              round(w, 1), round(b["h"], 1)], "text": b["text"],
              "size": b["size"], "bold": b["bold"], "fill": fill, "stroke": "#1f2937" if base == root else _dark(h, 0.8),
              "color": "#ffffff" if base == root else INK, "align": "left" if x.endswith(".list") else "center",
              "snap": False}
        if x.endswith(".list"):
            el["indent"] = PAD_X
        els.append(el)
    for p, ch in kids.items():
        targets = [p + ".list"] if p in lists else ch
        pb = boxes[p]
        for c in targets:
            cb = boxes[c]
            x0, y0 = xs[pb["d"]] + (pb["w"] if p == root else colw[pb["d"]]), pb["y"] + pb["h"] / 2
            x1, y1 = xs[cb["d"]], cb["y"] + cb["h"] / 2
            xm = x0 + (x1 - x0) / 2 if c.endswith(".list") else xs[pb["d"]] + colw[pb["d"]] + GAP_X / 2
            e = {"from": p, "to": c.replace(".", "_"), "arrow": "none", "color": LINE}
            if abs(y1 - y0) > 1:
                e["via"] = [[round(xm, 1), round(y0, 1)], [round(xm, 1), round(y1, 1)]]
            edges.append(e)
    return els, edges, y[0] - GAP_Y


def _timeline(spec, W):
    nodes = spec["nodes"]
    cats = []
    for n in nodes:
        c = n.get("category") or ""
        if c not in cats:
            cats.append(c)
    t = [n["year"] + ((n.get("month") or 6) - 0.5) / 12 for n in nodes]
    lo, hi = min(t), max(t)
    lo, hi = (lo - 0.5, hi + 0.5) if hi - lo < 1 else (lo - 0.25, hi + 0.25)
    labw = max([_measure(c, BOLD, True)[0] for c in cats if c] + [0]) + 2 * PAD_X if any(cats) else 0
    x0, x1 = labw + GAP_X / 2, W - 10
    X = lambda v: x0 + (v - lo) / (hi - lo) * (x1 - x0)  # noqa: E731
    els, edges = [], []
    y = 0.0
    chips = {}
    for ci, c in enumerate(cats):
        mine = sorted([(t[i], n) for i, n in enumerate(nodes) if (n.get("category") or "") == c], key=lambda p: p[0])
        rows: list = []  # each row's right edge: a chip goes on the first row it does not collide with
        placed = []
        for tv, n in mine:
            text = n["label"]
            w, h = _measure(text, LABEL)
            w, h = w + 2 * PAD_X, h + 2 * PAD_Y
            cx = min(max(X(tv), x0 + w / 2), x1 - w / 2)
            r = next((i for i, right in enumerate(rows) if cx - w / 2 >= right + 8), None)
            if r is None:
                rows.append(0.0)
                r = len(rows) - 1
            rows[r] = cx + w / 2
            placed.append((n, cx - w / 2, r, w, h))
        rh = max([p[4] for p in placed] + [LABEL + 2 * PAD_Y])
        lane_h = len(rows) * (rh + 10) + 14
        hue = HUES[ci % len(HUES)]
        lane = f"lane_{ci}"
        els.append({"id": lane, "kind": "lane", "box": [0, round(y, 1), W, round(lane_h, 1)], "fill": _tint(hue, 0.08),
                    "stroke": _tint(hue, 0.35), "snap": False, "positions": "data"})
        if c:
            els.append({"id": f"{lane}_label", "kind": "text", "box": [PAD_X / 2, round(y, 1), labw, round(lane_h, 1)],
                        "text": c, "size": BOLD, "bold": True, "color": _dark(hue, 0.5), "align": "left", "in": lane})
        for n, left, r, w, h in placed:
            el = {"id": n["id"], "kind": "box", "in": lane, "box": [round(left, 1), round(y + 7 + r * (rh + 10), 1),
                  round(w, 1), round(h, 1)], "text": n["label"], "size": LABEL, "fill": "#ffffff",
                  "stroke": _dark(hue, 0.9), "color": INK, "snap": False}
            els.append(el)
            chips[n["id"]] = el
        y += lane_h + 6
    # the year axis: a line along the bottom and a label every k years that fit side by side
    ya = y + 10
    els.append({"id": "axis_l", "kind": "text", "box": [x0, ya, 1, 1], "text": "", "snap": False})
    els.append({"id": "axis_r", "kind": "text", "box": [x1, ya, 1, 1], "text": "", "snap": False})
    edges.append({"from": "axis_l", "to": "axis_r", "color": LINE, "arrow": "end"})
    yw = _measure("2000", LABEL)[0] + 16
    span = int(hi) - int(lo) + 1
    step = next(s for s in (1, 2, 5, 10, 20, 50, 100) if span / s * yw <= (x1 - x0) or s == 100)
    first = (int(lo) // step + (1 if int(lo) % step else 0)) * step
    for yr in range(first, int(hi) + 1, step):
        if lo <= yr <= hi:
            els.append({"id": f"year_{yr}", "kind": "text", "box": [round(X(yr) - yw / 2, 1), ya + 6, yw, LABEL + 8],
                        "text": str(yr), "size": LABEL, "color": INK, "snap": False})
    for j, ln in enumerate(spec.get("links") or []):
        a, b = chips[ln["from"]], chips[ln["to"]]
        ax, ay = a["box"][0] + a["box"][2], a["box"][1] + a["box"][3] / 2
        bx, by = b["box"][0], b["box"][1] + b["box"][3] / 2
        e = {"id": f"link{j}", "from": ln["from"], "to": ln["to"], "color": LINE, "line": "dash"}
        if abs(ay - by) > 1 and bx > ax:
            xm = round(min(ax + 16, (ax + bx) / 2), 1)  # turn at once: a run along the row would read as a link
            e["via"] = [[xm, round(ay, 1)], [xm, round(by, 1)]]
        if ln.get("label"):
            e["label"] = ln["label"]
        edges.append(e)
    if spec.get("links"):  # the dashed lineage line needs its key (legend-missing)
        word = "builds on"
        kw = _measure(word, LABEL)[0]
        kx = x1 - kw - 70
        els.append({"id": "key_link", "kind": "key", "line": "dash", "color": LINE, "box": [kx, ya + LABEL + 22, 54, LABEL]})
        els.append({"id": "key_link_l", "kind": "text", "box": [kx + 60, ya + LABEL + 18, kw + 8, LABEL + 8],
                    "text": word, "size": LABEL, "color": INK, "align": "left", "snap": False})
        return els, edges, ya + 2 * LABEL + 40
    return els, edges, ya + LABEL + 20


def scene(spec: dict, out_dir, print_width_in: float = 7.0) -> Path:
    """Write OUT/scene.json and its blank canvas (the rebuild samples nothing from it: every colour is given)."""
    from PIL import Image

    W = print_width_in * 72.0 / K
    els, edges, h = (_taxonomy if spec["kind"] == "taxonomy" else _timeline)(spec, W)
    top = 0.0
    if spec.get("title"):
        tw, th = _measure(spec["title"], TITLE, True)
        els.insert(0, {"id": "title", "kind": "text", "box": [0, 0, W, th + 12], "text": spec["title"], "size": TITLE,
                       "bold": True, "color": INK, "align": "left", "snap": False})
        top = th + 24
        for e in els[1:]:
            e["box"][1] = round(e["box"][1] + top, 1)
        for e in edges:
            for p in e.get("via", []):
                p[1] = round(p[1] + top, 1)
    H = int(top + h + 24)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (int(round(W)), H), "white").save(out / "canvas.png")
    sc = {"render": "canvas.png", "print_width_in": print_width_in, "figure_type": spec["kind"],
          "type": {"family": "Helvetica", "title_family": "Helvetica", "label": LABEL, "small": LABEL, "title": TITLE},
          "elements": els, "edges": edges}
    (out / "scene.json").write_text(json.dumps(sc, indent=1, ensure_ascii=False), encoding="utf-8")
    return out / "scene.json"


def build(spec_path, out_dir, print_width_in: float = 7.0, text=None, bib=None, formats=("png", "pdf")) -> dict:
    """Check the spec against the draft, lay it out and build it: draw.io + PNG + PDF + lint, the evidence findings
    in the same lint as the build's own."""
    from .rebuild import Rebuild

    spec = load(spec_path)
    found = evidence(spec, text, bib)
    sp = scene(spec, out_dir, print_width_in)
    (Path(out_dir) / "survey.json").write_bytes(Path(spec_path).read_bytes())  # what this build drew (run check)
    return Rebuild(sp).build(out_dir, formats=formats, extra=found)
