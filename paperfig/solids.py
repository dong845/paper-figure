"""Native draw.io shapes for what a concept render draws as a picture of a structure: 3D feature blocks, stacks of
sheets, and the snowflake / flame that mark frozen and tuned parts.

Each is one draw.io shape (an inline stencil): vector in the PDF, resized and recoloured like any box (its colours
come from the cell's fillColor / strokeColor). The user, 2026-12-12, on the MARS figure: blocks cut from the render
"looked out of place — their lines did not line up"; every component must be editable.

Coordinates are the shape's own (its width × height); draw.io scales them to the cell.
"""
from __future__ import annotations

import base64
import math
import random
import urllib.parse
import zlib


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


def solid_xml(w: float, h: float, depth: float, grid=(0, 0, 0), *, grid_alpha: float = 0.55, marks: float = 0.0,
              seed: str = "") -> str:
    """A block seen from the front, its top and right side receding by `depth` (a tensor, a feature volume, a slab).
    `grid` = (columns, rows, layers): cell lines on the front (columns × rows), top (columns × layers) and side
    (layers × rows); `grid_alpha` how strongly they show (low = a smoothed volume). `marks` = the fraction of front
    cells shaded darker (a sparse response, such as a difference of two smoothings), placed by `seed`."""
    d = max(0.0, min(depth, w * 0.6, h * 0.6))
    fw, fh = w - d, h - d
    front = [(0, d), (fw, d), (fw, h), (0, h)]
    top = [(0, d), (d, 0), (w, 0), (fw, d)]
    side = [(fw, d), (w, 0), (w, fh), (fw, h)]
    b = _poly(front) + "<fillstroke/>"
    if d > 0.5:
        b += _poly(top) + "<fillstroke/>" + _poly(side) + "<fillstroke/>"
        b += ('<fillcolor color="#ffffff"/><alpha alpha="0.45"/>' + _poly(top) + "<fill/>"
              '<fillcolor color="#000000"/><alpha alpha="0.16"/>' + _poly(side) + "<fill/>")
    cols, rows, layers = (int(x) for x in grid)
    if marks > 0 and cols and rows:
        rng = random.Random(f"{seed}:{cols}x{rows}")
        cells = [(i, j) for i in range(cols) for j in range(rows)]
        pick = rng.sample(cells, max(1, round(marks * len(cells))))
        b += '<fillcolor color="#000000"/><alpha alpha="0.28"/>'
        for i, j in pick:
            x0, y0 = fw * i / cols, d + fh * j / rows
            b += _poly([(x0, y0), (x0 + fw / cols, y0), (x0 + fw / cols, y0 + fh / rows), (x0, y0 + fh / rows)]) + "<fill/>"
    if cols or rows or layers:
        g = f'<alpha alpha="{grid_alpha:.2f}"/><path>'
        for i in range(1, cols):
            x = fw * i / cols
            g += f'<move x="{x:.2f}" y="{d:.2f}"/><line x="{x:.2f}" y="{h:.2f}"/>'
            if d > 0.5:
                g += f'<move x="{x:.2f}" y="{d:.2f}"/><line x="{x + d:.2f}" y="0"/>'
        for j in range(1, rows):
            y = d + fh * j / rows
            g += f'<move x="0" y="{y:.2f}"/><line x="{fw:.2f}" y="{y:.2f}"/>'
            if d > 0.5:
                g += f'<move x="{fw:.2f}" y="{y:.2f}"/><line x="{w:.2f}" y="{y - d:.2f}"/>'
        for k in range(1, layers if d > 0.5 else 0):
            t = k / layers
            g += f'<move x="{d * t:.2f}" y="{d - d * t:.2f}"/><line x="{fw + d * t:.2f}" y="{d - d * t:.2f}"/>'
            g += f'<move x="{fw + d * t:.2f}" y="{d - d * t:.2f}"/><line x="{fw + d * t:.2f}" y="{h - d * t:.2f}"/>'
        b += g + "</path><stroke/>"
    b += '<alpha alpha="1"/>'
    return _shape("solid", w, h, b)


def stack_xml(w: float, h: float, n: int = 4, offset: float = 8.0, toward: str = "right") -> str:
    """`n` sheets, each shifted up by `offset` and toward `toward` (a clip of frames, a stack of feature maps). The
    front sheet is the lowest one (`stack_front`), where a picture can sit; with `toward="left"` it is on the right,
    so lines leave it to the right without crossing the sheets behind."""
    n = max(1, int(n))
    o = max(0.0, min(offset, w / (n + 1), h / (n + 1)))
    sw, sh = w - o * (n - 1), h - o * (n - 1)
    b = ""
    for k in range(n - 1, -1, -1):
        x, y = o * k, o * (n - 1 - k)
        if toward == "left":
            x = w - sw - x
        b += _poly([(x, y), (x + sw, y), (x + sw, y + sh), (x, y + sh)]) + "<fillstroke/>"
    return _shape("stack", w, h, b)


def stack_front(box, n: int = 4, offset: float = 8.0, toward: str = "right"):
    """The front sheet of a `stack_xml` drawn into `box` = [x, y, w, h] (where its picture goes)."""
    x, y, w, h = box
    n = max(1, int(n))
    o = max(0.0, min(offset, w / (n + 1), h / (n + 1)))
    return [x + (o * (n - 1) if toward == "left" else 0), y + o * (n - 1), w - o * (n - 1), h - o * (n - 1)]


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
