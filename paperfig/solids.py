"""Native draw.io shapes for what a concept render draws as a picture of a structure: 3D feature blocks, stacks of
sheets, grids of cells (masks, weights, tokens), graphs, curves, and the snowflake / flame that mark frozen and tuned parts.

Blocks and stacks are groups of ordinary draw.io cells — every grid cell, face and sheet its own shape, selectable,
movable and recoloured like any box; the icons are single native shapes (inline stencils). All are vector in the PDF.
The user, 2026-12-12, on the MARS figure: blocks cut from the render "looked out of place — their lines did not line
up"; every component, down to each small cell, must be editable.

Coordinates are the shape's own (its width × height); draw.io scales them to the cell.
"""
from __future__ import annotations

import base64
import math
import random
import urllib.parse
import zlib

from .errors import PaperFigError


def stencil_style(xml: str) -> str:
    """`shape=stencil(…)` as draw.io writes it: the XML URI-encoded, raw-deflated, base64."""
    raw = urllib.parse.quote(xml, safe="~()*!.'")
    c = zlib.compressobj(9, zlib.DEFLATED, -15)
    return "shape=stencil(" + base64.b64encode(c.compress(raw.encode()) + c.flush()).decode() + ")"


def _poly(pts) -> str:
    (x0, y0), rest = pts[0], pts[1:]
    return ("<path>" + f'<move x="{x0:.2f}" y="{y0:.2f}"/>' + "".join(f'<line x="{x:.2f}" y="{y:.2f}"/>' for x, y in rest)
            + "<close/></path>")


def _shape(name: str, w: float, h: float, body: str, aspect: str = "variable") -> str:
    return (f'<shape name="{name}" w="{w:.2f}" h="{h:.2f}" aspect="{aspect}" strokewidth="inherit">'
            f"<foreground>{body}</foreground></shape>")


def _hex(c: str) -> tuple:
    c = c.lstrip("#")
    return tuple(int(c[k:k + 2], 16) for k in (0, 2, 4))


def mix(a: str, b: str, t: float) -> str:
    """Colour `a` moved a fraction `t` toward `b` (hex)."""
    if not (str(a).startswith("#") and str(b).startswith("#")):
        return a
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(_hex(a), _hex(b)))


def _parallelogram(name: str, pts) -> str:
    """A cell of a receding face: a stencil in unit coordinates (0–100), so every cell of one face shares it."""
    return stencil_style(_shape(name, 100, 100, _poly(pts) + "<fillstroke/>"))


