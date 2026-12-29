"""A long line as a pair of matching tags (`paperfig rebuild tag SCENE LINE --name "Video"`).

Why a command: the one figure delivered with a line crossing four others had the finding in its lint report and "a pair of tags"
in its review; the change meant two new elements, two new lines and two free places found by hand, and it was left as an open issue."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from .errors import PaperFigError
from .measure import measure

STUBS_PT = (7.0, 5.0, 4.0)  # the short line to a tag: the longest that fits
CLEAR_PT, LINE_PT = 2.1, 1.6  # the air around it: to a part (`near` fires under 2 pt), to a line or a word


def _hit(a, b, m=0.0) -> bool:
    return a[0] - m < b[0] + b[2] and b[0] < a[0] + a[2] + m and a[1] - m < b[1] + b[3] and b[1] < a[1] + a[3] + m


def _by(a, b, m) -> str:
    """How far one of the two must move for `m` px of air between them."""
    return f" ({max(1, round(min(a[0] + a[2] - b[0], b[0] + b[2] - a[0], a[1] + a[3] - b[1], b[1] + b[3] - a[1]) + m))} px in the way)"


def _place(r, end: str, toward, size, lines, taken=()):
    tried = [_place_at(r, end, toward, size, lines, taken, s / r.k) for s in STUBS_PT]
    return next((t for t in tried if t[0]), tried[-1])


def _place_at(r, end: str, toward, size, lines, taken, stub):
    """The free place for a tag beside `end`, on the side the line used first, then on the others, as near the line's own place as
    can be: (box, container, side, where the short line leaves), or (None, the best place, what stands in it)."""
    x, y, w, h = r.els[end].box
    tw, th = size
    cx, cy = x + w / 2, y + h / 2
    sides = sorted(((1, 0), (-1, 0), (0, 1), (0, -1)), key=lambda d: -(d[0] * (toward[0] - cx) / max(w, 1) + d[1] * (toward[1] - cy) / max(h, 1)))
    up = r._up(end)
    wide, slim = CLEAR_PT / r.k, LINE_PT / r.k
    walls = [(f"'{el.id}'", el.box, slim if el.kind == "text" else wide) for el in r.els.values() if el.box and el.id != end and el.id not in up and end not in r._up(el.id)]
    walls += [(f"the title of '{i}'", b, slim) for i, b in r.titles.items()] + [("the other tag", b, wide) for b in taken]
    runs = [(f"line {i}", [min(a[0], b[0]), min(a[1], b[1]), abs(a[0] - b[0]), abs(a[1] - b[1])], slim) for i, a, b in lines]
    drawn = [el.box for el in r.els.values() if el.box]
    page = [min(0, *(b[0] for b in drawn)), min(0, *(b[1] for b in drawn)), max(r.W, *(b[0] + b[2] for b in drawn)), max(r.H, *(b[1] + b[3] for b in drawn))]
    best = (None, None, ["the figure's edge on every side"])
    for dx, dy in sides:
        lo, hi = (y + .15 * h, y + .85 * h) if dx else (x + .15 * w, x + .85 * w)  # by a corner reads as a slip (`line-end-corner`)
        own = min(max(toward[1] if dx else toward[0], lo), hi)
        steps = sorted({own, (lo + hi) / 2, *(lo + 4 * i for i in range(int((hi - lo) / 4) + 1))}, key=lambda v: abs(v - own))
        for at in steps:
            ax, ay = (x + w if dx > 0 else x, at) if dx else (at, y + h if dy > 0 else y)
            box = [ax + dx * stub - (tw if dx < 0 else 0), ay - th / 2, tw, th] if dx else [ax - tw / 2, ay + dy * stub - (th if dy < 0 else 0), tw, th]
            run = [min(ax, ax + dx * stub), ay - 1, stub, 2] if dx else [ax - 1, min(ay, ay + dy * stub), 2, stub]
            block = [n + _by(box, b, m) for n, b, m in [*walls, *runs] if _hit(box, b, m)] + [n for n, b, m in walls if _hit(run, b) and not _hit(box, b, m)]
            for u in up:  # on the border of a container of `end`: neither in nor out
                f = r.els[u].box
                if _hit(box, f) and not (f[0] <= box[0] and f[1] <= box[1] and box[0] + tw <= f[0] + f[2] and box[1] + th <= f[1] + f[3]):
                    block.append(f"the edge of '{u}'")
            if box[0] < page[0] or box[1] < page[1] or box[0] + tw > page[2] or box[1] + th > page[3]:
                continue  # it would make the figure wider or taller, and all its type smaller
            box = [round(v, 1) for v in box]
            if not block:
                home = min((u for u in up if _hit(box, r.els[u].box)), key=lambda u: r.els[u].box[2] * r.els[u].box[3], default=None)
                return box, home, (dx, dy), (round(ax, 1), round(ay, 1))
            if best[1] is None or len(block) < len(best[2]):
                best = (None, box, block)
    return best


def tag_line(scene_path, line: str, name: str | None = None) -> dict:
    """Replace one line of a scene by two tags of the same name and the two short lines to them; the scene is written in place."""
    from .rebuild import Rebuild

    path = Path(scene_path)
    scene = json.loads(path.read_text(encoding="utf-8"))
    edges = scene.get("edges", [])
    at = next((i for i, e in enumerate(edges) if e.get("id", f"e{i}") == line), None)
    if at is None:
        raise PaperFigError(f"no line '{line}' in {path} (an unnamed line is e0, e1, … in the order of `edges`)")
    e = edges[at]
    a, b = e["from"], e["to"]
    if not (isinstance(a, str) and isinstance(b, str)) or e.get("arrow") == "both":
        raise PaperFigError(f"line {line} must run one way from one element to another to become a pair of tags")
    text = name or e.get("label")
    if not text:
        raise PaperFigError(f"line {line} carries no label: give --name, the words both tags show (what travels along the line)")
    r = Rebuild(path)
    with tempfile.TemporaryDirectory() as tmp:
        r.build(tmp, formats=())
    size = max(r.t["small"], r.goal / r.k)
    tw, th = measure(text, size, False, r.t["family"])
    wh = (round(tw + size, 1), round(th + 5, 1))  # round ends: half a letter's height clear on each side
    pts = next(p for i, p, _ in r.lines if i == line)
    lines = [(i, p, q) for i, ps, _ in r.lines if i != line for p, q in zip(ps, ps[1:])]
    first = _place(r, a, pts[1], wh, lines)
    last = _place(r, b, pts[-2], wh, lines, [first[0] or first[1]] if first[0] or first[1] else [])
    if not (first[0] and last[0]):
        raise PaperFigError(f"line {line}: no free place for a tag of {wh[0]:.0f} × {wh[1]:.0f} px — " + "; ".join(
            f"beside '{end}' the nearest is {got[1]}, where {', '.join(got[2])} stand{'s' if len(got[2]) == 1 else ''}"
            for end, got in ((a, first), (b, last)) if not got[0]) + ". Move what stands there (or give a shorter --name), then run this again")
    ids = {x["id"] for x in scene["elements"]}
    named = []
    for base in (f"{a}_out", f"{b}_in"):
        i, n = base, 1
        while i in ids:
            n += 1
            i = f"{base}{n}"
        ids.add(i)
        named.append(i)
    for me, twin, (box, home, _, _) in ((named[0], named[1], first), (named[1], named[0], last)):
        scene["elements"].append({"id": me, "kind": "port", "text": text, "joins": twin, "box": box, "snap": False, "align": False, "fill": "#ffffff",
                                  **({"in": home} if home else {})})
    keep = {k: v for k, v in e.items() if k in ("line", "color", "width", "head", "grounds")}
    ends = []
    for (frm, to), (_, _, d, p) in (((a, named[0]), first), ((named[1], b), last)):
        ends.append({"from": frm, "to": to, **keep, **({"y": p[1]} if d[0] else {"x": p[0]})})
    if e.get("id"):
        ends[0]["id"], ends[1]["id"] = e["id"], f"{e['id']}_in"
    edges[at:at + 1] = ends
    path.write_text(json.dumps(scene, indent=1, ensure_ascii=False), encoding="utf-8")
    return {"line": line, "tags": named, "at": [first[0], last[0]], "legend": any(x.get("kind") == "key" and x.get("port") for x in scene["elements"])}