def solid_cells(w: float, h: float, depth: float, grid=(0, 0, 0), *, fill: str, stroke: str, grid_alpha: float = 0.55,
                marks: float = 0.0, seed: str = "", stroke_width: float = 1.2, mark_fill: str | None = None) -> list[dict]:
    """A block seen from the front, its top and right side receding by `depth` (a tensor, a feature volume, a slab,
    a bar), as separate draw.io cells — one per grid cell, so every cell can be selected, moved and recoloured
    (user, 2026-12-12). `grid` = (columns, rows, layers): front columns × rows, top columns × layers, side layers ×
    rows (0 = one cell). `grid_alpha` = how strongly the cell lines show (low = a smoothed volume); `marks` = the
    fraction of front cells shaded (a sparse response, such as a difference of two smoothings), placed by `seed`, in
    `mark_fill` (noise in a tinted tile) or a mix of fill and outline.
    Returns {"id", "geo": [x, y, w, h] relative to the block, "style"}; three outline cells keep the edges crisp."""
    d = max(0.0, min(depth, w * 0.6, h * 0.6))
    fw, fh = w - d, h - d
    cols, rows, layers = (max(1, int(x)) for x in (*grid, 0, 0, 0)[:3])
    line = mix(stroke, fill, 1 - grid_alpha)
    top_fill, side_fill = mix(fill, "#ffffff", 0.45), mix(fill, "#000000", 0.16)
    base = f"strokeColor={line};strokeWidth={stroke_width * 0.6:.2f};"
    out = []
    marked = set()
    if marks > 0:
        rng = random.Random(f"{seed}:{cols}x{rows}")
        cells = [(i, j) for i in range(cols) for j in range(rows)]
        marked = set(rng.sample(cells, max(1, round(marks * len(cells)))))
    cw, ch = fw / cols, fh / rows
    for i in range(cols):
        for j in range(rows):
            f = (mark_fill or mix(fill, stroke, 0.45)) if (i, j) in marked else fill
            out.append({"id": f"f{i}_{j}", "geo": [cw * i, d + ch * j, cw, ch], "style": f"rounded=0;fillColor={f};" + base})
    if d > 0.5:
        dx = dy = d / layers
        top = _parallelogram("top", [(dx / (cw + dx) * 100, 0), (100, 0), (cw / (cw + dx) * 100, 100), (0, 100)])
        for i in range(cols):
            for k in range(layers):
                out.append({"id": f"t{i}_{k}", "geo": [cw * i + dx * k, d - dy * (k + 1), cw + dx, dy],
                            "style": f"{top};fillColor={top_fill};" + base})
        side = _parallelogram("side", [(0, dy / (ch + dy) * 100), (100, 0), (100, ch / (ch + dy) * 100), (0, 100)])
        for k in range(layers):
            for j in range(rows):
                out.append({"id": f"s{k}_{j}", "geo": [fw + dx * k, d + ch * j - dy * (k + 1), dx, ch + dy],
                            "style": f"{side};fillColor={side_fill};" + base})
    edge = f"fillColor=none;strokeColor={stroke};strokeWidth={stroke_width};"
    out.append({"id": "front", "geo": [0, d, fw, fh], "style": "rounded=0;" + edge})
    if d > 0.5:
        out.append({"id": "top", "geo": [0, 0, w, d], "style": _parallelogram("top", [(d / w * 100, 0), (100, 0),
                    (fw / w * 100, 100), (0, 100)]) + ";" + edge})
        out.append({"id": "side", "geo": [fw, 0, d, h], "style": _parallelogram("side", [(0, d / h * 100), (100, 0),
                    (100, fh / h * 100), (0, 100)]) + ";" + edge})
    return out


def stack_cells(w: float, h: float, n: int = 4, offset: float = 8.0, toward: str = "right", *, fill: list[str],
                stroke: list[str], stroke_width: float = 1.2) -> list[dict]:
    """`n` sheets, each shifted up by `offset` and toward `toward` (a clip of frames, a stack of feature maps), one
    cell each, back to front; `fill` / `stroke`: a colour per sheet, front first. The front sheet is the lowest (`stack_front`), where a picture can sit; with
    `toward="left"` it is on the right, so lines leave it without crossing the sheets behind."""
    n = max(1, int(n))
    o = max(0.0, min(offset, w / (n + 1), h / (n + 1)))
    sw, sh = w - o * (n - 1), h - o * (n - 1)
    out = []
    for k in range(n - 1, -1, -1):
        x, y = o * k, o * (n - 1 - k)
        if toward == "left":
            x = w - sw - x
        out.append({"id": f"sheet{k}", "geo": [x, y, sw, sh],
                    "style": f"rounded=0;fillColor={fill[k]};strokeColor={stroke[k]};strokeWidth={stroke_width};"})
    return out


def stack_front(box, n: int = 4, offset: float = 8.0, toward: str = "right"):
    """The front sheet of `stack_cells` drawn into `box` = [x, y, w, h] (where its picture goes)."""
    x, y, w, h = box
    n = max(1, int(n))
    o = max(0.0, min(offset, w / (n + 1), h / (n + 1)))
    return [x + (o * (n - 1) if toward == "left" else 0), y + o * (n - 1), w - o * (n - 1), h - o * (n - 1)]


def dots_cells(w: float, h: float, *, color: str = "#374151", n: int = 3) -> list[dict]:
    """An ellipsis (more of the same: frames, blocks) as `n` native dots along the box: down a tall one."""
    if h > 1.5 * w:
        return [{**c, "geo": [c["geo"][1], c["geo"][0], *c["geo"][2:]]} for c in dots_cells(h, w, color=color, n=n)]
    r = min(h, w / (2 * n))
    gap = (w - n * r) / max(1, n - 1) if n > 1 else 0
    return [{"id": f"dot{k}", "geo": [k * (r + gap), (h - r) / 2, r, r],
             "style": f"ellipse;fillColor={color};strokeColor=none;"} for k in range(n)]


def bar_boxes(w: float, h: float, values, align: str = "middle") -> list[list[float] | None]:
    """One bar per value (0–1, the share of the height), left to right, half a bar apart: the levels of an encoder
    (`middle`) or the values of a schedule (`bottom`). null keeps the place and draws no bar."""
    n = len(values)
    bw = w / (1.5 * n - 0.5)
    tall = [None if v is None else max(h * v, 1.0) for v in values]  # a step at 0 keeps its place on the axis
    return [None if t is None else [1.5 * bw * k, (h - t) * (0.5 if align == "middle" else 1), bw, t] for k, t in enumerate(tall)]


def grid_of(spec: dict, fill: str) -> list[list]:
    """The entries of a `cells` element, one list per row: (key or value, fill, outline or None), None = no cell there.
    `rows`: a string per row, one character per cell, looked up in `colors` ("#fill" or "#fill/#outline"; a space = no
    cell). `values`: numbers 0–1 per row (a flat list = one row), tinted from white to `fill`; null = no cell."""
    who = spec.get("id", "cells")
    rows, values, colors = spec.get("rows"), spec.get("values"), spec.get("colors") or {}
    if bool(rows) == bool(values):
        raise PaperFigError(f"'{who}': cells take `rows` (a string per row, one character per cell, with `colors`) or `values` (0–1 per cell)")
    if values and not isinstance(values[0], list):
        values = [values]
    table = rows or values
    if len({len(r) for r in table}) != 1 or not len(table[0]):
        raise PaperFigError(f"'{who}': every row of cells has the same length (here {', '.join(str(len(r)) for r in table[:8])}); a space or null leaves a cell out")
    out = []
    for r in table:
        line = []
        for x in r:
            if x is None or x == " ":
                line.append(None)
            elif rows:
                if x not in colors:
                    raise PaperFigError(f"'{who}': `colors` has no entry for '{x}' (it has {', '.join(map(repr, colors)) or 'none'})")
                f, _, s = str(colors[x]).partition("/")
                line.append((x, f, s or None))
            else:
                if isinstance(x, bool) or not isinstance(x, (int, float)) or not 0 <= x <= 1:
                    raise PaperFigError(f"'{who}': cell values are numbers from 0 to 1, not {x!r}")
                line.append((x, mix("#ffffff", fill, x), None))
        out.append(line)
    return out


def grid_cells(w: float, h: float, table, *, stroke: str, gap: float = 0.0, stroke_width: float = 0.7, mark=(),
               mark_stroke: str = "#374151") -> list[dict]:
    """A matrix, a mask, a table of weights or a row of tokens: one native cell per entry of `grid_of`, `gap` px apart (0 = a
    grid). `mark`: [row, column, rows, columns] of each block of cells to outline (counted from 0)."""
    nr, nc = len(table), len(table[0])
    cw, ch = (w - gap * (nc - 1)) / nc, (h - gap * (nr - 1)) / nr
    if min(cw, ch) <= 0:
        raise PaperFigError(f"{nr} × {nc} cells with a gap of {gap:g} px do not fit in {w:.0f} × {h:.0f} px")
    out = []
    for i, row in enumerate(table):
        for j, c in enumerate(row):
            if c:
                out.append({"id": f"c{i}_{j}", "geo": [(cw + gap) * j, (ch + gap) * i, cw, ch],
                            "style": f"rounded=0;fillColor={c[1]};strokeColor={c[2] or stroke};strokeWidth={stroke_width:.2f};"})
    for k, m in enumerate(mark):
        i, j, n, o = (int(v) for v in m)
        if not (0 <= i and 0 <= j and n > 0 and o > 0 and i + n <= nr and j + o <= nc):
            raise PaperFigError(f"mark {list(m)}: [row, column, rows, columns] reaches outside the {nr} × {nc} cells")
        out.append({"id": f"mark{k}", "geo": [(cw + gap) * j, (ch + gap) * i, cw * o + gap * (o - 1), ch * n + gap * (n - 1)],
                    "style": f"rounded=0;fillColor=none;strokeColor={mark_stroke};strokeWidth={max(1.6, 2.4 * stroke_width):.2f};"})
    return out


def graph_of(spec: dict) -> tuple[dict, list]:
    """The nodes {name: {at, text, fill, stroke, r}} and edges [{from, to, directed, weight, line, color}] of a `graph` element. A node
    is [x, y] (0–1 across and down its box) or an object with `at`; an edge is "a-b", "a>b" (an arrow) or an object with `pair`."""
    who = spec.get("id", "graph")
    nodes = {str(k): dict(v) if isinstance(v, dict) else {"at": v} for k, v in (spec.get("nodes") or {}).items()}
    if not nodes:
        raise PaperFigError(f"'{who}': a graph takes `nodes` {{name: [x, y]}} (0–1 across and down its box) and `edges` [\"a-b\", \"a>b\"]")
    for n, v in nodes.items():
        at = v.get("at")
        if not (isinstance(at, (list, tuple)) and len(at) == 2 and all(isinstance(x, (int, float)) and 0 <= x <= 1 for x in at)):
            raise PaperFigError(f"'{who}': node '{n}' needs its place [x, y], each from 0 to 1")
    edges = []
    for e in spec.get("edges") or []:
        e = dict(e) if isinstance(e, dict) else {"pair": e}
        pair = str(e.get("pair", ""))
        hit = next(((a, b, sep) for sep in ">-" for a, _, b in [pair.partition(sep)] if a in nodes and b in nodes), None)
        if hit is None:
            raise PaperFigError(f"'{who}': edge '{pair}' joins two of its nodes as \"a-b\" or \"a>b\" (nodes: {', '.join(list(nodes)[:12])})")
        edges.append({**e, "from": hit[0], "to": hit[1], "directed": hit[2] == ">"})
    return nodes, edges


def curves_of(spec: dict) -> list[list[float]]:
    """The curves of a `curve` element: `values` one list of numbers 0–1 (their share of the height, left to right) or a list of lists."""
    v = spec.get("values")
    many = v if isinstance(v, list) and v and isinstance(v[0], list) else [v]
    if not all(isinstance(c, list) and len(c) > 1 and all(isinstance(x, (int, float)) and 0 <= x <= 1 for x in c) for c in many):
        raise PaperFigError(f"'{spec.get('id', 'curve')}': a curve takes `values`, at least two numbers from 0 to 1, or a list of such lists")
    return many


def shaping(pts: list[tuple], tol: float = 0.2) -> list[tuple]:
    """The points that give a line its shape: one within `tol` px of the line without it is left out (Douglas–Peucker). draw.io drops
    points less than a pixel apart when it draws small, and a staircase of 384 values came out as a slope (2026-12-29)."""
    keep, spans = {0, len(pts) - 1}, [(0, len(pts) - 1)]
    while spans:
        i, j = spans.pop()
        (ax, ay), (bx, by) = pts[i], pts[j]
        n = math.hypot(bx - ax, by - ay) or 1.0
        far, k = max(((abs((bx - ax) * (ay - pts[m][1]) - (ax - pts[m][0]) * (by - ay)) / n, m) for m in range(i + 1, j)), default=(0.0, i))
        if far > tol:
            keep.add(k)
            spans += [(i, k), (k, j)]
    return [pts[k] for k in sorted(keep)]


def curve_points(w: float, h: float, curves, tracks: bool = False) -> list[list[tuple]]:
    """Each curve's points in its box; `tracks`: every curve in a strip of its own, the first on top (the channels of a signal)."""
    n = len(curves) if tracks else 1
    s = h / n
    return [shaping([(w * i / (len(c) - 1), s * ((k if tracks else 0) + 1 - y)) for i, y in enumerate(c)]) for k, c in enumerate(curves)]


def _bar(cx, cy, ang, r0, r1, half):
    """A filled bar from radius r0 to r1 along angle `ang` (radians), `half` its half-width."""
    ux, uy = math.cos(ang), math.sin(ang)
    px, py = -uy * half, ux * half
    a, b = (cx + ux * r0, cy + uy * r0), (cx + ux * r1, cy + uy * r1)
    return _poly([(a[0] + px, a[1] + py), (b[0] + px, b[1] + py), (b[0] - px, b[1] - py), (a[0] - px, a[1] - py)])


def snowflake_xml() -> str:
    """Frozen: six arms with two branches each, filled in the cell's fillColor."""
    body = ""
    for k in range(6):
        a = math.radians(90 + 60 * k)
        body += _bar(50, 50, a, 0, 47, 4.6) + "<fill/>"
        for s in (-1, 1):
            bx, by = 50 + math.cos(a) * 30, 50 + math.sin(a) * 30
            body += _bar(bx, by, a + s * math.radians(50), 0, 15, 3.6) + "<fill/>"
    body += _poly([(50 + 9 * math.cos(math.radians(30 + 60 * k)), 50 + 9 * math.sin(math.radians(30 + 60 * k)))
                   for k in range(6)]) + "<fill/>"
    return _shape("snowflake", 100, 100, body, aspect="fixed")


def flame_xml() -> str:
    """Tuned: a flame in the cell's fillColor with a yellow core."""
    outer = ('<path><move x="50" y="98"/><curve x1="24" y1="98" x2="10" y2="80" x3="14" y3="60"/>'
             '<curve x1="17" y1="44" x2="30" y2="36" x3="32" y3="20"/><curve x1="42" y1="30" x2="46" y2="38" x3="46" y3="48"/>'
             '<curve x1="52" y1="38" x2="54" y2="24" x3="50" y3="4"/><curve x1="70" y1="18" x2="86" y2="42" x3="86" y3="64"/>'
             '<curve x1="86" y1="84" x2="72" y2="98" x3="50" y3="98"/><close/></path><fill/>')
    core = ('<fillcolor color="#ffc531"/><path><move x="50" y="94"/><curve x1="38" y1="94" x2="30" y2="85" x3="32" y3="74"/>'
            '<curve x1="34" y1="64" x2="42" y2="58" x3="44" y3="50"/><curve x1="50" y1="58" x2="52" y2="62" x3="52" y3="68"/>'
            '<curve x1="56" y1="64" x2="58" y2="60" x3="58" y3="54"/><curve x1="66" y1="62" x2="70" y2="70" x3="68" y3="78"/>'
            '<curve x1="66" y1="88" x2="60" y2="94" x3="50" y3="94"/><close/></path><fill/>')
    return _shape("flame", 100, 100, outer + core, aspect="fixed")


ICONS = {"snowflake": (snowflake_xml, "#3b8fd9"), "flame": (flame_xml, "#f0641e")}


def icon_style(name: str) -> str:
    make, color = ICONS[name]
    return f"{stencil_style(make())};fillColor={color};strokeColor=none;aspect=fixed;"
