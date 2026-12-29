"""Rebuild a concept render as an editable draw.io figure.

The render (a Codex image of the whole figure) carries the composition and the look; this module carries the truth
and the editability. A scene file — written by the agent while looking at the render and the paper's facts — lists
every element with its place in render pixels and its text from the facts; the builder

  * snaps each box to the edges actually drawn in the render (the agent's estimate is only a start),
  * samples fill, stroke and band colours from the render's pixels (the palette is the render's, exactly),
  * draws structures (blocks, tensors, slabs, stacks) natively and crops only data pictures and icons out of the
    render, with their background made transparent (or embeds a real file),
  * writes native draw.io: header-band panels (containers), boxes, op circles, text, connectors attached to the
    elements they join — so a box dragged in draw.io keeps its lines,
  * exports PNG / PDF at print width and a side-by-side + difference sheet against the render.

Text never comes from the render: the image model misspells and invents; every string is in the scene.

Scene (JSON; coordinates in render pixels, [x, y, w, h]):
  {"render": "concept.png", "print_width_in": 7.16,
   "type": {"family": "Helvetica", "title_family": "Nunito", "title": 30, "label": 24, "small": 20},
   "elements": [ {"id", "kind": panel|lane|box|chip|op|picture|text|port|key|solid|stack|bars|cells|graph|curve|dots, "box": [..] or "region": n, "in": parent id,
                  "called" (a part without words: what it is meant as, for the claim checker; not drawn), "crop": [..] (picture: its place in the render when it moves), "vertical" (text runs upward),
                  picture: "depicts": icon|glyph|illustration|data, "src" (a real file), "illustrative",
                  "grounds": {"ref", "quote"} (illustration),
                  "text", "role": title|label|small, "bold", "align", "band": px (panel header), "fill"/"stroke"/
                  "color" overrides, "src": file (picture), "snap": false, "symbol" + "eq" (an analysis equation with a form) or "grounds": {ref, quote} (op),
                  "state": frozen|tuned|trainable|none (box, chip, op); key: "state" | "symbol" | "line" | "port" (a legend
                  sample beside its word); dots: "n", "color";
                  solid: "depth", "grid" [c, r, l], "grid_alpha", "marks", "mark_fill"; stack: "n", "offset", "toward",
                  "frames" (one file per sheet; else its picture repeats on every sheet); bars: "values" (0–1, one per
                  level or step), "align": middle (an encoder's levels) | bottom (a schedule);
                  cells (a matrix, mask, weights, tokens): "rows" (a string per row, one character per cell, space = none) + "colors" {character:
                  "#fill" or "#fill/#outline"} + "means" {character: words}, or "values" (0–1, tinted to "fill"); "gap", "mark" [[row, column, rows, columns]];
                  graph: "nodes" {name: [x, y] (0–1) or {"at", "text", "fill", "r"}}, "edges" ["a-b", "a>b", {"pair", "weight", "line"}], "r";
                  curve: "values" (0–1; a list, or one per curve), "axes", "tracks" (a strip per curve), "line"}, ...],
   "edges": [ {"from": id or [x, y], "to": id or [x, y], "via": [[x, y], ...], "line": solid|dash|dashdot|dot,
               "color", "width", "arrow": end|both|none, "label", "label_at": [x, y], "size" / "role": "small"
               (the label's type), "label_fill", "each": true (between two `bars`: one line per level, over the top),
               "of": [from id, to id] (the logical ends when an end is a junction point)}, ...],
   "lead": [ids] (3 to 8 elements with words, in reading order: the figure's main line. Their type is set LEAD times the
              labels', and fig.glance.png shows what is left without the small type),
   "dense": why (the user asked for more text than published figures carry),
   "computed_with": the method's values at which the scene's computed pictures were made (a statement for the claim checker),
   "codes": {"stop_gradient": "dash"} (the line style that means a detached term), "family": an earlier
   figure's fig.drawio of the same paper (its components keep shape, colour and name here),
   "facts": {"omitted": {fact id: {"reason", "where"}}, "drawn_as": [{"ids": [...], "into": element id}]}}

Element ids are the analysis' component ids wherever an element draws a component: the facts gate (`--facts`)
reads the scene as a graph and needs every fact drawn as a path of lines, or omitted with a reason.
"""
from __future__ import annotations

import base64
import html
import io
import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image

from . import depth
from .errors import PaperFigError
from .measure import measure
from .solids import grid_of
from .words import CJK

SNAP_PX = 12  # how far an estimated box side may move to meet a drawn edge
# a trapezoid's taper → draw.io direction; draw.io turns a shape's connection points with its direction, so a
# point meant at (vx, vy) of the box is given as the turned point (measured on the export: direction=south moved an
# exit at (1, 0.5) to the bottom middle)
TRAPEZOID_DIR = {"in": "south", "out": "north", "up": "east", "down": "west"}
_UNTURN = {"south": lambda vx, vy: (vy, 1 - vx), "north": lambda vx, vy: (1 - vy, vx),
           "east": lambda vx, vy: (vx, vy), "west": lambda vx, vy: (1 - vx, 1 - vy)}
TRAPEZOID_CUT = 0.22  # how far a trapezoid's slanted sides come in, as a share of its shorter side
EDGE_T = 22  # colour step (max channel) that counts as a drawn edge
LINE_COLOR = "#374151"
TEXT_COLOR = "#1f2937"
# ids draw.io cannot load: it keeps cells under their ids in a JavaScript array, so these overwrite its methods and an export only says "failed"
JS_NAMES = frozenset("""at concat constructor copyWithin entries every fill filter find findIndex findLast findLastIndex flat flatMap forEach
    hasOwnProperty includes indexOf isPrototypeOf join keys lastIndexOf length map pop propertyIsEnumerable push reduce reduceRight reverse shift
    slice some sort splice toLocaleString toReversed toSorted toSpliced toString unshift valueOf values with""".split())
STRUCTURES = ("solid", "stack", "bars", "cells", "graph", "curve")  # drawn as native parts (paperfig/solids.py), one element for lines and checks
KINDS = ("panel", "lane", "box", "chip", "op", "picture", "text", "port", "key", "dots", *STRUCTURES)
DASH = {"solid": None, "dash": "8 5", "dashdot": "10 4 2 4", "dot": "2 4"}


# ---------------------------------------------------------------- render analysis

def _open_rgb(path) -> Image.Image:
    """A render as RGB on white. Codex sometimes returns RGBA whose transparent pixels hold noise; read as plain RGB
    that noise is what every viewer, the colour sampling and the crops would see (blind ISTA-Net run, 2026-12-11)."""
    im = Image.open(path)
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        return Image.alpha_composite(Image.new("RGBA", im.size, "white"), im).convert("RGB")
    return im.convert("RGB")


SHAPE_ASKED = re.compile(r"aspect\s+(?:ratio\s+)?(?:of\s+)?(?:about|around|≈|~)?\s*(\d+(?:\.\d+)?)\s*(?::|to|×)\s*(\d+(?:\.\d+)?)", re.I)
SHAPE_OFF = 1.15  # a render this far from the shape its prompt asked for has its composition drawn again in the rebuild


def shape_note(render) -> str:
    """The render's shape against the one its prompt asked for. Until 2026-12-29 the image script added "wide 16:9" to every prompt, and
    renders asked for at 2.3 : 1 came back at 1.78 : 1; their rebuilds had to be composed anew."""
    render = Path(render)
    w, h = Image.open(render).size
    said, man = f"{w / h:.2f} : 1", render.parent / "manifest.json"
    items = json.loads(man.read_text(encoding="utf-8")) if man.is_file() else []
    m = next((SHAPE_ASKED.search(str(i.get("prompt"))) for i in items if isinstance(i, dict) and i.get("filename") == render.name), None)
    if not m or not float(m[2]):
        return said
    asked = float(m[1]) / float(m[2])
    off = max(w / h / asked, asked * h / w)
    return said + (f", asked for {asked:.2f} : 1 — draw it again (--overwrite --only {render.stem}) with the shape as the prompt's first sentence, "
                   "or pick another; a rebuild cannot keep its composition at the other shape" if off > SHAPE_OFF else f" (asked for {asked:.2f} : 1)")


def flatten(path) -> bool:
    """Composite a render onto white in place (the original kept as <name>.rgba.png); False if it had no alpha."""
    path = Path(path)
    if Image.open(path).mode not in ("RGBA", "LA", "P"):
        return False
    rgb = _open_rgb(path)
    path.replace(path.with_suffix(".rgba.png"))
    rgb.save(path)
    return True


def _load(path) -> np.ndarray:
    return np.asarray(_open_rgb(path)).astype(int)


def detect(render, min_area: int = 900, rect_min: float = 0.88) -> list[dict]:
    """Regions enclosed by drawn edges (panels, header bands, boxes, chips, picture frames), in render pixels.
    The box is the region's interior; its stroke lies just outside."""
    from scipy import ndimage as ndi

    a = _load(render)
    H, W = a.shape[:2]
    dx = np.abs(np.diff(a, axis=1)).max(2) > EDGE_T
    dy = np.abs(np.diff(a, axis=0)).max(2) > EDGE_T
    edge = np.zeros((H, W), bool)
    edge[:, 1:] |= dx
    edge[:, :-1] |= dx
    edge[1:] |= dy
    edge[:-1] |= dy
    lab, _ = ndi.label(~edge)
    out = []
    for k, sl in enumerate(ndi.find_objects(lab), 1):
        if sl is None:
            continue
        h, w = sl[0].stop - sl[0].start, sl[1].stop - sl[1].start
        if h * w < min_area or h < 12 or w < 12 or (h > 0.9 * H and w > 0.9 * W):
            continue
        comp = lab[sl] == k
        filled = ndi.binary_fill_holes(comp)
        if filled.mean() < rect_min:
            continue
        col = np.median(a[sl][comp], axis=0).astype(int)
        out.append({"x": int(sl[1].start), "y": int(sl[0].start), "w": int(w), "h": int(h), "fill": _hex(col)})
    out.sort(key=lambda r: (r["y"], r["x"]))
    for i, r in enumerate(out):
        r["n"] = i
    return out


def annotate(render, regions, out_path):
    from PIL import ImageDraw

    im = _open_rgb(render)
    d = ImageDraw.Draw(im)
    for r in regions:
        d.rectangle((r["x"], r["y"], r["x"] + r["w"], r["y"] + r["h"]), outline=(230, 0, 0), width=1)
        d.text((r["x"] + 2, r["y"] + 1), str(r["n"]), fill=(230, 0, 0))
    im.save(out_path)


def _hex(c) -> str:
    return "#%02x%02x%02x" % tuple(int(max(0, min(255, v))) for v in c[:3])


def _snap(a: np.ndarray, box, reach: int = SNAP_PX) -> list[float]:
    """Move each side of an estimated box to the strongest straight edge within `reach` px (an edge = a colour step
    along most of that side). A side with no clear edge stays where it was estimated."""
    H, W = a.shape[:2]
    x, y, w, h = box
    out = [x, y, x + w, y + h]
    gx = np.abs(np.diff(a, axis=1)).max(2)  # between columns c and c+1
    gy = np.abs(np.diff(a, axis=0)).max(2)
    def best(vals, base):
        if not vals:
            return base
        s, pos = max(vals)
        return pos if s > 0.55 else base
    y0, y1 = int(max(0, y + 0.2 * h)), int(min(H, y + 0.8 * h))
    x0, x1 = int(max(0, x + 0.2 * w)), int(min(W, x + 0.8 * w))
    for side, pos in (("l", x), ("r", x + w)):
        cand = []
        for c in range(int(pos - reach), int(pos + reach) + 1):
            if 0 <= c < W - 1 and y1 > y0:
                cand.append((float((gx[y0:y1, c] > EDGE_T).mean()), c + 1 if side == "l" else c + 1))
        out[0 if side == "l" else 2] = best(cand, out[0 if side == "l" else 2])
    for side, pos in (("t", y), ("b", y + h)):
        cand = []
        for r in range(int(pos - reach), int(pos + reach) + 1):
            if 0 <= r < H - 1 and x1 > x0:
                cand.append((float((gy[r, x0:x1] > EDGE_T).mean()), r + 1))
        out[1 if side == "t" else 3] = best(cand, out[1 if side == "t" else 3])
    return [out[0], out[1], out[2] - out[0], out[3] - out[1]]


def _colors(a: np.ndarray, box) -> tuple[str, str]:
    """(fill, stroke) of a drawn box: the interior median, and the ring colour farthest from it."""
    x, y, w, h = (int(round(v)) for v in box)
    H, W = a.shape[:2]
    ix0, iy0 = max(0, x + int(0.12 * w)), max(0, y + int(0.12 * h))
    ix1, iy1 = min(W, x + w - int(0.12 * w)), min(H, y + h - int(0.12 * h))
    inner = a[iy0:iy1, ix0:ix1].reshape(-1, 3)
    fill = np.median(inner, axis=0) if len(inner) else np.array([255, 255, 255])
    best, bd = fill, 0.0
    for o in range(-2, 4):
        ring = []
        xa, xb, ya, yb = x + o, x + w - 1 - o, y + o, y + h - 1 - o
        if xb <= xa or yb <= ya:
            continue
        ys = slice(max(0, y + int(0.25 * h)), min(H, y + int(0.75 * h)))
        xs = slice(max(0, x + int(0.25 * w)), min(W, x + int(0.75 * w)))
        for col in (xa, xb):
            if 0 <= col < W and ys.start < ys.stop:
                ring.append(a[ys, col])
        for row in (ya, yb):
            if 0 <= row < H and xs.start < xs.stop:
                ring.append(a[row, xs])
        if not ring:
            continue
        med = np.median(np.concatenate(ring), axis=0)
        d = float(np.abs(med - fill).max())
        if d > bd:
            best, bd = med, d
    return _hex(fill), (_hex(best) if bd > 18 else "none")


def _crop(render_img: Image.Image, box, out_path: Path, clear_bg: bool = True, tol: int = 18) -> Path:
    """Cut a picture out of the render; the background that touches the crop's border becomes transparent, so the
    picture sits on whatever panel tint is behind it."""
    from scipy import ndimage as ndi

    x, y, w, h = (int(round(v)) for v in box)
    im = render_img.crop((x, y, x + w, y + h)).convert("RGBA")
    if clear_bg:
        a = np.asarray(im).astype(int)
        border = np.concatenate([a[0, :, :3], a[-1, :, :3], a[:, 0, :3], a[:, -1, :3]])
        bg = np.median(border, axis=0)
        near = np.abs(a[..., :3] - bg).max(2) <= tol
        lab, _ = ndi.label(near)
        edge_labels = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))) - {0}
        clear = np.isin(lab, list(edge_labels))
        alpha = np.where(clear, 0, 255).astype(np.uint8)
        alpha = np.asarray(Image.fromarray(alpha).filter(__import__("PIL.ImageFilter", fromlist=["x"]).GaussianBlur(0.6)))
        a = a.astype(np.uint8)
        a[..., 3] = alpha
        im = Image.fromarray(a, "RGBA")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    im.save(out_path)
    return out_path


def _data_uri(path: Path) -> str:
    raw = Path(path).read_bytes()
    ext = str(path).lower().rsplit(".", 1)[-1]
    mime = {"png": "image/png", "svg": "image/svg+xml", "jpg": "image/jpeg", "jpeg": "image/jpeg",
            "gif": "image/gif", "webp": "image/webp"}.get(ext)
    if mime is None:
        raise PaperFigError(f"{path}: a picture is PNG, JPEG, SVG, GIF or WebP")
    return f"data:{mime}," + base64.b64encode(raw).decode("ascii")  # an SVG labelled JPEG drew blank (EADO run)


# ---------------------------------------------------------------- scene → draw.io

@dataclass
class El:
    id: str
    kind: str
    box: list
    spec: dict
    fill: str = "none"
    stroke: str = "none"
    parent: str | None = None
    children: list = field(default_factory=list)
    src: list | None = None  # where it sits in the render (colours sampled there) — `fit` moves `box`, not this


def _style(d: dict) -> str:
    return ";".join(f"{k}={v}" for k, v in d.items() if v is not None) + ";"


def _font_keys(fam: str, size: float, bold: bool, color: str) -> dict:
    from .styles import DISPLAY_FONTS, _font_source

    st = {"fontFamily": fam, "fontSize": f"{size:.2f}", "fontColor": color, "fontStyle": 1 if bold else 0}
    if fam in DISPLAY_FONTS:
        st["fontSource"] = _font_source(fam)
    return st


# The largest empty square on a figure, as a share of its content area. Measured 2026-12-16 on 401 published method
# figures (kb crops): median 0.034, p90 0.080, p95 0.101. A user rejected a delivered figure whose left side stood
# empty (0.096; the authors' figure of the same method 0.014); every other delivered figure measured 0.018–0.047.
VOID_P90 = 0.080


def largest_void(png) -> dict | None:
    """The largest square with no edge in it (any flat fill counts as empty: a bare panel interior is empty too), on
    a grid of ~160 cells across the content. Returns its share of the content area and its centre (fractions)."""
    im = np.asarray(Image.open(png).convert("RGB")).astype(np.int16)
    ys, xs = np.where(np.abs(im - 255).max(axis=2) > 24)
    if not len(ys):
        return None
    im = im[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    H, W = im.shape[:2]
    c = max(2, W // 160)
    h, w = H // c, W // c
    if h < 4 or w < 4:
        return None
    blk = im[:h * c, :w * c].reshape(h, c, w, c, 3)
    flat = ((blk.max(axis=(1, 3)) - blk.min(axis=(1, 3))).max(axis=2) < 18).tolist()
    dp = [[0] * (w + 1) for _ in range(h + 1)]
    side, bi, bj = 0, 0, 0
    for i in range(h):
        row, up, cur = flat[i], dp[i], dp[i + 1]
        for j in range(w):
            if row[j]:
                v = 1 + min(up[j], up[j + 1], cur[j])
                cur[j + 1] = v
                if v > side:
                    side, bi, bj = v, i, j
    return {"share": side * side / (h * w), "cx": (bj + 1 - side / 2) / w, "cy": (bi + 1 - side / 2) / h}


def _void_check(png) -> list[tuple[str, str, str]]:
    v = largest_void(png)
    if not v:
        return []
    where = (("top", "middle", "bottom")[min(2, int(v["cy"] * 3))] + " " +
             ("left", "centre", "right")[min(2, int(v["cx"] * 3))])
    msg = (f"the largest empty area, {where}, is {v['share']:.1%} of the figure (published method figures: median "
           f"3.4 %, 90 % of them under {VOID_P90:.0%})")
    if v["share"] > VOID_P90:
        return [("warn", "void", msg + " — move the parts beside it into it (an input beside the block it feeds), "
                 "or shrink the figure's height or width to its content")]
    return [("info", "void", msg)]


class Rebuild:
    def __init__(self, scene_path):
        self.path = Path(scene_path)
        self.s = json.loads(self.path.read_text())
        self.render = (self.path.parent / self.s["render"]).resolve()
        self.s["render"] = str(self.render)  # absolute in the copy the build keeps (fig.scene.json)
        if not self.render.is_file():
            raise PaperFigError(f"render not found: {self.render}")
        if self.s.get("family"):  # an earlier figure of the same paper this one must match (its fig.drawio)
            fam = (self.path.parent / self.s["family"]).resolve()
            if not fam.is_file():
                raise PaperFigError(f"family figure not found: {fam}")
            self.s["family"] = str(fam)
        self.img = _open_rgb(self.render)
        self.a = np.asarray(self.img).astype(int)
        self.W, self.H = self.img.size
        self.t = {"family": "Helvetica", "title_family": "Helvetica", "title": 30, "label": 24, "small": 20}
        from . import ga as _ga
        self.ga = _ga.profile(self.s.get("ga"))  # a graphical abstract: the publisher's size, type and font rules
        if self.ga and not {"family", "title_family"} & set(self.s.get("type", {})):
            self.t["family"] = self.t["title_family"] = self.ga["fonts"][0]
        self.t.update(self.s.get("type", {}))
        # the size a label is drawn at is settled before the elements: their boxes are measured with it (raised afterwards, every text box was too small)
        self.pw = self.s.get("print_width_in")
        if self.ga and self.ga["width_in"]:
            self.pw = self.ga["width_in"]  # the publisher's minimum pixel width at 300 dpi
        if self.pw is None:  # the venue's text or column width (kb/formats.json), like a blueprint's
            if not self.s.get("venue"):
                raise PaperFigError("the scene needs print_width_in, or venue + width (double / single)")
            from .blueprint import Figure
            from .pipeline import venue_width
            self.pw = venue_width(Figure(type="overview", venue=self.s["venue"],
                                                          width=self.s.get("width", "double")))
        self.goal = max(GOAL_PT, (self.ga or {}).get("min_pt") or 0)  # Cell asks 12 pt, JCB 8 pt
        self.floor = (self.ga or {}).get("min_pt") or FLOOR_PT
        self.k = self.pw * 72.0 / self.W  # pt per render px
        goal_px = self.goal / self.k  # 7 pt at the print width, by construction (renders come back at 4.5–6 pt)
        self.raised = []
        for role in ("label", "small"):
            if self.t[role] < goal_px - 0.05:
                self.raised.append(f"{role} {self.t[role]:.0f} → {goal_px:.1f} px")
                self.t[role] = math.ceil(goal_px * 10) / 10  # never round under the goal (21.7 px printed 6.99 pt)
        self.t["title"] = max(self.t["title"], round(self.t["label"] * 1.15, 1))
        self.lead = [i for i in self.s.get("lead") or [] if isinstance(i, str)]
        self.notes: list[str] = []
        self.snapped: list[str] = []
        self.shrunk: list[str] = []
        self.els: dict[str, El] = {}
        regions = None
        for e in [*self.s["elements"], *self.s.get("edges", [])]:
            if e.get("id") in JS_NAMES:
                raise PaperFigError(f"id '{e['id']}': draw.io cannot load a cell of this name (its own code uses it) — call it '{e['id']}_1' or by its role")
        for e in self.s["elements"]:
            if e.get("src"):  # absolute, so the copy a build keeps still finds the file
                e["src"] = str((self.path.parent / e["src"]).resolve())
            if e.get("frames"):
                e["frames"] = [str((self.path.parent / f).resolve()) for f in e["frames"]]
            if e["id"] in self.els:
                raise PaperFigError(f"duplicate element id '{e['id']}'")
            if e.get("kind", "box") not in KINDS:
                raise PaperFigError(f"'{e['id']}': no kind '{e['kind']}' — one of {', '.join(KINDS)}")
            if "region" in e:
                if regions is None:
                    regions = {r["n"]: r for r in detect(self.render)}
                r = regions.get(e["region"])
                if r is None:
                    raise PaperFigError(f"'{e['id']}': no detected region {e['region']}")
                box = [r["x"] - 1.5, r["y"] - 1.5, r["w"] + 3, r["h"] + 3]  # the stroke sits around the interior
            elif "box" in e:
                box = list(map(float, e["box"]))
                if e.get("snap", e.get("kind") in ("panel", "lane", "box", "chip", "picture")) and e.get("kind") != "text":
                    est, box = box, _snap(self.a, box)
                    moved = max(abs(a_ - b_) for a_, b_ in zip(est, box))
                    if moved > 4:
                        self.snapped.append(f"'{e['id']}': snapped to the render's edges, moved {moved:.0f} px "
                                            "(\"snap\": false keeps the box as given)")
            else:
                raise PaperFigError(f"'{e['id']}': give a box or a region")
            if e.get("kind") == "text" and e.get("text") and e.get("tight", True):
                role = e.get("role", "label")
                fam = self.t["title_family"] if role == "title" else self.t["family"]
                tw, th = measure(e["text"], self._size(role, e),
                                 e.get("bold", role == "title"), fam)
                tw, th = tw + 4, th + 2
                if e.get("vertical"):
                    tw, th = th, tw
                al = e.get("align", "center")
                nx = box[0] if al == "left" else (box[0] + box[2] - tw if al == "right" else box[0] + (box[2] - tw) / 2)
                va = e.get("valign", "middle")  # one- and two-line titles of a row of cards share their top
                ny = box[1] if va == "top" else (box[1] + box[3] - th if va == "bottom" else box[1] + (box[3] - th) / 2)
                box = [nx, ny, tw, th]
            el = El(e["id"], e.get("kind", "box"), box, e, parent=e.get("in"))
            at = list(map(float, e["sample_at"])) if e.get("sample_at") else box  # moved: its colours stay where drawn
            if el.kind in ("panel", "lane", "box", "chip", "op", "port", *STRUCTURES):
                f, s = _colors(self.a, at)
                if el.kind == "lane":  # content covers a lane's middle: its tint is in the margin
                    f = self._margin_color(box, 0)
                el.fill, el.stroke = (v[0] if isinstance(v, list) else v for v in (e.get("fill", f), e.get("stroke", s)))
                if el.kind == "cells" and e.get("rows"):  # its cells have colours of their own: the commonest stands for it
                    seen = [c[1] for r in grid_of(e, el.fill) for c in r if c]
                    el.fill = max(seen, key=seen.count) if seen else el.fill
            self.els[el.id] = el
        for el in self.els.values():
            if el.parent:
                if el.parent not in self.els:
                    raise PaperFigError(f"'{el.id}' is in unknown '{el.parent}'")
                self.els[el.parent].children.append(el.id)
        for el in self.els.values():
            el.src = list(map(float, el.spec["sample_at"])) if el.spec.get("sample_at") else list(el.box)
        for el in self.els.values():  # a container's middle is its content: its tint is in the margin
            if el.children and el.kind in ("box", "chip") and "fill" not in el.spec:
                el.fill = self._margin_color(el.box, 0)
        self.aligned = self._align()
        self._fit_containers()
        self.cells: list[str] = []
        self.min_pt: list[tuple[float, str]] = []
        self.badge_misses: list[str] = []  # boxes too small for their state icons
        self.band_fills: dict = {}  # panel id → its title band's fill as drawn
        self.vertical_state: list[str] = []  # boxes with upright text whose state icon is not drawn
        self.band_short: list[str] = []  # panel bands too short for title + subtitle
        self.titles: dict[str, list[float]] = {}  # panel or titled group → where its title is drawn
        self.node_boxes: dict[str, list] = {}  # graph id → its nodes, where a line can meet it
        self.lines: list[tuple[str, list, tuple]] = []  # (edge id, points, (from id, to id)) for the line checks

    # -- helpers
    def _w(self, sp: dict, default_px: float, floor_pt: float, key: str = "stroke_width") -> float:
        """A stroke width in render px: the scene's, else the default raised to `floor_pt` at the print width."""
        return float(sp[key]) if key in sp else max(default_px, floor_pt / self.k)

    def _abs(self, eid):
        return self.els[eid].box

    def _rel(self, el: El):
        x, y, w, h = el.box
        if el.parent:
            px, py = self.els[el.parent].box[:2]
            return x - px, y - py, w, h
        return x, y, w, h

    def _cell(self, cid, value, style, el: El | None = None, geo=None, vertex=True, parent="1", extra=""):
        g = geo if geo is not None else self._rel(el)
        par = (el.parent if el is not None and el.parent else parent)
        val = html.escape(value or "", quote=True)
        self.cells.append(
            f'<mxCell id="{cid}" value="{val}" style="{html.escape(style, quote=True)}" '
            f'{"vertex" if vertex else "edge"}="1" parent="{par}">'
            f'<mxGeometry x="{g[0]:.2f}" y="{g[1]:.2f}" width="{g[2]:.2f}" height="{g[3]:.2f}" as="geometry"/>'
            f'</mxCell>' if vertex else extra)

    def _size(self, role, el_spec):
        if "size" in el_spec:
            return float(el_spec["size"])
        sz = float(self.t[role if role in self.t else "label"])
        return max(sz, round(LEAD * self.t["label"], 1)) if el_spec.get("id") in self.lead else sz

    def _text_html(self, text, color=None):
        from .markup import SMALL_COLOR, to_html
        h = to_html(text)
        return h.replace(SMALL_COLOR, color) if color else h  # white text on a saturated box: its <small> too

    def _fit(self, el: El, text: str, size: float, bold: bool, fam: str, pad_x: float, pad_y: float, clear=None) -> float:
        """The largest size ≤ the asked one at which the text fits the box (and `clear(width, height)` of its letters holds); note any shrink."""
        if not text:
            return size
        w, h = el.box[2] - 2 * pad_x, el.box[3] - 2 * pad_y
        s = size
        while s > 6:
            tw, th = measure(text, s, bold, fam)
            if tw <= w + 0.5 and th <= h + 0.5 and (clear is None or clear(tw, th - 0.4 * s)):  # the letters, without the line's leading
                break
            s -= 0.5
        if s < size:
            msg = f"'{el.id}': text shrunk {size:.1f} → {s:.1f} px to fit"
            (self.shrunk if s < 0.85 * size else self.notes).append(msg)
        self.min_pt.append((s * self.k, el.id))
        return s

    ALIGN_PX, PEER_H = 6.0, 0.08
    VIA_SNAP = 6.0  # a bend this close to the previous point's line is put on it (render-measured near misses);
    # 10 swallowed an intended 8 px offset beside a column (2026-12-16); 6 changed no check on eight real figures

    def _align(self) -> list[str]:
        """Neighbours a reader expects in line are put in line, by construction (2026-12-15). Boxes are measured
        on the render, so peers in one row came back 1–5 px apart (24 such pairs in one blind run's figure): too
        little to read as a choice, enough to look careless at 100 %. Within one container, leaf parts whose
        rows overlap and whose centres are within ALIGN_PX share the cluster's median centre; the same for
        columns; boxes of one kind in one row whose heights differ by less than PEER_H share the largest height.
        Containers never move; `"align": false` keeps a part where the scene put it."""
        kinds = ("box", "chip", "op", "solid", "stack", "cells", "graph", "picture", "port")
        moved = []
        groups: dict = {}
        for el in self.els.values():
            if el.kind in kinds and not el.children and el.spec.get("align", True) is not False:
                groups.setdefault(el.parent, []).append(el)

        def span_overlap(a, b, i):  # overlap of the two boxes along axis i (0: x, 1: y)
            return min(a.box[i] + a.box[i + 2], b.box[i] + b.box[i + 2]) - max(a.box[i], b.box[i])

        def same_row(a, b):  # side by side: their heights overlap by half the smaller, centres nearly level
            return span_overlap(a, b, 1) > 0.5 * min(a.box[3], b.box[3]) and span_overlap(a, b, 0) <= 0 and \
                abs((a.box[1] + a.box[3] / 2) - (b.box[1] + b.box[3] / 2)) <= self.ALIGN_PX

        def same_col(a, b):  # stacked: their widths overlap by half the smaller, centres nearly plumb
            return span_overlap(a, b, 0) > 0.5 * min(a.box[2], b.box[2]) and span_overlap(a, b, 1) <= 0 and \
                abs((a.box[0] + a.box[2] / 2) - (b.box[0] + b.box[2] / 2)) <= self.ALIGN_PX

        def clusters(es, axis):  # pairs in one row (axis 1) or one column (axis 0), joined into groups
            parent = list(range(len(es)))
            test = same_row if axis == 1 else same_col

            def find(i):
                while parent[i] != i:
                    parent[i] = parent[parent[i]]
                    i = parent[i]
                return i
            for i, a in enumerate(es):
                for j in range(i + 1, len(es)):
                    if test(a, es[j]):
                        parent[find(i)] = find(j)
            out: dict = {}
            for i in range(len(es)):
                out.setdefault(find(i), []).append(es[i])
            return [c for c in out.values() if len(c) > 1]

        def tight(c, i):  # a chain of near pairs can spread wider than one step: a wider spread is a choice
            cs = [e.box[i] + e.box[i + 2] / 2 for e in c]
            return max(cs) - min(cs) <= 1.5 * self.ALIGN_PX

        before = {el.id: list(el.box) for es in groups.values() for el in es}

        def overlaps(a, b):
            return span_overlap(a, b, 0) > 0.5 and span_overlap(a, b, 1) > 0.5

        for es in groups.values():
            for c in [c for c in clusters(es, 1) if tight(c, 1)]:  # rows: one centre line, one height for peers
                hs = {}
                for el in c:
                    if el.kind in ("box", "chip"):
                        hs.setdefault(el.kind, []).append(el)
                for same in hs.values():
                    tall = max(e.box[3] for e in same)
                    for e in same:
                        if e.box[3] < tall and (tall - e.box[3]) / tall < self.PEER_H:
                            e.box = [e.box[0], e.box[1] - (tall - e.box[3]) / 2, e.box[2], tall]
                cy = sorted(e.box[1] + e.box[3] / 2 for e in c)[len(c) // 2]
                for e in c:
                    d = cy - (e.box[1] + e.box[3] / 2)
                    if abs(d) > 0.05:
                        e.box = [e.box[0], e.box[1] + d, e.box[2], e.box[3]]
                        moved.append(e.id)
            for c in [c for c in clusters(es, 0) if tight(c, 0)]:  # columns (stacked): one centre line
                cx = sorted(e.box[0] + e.box[2] / 2 for e in c)[len(c) // 2]
                for e in c:
                    d = cx - (e.box[0] + e.box[2] / 2)
                    if abs(d) > 0.05:
                        e.box = [e.box[0] + d, e.box[1], e.box[2], e.box[3]]
                        moved.append(e.id)
        # a move that makes two parts overlap is undone: alignment never trades a jitter for a collision. Same
        # test as the build's `overlap` warning, against every leaf (labels and other containers' parts too).
        leaves = [el for el in self.els.values() if not el.children and el.kind != "lane"]

        def hit(a, abox, b, bbox):
            if a.parent == b.id or b.parent == a.id or a is b:
                return False
            ox = min(abox[0] + abox[2], bbox[0] + bbox[2]) - max(abox[0], bbox[0])
            oy = min(abox[1] + abox[3], bbox[1] + bbox[3]) - max(abox[1], bbox[1])
            return ox > 3 and oy > 3 and ox * oy > 0.08 * min(abox[2] * abox[3], bbox[2] * bbox[3])

        changed = True
        while changed:  # undoing one move can uncover another collision with it: repeat until none
            changed = False
            for a in [self.els[m] for m in set(moved)]:
                for b in leaves:
                    if hit(a, a.box, b, b.box) and not hit(a, before[a.id], b, before.get(b.id, b.box)):
                        a.box = before[a.id]
                        moved = [m for m in moved if m != a.id]
                        changed = True
                        break
        return sorted(set(moved))

    def _fit_containers(self):
        """`"fit": true` on a panel, lane or container: its box becomes its children's extent plus `pad` (and the
        header band) — the render's panel size was set before the level dropped details, so it holds empty space."""
        def depth(eid):
            d, x = 0, self.els[eid].parent
            while x:
                d, x = d + 1, self.els[x].parent
            return d
        for el in sorted(self.els.values(), key=lambda e: -depth(e.id)):  # inner containers first
            if not (el.spec.get("fit") and el.children):
                continue
            boxes = [self.els[c].box for c in el.children]
            x0 = min(b[0] for b in boxes); y0 = min(b[1] for b in boxes)
            x1 = max(b[0] + b[2] for b in boxes); y1 = max(b[1] + b[3] for b in boxes)
            pad = float(el.spec.get("pad", 16))
            top = float(el.spec.get("band", 0)) + pad
            el.box = [x0 - pad, y0 - top, x1 - x0 + 2 * pad, y1 - y0 + top + pad]

    def _margin_color(self, box, band) -> str:
        """A panel's body tint: the pixels 5-9 px inside its left, right and bottom borders (its content covers
        the middle)."""
        x, y, w, h = (int(round(v)) for v in box)
        a = self.a
        y0, y1 = y + int(band) + 10, y + h - 12
        strips = [a[y0:y1, x + 5:x + 9], a[y0:y1, x + w - 9:x + w - 5], a[y + h - 9:y + h - 5, x + 12:x + w - 12]]
        px = np.concatenate([s_.reshape(-1, 3) for s_ in strips if s_.size] or [a[y:y + h, x:x + w].reshape(-1, 3)])  # too low for a margin
        return _hex(np.median(px, axis=0))

    # -- emitters
    def _panel(self, el: El):
        sp = el.spec
        band = float(sp.get("band", 0))
        fam = self.t["title_family"]
        size = self._size("title", sp)
        r = sp.get("radius", 14)
        if band:
            bx = [el.src[0], el.src[1], el.src[2], band]
            bf, _ = _colors(self.a, [bx[0] + 4, bx[1] + 3, bx[2] - 8, max(6, band - 6)])
            of = self._margin_color(el.src, band)
            self.band_fills[el.id] = sp.get("band_fill", bf)  # sampled from the render when not given: checked too
            st = {"swimlane": None, "rounded": 1, "arcSize": r, "absoluteArcSize": 1, "startSize": f"{band:.1f}",
                  "fillColor": sp.get("band_fill", bf), "swimlaneFillColor": sp.get("fill", of),
                  "strokeColor": el.stroke, "strokeWidth": f"{self._w(sp, 1.6, OUTLINE_PT):.2f}", "horizontal": 1,
                  "align": sp.get("align", "left"), "spacingLeft": sp.get("indent", 18), "verticalAlign": "middle",
                  "html": 1, "collapsible": 0, "container": 1, "swimlaneLine": 0, "shadow": 0}
            st["swimlane"] = None
            style = "swimlane;" + _style({k: v for k, v in st.items() if k != "swimlane"})
            self.min_pt.append((size * self.k, el.id))
        else:
            style = _style({"rounded": 1, "arcSize": r, "absoluteArcSize": 1, "fillColor": el.fill,
                            "strokeColor": el.stroke, "strokeWidth": f"{self._w(sp, 1.4, OUTLINE_PT):.2f}", "container": 1,
                            "html": 1, "align": "left", "verticalAlign": "top", "spacingLeft": 12, "spacingTop": 4})
        if sp.get("dashed"):  # a dashed container (a render's dashed stage frame): boxes took it, panels ignored it
            style += "dashed=1;dashPattern=6 4;"
        fk = _font_keys(fam, size, sp.get("bold", True), sp.get("color", TEXT_COLOR))
        value = self._text_html(sp.get("text", ""))
        if sp.get("subtitle"):  # a second, lighter line under the title, in the header band
            sub = float(sp.get("subtitle_size", self.t["small"]))
            self.min_pt.append((sub * self.k, el.id + " subtitle"))
            value += (f'<br><span style="font-size:{sub:.1f}px;font-weight:normal;color:{sp.get("subtitle_color", "#374151")}">'
                      f'{self._text_html(sp["subtitle"])}</span>')
        if sp.get("text"):
            self.titles[el.id] = self._title_box(el)
        need = self.titles.get(el.id, (0, 0, 0, 0.0))[3]
        if band and band < need + 6 - 0.5:  # (half a px of measuring noise: "need 92, has 92")
            self.band_short.append(f"'{el.id}': its title{' and subtitle need' if sp.get('subtitle') else ' needs'} a "
                                   f"{need + 6:.0f} px band, it has {band:.0f}")
        self._cell(el.id, value, style + _style(fk), el)

    def _title_box(self, el: El) -> list[float]:
        """Where a panel's title (and subtitle) is drawn: centred in its header band, or at the panel's top left."""
        sp = el.spec
        x, y, w, _ = el.box
        tw, th = measure(sp.get("text", ""), self._size("title", sp), sp.get("bold", True), self.t["title_family"])
        if sp.get("subtitle"):
            sw, sh = measure(sp["subtitle"], float(sp.get("subtitle_size", self.t["small"])), False, self.t["title_family"])
            tw, th = max(tw, sw), th + sh
        band = float(sp.get("band", 0))
        if not band:
            return [x + 12, y + 4, tw, th]
        left = sp.get("align", "left") == "left"
        return [x + float(sp.get("indent", 18)) if left else x + (w - tw) / 2, y + (band - th) / 2, tw, th]

    def _title_problems(self) -> list[tuple[str, str, str]]:
        """A panel's or group's title that leaves it, or lies on what it holds (README's InstantProtect figure: two-line
        titles on the boxes below them; `overlap` reads leaves only, and a title is part of its container)."""
        out = []
        for eid, (tx, ty, tw, th) in self.titles.items():
            el = self.els[eid]
            x, _, w, _ = el.box
            if tx < x + 2 or tx + tw > x + w - 2:
                out.append(("warn", "title-room", f"the title of '{el.id}' is {tw:.0f} px wide and leaves its {w:.0f} px "
                            "container — break it over two lines (and raise a panel's `band`), shorten it, or widen it"))
            on = []
            for o in self.els.values():
                if o.id == eid or o.id in self._up(eid) or o.kind == "lane" or not _drawn(o.spec):
                    continue
                ox, oy, ow, oh = o.box
                dx, dy = min(tx + tw, ox + ow) - max(tx, ox), min(ty + th, oy + oh) - max(ty, oy)
                if dx > 3 and dy * self.k > -1:  # a title's descenders under 1 pt from a border read as on it
                    on.append(o.id)
            if on:
                out.append(("warn", "title-room", f"the title of '{el.id}' lies on or touches {', '.join(on)} — move the "
                            "content away from it, or shorten the title"))
        return out

    def _box(self, el: El):
        sp = el.spec
        role = sp.get("role", "label")
        fam = self.t["title_family"] if role == "title" else self.t["family"]
        bold = sp.get("bold", role == "title")
        vertical = sp.get("vertical", False)
        if vertical:  # fit against the swapped box: the text runs bottom-to-top
            el.box = [el.box[0], el.box[1], el.box[3], el.box[2]]
        icons = () if el.kind == "lane" or vertical else STATE_ICONS.get(sp.get("state"), ())
        if vertical and STATE_ICONS.get(sp.get("state")):  # a tall box's state was dropped with no word (2026-12-16)
            self.vertical_state.append(el.id)
        room, full = self._badge_room(el, icons, sp.get("text", ""), self._size(role, sp), bold, fam), el.box
        if room:
            el.box = room["fit"]
        clear = None
        if sp.get("shape") == "trapezoid" and not el.children and (sp.get("align", "center"), sp.get("valign", "middle")) == ("center", "middle"):
            whole, lies = (full if not vertical else [full[0], full[1], full[3], full[2]]), sp.get("taper", "in") in ("in", "out")
            fx, fy, fw, fh = el.box if not vertical else whole
            narrow_high = sp.get("taper", "in") in ("in", "down")  # the narrow end: right / bottom, else left / top

            def clear(tw, th):  # the label's corners towards the narrow end stay inside the slanted sides
                tw, th = (th, tw) if vertical else (tw, th)
                _, _, w, h = whole
                run, along, across = (w, tw, th) if lies else (h, th, tw)
                mid = (fx - whole[0] + fw / 2) if lies else (fy - whole[1] + fh / 2)
                cross, room_ = ((fy - whole[1] + fh / 2), h) if lies else ((fx - whole[0] + fw / 2), w)
                end = (mid + along / 2 if narrow_high else run - mid + along / 2) / run
                cut = min(w, h) * TRAPEZOID_CUT * end
                return cross - across / 2 >= cut - 0.5 and cross + across / 2 <= room_ - cut + 0.5
        size = self._fit(el, sp.get("text", ""), self._size(role, sp), bold, fam, 6 + sp.get("indent", 0) / 2, 3, clear)
        el.box = full
        if vertical:
            el.box = [el.box[0], el.box[1], el.box[3], el.box[2]]
        shape = {}
        if sp.get("shape") == "trapezoid":  # an encoder narrows along the flow, a decoder widens (`taper`: in / out)
            shape = {"shape": "trapezoid", "perimeter": "trapezoidPerimeter", "fixedSize": 1,
                     "size": round(min(el.box[2], el.box[3]) * TRAPEZOID_CUT, 1),
                     "direction": TRAPEZOID_DIR[sp.get("taper", "in")]}
        elif sp.get("shape") == "ellipse":  # a badge or a step number: draw.io caps a box's corner radius
            shape = {"shape": "ellipse", "perimeter": "ellipsePerimeter"}
        st = {**shape, "rounded": 1, "arcSize": sp.get("radius", 10), "absoluteArcSize": 1, "whiteSpace": "wrap", "html": 1,
              "fillColor": el.fill, "strokeColor": el.stroke, "strokeWidth": f"{self._w(sp, 1.4, OUTLINE_PT):.2f}",
              "align": sp.get("align", "center"), "verticalAlign": sp.get("valign", "middle"),
              "spacingLeft": sp.get("indent", 0)}
        if room:
            for side, px in room["spacing"].items():
                st[side] = st.get(side, 0) + round(px, 1)
        if sp.get("state") == "none" and el.kind in ("box", "chip"):  # parameter-free: unmarked would read as trained
            st["dashed"], st["dashPattern"] = 1, "6 4"
        if sp.get("dashed"):
            st["dashed"] = 1
        if vertical:
            st["horizontal"] = 0
        if el.children:
            st["container"] = 1
            if sp.get("text"):  # a group's own title
                (tw, th), (x, y, w, h) = measure(sp["text"], size, bold, fam), el.box
                ty = {"top": y + 2, "bottom": y + h - th - 2}.get(sp.get("valign", "middle"), y + (h - th) / 2)
                tx = {"left": x + 4 + sp.get("indent", 0), "right": x + w - tw - 4}.get(sp.get("align", "center"), x + (w - tw) / 2)
                self.titles[el.id] = [tx, ty, tw, th]
        st.update(_font_keys(fam, size, bold, sp.get("color", TEXT_COLOR)))
        self._cell(el.id, self._text_html(sp.get("text", ""), sp.get("color")), _style(st), el)
        if icons:
            self._badges(el)

    def _badge_room(self, el: El, icons, text, size, bold, fam):
        """Where a part's state icons go inside it: centred above the label when the box is tall enough, else left
        of it. Returns the box the label is fitted into, the spacing that keeps it clear, and the icons' boxes."""
        if not icons:
            return None
        x, y, w, h = el.box
        n = len(icons)
        s = max(14.0, min(self.t["label"] * 1.15, h * 0.34, (w - 12) / n * 0.8))
        tw, th = measure(text, size, bold, fam) if text else (0.0, 0.0)
        top_inset = bottom = side = 0.0
        if el.spec.get("shape") == "trapezoid":
            cut = min(w, h) * TRAPEZOID_CUT
            if el.spec.get("taper", "in") in ("in", "out"):  # slanted top and bottom: lower and higher towards the narrow end
                top_inset, bottom = cut * (0.5 + n * s / (2 * w)), cut * (0.5 + min(tw, w) / (2 * w))
            else:  # slanted sides, at the row the icons take beside the label
                side = cut * (0.5 + s / (2 * h))
        if h - th - 10 >= s + 8 + top_inset + bottom:
            y0 = y + 6 + top_inset
            boxes = [[x + (w - n * s) / 2 + k * s, y0, s, s] for k in range(n)]
            dy = y0 + s + 2 - y
            return {"fit": [x, y + dy, w, h - dy - bottom], "spacing": {"spacingTop": dy, **({"spacingBottom": bottom} if bottom else {})}, "icons": boxes}
        x0 = x + 8 + side
        boxes = [[x0 + k * s, y + (h - s) / 2, s, s] for k in range(n)]
        dx = 8 + side + n * s + 4
        need = measure(text, size * 0.85, bold, fam)[0] + 12 if text else 0.0  # the label at its smallest quiet fit
        if w - dx - side < max(need, 12.0) or h < s + 4:  # no room beside the label either: say so, never squash it
            if el.id not in self.badge_misses:
                self.badge_misses.append(el.id)
            return None
        return {"fit": [x + dx, y, w - dx - side, h], "spacing": {"spacingLeft": dx, **({"spacingRight": side} if side else {})}, "icons": boxes}

    def _badges(self, el: El, legend=False):
        """The part's parameter state as native icons (a snowflake: frozen; a snowflake and a flame: tuned) inside it,
        or a `key` legend entry's one icon filling its box. Separate cells in the part's container, so they move
        with it and can be recoloured or deleted."""
        from .solids import icon_style
        st = el.spec.get("state")
        if legend:
            icons = LEGEND_ICON.get(st, ())
            x, y, w, h = el.box
            sz = min(h, w / max(1, len(icons)))
            boxes = [[x + k * sz, y + (h - sz) / 2, sz, sz] for k in range(len(icons))]
        else:  # a box or chip: the same room its label was fitted around
            role = el.spec.get("role", "label")
            fam = self.t["title_family"] if role == "title" else self.t["family"]
            icons = STATE_ICONS.get(st, ())
            room = self._badge_room(el, icons, el.spec.get("text", ""), self._size(role, el.spec),
                                    el.spec.get("bold", role == "title"), fam)
            boxes = room["icons"] if room else []
        px, py = (self.els[el.parent].box[:2] if el.parent else (0.0, 0.0))
        for k, (name, b) in enumerate(zip(icons, boxes)):
            self._cell(f"{el.id}.state{k}", "", icon_style(name), geo=(b[0] - px, b[1] - py, b[2], b[3]),
                       parent=el.parent or "1")

    def _group(self, el: El, cells):
        """A container cell (the element: lines attach to it, dragging it moves its parts) holding native cells."""
        self._cell(el.id, "", "fillColor=none;strokeColor=none;container=1;collapsible=0;recursiveResize=1;", el)
        for c in cells:
            self._cell(f"{el.id}.{c['id']}", "", c["style"], geo=c["geo"], parent=el.id)

    def _solid(self, el: El):
        """A block, tensor, slab or bar, every grid cell its own shape (paperfig/solids.py): `depth` (render px the top
        and side recede; 0 = flat), `grid` [columns, rows, layers], `grid_alpha` (low = a smoothed volume), `marks`
        (fraction of front cells shaded: a sparse response; `mark_fill` their colour)."""
        from .solids import solid_cells
        sp = el.spec
        x, y, w, h = el.box
        self._group(el, solid_cells(w, h, float(sp.get("depth", min(w, h) * 0.25)), sp.get("grid", (0, 0, 0)),
                                    fill=el.fill, stroke=el.stroke, grid_alpha=float(sp.get("grid_alpha", 0.55)),
                                    marks=float(sp.get("marks", 0)), mark_fill=sp.get("mark_fill"), seed=el.id,
                                    stroke_width=self._w(sp, 1.2, OUTLINE_PT)))

    def _stack(self, el: El, assets: Path):
        """`n` sheets shifted by `offset` px (a clip of frames, a stack of maps), one cell each, `fill` / `stroke` one
        colour or one per sheet, front first (features joined from several sources). A stack of frames
        shows a frame on every sheet (user, 2026-12-12: "只有第一张是人脸，后面全是空白的"): `frames` gives one file per
        sheet (the first is the front); otherwise the picture placed `in` the stack (on its front sheet) is repeated
        on every sheet behind it — a video with one frame given is drawn as that frame, repeated."""
        from .solids import stack_cells
        sp = el.spec
        x, y, w, h = el.box
        n = int(sp.get("n", 4))
        fills, strokes = (v if isinstance(v, list) else [v] * n for v in (sp.get("fill", "#ffffff"), sp.get("stroke", el.stroke)))
        if len(fills) != n or len(strokes) != n:
            raise PaperFigError(f"'{el.id}': a list of colours gives one per sheet, front first — {n} sheets, "
                                f"{len(fills)} fill(s), {len(strokes)} stroke(s)")
        sheets = stack_cells(w, h, n, float(sp.get("offset", 8)), sp.get("toward", "right"),
                             fill=fills, stroke=strokes, stroke_width=self._w(sp, 1.2, OUTLINE_PT))
        files = [(self.path.parent / f).resolve() for f in sp.get("frames", [])]
        for f in files:
            if not f.is_file():
                raise PaperFigError(f"'{el.id}': frame file not found: {f}")
        pic = next((self.els[c] for c in el.children if self.els[c].kind == "picture"), None)
        if not files and pic is not None:
            files = [self._picture_file(pic, assets)]
        self._cell(el.id, "", "fillColor=none;strokeColor=none;container=1;collapsible=0;recursiveResize=1;", el)
        n = len(sheets)
        for k, c in enumerate(sheets):  # back to front: each sheet, then its frame, so nearer sheets cover farther
            self._cell(f"{el.id}.{c['id']}", "", c["style"], geo=c["geo"], parent=el.id)
            front = k == n - 1
            if files and not (front and pic is not None):
                f = files[(n - 1 - k) % len(files)]
                gx, gy, gw, gh = c["geo"]
                st = {"shape": "image", "imageAspect": 0, "image": _data_uri(f), "html": 1}
                self._cell(f"{el.id}.frame{n - 1 - k}", "", _style(st), geo=(gx + 1, gy + 1, gw - 2, gh - 2), parent=el.id)

    def _dots(self, el: El):
        """An ellipsis — more of the same frames or blocks — as native dots."""
        from .solids import dots_cells
        x, y, w, h = el.box
        self._group(el, dots_cells(w, h, color=el.spec.get("color", LINE_COLOR), n=int(el.spec.get("n", 3))))

    def _bars(self, el: El):
        """One native bar per value: an encoder's levels, or a schedule computed from the paper's formula."""
        from .solids import bar_boxes
        v = el.spec.get("values")
        if not (isinstance(v, list) and all(x is None or isinstance(x, (int, float)) and 0 <= x <= 1 for x in v) and any(v)):
            raise PaperFigError(f"'{el.id}': bars take `values`, one number from 0 to 1 per bar (its share of the height; null = no bar there)")
        st = f"rounded=0;fillColor={el.fill};strokeColor={el.stroke};strokeWidth={self._w(el.spec, 1.2, OUTLINE_PT):.2f};"
        self._group(el, [{"id": f"b{k}", "geo": g, "style": st}
                         for k, g in enumerate(bar_boxes(el.box[2], el.box[3], v, el.spec.get("align", "middle"))) if g])

    def _cells(self, el: El):
        """A matrix, mask, table of weights or row of tokens, one native cell per entry (`grid_of`)."""
        from .solids import grid_cells
        sp = el.spec
        self._group(el, grid_cells(el.box[2], el.box[3], grid_of(sp, el.fill), stroke=el.stroke, gap=float(sp.get("gap", 0)),
                                   stroke_width=self._w(sp, 0.7, HAIR_PT), mark=sp.get("mark", ()), mark_stroke=sp.get("mark_stroke", LINE_COLOR)))

    def _stroke_cell(self, cid, parent, pts, style: dict, ends=None):
        """A native line inside a glyph: through `pts`, or from one of its cells to another (`ends`), which it then follows."""
        a, b = ends or ("", "")
        tie = f' source="{a}" target="{b}"' if ends else ""
        mid = "".join(f'<mxPoint x="{x:.2f}" y="{y:.2f}"/>' for x, y in pts[1:-1])
        st = _style({"edgeStyle": "none", "rounded": 0, "html": 1, "endArrow": "none", **style})
        self.cells.append(f'<mxCell id="{cid}" value="" style="{html.escape(st, quote=True)}" edge="1" parent="{parent}"{tie}>'
                          f'<mxGeometry relative="1" as="geometry"><mxPoint x="{pts[0][0]:.2f}" y="{pts[0][1]:.2f}" as="sourcePoint"/>'
                          f'<mxPoint x="{pts[-1][0]:.2f}" y="{pts[-1][1]:.2f}" as="targetPoint"/>'
                          + (f'<Array as="points">{mid}</Array>' if mid else "") + "</mxGeometry></mxCell>")

    def _graph(self, el: El):
        """A graph on its own nodes and edges: each node a circle, each edge a line tied to its two nodes (drag a node, its lines
        follow)."""
        from .solids import graph_of
        sp = el.spec
        w, h = el.box[2:]
        nodes, edges = graph_of(sp)
        r0 = float(sp.get("r", max(min(w, h) / 12, 2.5 / self.k)))
        big = max(float(v.get("r", r0)) for v in nodes.values())
        at = {n: (big + v["at"][0] * (w - 2 * big), big + v["at"][1] * (h - 2 * big)) for n, v in nodes.items()}
        num = {n: f"{el.id}.n{k}" for k, n in enumerate(nodes)}
        self._group(el, [])
        for k, e in enumerate(edges):
            wd = self._w(sp, 1.4, LINE_PT, "width") * (0.5 + 1.5 * float(e["weight"]) if "weight" in e else 1)
            self._stroke_cell(f"{el.id}.e{k}", el.id, [at[e["from"]], at[e["to"]]], {
                "strokeColor": e.get("color", sp.get("line_color", LINE_COLOR)), "strokeWidth": f"{wd:.2f}",
                **({"endArrow": "block", "endFill": 1, "endSize": 3} if e["directed"] else {}),
                **({"dashed": 1, "dashPattern": DASH[e["line"]]} if DASH.get(e.get("line")) else {})}, (num[e["from"]], num[e["to"]]))
        for n, v in nodes.items():
            r, (x, y) = float(v.get("r", r0)), at[n]
            st = {"whiteSpace": "wrap", "html": 1, "fillColor": v.get("fill", el.fill), "strokeColor": v.get("stroke", el.stroke),
                  "strokeWidth": f"{self._w(sp, 1.2, OUTLINE_PT):.2f}", "spacing": 0}
            if v.get("text"):
                size = float(v.get("size", self.t["small"]))
                st.update(_font_keys(self.t["family"], size, False, v.get("color", TEXT_COLOR)))
                self.min_pt.append((size * self.k, el.id))
            self.node_boxes.setdefault(el.id, []).append([el.box[0] + x - r, el.box[1] + y - r, 2 * r, 2 * r])
            self._cell(num[n], self._text_html(v["text"]) if v.get("text") else "", "ellipse;" + _style(st), geo=(x - r, y - r, 2 * r, 2 * r), parent=el.id)

    def _curve(self, el: El):
        """A signal, a schedule, a forecast: each curve one native line through its values; `axes` draws the two axes."""
        from .solids import curve_points, curves_of
        sp = el.spec
        w, h = el.box[2:]
        curves = curves_of(sp)
        strokes, lines = (v if isinstance(v, list) else [v] * len(curves) for v in (sp.get("stroke", el.stroke), sp.get("line", "solid")))
        if len(strokes) != len(curves) or len(lines) != len(curves):
            raise PaperFigError(f"'{el.id}': `stroke` and `line` are one value or one per curve ({len(curves)})")
        wd = f"{self._w(sp, 1.6, LINE_PT):.2f}"
        self._group(el, [])
        if sp.get("axes"):
            ax = {"strokeColor": LINE_COLOR, "strokeWidth": f"{self._w({}, 1.2, OUTLINE_PT):.2f}", "endArrow": "block", "endFill": 1, "endSize": 3}
            self._stroke_cell(f"{el.id}.axis_y", el.id, [(0, h), (0, 0)], ax)
            self._stroke_cell(f"{el.id}.axis_x", el.id, [(0, h), (w, h)], ax)
        for k, pts in enumerate(curve_points(w, h, curves, bool(sp.get("tracks")))):
            self._stroke_cell(f"{el.id}.l{k}", el.id, pts, {"strokeColor": strokes[k], "strokeWidth": wd, "lineJoin": "round",
                              **({"dashed": 1, "dashPattern": DASH[lines[k]]} if DASH.get(lines[k]) else {})})

    def _on_curve(self, el: El, box) -> bool:
        """Does a plotted line pass through `box`? A plot's own box is empty paper."""
        from .solids import curve_points, curves_of
        x0, y0, x1, y1 = box[0] - el.box[0], box[1] - el.box[1], box[0] + box[2] - el.box[0], box[1] + box[3] - el.box[1]
        for pts in curve_points(*el.box[2:], curves_of(el.spec), bool(el.spec.get("tracks"))):
            for (ax, ay), (bx, by) in zip(pts, pts[1:]):
                lo, hi = 0.0, 1.0  # the part of the segment inside the box (Liang–Barsky)
                for p, d, a, b in ((ax, bx - ax, x0, x1), (ay, by - ay, y0, y1)):
                    if abs(d) < 1e-9:
                        lo, hi = (lo, hi) if a <= p <= b else (1.0, 0.0)
                    else:
                        t = sorted(((a - p) / d, (b - p) / d))
                        lo, hi = max(lo, t[0]), min(hi, t[1])
                if lo < hi or lo == hi and 0 < lo < 1:
                    return True
        return False

    def _key(self, el: El):
        """A legend sample: a parameter state (`state`), an operator (`symbol`) or a line style (`line`). Its word is a
        `text` beside it."""
        sp = el.spec
        x, y, w, h = self._rel(el)
        par = el.parent or "1"
        if sp.get("state") in LEGEND_ICON:
            self._badges(el, legend=True)
        elif sp.get("state") == "none":
            st = {"rounded": 1, "arcSize": 6, "absoluteArcSize": 1, "fillColor": "#ffffff", "strokeColor": LINE_COLOR,
                  "strokeWidth": 1.4, "dashed": 1, "dashPattern": "6 4"}
            self._cell(f"{el.id}.box", "", _style(st), geo=(x, y + h * 0.15, w, h * 0.7), parent=par)
        elif sp.get("symbol"):
            size = float(sp.get("size", self.t["label"]))
            st = {"whiteSpace": "wrap", "html": 1, "fillColor": "#ffffff", "strokeColor": LINE_COLOR, "strokeWidth": 1.6,
                  "aspect": "fixed"}
            st.update(_font_keys(self.t["family"], size, True, TEXT_COLOR))
            d = min(w, h)
            self.min_pt.append((size * self.k, el.id))
            self._cell(f"{el.id}.op", sp["symbol"], "ellipse;" + _style(st), geo=(x + (w - d) / 2, y + (h - d) / 2, d, d),
                       parent=par)
        elif sp.get("port"):  # a hand-over tag: the same pill as `_port`
            st = {"rounded": 1, "arcSize": 50, "fillColor": "#f3f4f6", "strokeColor": LINE_COLOR, "strokeWidth": 1.2}
            self._cell(f"{el.id}.port", "", _style(st), geo=(x, y + h * 0.2, w, h * 0.6), parent=par)
        elif sp.get("line"):
            # drawn like the lines it names: their pattern, and the width most of them have
            same = [self._w(e, 1.8, LINE_PT, "width") for e in self.s.get("edges", []) if e.get("line", "solid") == sp["line"]]
            wd = self._w(sp, max(same, key=same.count) if same else 1.8, LINE_PT, "width")
            dash = f"dashed=1;dashPattern={DASH[sp['line']]};" if DASH.get(sp["line"]) else ""
            st = f"endArrow=block;endFill=1;endSize=5;html=1;strokeColor={sp.get('color', LINE_COLOR)};strokeWidth={wd:.2f};" + dash
            ym = y + h / 2
            self.cells.append(f'<mxCell id="{el.id}.line" value="" style="{html.escape(st, quote=True)}" edge="1" '
                              f'parent="{par}"><mxGeometry relative="1" as="geometry"><mxPoint x="{x:.2f}" y="{ym:.2f}" '
                              f'as="sourcePoint"/><mxPoint x="{x + w:.2f}" y="{ym:.2f}" as="targetPoint"/></mxGeometry>'
                              "</mxCell>")

    def _near(self) -> list[tuple[str, str, str]]:
        """A part that nearly touches a panel or group it does not belong to reads as part of it, or as a slip (user,
        2026-12-17: a hand-over tag sat 2 px above the pyramid box — "离的很近"). Overlaps are `overlap`'s; text
        labels sit close by design; an element and its own ancestors are not neighbours."""
        found, seen, tight = [], set(), {}
        groups = [g for g in self.els.values() if g.children and g.kind != "lane" and _drawn(g.spec)]  # an unseen wrapper has no border to touch
        tile = lambda a, b: a.parent == b.parent and a.kind == b.kind and all(abs(p - q) < 1.5 for p, q in zip(a.box[2:], b.box[2:]))  # noqa: E731
        for a in self.els.values():
            if a.kind in ("text", "key", "lane") or not a.box or not _drawn(a.spec):
                continue
            up = self._up(a.id)
            for g in groups:
                if g.id == a.id or g.id in up or a.id in self._up(g.id) or frozenset((a.id, g.id)) in seen or tile(a, g):
                    continue  # tiles: peers of one size set side by side, a sheet of frames or tokens
                ax, ay, aw, ah = a.box
                gx, gy, gw, gh = g.box
                dx = max(gx - (ax + aw), ax - (gx + gw))  # the gap along x (negative: they overlap in x)
                dy = max(gy - (ay + ah), ay - (gy + gh))
                gap = dx if dy < 0 else dy if dx < 0 else None
                if gap is not None and 0 <= gap * self.k < 2:  # under 2 pt (0.7 mm) they touch in print
                    seen.add(frozenset((a.id, g.id)))
                    found.append(("warn", "near", f"'{a.id}' sits {gap * self.k:.1f} pt from '{g.id}', which it is not "
                                  "part of: in print they touch — move it at least 3 pt away (or into it)"))
            # the same from inside: a part against the border of its own panel or titled group (a frame drawn round a
            # picture has no title, and is meant to touch it)
            g = self.els.get(a.parent)
            if g is None or a.kind == "dots" or not _drawn(a.spec) or not _drawn(g.spec) or not (g.kind == "panel" or g.id in self.titles):
                continue
            (ax, ay, aw, ah), (gx, gy, gw, gh) = a.box, g.box
            gap = min(ax - gx, ay - gy, gx + gw - ax - aw, gy + gh - ay - ah)
            if 0 <= gap * self.k < 1.5:
                tight.setdefault(g.id, []).append(a.id)
        for gid, ids in tight.items():
            found.append(("warn", "near", f"{', '.join(ids)}: under 1.5 pt inside the border of their own '{gid}' — in "
                          "print they touch it; give them at least 3 pt of padding"))
        return found

    def _port(self, el: El):
        """One end of a connection drawn as a pair of matching tags (`joins`: the other end) instead of a line across
        the figure — a loop back to the start, a hand-over to a distant panel."""
        sp = el.spec
        want = float(sp["size"]) if "size" in sp else max(self.t["small"], self.goal / self.k)  # a tag is read: 7 pt
        size = self._fit(el, sp.get("text", ""), want, False, self.t["family"], 6, 2)
        # solid, lightly filled: a dashed outline already means "parameter-free" — a reader took the tags for modules
        # and did not see the twin tags as one connection (user, 2026-12-16)
        st = {"rounded": 1, "arcSize": 50, "whiteSpace": "wrap", "html": 1, "fillColor": sp.get("fill", "#f3f4f6"),
              "strokeColor": sp.get("stroke", LINE_COLOR), "strokeWidth": 1.2}
        st.update(_font_keys(self.t["family"], size, False, sp.get("color", TEXT_COLOR)))
        self._cell(el.id, self._text_html(sp.get("text", "")), _style(st), el)

    def _op(self, el: El):
        sp = el.spec
        size = float(sp.get("size", self.t["label"]))
        st = {"ellipse": None, "whiteSpace": "wrap", "html": 1, "fillColor": sp.get("fill", "#ffffff"),
              "strokeColor": sp.get("stroke", LINE_COLOR), "strokeWidth": f"{self._w(sp, 1.6, OUTLINE_PT):.2f}",
              "aspect": "fixed"}
        st.update(_font_keys(self.t["family"], size, True, sp.get("color", TEXT_COLOR)))
        self.min_pt.append((size * self.k, el.id))
        self._cell(el.id, sp.get("symbol", "+"), "ellipse;" + _style({k: v for k, v in st.items() if k != "ellipse"}), el)

    def _picture_file(self, el: El, assets: Path) -> Path:
        sp = el.spec
        if sp.get("src"):
            p = (self.path.parent / sp["src"]).resolve()
            if not p.is_file():
                raise PaperFigError(f"'{el.id}': picture file not found: {p}")
            return p
        src = sp.get("crop", el.box)  # where the picture is in the render; "box" is where it goes
        x, y, w, h = src
        if w <= 0 or h <= 0 or x + w > self.img.width + 2 or y + h > self.img.height + 2:
            # a blind run wrote [x0, y0, x1, y1] and got black crops with no error (2026-12-17)
            raise PaperFigError(f"'{el.id}': crop {src} reaches past the {self.img.width}×{self.img.height} render — "
                                "a crop is [x, y, w, h] in render pixels, like a box")
        return _crop(self.img, src, assets / f"{el.id}.png", clear_bg=sp.get("clear_bg", True))

    def _picture(self, el: El, assets: Path):
        st = {"shape": "image", "imageAspect": 0, "image": _data_uri(self._picture_file(el, assets)), "html": 1}
        if str(el.spec.get("stroke", "none")).lower() not in ("none", "transparent"):
            st.update(imageBorder=el.spec["stroke"], strokeWidth=f"{self._w(el.spec, 1.2, OUTLINE_PT):.2f}")
        self._cell(el.id, "", _style(st), el)

    def _text(self, el: El):
        sp = el.spec
        role = sp.get("role", "label")
        fam = self.t["title_family"] if role == "title" else self.t["family"]
        bold = sp.get("bold", role == "title")
        size = self._size(role, sp)
        self.min_pt.append((size * self.k, el.id))
        st = {"text": None, "html": 1, "whiteSpace": "nowrap", "align": sp.get("align", "center"),
              "verticalAlign": "middle", "strokeColor": "none", "fillColor": "none"}
        if sp.get("vertical"):
            st["horizontal"] = 0
        st.update(_font_keys(fam, size, bold, sp.get("color", TEXT_COLOR)))
        self._cell(el.id, self._text_html(sp.get("text", ""), sp.get("color")),
                   "text;" + _style({k: v for k, v in st.items() if k != "text"}), el)

    def _attach(self, end, other_pt):
        """(cell id or None, point) where a line leaves / meets `end`: an element's side facing `other_pt`, or a
        bare point."""
        if isinstance(end, list):
            return None, (float(end[0]), float(end[1])), None
        el = self.els[end]
        x, y, w, h = el.box
        ox, oy = other_pt
        if el.kind == "op":
            cx, cy = x + w / 2, y + h / 2
            if abs(ox - cx) >= abs(oy - cy):
                return el.id, (x if ox < cx else x + w, cy), (0 if ox < cx else 1, 0.5)
            return el.id, (cx, y if oy < cy else y + h), (0.5, 0 if oy < cy else 1)
        # the side facing the neighbour point; stay on the shared span when the point lies beside the box
        # (compared with the middle, not the edge: a bend placed exactly on the top edge enters from the top — a
        # strict `oy < y` sent such lines to the far side, through the box; EADO run, 2026-12-12)
        if x <= ox <= x + w:
            top = oy < y + h / 2
            return el.id, (ox, y if top else y + h), ((ox - x) / w, 0 if top else 1)
        if y <= oy <= y + h:
            left = ox < x + w / 2
            return el.id, (x if left else x + w, oy), (0 if left else 1, (oy - y) / h)
        cx, cy = x + w / 2, y + h / 2
        if abs(ox - cx) / max(w, 1) >= abs(oy - cy) / max(h, 1):
            px = x if ox < cx else x + w
            return el.id, (px, cy), (0 if ox < cx else 1, 0.5)
        py = y if oy < cy else y + h
        return el.id, (cx, py), (0.5, 0 if oy < cy else 1)

    def _center(self, end):
        if isinstance(end, list):
            return float(end[0]), float(end[1])
        x, y, w, h = self.els[end].box
        return x + w / 2, y + h / 2

    def _each(self, i, e):
        """One line per level between two `bars`: each bar to its mirror, nested over the top, so none crosses."""
        from .solids import bar_boxes
        a, b = (self.els.get(e[k]) if isinstance(e[k], str) else None for k in ("from", "to"))
        if not (a and b and a.kind == b.kind == "bars" and len(a.spec["values"]) == len(b.spec["values"])
                and None not in a.spec["values"] + b.spec["values"] and (a.box[0] + a.box[2] <= b.box[0] or b.box[0] + b.box[2] <= a.box[0])):
            raise PaperFigError(f"line {e.get('id', f'e{i}')}: `each` joins two `bars` with as many values, side by side")
        A, B = ([[el.box[0] + g[0], el.box[1] + g[1], *g[2:]] for g in bar_boxes(el.box[2], el.box[3], el.spec["values"],
                                                                               el.spec.get("align", "middle"))] for el in (a, b))
        cid, n = e.get("id", f"e{i}"), len(A)
        step = max(8.0, 3.0 / self.k)
        top = min(a.box[1], b.box[1])
        inner = n - 1 if a.box[0] < b.box[0] else 0  # the bar beside the gap: its line runs lowest
        st = {"edgeStyle": "none", "rounded": 1, "html": 1, "strokeColor": e.get("color", LINE_COLOR), "endFill": 1,
              "strokeWidth": f"{self._w(e, 1.4, LINE_PT, 'width'):.2f}", "endArrow": "block", "endSize": e.get("head", 5),
              "exitX": 0.5, "exitY": 0, "entryX": 0.5, "entryY": 0, **({"dashed": 1, "dashPattern": DASH[e["line"]]} if DASH.get(e.get("line")) else {})}
        for k in range(n):
            s, t = A[k], B[n - 1 - k]
            x0, x1, y = s[0] + s[2] / 2, t[0] + t[2] / 2, top - step * (abs(k - inner) + 1)
            self.lines.append((f"{cid}.{k}", [(x0, s[1]), (x0, y), (x1, y), (x1, t[1])], (a.id, b.id)))
            self.cells.append(f'<mxCell id="{cid}.{k}" value="" style="{html.escape(_style(st), quote=True)}" edge="1" parent="1" '
                              f'source="{a.id}.b{k}" target="{b.id}.b{n - 1 - k}"><mxGeometry relative="1" as="geometry"><Array as="points">'
                              f'<mxPoint x="{x0:.2f}" y="{y:.2f}"/><mxPoint x="{x1:.2f}" y="{y:.2f}"/></Array></mxGeometry></mxCell>')
        if e.get("label"):
            self._edge_label(e, cid, ((a.box[0] + b.box[0] + b.box[2]) / 2, top - step * n - 14))

    def _edge(self, i, e):
        if e.get("each"):
            return self._each(i, e)
        via = [tuple(map(float, p)) for p in e.get("via", [])]
        # a line starts where it leaves its source and ends where it first meets its target: a bend inside either box
        # sent the last leg back out, its arrowhead reversed (README's EADO figure, a bend 7 px under the top edge)
        nested = isinstance(e["from"], str) and isinstance(e["to"], str) and self._related(e["from"], e["to"])
        def inside(p, end):
            if nested or not isinstance(end, str):
                return False
            x, y, w, h = self.els[end].box
            return x < p[0] < x + w and y < p[1] < y + h
        aim = None  # a dropped bend still says where the line should meet the box
        while via and inside(via[0], e["from"]):
            aim = via.pop(0)
        while via and inside(via[-1], e["to"]):
            aim = via.pop()
        first = via[0] if via else aim or self._center(e["to"])
        sid, sp, sc = self._attach(e["from"], first)
        last = via[-1] if via else sp if aim else self._center(e["from"])
        tid, tp, tc = self._attach(e["to"], last)
        if not via and not aim:  # a straight run when the two ends share a span
            if sid and tid:
                a, b = self.els[e["from"]].box, self.els[e["to"]].box
                lo, hi = max(a[1], b[1]), min(a[1] + a[3], b[1] + b[3])
                if hi - lo > 4 and (a[0] + a[2] <= b[0] or b[0] + b[2] <= a[0]):
                    yy = e.get("y", (lo + hi) / 2)
                    sp, tp = (a[0] + a[2] if a[0] < b[0] else a[0], yy), (b[0] if a[0] < b[0] else b[0] + b[2], yy)
                    sc, tc = ((1 if a[0] < b[0] else 0), (yy - a[1]) / a[3]), ((0 if a[0] < b[0] else 1), (yy - b[1]) / b[3])
                lo, hi = max(a[0], b[0]), min(a[0] + a[2], b[0] + b[2])
                if hi - lo > 4 and (a[1] + a[3] <= b[1] or b[1] + b[3] <= a[1]):
                    xx = e.get("x", (lo + hi) / 2)
                    sp, tp = (xx, a[1] + a[3] if a[1] < b[1] else a[1]), (xx, b[1] if a[1] < b[1] else b[1] + b[3])
                    sc, tc = ((xx - a[0]) / a[2], 1 if a[1] < b[1] else 0), ((xx - b[0]) / b[2], 0 if a[1] < b[1] else 1)
        # make every segment axis-aligned: snap each via to the previous point's x or y when nearly aligned
        pts = [sp] + via + [tp]
        fixed = [pts[0]]
        for p in pts[1:]:
            q = fixed[-1]
            if abs(p[0] - q[0]) < self.VIA_SNAP:
                p = (q[0], p[1])
            elif abs(p[1] - q[1]) < self.VIA_SNAP:
                p = (p[0], q[1])
            fixed.append(p)
        # the end point is on the target: slide it along the target's side to the last bend when the bend faces
        # that side; otherwise move the bend (and the bend before it, so that segment stays straight too)
        if len(fixed) >= 3:
            a2, b2 = fixed[-2], fixed[-1]
            tb = self.els[tid].box if tid else None
            for ax in (0, 1):
                if 0 < abs(a2[ax] - b2[ax]) < self.VIA_SNAP:
                    if tb and tb[ax] <= a2[ax] <= tb[ax] + tb[ax + 2] and tc is not None and tc[1 - ax] in (0, 1):
                        fixed[-1] = tuple(a2[k] if k == ax else b2[k] for k in (0, 1))
                        tc = tuple((a2[ax] - tb[ax]) / tb[ax + 2] if k == ax else tc[k] for k in (0, 1))
                    else:
                        moved = tuple(b2[k] if k == ax else a2[k] for k in (0, 1))
                        if tb and len(fixed) >= 3 and moved[ax] in (tb[ax], tb[ax] + tb[ax + 2]) and \
                                fixed[-3][ax] == a2[ax]:
                            break  # moving the bend would lay the run on the target's own edge (an arrow along the
                            # border of a hand-over tag, 2026-12-16): keep the short entry into the side instead
                        if len(fixed) >= 4 and fixed[-3][ax] == a2[ax]:
                            fixed[-3] = tuple(b2[k] if k == ax else fixed[-3][k] for k in (0, 1))
                        fixed[-2] = moved
                    break
            tp = fixed[-1]
        inner = fixed[1:-1]
        ends = tuple(x if isinstance(x, str) else None for x in (e["from"], e["to"]))
        self.lines.append((e.get("id", f"e{i}"), fixed, tuple(e.get("of") or ends)))
        line = e.get("line", "solid")
        col = e.get("color", LINE_COLOR)
        st = {"edgeStyle": "none", "rounded": 1, "html": 1, "strokeColor": col, "strokeWidth": f"{self._w(e, 1.8, LINE_PT, 'width'):.2f}",
              "endArrow": "block" if e.get("arrow", "end") in ("end", "both") else "none",
              "startArrow": "block" if e.get("arrow") == "both" else "none", "endFill": 1, "startFill": 1,
              "endSize": e.get("head", 7), "startSize": e.get("head", 7), "jettySize": "auto",
              "jumpStyle": "arc" if e.get("jump", self.s.get("jumps", True)) else "none", "jumpSize": 10}
        if DASH.get(line):
            st["dashed"] = 1
            st["dashPattern"] = DASH[line]
        def unturn(eid, c):
            sp_ = self.els[eid].spec if eid in self.els else {}
            return _UNTURN[TRAPEZOID_DIR[sp_.get("taper", "in")]](*c) if sp_.get("shape") == "trapezoid" else c
        if sc:
            sc = unturn(sid, sc)
            st.update(exitX=f"{sc[0]:.4f}", exitY=f"{sc[1]:.4f}", exitDx=0, exitDy=0, exitPerimeter=0)
        if tc:
            tc = unturn(tid, tc)
            st.update(entryX=f"{tc[0]:.4f}", entryY=f"{tc[1]:.4f}", entryDx=0, entryDy=0, entryPerimeter=0)
        cid = e.get("id", f"e{i}")
        src = f' source="{sid}"' if sid else ""
        tgt = f' target="{tid}"' if tid else ""
        pts_xml = "".join(f'<mxPoint x="{p[0]:.2f}" y="{p[1]:.2f}"/>' for p in inner)
        geo = (f'<mxGeometry relative="1" as="geometry">'
               f'<mxPoint x="{sp[0]:.2f}" y="{sp[1]:.2f}" as="sourcePoint"/>'
               f'<mxPoint x="{tp[0]:.2f}" y="{tp[1]:.2f}" as="targetPoint"/>'
               + (f'<Array as="points">{pts_xml}</Array>' if inner else "") + "</mxGeometry>")
        self.cells.append(f'<mxCell id="{cid}" value="" style="{html.escape(_style(st), quote=True)}" edge="1" '
                          f'parent="1"{src}{tgt}>{geo}</mxCell>')
        if e.get("label"):
            self._edge_label(e, cid, ((sp[0] + tp[0]) / 2, (sp[1] + tp[1]) / 2 - 14))

    def _edge_label(self, e, cid, at):
        lx, ly = e.get("label_at", at)
        size = float(e.get("size", self.t["small"] if e.get("role") == "small" else self.t["label"]))
        tw, th = measure(e["label"], size, False, self.t["family"])
        self.min_pt.append((size * self.k, cid))
        fk = _font_keys(self.t["family"], size, e.get("bold", False), e.get("label_color", TEXT_COLOR))
        st2 = {"html": 1, "align": "center", "verticalAlign": "middle", "strokeColor": "none",
               "fillColor": e.get("label_fill", "none")}
        st2.update(fk)
        self._cell(cid + "-label", self._text_html(e["label"]), "text;" + _style(st2),
                   geo=(lx - tw / 2 - 3, ly - th / 2 - 1, tw + 6, th + 2))

    def _up(self, eid: str) -> set[str]:
        """The containers an element is in, from its own to the outermost."""
        out, p = set(), self.els[eid].parent
        while p in self.els and p not in out:
            out.add(p)
            p = self.els[p].parent
        return out

    def _related(self, a: str | None, b: str) -> bool:
        """b is a or one of a's ancestors / descendants (a line may run inside its own end's container)."""
        if a is None:
            return False
        x = a
        while x:
            if x == b:
                return True
            x = self.els[x].parent if x in self.els else None
        x = b
        while x:
            if x == a:
                return True
            x = self.els[x].parent if x in self.els else None
        return False

    @staticmethod
    def _largest_empty(region, boxes, cell=6.0):
        """The largest axis-aligned rectangle inside `region` that touches none of `boxes` — (w, h, x, y) in px."""
        rx, ry, rw, rh = region
        nx, ny = max(1, int(rw // cell)), max(1, int(rh // cell))
        occ = np.zeros((ny, nx), bool)
        for bx, by, bw, bh in boxes:
            i0, i1 = int(max(0, (by - ry) // cell)), int(min(ny, -(-(by + bh - ry) // cell)))
            j0, j1 = int(max(0, (bx - rx) // cell)), int(min(nx, -(-(bx + bw - rx) // cell)))
            if i1 > i0 and j1 > j0:
                occ[i0:i1, j0:j1] = True
        best, hist = (0, 0, 0, 0), np.zeros(nx, int)
        for i in range(ny):  # maximal rectangle in a binary matrix, row by row (histogram + stack)
            hist = np.where(occ[i], 0, hist + 1)
            stack = []
            for j in range(nx + 1):
                h = hist[j] if j < nx else 0
                start = j
                while stack and stack[-1][1] >= h:
                    s0, sh = stack.pop()
                    if sh * (j - s0) > best[0] * best[1] / (cell * cell):
                        best = ((j - s0) * cell, sh * cell, rx + s0 * cell, ry + (i - sh + 1) * cell)
                    start = s0
                stack.append((start, h))
        return best

    def _own_text_box(self, el: El, band: float):
        """Where a container's own label sits (its name at the top of a block that holds parts) — space in use."""
        sp = el.spec
        if el.kind == "panel" or not sp.get("text"):
            return None
        role = sp.get("role", "label")
        fam = self.t["title_family"] if role == "title" else self.t["family"]
        tw, th = measure(sp["text"], self._size(role, sp), sp.get("bold", role == "title"), fam)
        x, y, w, h = el.box
        tw, th = min(tw + 8, w), min(th + 6, h)
        al, va = sp.get("align", "center"), sp.get("valign", "middle")
        tx = x + sp.get("indent", 0) if al == "left" else (x + w - tw if al == "right" else x + (w - tw) / 2)
        ty = y if va == "top" else (y + h - th if va == "bottom" else y + (h - th) / 2)
        return [tx, ty, tw, th]

    def _space(self) -> list[tuple[str, str, str]]:
        """Empty space the reader sees as a hole: inside a panel (its content does not fill it) and between the
        figure's top-level parts. A render lays panels out before the level drops details, so they keep its size."""
        out = []
        m = 6.0
        for el in self.els.values():
            if not el.children or el.kind in ("op", "curve") or el.spec.get("positions") == "data":
                continue  # a plot, or "positions": "data" — where a part sits encodes a value (a timeline's year): gaps are data
            band = float(el.spec.get("band", 0)) if el.kind == "panel" else 0.0
            x, y, w, h = el.box
            body = [x + m, y + band + m, w - 2 * m, h - band - 2 * m]
            if body[2] < 60 or body[3] < 60:
                continue
            kids = [self.els[c].box for c in el.children]
            for _, pts, _ in getattr(self, "lines", []):  # a wire through the panel is content, not a hole (a blind
                for (ax, ay), (bx, by) in zip(pts, pts[1:]):  # run's bypass wire left its row "empty")
                    sx0, sx1, sy0, sy1 = min(ax, bx), max(ax, bx), min(ay, by), max(ay, by)
                    if sx1 >= body[0] and sx0 <= body[0] + body[2] and sy1 >= body[1] and sy0 <= body[1] + body[3]:
                        kids.append([sx0, sy0, max(sx1 - sx0, 1.0), max(sy1 - sy0, 1.0)])
            own = self._own_text_box(el, band)
            if own:
                kids.append(own)
            ew, eh, ex, ey = self._largest_empty(body, [[b[0] - m, b[1] - m, b[2] + 2 * m, b[3] + 2 * m] for b in kids])
            if ew * eh > 0.25 * body[2] * body[3] and min(ew, eh) > 60:
                out.append(("warn", "panel-empty", f"'{el.id}': an empty {ew:.0f}×{eh:.0f} px area at ({ex:.0f},"
                            f"{ey:.0f}) — {ew * eh / (body[2] * body[3]):.0%} of the panel; set \"fit\": true (or move its "
                            "parts) and close the gap"))
        tops = [e.box for e in self.els.values() if not e.parent]
        if len(tops) >= 2:
            x0 = min(b[0] for b in tops); y0 = min(b[1] for b in tops)
            x1 = max(b[0] + b[2] for b in tops); y1 = max(b[1] + b[3] for b in tops)
            ew, eh, ex, ey = self._largest_empty([x0, y0, x1 - x0, y1 - y0],
                                                 [[b[0] - m, b[1] - m, b[2] + 2 * m, b[3] + 2 * m] for b in tops])
            if ew * eh > 0.12 * (x1 - x0) * (y1 - y0) and min(ew, eh) > 80:
                out.append(("warn", "figure-empty", f"an empty {ew:.0f}×{eh:.0f} px area between the figure's parts at "
                            f"({ex:.0f},{ey:.0f}) — move the parts together"))
        return out

    def _family_checks(self) -> list[tuple[str, str, str]]:
        """A paper's figures read as one set: a component drawn in an earlier figure of the paper (`family`: its
        fig.drawio) keeps its shape, colour and name here, and the typeface is the same."""
        if not self.s.get("family"):
            return []
        from . import color
        prev = drawio_cells(self.s["family"])
        out, diff = [], []
        for el in self.els.values():
            c = prev.get(el.id)
            if c is None or el.kind in ("text", "picture", "key", "port"):
                continue
            st, val = c
            shape_now = el.spec.get("shape") or ("swimlane" if el.kind == "panel" else "ellipse" if el.kind == "op" else "")
            shape_then = st.get("shape") or ("swimlane" if "swimlane" in st else "ellipse" if "ellipse" in st else "")
            if shape_now == "trapezoid" or shape_then == "trapezoid":
                if shape_now != shape_then:
                    diff.append(f"'{el.id}' is a {shape_then or 'box'} there, a {shape_now or 'box'} here")
            f0 = st.get("fillColor", "")
            if f0.startswith("#") and str(el.fill).startswith("#") and color.de2000(f0, el.fill) > 8:
                diff.append(f"'{el.id}' is filled {f0} there, {el.fill} here")
            if el.spec.get("text") and _plain(val) and _plain(val) != _plain(el.spec.get("text")):
                diff.append(f"'{el.id}' reads “{_plain(val)[:30]}” there, “{_plain(el.spec['text'])[:30]}” here")
        if diff:
            out.append(("warn", "family-mismatch", "this figure differs from the paper's earlier figure: " + "; ".join(diff[:8])
                        + " — the same component keeps its shape, colour and name across the paper's figures"))
        fonts = {st.get("fontFamily") for st, _ in prev.values() if st.get("fontFamily")}
        if fonts and self.t["family"] not in fonts:
            out.append(("warn", "family-mismatch", f"the earlier figure is set in {', '.join(sorted(fonts))}, this one in "
                        f"{self.t['family']} — use the same typeface (`type.family`)"))
        return out

    def _print_checks(self) -> list[tuple[str, str, str]]:
        """What print and readers need beyond the drawing: colour codes that survive colour-vision deficiency and
        greyscale, text that contrasts with what it sits on, lines thick enough to reproduce. The engine path had these
        checks; the render path lost them until 2026-12-12."""
        from . import color
        from .markup import SMALL_COLOR
        out = []
        if self.raised:
            out.append(("info", "type-raised", f"type raised to {self.goal:g} pt at the print width: " + ", ".join(self.raised)))
        # colour codes: line colours, legend-key colours, block fills — where colour alone tells things apart
        codes: dict = {}  # (line or block, colour, a block's outline) → who carries it first
        pattern: dict = {}
        named: dict = {}  # a block's words beside it: with different words on every one, colour is not all that tells them apart
        from .claims import labels, words
        beside = {i: words(self.els[t].spec.get("text")) for i, t in labels(self.s).items() if i in self.els and t in self.els}

        def block(fill, stroke, who, label=None):
            edge = stroke.lower() if str(stroke).startswith("#") and color.de2000(stroke, fill) >= TONE_DE else None  # light tint + a darker outline of its hue (SKILL ③)
            codes.setdefault(("block", fill.lower(), edge), who)
            named.setdefault(("block", fill.lower(), edge), set()).add(label)
        for i, e in enumerate(self.s.get("edges", [])):
            if str(e.get("color", "")).startswith("#"):
                codes.setdefault(("line", e["color"].lower(), None), e.get("id", f"e{i}"))
                pattern.setdefault(e["color"].lower(), set()).add(e.get("line", "solid"))
        for el in self.els.values():
            if el.kind == "solid" and str(el.fill).startswith("#"):
                block(el.fill, el.stroke, el.id, beside.get(el.id))
            if el.kind == "cells" and el.spec.get("rows"):
                for x, f, edge in dict.fromkeys(c for r in grid_of(el.spec, el.fill) for c in r if c):
                    if f.startswith("#"):
                        block(f, edge or el.stroke, f"{el.id} '{x}'")
            if el.kind == "key" and str(el.spec.get("color", "")).startswith("#"):
                codes.setdefault(("line", el.spec["color"].lower(), None), el.id)
                pattern.setdefault(el.spec["color"].lower(), set()).add(el.spec.get("line", "solid"))
        cl = list(codes.items())
        cvd, gray = [], []
        for a in range(len(cl)):
            for b in range(a + 1, len(cl)):
                ((k1, c1, o1), i1), ((k2, c2, o2), i2) = cl[a], cl[b]
                if color.de2000(c1, c2) < TONE_DE:
                    continue  # one colour twice: not a code
                if min(color.de2000(c, "#ffffff") for c in (c1, c2)) < 3 and i1.split(" '")[0] != i2.split(" '")[0]:
                    continue  # white codes nothing, except beside the filled cells of its own grid
                if k1 == k2 == "line" and not pattern[c1] & pattern[c2]:
                    continue  # told apart by their pattern
                n1, n2 = named.get(cl[a][0], {None}), named.get(cl[b][0], {None})
                if None not in n1 | n2 and not n1 & n2:
                    continue  # told apart by their words
                bad = [(k, color.de2000(color.simulate(c1, k), color.simulate(c2, k))) for k in ("protan", "deutan", "tritan")]
                bad = [f"{k} ΔE {d:.0f}" for k, d in bad if d < TONE_DE and not (
                    o1 and o2 and color.de2000(color.simulate(o1, k), color.simulate(o2, k)) >= TONE_DE)]
                if bad:
                    cvd.append(f"{i1} {c1} / {i2} {c2} ({', '.join(bad)})")
                if "line" in (k1, k2) and color.de2000(color.simulate(c1, "gray"), color.simulate(c2, "gray")) < TONE_DE:
                    gray.append(f"{i1} {c1} / {i2} {c2}")
        # how many colours the figure uses, against published figures of its kind (kb conventions)
        import colorsys
        chroma = []
        for el in self.els.values():
            f = str(el.fill)
            if el.kind in ("panel", "lane", "box", "chip", "solid") and f.startswith("#") and len(f) == 7:
                r, g, b = (int(f[i:i + 2], 16) / 255 for i in (1, 3, 5))
                h, l, sat = colorsys.rgb_to_hls(r, g, b)
                if sat > 0.25 and 0.12 < l < 0.97 and all(color.de2000(f, c) >= TONE_DE for c in chroma):
                    chroma.append(f)
        try:
            from .kb import conventions
            p75 = conventions(None, self.s.get("figure_type", "overview"))["colours"]["p75"]
        except Exception:  # noqa: BLE001 — no knowledge base: no comparison
            p75 = None
        # the figure's shape against published figures of its kind: a blind run (2026-12-15) trimmed a 2.4 : 1 render
        # into a 5 : 1 strip, and the labels had to be set upright to keep 7 pt
        kind = self.s.get("figure_type", "overview")
        if self.els and not self.ga and kind not in ("taxonomy", "timeline"):
            w, h = self.extent()
            try:
                from .kb import conventions
                asp = conventions(None, kind if kind in ("overview", "teaser", "module-detail") else "overview")["aspect"]
            except Exception:  # noqa: BLE001 — no knowledge base: no comparison
                asp = None
            if asp and asp.get("p10") and h > 0:
                a = w / h
                if a > asp["p90"] or a < asp["p10"]:
                    out.append(("warn", "aspect-off", f"the figure is {a:.1f} : 1; published {kind} figures span "
                                f"{asp['p10']}–{asp['p90']} : 1 (p10–p90, median {asp['p50']}) — at "
                                f"{self.pw:.1f} in wide it is {self.pw / a:.1f} in tall; recompose "
                                + ("taller (stack the stages, give an inset its own row)" if a > asp["p90"]
                                   else "wider (put stages side by side)") + " rather than set labels upright"))
        if p75 and len(chroma) > p75:
            out.append(("warn", "palette-busy", f"{len(chroma)} distinct colours; published figures of this kind use at most "
                        f"{p75:.0f} (p75) — merge colours that mean the same thing (one colour, one meaning)"))
        if cvd:
            out.append(("warn", "cvd-confusable", "colours that code a difference merge for colour-blind readers: "
                        + "; ".join(cvd[:6]) + " — pick colours apart in lightness too (a tint with a darker outline of its hue counts; `paperfig rebuild hues 5 --keep '#f0a050'` lists fills with outlines that stay apart), or give one of two lines another pattern"))
        if gray:
            out.append(("warn", "gray-confusable", "line colours that merge in greyscale print: " + "; ".join(gray[:6])
                        + " — give one line another pattern (dashed, dotted) or a clearly different lightness"))
        # text contrast against what it sits on
        def bg(el):  # its own fill (a box with a label), else the nearest container's, else the white page
            if el.kind in ("box", "chip", "port") and str(el.fill).startswith("#"):
                return el.fill
            x = self.els.get(el.parent) if el.parent else None
            while x is not None:
                if x.kind in ("box", "chip", "panel", "lane") and str(x.fill).startswith("#"):
                    return x.fill
                x = self.els.get(x.parent) if x.parent else None
            return "#ffffff"
        seen = set()
        for el in self.els.values():
            text = str(el.spec.get("text") or "")
            if not text or el.kind in ("panel",):
                continue
            back = bg(el)
            fg = el.spec.get("color", TEXT_COLOR)
            pairs = [(fg, "text")] + ([(el.spec.get("color", SMALL_COLOR), "small text")] if "<small>" in text else [])
            for f, what in pairs:
                try:
                    cr = color.contrast(f, back)
                except (ValueError, TypeError):
                    continue
                if (el.id, what) in seen:
                    continue
                seen.add((el.id, what))
                if cr < 3.0:
                    out.append(("error", "text-contrast", f"'{el.id}': {what} {f} on {back} has contrast {cr:.1f} < 3"))
                elif cr < 4.5:
                    out.append(("warn", "text-contrast", f"'{el.id}': {what} {f} on {back} has contrast {cr:.1f} < 4.5 "
                                "— darken the text or lighten the fill"))
        # line weights the scene set below what print reproduces
        for i, e in enumerate(self.s.get("edges", [])):
            if "width" in e and float(e["width"]) * self.k < HAIR_PT:
                out.append(("warn", "thin-line", f"line {e.get('id', f'e{i}')} prints at {float(e['width']) * self.k:.2f} pt, "
                            f"below {HAIR_PT} pt — it may vanish in print"))
        for el in self.els.values():
            if "stroke_width" in el.spec and float(el.spec["stroke_width"]) * self.k < HAIR_PT:
                out.append(("warn", "thin-line", f"'{el.id}': outline prints at {float(el.spec['stroke_width']) * self.k:.2f} "
                            f"pt, below {HAIR_PT} pt"))
        return out

    def _ga_checks(self, res: dict) -> list[tuple[str, str, str]]:
        """A graphical abstract against its publisher's profile (paperfig/ga.py): the font family, the heading rule,
        no data where the publisher forbids it, and an exported PNG that needed little padding to reach the ratio."""
        if not self.ga:
            return []
        from . import ga as _ga
        name = self.s["ga"]
        out = []
        for fam in {self.t["family"], self.t["title_family"]}:
            if fam not in self.ga["fonts"]:
                out.append(("error", "ga-font", f"{name} accepts {', '.join(self.ga['fonts'])}; the figure uses {fam}"))
        texts = [str(e.get("text") or "") for e in self.s.get("elements", [])]
        texts += [str(e.get("label") or "") for e in self.s.get("edges", [])]
        data = [e["id"] for e in self.s.get("elements", []) if e.get("depicts") == "data"]
        out.extend(_ga.text_problems(name, texts, data))
        if "ga_size" in res:
            w, h, pad = res["ga_size"]
            out.append(("info", "ga-size", f"{name}: {w}×{h} px at 300 dpi"))
            if pad > 0.08:
                out.append(("warn", "ga-size", f"{name}: {pad:.0%} of the canvas is padding to reach the publisher's "
                            "ratio — compose the figure closer to that shape (Elsevier 5:2, Cell Press square)"))
        if name == "jcb":
            for i, e in enumerate(self.s.get("edges", [])):
                pt = float(e.get("width", 1.8)) * self.k
                if pt > 1.0 + 1e-6:
                    out.append(("warn", "ga-lines", f"JCB asks for lines of 0.5–1 pt; line {e.get('id', f'e{i}')} "
                                f"prints at {pt:.2f} pt"))
                    break
        return out

    def _weight_checks(self, analysis_path=None) -> list[tuple[str, str, str]]:
        """Light fills (SKILL ③). The eye goes to the darkest fill first. Near-black or grey-black on any part, and any
        dark fill on a block, band or panel (L* < 55), warn: 491 published figures keep a median 76 % of their coloured
        area light (L* >= 75) and 5 % dark; the user, on two blind pairs (2026-12-16): black tokens "配色也不好", then
        deep-indigo title bands "不要使用深色，都采用浅色". Also (info): an operation the analysis names, titled by a symbol alone — a reader must know the
        equation to read it (the authors' figure the user preferred named every step in words)."""
        from . import color
        out, dark = [], []
        for el in self.els.values():
            if el.kind in ("text", "picture", "icon", "key", "op") or el.spec.get("depicts") == "data" and el.kind == "stack":
                continue
            cells = [c[1] for r in grid_of(el.spec, el.fill) for c in r if c] if el.kind == "cells" else []
            for f in dict.fromkeys((str(el.fill), str(self.band_fills.get(el.id, "")), *cells)) if el.kind != "curve" else ():
                if not f.startswith("#") or len(f) != 7:
                    continue
                rgb, L = color.hex_rgb(f), color.lab(f)[0]
                big = el.kind not in ("cells", "graph") and el.box[2] * self.k >= 10 and el.box[3] * self.k >= 10  # not a dot or a cell: a block, band, panel
                if (L < 32 and max(rgb) - min(rgb) < 40 or L < 55 and big) and el.id not in dark:
                    dark.append(el.id)  # a panel's title band (band_fill) counts: a dark band with white type
        if dark:
            out.append(("warn", "fill-dark", f"{len(dark)} part(s) with a dark fill ({', '.join(dark[:6])}"
                        f"{', …' if len(dark) > 6 else ''}) — published figures keep three quarters of their coloured area "
                        "light and use dark only for lines, text and small marks: give them a light tint of their colour "
                        "with a darker outline, and mark the contribution by its outline, title colour, size and place"))
        if analysis_path and Path(analysis_path).is_file():
            try:
                comps = json.loads(Path(analysis_path).read_text(encoding="utf-8")).get("components", [])
            except (OSError, ValueError):
                comps = []
            role = {c.get("id"): c.get("role") for c in comps}
            sym = []
            for el in self.els.values():
                t = str(el.spec.get("text") or "")
                if el.kind == "box" and t and role.get(el.id) in ("op", "reused", "proposed") and not el.children:
                    bare = re.sub(r"<(sub|sup)>.*?</\1>", "", t, flags=re.S)
                    if not re.findall(rf"[A-Za-z]{{3,}}|[{CJK}]{{2,}}", re.sub(r"<[^>]+>|\$[^$]*\$|\\\(.*?\\\)", " ", bare)):
                        sym.append(el.id)
            if sym:
                out.append(("info", "op-symbol", f"step(s) titled by a symbol alone: {', '.join(sym[:6])} — a reader "
                            "must know the equation to read them; name the step in words (Linear, Pooling, Cosine score) "
                            "and put the symbol on its output, unless the paper's own figures name it so"))
        return out

    def _outline_checks(self) -> list[tuple[str, str, str]]:
        """A box whose colours were sampled from blank render reads as no box at all: its fill and outline come back
        the colour of what it sits on. That happens when a scene moves a box off where the render drew it without
        giving `fill` / `stroke` or `sample_at` (2026-12-16: five boxes lost their outlines; only the 100 % tiles
        showed it)."""
        from . import color
        out = []
        for el in self.els.values():
            if el.kind not in ("box", "chip") or "stroke" in el.spec or el.spec.get("sample_at"):
                continue
            under = "#ffffff"
            x = self.els.get(el.parent) if el.parent else None
            while x is not None:
                if x.kind in ("panel", "lane", "box", "chip") and str(x.fill).startswith("#"):
                    under = x.fill
                    break
                x = self.els.get(x.parent) if x.parent else None
            try:
                # invisible, not merely pale: a light-grey block with no outline (ΔE 4.8) still reads as a block
                edge = color.de2000(el.stroke, under) if str(el.stroke).startswith("#") else 0.0  # "none": no ring found
                if edge < 3 and color.de2000(el.fill, under) < 2.5:
                    out.append(("warn", "outline-lost", f"'{el.id}' has no visible edge: its colours were sampled where "
                                "it now sits, not where the render drew it — give it `stroke` (and `fill`), or "
                                "`sample_at` = its box on the render"))
            except (ValueError, TypeError):
                continue
        return out

    def _type_checks(self) -> list[tuple[str, str, str]]:
        """Type hierarchy beyond the 7 pt floor (2026-12-13). Peers — parts of one kind and role in one container —
        print at one size: the fit shrinks a long label alone, and a row of boxes in three sizes reads as careless (an
        early blind run: one panel's boxes at 5.8–7.2 pt). A panel's title prints larger than the text inside it.
        Measured on the last builds of seven render runs: each fired once, both times on a real defect; a count of
        distinct sizes was dropped, as it fired on accepted figures without naming what to fix."""
        pts: dict = {}
        for pt, who in self.min_pt:
            if who in self.els:
                pts[who] = min(pt, pts.get(who, pt))
        out = []
        groups: dict = {}
        for i, pt in pts.items():
            el = self.els[i]
            if el.kind in ("box", "chip", "text", "port") and "size" not in el.spec:
                groups.setdefault((el.parent, el.kind, el.spec.get("role", "label"), i in self.lead), []).append((pt, i))
        for (par, kind, role, _), v in groups.items():
            if len(v) > 1 and max(v)[0] - min(v)[0] > 0.6:
                (lo, a), (hi, b) = min(v), max(v)
                out.append(("warn", "type-peers", f"{kind} {role}s in '{par or 'the page'}' print at {lo:.1f}–{hi:.1f} pt "
                            f"('{a}' smallest, '{b}' largest) — shorten the long label or widen its {kind} so peers "
                            "share one size"))
        for el in self.els.values():
            if el.kind != "panel" or el.id not in pts:
                continue
            inner = [(pts[c], c) for c in el.children if c in pts and self.els[c].kind in ("box", "chip", "text")
                     and self.els[c].spec.get("role") != "title" and c not in self.lead]
            if inner and pts[el.id] <= max(inner)[0]:
                big, who = max(inner)
                out.append(("warn", "type-title", f"panel '{el.id}' is titled at {pts[el.id]:.1f} pt, no larger than "
                            f"'{who}' inside it ({big:.1f} pt) — the title should lead (about 1.2× the labels)"))
        return out

    def _glance(self) -> list[tuple[str, str, str]]:
        """What is read before the small type: the main line (`lead`), larger than everything beside it."""
        pts: dict = {}
        for pt, who in self.min_pt:
            if who in self.els:
                pts[who] = max(pt, pts.get(who, 0))
        if not self.lead:
            size = sorted(pt for i, pt in pts.items() for _ in range(str(self.els[i].spec.get("text") or "").count("<br>") + 1))
            if len(size) < FLAT_LINES or self.ga or self.s.get("figure_type") in ("taxonomy", "timeline") \
                    or size[int(0.9 * len(size))] >= 1.1 * size[len(size) // 4]:
                return []
            return [("warn", "type-flat", f"{len(size)} lines of text print at one size ({size[len(size) // 4]:.1f} pt): nothing says what to read "
                     'first — name the main line in the scene ("lead": 3 to 8 ids in reading order); its type is set larger')]
        bad = [i for i in self.lead if not (i in self.els and i in pts and self.els[i].spec.get("text"))]
        if bad or not 3 <= len(self.lead) <= 8:
            return [("error", "glance", "`lead`: " + (f"{', '.join(bad)}: no element with words of this name" if bad else
                     f"{len(self.lead)} names; the main line is 3 to 8 of them, in reading order"))]
        least = min(self.lead, key=pts.get)
        out = [("info", "glance", "without its small type the figure says: " + " → ".join(
            re.sub(r"<[^>]+>", "", re.sub(r"<br>|<small>.*?</small>", " ", str(self.els[i].spec["text"]))).strip() for i in self.lead))]
        loud = [i for i, pt in pts.items() if i not in self.lead and pt > pts[least] + 0.05]
        if loud:
            out.append(("warn", "glance", f"{', '.join(loud)} print{'s' * (len(loud) == 1)} larger than '{least}' ({pts[least]:.1f} pt) of the main line — "
                        "give the main line its room, or put the louder name in `lead`"))
        return out

    def _glance_cells(self) -> list[str]:
        """The figure without its small type: only the main line keeps its words."""
        def words(m):
            return m[0] if m[1] in self.lead else re.sub(r' value="[^"]*"', ' value=""', m[0], count=1)
        return [re.sub(r'<mxCell id="([^"]*)"[^>]*>', words, c) for c in self.cells[1:]]

    def extent(self) -> tuple[float, float]:
        """Width and height of what is drawn, in render px: the figure is cropped to it and printed at its width."""
        tops = [e.box for e in self.els.values() if not e.parent]
        return (max(b[0] + b[2] for b in tops) - min(b[0] for b in tops),
                max(b[1] + b[3] for b in tops) - min(b[1] for b in tops)) if tops else (0.0, 0.0)

    def _parts(self) -> dict:
        """{structure: {part: its colour}}: the cells, nodes, sheets and lines a structure was drawn as."""
        out: dict = {}
        for c in self.cells:
            m = re.match(r'<mxCell id="([^"]+)\.([^".]+)" .*?style="([^"]*)"', c)
            if m and m[1] in self.els and self.els[m[1]].kind in STRUCTURES:
                tint = re.search(r"(?:^|;)fillColor=(#\w+)", m[3]) or re.search(r"(?:^|;)strokeColor=(#\w+)", m[3])
                out.setdefault(m[1], {})[m[2]] = tint[1] if tint else ""
        return out

    def _density(self) -> list[tuple[str, str, str]]:
        """Text lines on the figure against what published figures of this kind carry (kb/density.json) — counted
        the way the budget was measured: one per line of text."""
        from .kb import density_budget
        lines = sum(str(e.get("text") or "").count("<br>") + 1 for e in self.s.get("elements", []) if e.get("text"))
        lines += sum(1 for e in self.s.get("edges", []) if e.get("label"))
        lines += sum(1 for e in self.s.get("elements", []) if e.get("kind") == "graph" for v in (e.get("nodes") or {}).values() if isinstance(v, dict) and v.get("text"))
        width = self.s.get("width") if self.s.get("width") in ("double", "single") else ("double" if self.pw >= 5.5 else "single")
        ftype = self.s.get("figure_type", "overview")
        b = density_budget(ftype, width)
        w, h = self.extent()
        area = self.pw * self.pw * h / w if w else 0  # what is printed, not the render's canvas (4.25 lines/sq in read as 5.2)
        self.density = {"text_lines": lines, "lines": len(self.lines), "pictures":
                        sum(1 for e in self.s.get("elements", []) if e.get("kind") == "picture"),
                        "per_in2": round(lines / area, 2) if area else None}
        if not b:
            return []
        self.density["published_lines"] = b["labels"]["p50"]
        msg = (f"{lines} text lines ({self.density['per_in2']}/sq in) on a {ftype} figure; published {ftype}/{width} "
               f"figures carry a median of {b['labels']['p50']:.0f} (p75 {b['labels']['p75']:.0f}, "
               f"{b['per_in2']['p50']}–{b['per_in2']['p75']}/sq in)")
        # crowding is text per area: a figure given more height to carry the training stage and the stated shapes
        # is not crowded at 2.2 lines/sq in (the median) even past 45 lines (two blind runs, 2026-12-16: the absolute
        # count fought the guidance to show more of the method). The count alone is reported as reading effort.
        most = b["per_in2"]["p75"]
        if (self.density["per_in2"] or 0) > most:
            # a warning alone was delivered with a note in the report (a blind run, 2026-12-25: 84 lines, then 89)
            asked = self.s.get("dense") or self.ga or ftype in ("taxonomy", "timeline")
            where: dict = {}
            for e in self.els.values():
                if e.spec.get("text"):
                    top = e
                    while top.parent:
                        top = self.els[top.parent]
                    where[top.id] = where.get(top.id, 0) + str(e.spec["text"]).count("<br>") + 1
            full = ", ".join(f"{i} {n}" for i, n in sorted(where.items(), key=lambda x: -x[1])[:5] if n > 1)
            return [("warn" if asked else "error", "density", msg + f" — crowded: at most {int(most * area)} lines fit at this size; "
                     "leave details out (content.md tiers: the caption takes them) or give the figure more room, before shrinking "
                     "anything" + (f"; lines per part: {full}" if full else "") + ("" if asked else
                     '; only when the user asked for this much, say so in the scene ("dense": why)'))]
        if lines > b["labels"]["p75"]:
            return [("info", "density", msg + " — more text than most published figures of this kind, at a readable "
                     "density: check every line earns its place")]
        return [("info", "density", msg)]

    def _edge_from(self, eid: str):
        """The element id a line is drawn from (None for a line that starts at a bare point)."""
        for i, e in enumerate(self.s.get("edges", [])):
            if e.get("id", f"e{i}") == eid:
                return e["from"] if isinstance(e["from"], str) else None
        return None

    def _apart(self, parts, at) -> list[str]:
        """The parts of a group that a gap wider than its others (3 pt or more) sets apart from the ones nearest `at`."""
        parts = [p for p in parts if p.kind != "text"]
        for ax in (0, 1):
            row, gaps = sorted(parts, key=lambda p: p.box[ax]), []
            end = row[0].box[ax] + row[0].box[ax + 2] if row else 0
            for n, p in enumerate(row[1:], 1):
                gaps.append((p.box[ax] - end, n))
                end = max(end, p.box[ax] + p.box[ax + 2])
            gaps.sort(reverse=True)
            if gaps and gaps[0][0] * self.k >= 3.0 and (len(gaps) == 1 or gaps[0][0] >= 2 * gaps[1][0]):
                n = gaps[0][1]
                return [p.id for p in (row[n:] if at[ax] < row[n].box[ax] - gaps[0][0] / 2 else row[:n])]
        return []

    def _line_problems(self) -> list[tuple[str, str, str]]:
        """The reader's line rules (user: straight runs, nothing through text): a slanted segment, or a line that
        crosses an element other than its own two ends."""
        out = []
        leaves = [el for el in self.els.values() if not el.children and el.kind not in ("lane",)]

        def on_line(pt, skip):
            for oid, opts, _ in self.lines:
                if oid == skip:
                    continue
                for (x1, y1), (x2, y2) in zip(opts, opts[1:]):
                    if min(x1, x2) - 3 <= pt[0] <= max(x1, x2) + 3 and min(y1, y2) - 3 <= pt[1] <= max(y1, y2) + 3:
                        return True
            return False

        titles = [(self.els[i], b) for i, b in self.titles.items()]
        for eid, pts, ends in self.lines:  # a line that starts at a bare point must branch off a drawn line or its source
            src = ends[0]
            if src is not None and src not in [x for x in (self._edge_from(eid),) if x]:
                sx, sy = pts[0]
                el = self.els.get(src)
                at_src = el is not None and el.box[0] - 8 <= sx <= el.box[0] + el.box[2] + 8 and \
                    el.box[1] - 8 <= sy <= el.box[1] + el.box[3] + 8
                if not at_src and not on_line(pts[0], eid):
                    near = None  # the closest point on a drawn line of the same source: where the branch should start
                    for oid, opts, oends in self.lines:
                        if oid == eid or oends[0] != src:
                            continue
                        for (ax, ay), (bx, by) in zip(opts, opts[1:]):
                            px = min(max(sx, min(ax, bx)), max(ax, bx))
                            py = min(max(sy, min(ay, by)), max(ay, by))
                            dd = abs(px - sx) + abs(py - sy)
                            if near is None or dd < near[0]:
                                near = (dd, px, py, oid)
                    hint = (f" — the drawn line {near[3]} passes [{near[1]:.0f}, {near[2]:.0f}], {near[0]:.0f} px away: "
                            "start there" if near and near[0] <= 60 else "")
                    begins = self._edge_from(eid)
                    out.append(("error", "line-stub", f"line {eid} " + (f"leaves '{begins}'" if begins else "starts at a bare point")
                                + f" and stands for '{src}' → … — "
                                "draw it from its source (or branch it off a drawn line); a stub is not a drawn fact"
                                + hint))
        for eid, pts, ends in self.lines:  # a line that travels far around for a short distance (a loop across the figure)
            run = sum(abs(b[0] - a[0]) + abs(b[1] - a[1]) for a, b in zip(pts, pts[1:]))
            span = abs(pts[-1][0] - pts[0][0]) + abs(pts[-1][1] - pts[0][1])
            back = pts[0][0] - pts[-1][0]  # against the reading direction (left to right)
            if run > 0.55 * self.W and (run > 1.8 * max(span, 1) or back > 0.4 * self.W):
                out.append(("warn", "line-detour", f"line {eid} runs " + (f"{run:.0f} px around for {span:.0f} px of distance" if run > 1.8 * max(span, 1)
                                                                          else f"{back:.0f} px back against the reading direction") + " — "
                            "a loop: a short return arrow beside the row, or a pair of matching `port` tags "
                            f"(`paperfig rebuild tag SCENE {eid} --name \"what it carries\"`)"))
        # an arrowhead that stops beside a label it does not point at crowds it (a blind run: "the arrowhead sits close
        # under its label"); 4 pt at print is about where a reader starts to see them as touching
        arrows = {e.get("id", f"e{i}"): e.get("arrow", "end") for i, e in enumerate(self.s.get("edges", []))}
        labels = [el for el in self.els.values() if el.kind == "text" and str(el.spec.get("text") or "").strip()]
        for eid, pts, ends in self.lines:
            if arrows.get(eid, "end") not in ("end", "both"):
                continue
            x, y = pts[-1]
            (sx, sy), (ex_, ey) = pts[-2], pts[-1]
            for t in labels:
                if t.id in ends or t.parent in ends:
                    continue
                tx, ty, tw, th = t.box
                # the line's own label sits beside its last segment (δ over the arrow into σ): not a crowded label
                cx_, cy_ = tx + tw / 2, ty + th / 2
                horiz = abs(ey - sy) < 0.5
                along = cx_ if horiz else cy_  # beside the segment (not past its tip): the line's own label
                lo_, hi_ = (min(sx, ex_), max(sx, ex_)) if horiz else (min(sy, ey), max(sy, ey))
                side_gap = max(ty - sy, 0, sy - ty - th) if horiz else max(tx - sx, 0, sx - tx - tw)
                if lo_ + 2 < along < hi_ - 2 and side_gap <= 10 and hi_ - lo_ > 2 * (tw if horiz else th):
                    continue
                gap = max(tx - x, 0, x - tx - tw) + max(ty - y, 0, y - ty - th)
                if gap * self.k < 4.0:
                    out.append(("warn", "head-near-text", f"line {eid}'s arrowhead stops {gap * self.k:.1f} pt from "
                                f"the label '{t.id}' it does not point at — move the label or the line's end apart"))
                    break
        # an arrowhead that lands at the end of a box's side reads as missing the box (user, 2026-12-16: the line
        # into a hand-over tag "is not connected" — it met the tag's bottom-left corner)
        for eid, pts, ends in self.lines:
            if arrows.get(eid, "end") not in ("end", "both") or ends[1] not in self.els:
                continue
            t = self.els[ends[1]]
            if t.kind in ("op", "bars", "graph", "curve") or t.children:
                continue
            x, y = pts[-1]
            bx, by, bw, bh = t.box
            on_lr = (abs(x - bx) < 1.5 or abs(x - bx - bw) < 1.5) and by - 1 <= y <= by + bh + 1
            on_tb = (abs(y - by) < 1.5 or abs(y - by - bh) < 1.5) and bx - 1 <= x <= bx + bw + 1
            seg = [p for p in pts[-3:]]
            (px_, py_) = next((q for q in reversed(seg[:-1]) if q != pts[-1]), pts[-1])
            along = on_tb and abs(py_ - y) < 0.5 and abs(px_ - x) > 0.5 or on_lr and abs(px_ - x) < 0.5 and abs(py_ - y) > 0.5
            frac = ((y - by) / bh if on_lr and bh else (x - bx) / bw if on_tb and bw else 0.5)
            if along:
                out.append(("warn", "line-end-corner", f"line {eid} runs along the edge of '{t.id}' into it — it reads as "
                            "not connected; enter the side square-on (move its last bend away from the edge)"))
            elif (on_lr or on_tb) and not 0.12 <= frac <= 0.88:
                out.append(("warn", "line-end-corner", f"line {eid} meets '{t.id}' at {frac:.0%} along its side, by the "
                            "corner — move its last bend so it enters the middle of the side"))
        # a line that starts or ends on an element with no fill and no outline seems to stop in empty space (a group
        # drawn invisible; a blind run's reviewer found two)
        untouched: dict = {}  # invisible group → its parts that no line reaches, though the lines count as reading the group
        for eid, pts, ends in self.lines:
            for end in ends:
                el = self.els.get(end) if isinstance(end, str) else None
                if el is None or el.kind in ("text", "op", "picture", "port", "key"):
                    continue
                if el.kind == "graph" or str(el.spec.get("fill", "")).lower() in ("none", "transparent") and \
                        str(el.spec.get("stroke", "")).lower() in ("none", "transparent"):
                    x, y = pts[-1] if end == ends[1] else pts[0]
                    kids = [self.els[c].box for c in el.children] if el.kind != "graph" else self.node_boxes.get(el.id, [])
                    gap = min((max(kx - x, 0, x - kx - kw) + max(ky - y, 0, y - ky - kh) for kx, ky, kw, kh in kids),
                              default=1e9)
                    if gap * self.k <= 4.0:  # a wrapper hugging its visible parts (within 4 pt): the line meets what is seen
                        apart = {i for i in self._apart([self.els[c] for c in el.children], (x, y)) if not any(i in e for _, _, e in self.lines)}
                        untouched[el.id] = untouched.get(el.id, apart) & apart
                        continue
                    out.append(("warn", "line-end-invisible", f"line {eid} meets '{el.id}', which has no fill and no "
                                f"outline, {gap * self.k:.0f} pt from anything visible — the line seems to stop in empty "
                                "space; attach it to a visible part, or give the group an outline"))
                    break
        for gid, ids in untouched.items():
            if ids:
                out.append(("warn", "line-end-group", f"the lines at the invisible group '{gid}' touch only a part of it: a gap sets "
                            + ", ".join(f"'{i}'" for i in sorted(ids)) + " apart, and a reader sees no line there — give the group an "
                            "outline, or each part its line"))
        # a fork must show its stem: lines from one source that leave at one point and split there read as separate
        # lines growing out of the source (user, 2026-12-15: "the lines have no shared part"; the stem was 2.4 pt)
        forks: dict = {}
        for eid, pts, ends in self.lines:
            if len(pts) >= 3 and ends[0] in self.els:
                forks.setdefault((ends[0], round(pts[0][0]), round(pts[0][1]), round(pts[1][0]), round(pts[1][1])), []).append(eid)
        for (src, x0, y0, x1, y1), ids in forks.items():
            stem_pt = (abs(x1 - x0) + abs(y1 - y0)) * self.k
            if len(ids) >= 2 and stem_pt < 6.0:
                out.append(("warn", "fork-stem", f"lines {', '.join(ids)} leave '{src}' together but split after "
                            f"{stem_pt:.1f} pt — give the fork a visible stem (6 pt or more): room between '{src}' "
                            "and the first block, the split point further from the source"))
        # a run along a box's or panel's edge reads as part of that border (a blind run's input fork ran 2 px from
        # its stage panel's left edge; the user saw the line "touching" the block, 2026-12-15)
        hugged = set()
        for eid, pts, _ in self.lines:
            for (ax, ay), (bx, by) in zip(pts, pts[1:]):
                vert, horiz = abs(ax - bx) < 0.5, abs(ay - by) < 0.5
                if not (vert or horiz) or abs(ax - bx) + abs(ay - by) < 14:
                    continue
                for el in self.els.values():
                    if el.kind not in ("panel", "lane", "box", "chip", "solid", "stack", "cells", "picture") or (eid, el.id) in hugged:
                        continue
                    if all(str(el.spec.get(k, "")).lower() in ("none", "transparent") for k in ("fill", "stroke")):
                        continue  # no border to see
                    x, y, w, h = el.box
                    if el.kind in ("solid", "stack", "cells", "picture") and all(
                            x <= px <= x + w and y <= py <= y + h for px, py in ((ax, ay), (bx, by))):
                        continue  # a line drawn on a glyph is part of what it shows (an offset grid's links)
                    if vert:
                        lo, hi = max(min(ay, by), y), min(max(ay, by), y + h)
                        near = min(abs(ax - x), abs(ax - x - w))
                    else:
                        lo, hi = max(min(ax, bx), x), min(max(ax, bx), x + w)
                        near = min(abs(ay - y), abs(ay - y - h))
                    if 0 < near <= 4 and hi - lo >= 14 or near == 0 and hi - lo >= 14 and el.kind in ("panel", "lane"):
                        hugged.add((eid, el.id))
                        out.append(("warn", "line-on-border", f"line {eid} runs {near:.0f} px from the edge of "
                                    f"'{el.id}' for {hi - lo:.0f} px — it reads as part of that border; keep it 8 px or "
                                    "more away (route the fork before the panel, or inside it)"))
        segs = [(eid, a, b) for eid, pts, _ in self.lines for a, b in zip(pts, pts[1:])]
        ends_of = {eid: ends for eid, _, ends in self.lines}
        par = {(x, y) for x in ends_of for y in ends_of if x != y and  # a fork (one source) or a join (one target)
               ((ends_of[x][0] and ends_of[x][0] == ends_of[y][0]) or (ends_of[x][1] and ends_of[x][1] == ends_of[y][1]))}
        for i, (e1, a1, b1) in enumerate(segs):  # two lines running side by side, close, for a long way
            for e2, a2, b2 in segs[i + 1:]:
                if e1 == e2 or (e1, e2) in par:
                    continue
                for ax in (0, 1):
                    o = 1 - ax
                    if abs(a1[o] - b1[o]) < 1.5 and abs(a2[o] - b2[o]) < 1.5 and abs(a1[o] - a2[o]) < 30:
                        lo = max(min(a1[ax], b1[ax]), min(a2[ax], b2[ax]))
                        hi = min(max(a1[ax], b1[ax]), max(a2[ax], b2[ax]))
                        if hi - lo > 150:
                            par.add((e1, e2))
                            out.append(("warn", "line-parallel", f"lines {e1} and {e2} run side by side for {hi - lo:.0f} px "
                                        f"{abs(a1[o] - a2[o]):.0f} px apart — merge them into one, or route one elsewhere"))
        crossings, by_line = 0, {}
        for i, (e1, (ax1, ay1), (ax2, ay2)) in enumerate(segs):
            for e2, (bx1, by1), (bx2, by2) in segs[i + 1:]:
                if e1 == e2:
                    continue
                h1, v2 = abs(ay1 - ay2) < 1.5, abs(bx1 - bx2) < 1.5
                v1, h2 = abs(ax1 - ax2) < 1.5, abs(by1 - by2) < 1.5
                if (h1 and v2 and min(ax1, ax2) + 2 < bx1 < max(ax1, ax2) - 2 and min(by1, by2) + 2 < ay1 < max(by1, by2) - 2
                        or v1 and h2 and min(bx1, bx2) + 2 < ax1 < max(bx1, bx2) - 2 and min(ay1, ay2) + 2 < by1 < max(ay1, ay2) - 2):
                    crossings += 1
                    for e in (e1, e2):
                        by_line[e] = by_line.get(e, 0) + 1
        worst = max(by_line, key=by_line.get, default=None)
        if crossings > 3 or worst and by_line[worst] > 2:  # 15 delivered figures have none, but one with 4 that every blind reader named (2026-12-29)
            a, b = ends_of[worst]
            out.append(("warn", "line-crossings", f"{crossings} line crossings, {by_line[worst]} of them by line {worst} ('{a}' → '{b}') — a tangle reads "
                        "slowly: " + (f"end that line in a pair of matching `port` tags (`paperfig rebuild tag SCENE {worst} --name \"what it carries\"`)"
                                      if by_line[worst] > 2 else "move blocks so lines run side by side") + ", or start it on the other side"))
        for eid, pts, ends in self.lines:
            for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
                if abs(x2 - x1) > 1.5 and abs(y2 - y1) > 1.5:
                    out.append(("warn", "line-slanted", f"line {eid}: a slanted segment ({x1:.0f},{y1:.0f})→({x2:.0f},"
                                f"{y2:.0f}) — run lines horizontally and vertically (add a `via` elbow)"))
                    break
            hit = set()
            for (x1, y1), (x2, y2) in zip(pts, pts[1:]):  # a panel's title is text too
                for el, tb in titles:
                    if el.id in hit:
                        continue
                    lo_x, hi_x, lo_y, hi_y = min(x1, x2), max(x1, x2), min(y1, y2), max(y1, y2)
                    if hi_x > tb[0] and lo_x < tb[0] + tb[2] and hi_y > tb[1] and lo_y < tb[1] + tb[3]:
                        hit.add(el.id)
                        out.append(("warn", "line-through", f"line {eid} runs through the title of '{el.id}' — route "
                                    "it around the header"))
            for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
                lo_x, hi_x, lo_y, hi_y = min(x1, x2), max(x1, x2), min(y1, y2), max(y1, y2)
                for el in leaves:
                    if el.id in hit or any(self._related(end, el.id) for end in ends if end):
                        continue
                    bx, by, bw, bh = el.box
                    if hi_x > bx + 2 and lo_x < bx + bw - 2 and hi_y > by + 2 and lo_y < by + bh - 2 and (
                            el.kind != "curve" or self._on_curve(el, [lo_x, lo_y, hi_x - lo_x, hi_y - lo_y])):
                        hit.add(el.id)
                        out.append(("warn", "line-through", f"line {eid} runs through '{el.id}' — route it around"))
        return out

    def build(self, out_dir, name="fig", formats=("png", "pdf"), facts=None, text=None, analysis=None, extra=()) -> dict:
        out = Path(out_dir)
        out.mkdir(parents=True, exist_ok=True)
        assets = out / "assets"
        order = []
        seen = set()
        def visit(eid):  # parents before children (draw.io needs the container first)
            if eid in seen:
                return
            p = self.els[eid].parent
            if p:
                visit(p)
            seen.add(eid)
            order.append(eid)
        for e in self.s["elements"]:
            visit(e["id"])
        self.cells.append(f'<mxCell id="page" value="" style="rounded=0;fillColor=#ffffff;strokeColor=none;'
                          f'locked=1;" vertex="1" parent="1"><mxGeometry x="0" y="0" width="{self.W}" '
                          f'height="{self.H}" as="geometry"/></mxCell>')
        for eid in order:
            el = self.els[eid]
            {"panel": self._panel, "lane": self._box, "box": self._box, "chip": self._box, "port": self._port,
             "op": self._op, "text": self._text, "key": self._key, "solid": self._solid,
             "stack": lambda x: self._stack(x, assets),
             "bars": self._bars, "dots": self._dots, "cells": self._cells, "graph": self._graph, "curve": self._curve
             }.get(el.kind, lambda x: self._picture(x, assets))(el)
        for i, e in enumerate(self.s.get("edges", [])):
            self._edge(i, e)
        def doc(cells):
            return ('<mxfile host="paperfig-rebuild"><diagram id="fig" name="figure"><mxGraphModel dx="0" dy="0" '
                    f'grid="0" gridSize="10" guides="1" tooltips="1" connect="1" arrows="1" fold="1" page="0" '
                    f'pageScale="1" pageWidth="{self.W}" pageHeight="{self.H}" math="1" shadow="0"><root>'
                    '<mxCell id="0"/><mxCell id="1" parent="0"/>' + "".join(cells) + "</root></mxGraphModel></diagram></mxfile>")
        dio = out / f"{name}.drawio"
        dio.write_text(doc(self.cells[1:]), encoding="utf-8")  # delivered: cropped to its content
        anchored = out / f".{name}.anchored.drawio"  # the page cell pins it to the render's frame, for the overlay
        anchored.write_text(doc(self.cells), encoding="utf-8")
        res = {"drawio": str(dio), "notes": self.notes}
        data = [e for e in self.s["elements"] if e.get("kind") == "picture" and e.get("depicts") == "data"
                and not str(e.get("src", "")).lower().endswith(".svg")]
        if len(data) > 1:  # side by side at one size: pictures of one subject must agree (side, shape, count)
            from .contact import grid
            grid([(e["id"], self._picture_file(self.els[e["id"]], assets)) for e in data], out / f"{name}.pictures.png")
        from .export import export
        from .pipeline import scale_pdf_to_width
        if "png" in formats:
            png = export(dio, "png", out / f"{name}.png", border=8,  # 300 dpi at the print width, like the engine
                         width_px=round(self.pw * 300))
            res["png"] = str(png)
            if self.ga:  # the publisher's exact ratio, padded with white; exported at its minimum width
                from . import ga as _ga
                res["ga_size"] = _ga.fit(png, self.s["ga"])
            if self.lead:  # a reader at print size reads the small type as well: this is what is seen before it
                quiet = out / f".{name}.glance.drawio"
                quiet.write_text(doc(self._glance_cells()), encoding="utf-8")
                res["glance"] = str(export(quiet, "png", out / f"{name}.glance.png", border=8, width_px=round(self.pw * 150)))
            ov = export(anchored, "png", out / f".{name}.anchored.png", width_px=self.W, border=0)
            res["compare"] = str(compare(self.render, ov, out / f"{name}.compare.png"))
        if "pdf" in formats:
            pdf = export(dio, "pdf", out / f"{name}.pdf", border=4)
            scale_pdf_to_width(pdf, self.pw * 72.0)
            res["pdf"] = str(pdf)
        if self.min_pt:
            pt, who = min(self.min_pt)
            res["min_text_pt"] = round(pt, 2)
            res["min_text_at"] = who
        found = check_scene(self.s, facts, text, analysis) + list(extra)  # extra: a caller's own findings (survey)
        if self.min_pt:
            pt, who = min(self.min_pt)
            if pt < self.floor:
                found.append(("error", "min-font", f"'{who}' prints at {pt:.2f} pt, below the {self.floor} pt floor — "
                              "shorten the text, widen its box or raise print_width_in"))
            elif pt < self.goal:
                found.append(("warn", "min-font", f"smallest text {pt:.2f} pt ('{who}'), below the {self.goal} pt goal"))
        for el in self.els.values():  # a child outside its container moves wrongly when the container is dragged
            if el.parent:
                px, py, pw, ph = self.els[el.parent].box
                x, y, w, h = el.box
                if x < px - 2 or y < py - 2 or x + w > px + pw + 2 or y + h > py + ph + 2:
                    found.append(("warn", "outside-parent", f"'{el.id}' sticks out of its container '{el.parent}'"))
        if self.aligned:
            found.append(("info", "aligned", "put in line with their neighbours (by construction): "
                          + ", ".join(self.aligned)))
        if res.get("png") and self.s.get("figure_type") not in ("taxonomy", "timeline"):  # calibrated on method figures
            found.extend(_void_check(res["png"]))
        found.extend(self._outline_checks())
        found.extend(self._weight_checks(analysis))
        found.extend(depth.problems(self, analysis))
        found.extend(self._print_checks())
        found.extend(self._type_checks())
        found.extend(self._glance())
        found.extend(self._ga_checks(res))
        found.extend(self._family_checks())
        found.extend(self._line_problems())
        found.extend(self._density())
        found.extend(self._space())
        leaves = [el for el in self.els.values() if not el.children and el.kind != "lane"]
        for i, a in enumerate(leaves):  # two drawn things on top of each other (TeX measured short, a label on a box)
            for b in leaves[i + 1:]:
                if a.parent == b.id or b.parent == a.id:
                    continue
                plot, other = (a, b) if a.kind == "curve" else (b, a)
                if plot.kind == "curve" and (other.kind != "text" or not self._on_curve(plot, other.box)):
                    continue  # bars, marks and labels stand in a plot; only a label its line runs through is in the way
                ax, ay, aw, ah = a.box
                bx, by, bw, bh = b.box
                ox = min(ax + aw, bx + bw) - max(ax, bx)
                oy = min(ay + ah, by + bh) - max(ay, by)
                label = "text" in (a.kind, b.kind)  # a label over a part's corner is a small share, and plain to see
                if ox > 3 and oy > 3 and (ox * oy > 0.08 * min(aw * ah, bw * bh) or label and min(ox, oy) * self.k >= 2):
                    found.append(("warn", "overlap", f"'{a.id}' and '{b.id}' overlap ({ox:.0f}×{oy:.0f} px) — look at it"))
        found.extend(self._near())
        found.extend(self._title_problems())
        for n in self.notes:
            found.append(("info", "text-fit", n))
        for n in self.shrunk:
            found.append(("warn", "text-shrunk", n + " — more than 15 % smaller than the type scale: widen the box"))
        for n in self.snapped:
            found.append(("info", "snapped", n))
        for b in self.band_short:
            found.append(("warn", "band-short", b + " — raise `band`"))
        for b in self.vertical_state:
            found.append(("warn", "state-room", f"'{b}' has upright text, so its state icon is not drawn — put a `key` "
                          "with the state inside the box, or set the text level"))
        for b in self.badge_misses:
            found.append(("warn", "state-room", f"'{b}' is too small for its {self.els[b].spec.get('state')} icons — "
                          "widen or heighten the box (they are not drawn)"))
        counts = {k: sum(1 for f in found if f[0] == k) for k in ("error", "warn", "info")}
        lint = {"ok": counts["error"] == 0, "counts": counts,
                "findings": [{"severity": a, "code": b, "message": c} for a, b, c in found],
                "stats": {"smallest_text_pt": res.get("min_text_pt"), "print_width_in": self.pw,
                          **({"data_pictures": [e["id"] for e in data]} if len(data) > 1 else {}),
                          **getattr(self, "density", {})}}
        (out / f"{name}.lint.json").write_text(json.dumps(lint, indent=1, ensure_ascii=False), encoding="utf-8")
        md = [f"# {name}: {counts['error']} error(s), {counts['warn']} warning(s)", ""]
        md += [f"- **{a}** `{b}` — {c}" for a, b, c in sorted(found, key=lambda f: ("error", "warn", "info").index(f[0]))]
        (out / f"{name}.lint.md").write_text("\n".join(md) + "\n", encoding="utf-8")
        built = dict(self.s, built={"pt_per_px": round(self.k, 6), "parts": self._parts()})  # `paperfig recheck` reads type at print size and what changed inside a structure
        (out / f"{name}.scene.json").write_text(json.dumps(built, indent=1, ensure_ascii=False), encoding="utf-8")
        res["ok"], res["counts"] = lint["ok"], counts
        return res


FLOOR_PT, GOAL_PT = 5.5, 7.0
# How far the main line's type stands above the labels. Measured on 2026-12-25: in 123 published method figures of two columns with 31 lines of
# text or more, the 90th percentile of the type sizes is 1.2 to 1.3 times the 25th, and only a quarter print nearly flat (under 1.1).
LEAD, FLAT_LINES = 1.3, 31
# Print line weights (pt at the print width): journals ask for lines that survive reproduction (Nature: 0.25–1 pt;
# most publishers: nothing thinner than 0.25 pt). Defaults are raised to these at the figure's own scale.
LINE_PT, OUTLINE_PT, HAIR_PT = 0.6, 0.5, 0.25
TONE_DE = 10.0  # ΔE2000 below which two colours read as one (the engine's TONE_DE_MIN)
DEPICTS = ("icon", "glyph", "illustration", "data")
SHOWS = ("input", "intermediate", "output")  # what a generated data picture stands for
# A part's parameters (the analysis' `params`): what is trained, what is frozen, what has none. The MARS blind run
# (arXiv 2611.12508) marked only its two encoders; the authors' figure marked every block, and that is what tells a
# reader which parts the method learns.
STATES = ("frozen", "tuned", "trainable", "none")
# Only what is not trained is marked (user, 2026-12-12: "trainable 这种不用表达，一般没有就是默认 trainable"), inside the
# block (the render's look), as native shapes (paperfig/solids.py). A legend entry shows one icon per state.
STATE_ICONS = {"frozen": ("snowflake",), "tuned": ("snowflake", "flame")}
LEGEND_ICON = {"frozen": ("snowflake",), "tuned": ("flame",)}


def _drawn(spec: dict) -> bool:
    """False for a wrapper with neither fill nor outline: nothing of it is seen."""
    return any(str(spec.get(k, "")).lower() not in ("none", "transparent") for k in ("fill", "stroke"))


def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", t).strip().lower()


def as_blueprint(scene: dict):
    """The scene as a blueprint graph for the facts gate: containers are groups, everything else a node, each line an
    edge between its logical ends (an end drawn at a junction point names its element with `of`)."""
    from .blueprint import load

    PV = [{"source": "draft", "ref": "scene"}]
    els = {e["id"]: e for e in scene.get("elements", [])}
    kids: dict = {}
    for e in scene.get("elements", []):
        kids.setdefault(e.get("in"), []).append(e["id"])

    def node(eid):
        e = els[eid]
        if kids.get(eid):
            return {"id": eid, "title": "", "provenance": PV, "layout": {"type": "column"},
                    "children": [node(c) for c in kids[eid]]}
        return {"id": eid, "label": eid, "provenance": PV}
    edges = []
    for i, e in enumerate(scene.get("edges", [])):
        of = e.get("of") or [None, None]
        a = e["from"] if isinstance(e["from"], str) else of[0]
        b = e["to"] if isinstance(e["to"], str) else of[1]
        if a in els and b in els and a != b:
            # an unnamed line's gate id must not collide with a scene id ("e1" for a picture, a blind run 2026-12-17)
            edges.append({"id": e.get("id") or f"edge.{i}", "src": a, "dst": b, "provenance": PV})
    for e in scene.get("elements", []):  # a port pair is one connection: the tag a line enters → its twin
        if e.get("kind") == "port" and e.get("joins") in els:
            edges.append({"id": f"port.{e['id']}", "src": e["id"], "dst": e["joins"], "provenance": PV})
    root = {"id": "_root", "provenance": PV, "layout": {"type": "column"}, "children": [node(c) for c in kids.get(None, [])]}
    return load({"schema_version": 1, "figure": {"type": "overview", "venue": "cvpr", "width": "double"},
                 "root": root, "edges": edges})


def _unstated_problems(scene: dict, analysis_path, facts_path, text) -> list[tuple[str, str, str]]:
    """Every drawn line between two analysed parts is a flow the paper (or code) states. The facts gate checks the
    other direction — what is stated is drawn — so before this a line from the wrong source passed every check, and a
    render's commonest error is a branch run out of the wrong source (SKILL ⑤). The engine path had this check
    (`edge-unstated`); the render path did not until 2026-12-15.

    A drawn pair (A, B) — a line from A to B, possibly through operators, junctions and port pairs that stand for no
    analysed part — is stated when the analyses or facts have a path from A to B (a part stands for its block and its
    own parts) whose intermediate parts the figure does not draw: a figure may skip undrawn details, never route
    around a part it draws. A line the gate cannot judge (an end on an unnamed container) is left alone. A line that
    is right but unstated takes `grounds` {ref, quote} from the method text."""
    if not analysis_path or not Path(analysis_path).is_file():
        return []
    ans = []
    for f in (Path(analysis_path), Path(analysis_path).with_name("analysis.code.json")):
        try:
            if f.is_file():
                ans.append(json.loads(f.read_text(encoding="utf-8")))
        except ValueError:
            pass
    parent: dict = {}
    adj: dict = {}
    for a in ans:
        for c in a.get("components") or []:
            if isinstance(c, dict) and isinstance(c.get("id"), str):
                parent.setdefault(c["id"], c.get("parent") if isinstance(c.get("parent"), str) else None)
        for e in a.get("data_flow") or []:
            if isinstance(e, dict) and isinstance(e.get("from"), str) and isinstance(e.get("to"), str):
                adj.setdefault(e["from"], set()).add(e["to"])
    if facts_path:
        try:
            from .facts import load_facts
            for f in load_facts(facts_path):
                chain = [f["from"], *f.get("via", []), f["to"]]
                for x, y in zip(chain, chain[1:]):
                    adj.setdefault(x, set()).add(y)
        except (PaperFigError, OSError, ValueError, KeyError):
            pass
    if not parent:
        return []
    kids: dict = {}
    for c, par in parent.items():
        if par:
            kids.setdefault(par, set()).add(c)

    def fam(x):  # a part, its block(s) and its own parts
        out, up = {x}, parent.get(x)
        while up and up not in out:
            out.add(up)
            up = parent.get(up)
        todo = [x]
        while todo:
            for k in kids.get(todo.pop(), ()):
                if k not in out:
                    out.add(k)
                    todo.append(k)
        return out

    els = {e["id"]: e for e in scene.get("elements", []) if isinstance(e, dict) and "id" in e}
    has_kids = {e.get("in") for e in els.values() if e.get("in")}
    comps_of: dict = {i: {i} for i in els if i in parent}
    for m in (scene.get("facts") or {}).get("drawn_as") or []:
        into = m.get("into") if isinstance(m.get("into"), list) else [m.get("into")]
        for el in into:
            if el in els:
                comps_of.setdefault(el, set()).update(i for i in m.get("ids", []) if i in parent)
    drawn = set().union(*comps_of.values()) if comps_of else set()
    lines: dict = {}
    grounded = set()
    for e in scene.get("edges", []):
        of = e.get("of") or [None, None]
        a = e.get("from") if isinstance(e.get("from"), str) else of[0]
        b = e.get("to") if isinstance(e.get("to"), str) else of[1]
        if a in els and b in els and a != b:
            lines.setdefault(a, set()).add(b)
            g = e.get("grounds") or {}
            if text is not None and str(g.get("quote", "")).strip() and _norm(g["quote"]) in text:
                grounded.add((a, b))
    for el in els.values():  # a port pair is one connection
        if el.get("kind") == "port" and el.get("joins") in els:
            lines.setdefault(el["id"], set()).add(el["joins"])

    def stated(s, d):
        goal, start = fam(d), fam(s)
        seen, todo = set(), list(start)
        while todo:
            x = todo.pop()
            for y in adj.get(x, ()):
                if y in goal:
                    return True
                if y not in seen and y not in drawn:  # an undrawn detail may be skipped, a drawn part not (a drawn
                    # panel does not draw its parts: grouping → φ_mem → M was refused inside a drawn panel, 2026-12-16)
                    seen.add(y)
                    todo.append(y)
        return False

    out, said = [], set()
    for u in comps_of:
        todo, seen = [(v, v) for v in lines.get(u, ())], set()  # (the line's first hop, where it has got to)
        while todo:
            first, v = todo.pop()
            if (first, v) in seen:
                continue
            seen.add((first, v))
            if v in comps_of:
                S, D = comps_of[u], comps_of[v]
                if (u, first) in grounded or S & D or any(d in fam(s) for s in S for d in D):
                    continue
                if not any(stated(s, d) for s in S for d in D) and (u, v) not in said:
                    said.add((u, v))
                    out.append(("error", "edge-unstated", f"the figure draws {u} → {v}, but neither the analyses nor "
                                f"the facts state a flow from {'/'.join(sorted(S))} to {'/'.join(sorted(D))} (without "
                                "passing a part the figure draws) — check the source of that line against the paper; "
                                "if it is right, add the flow with its quote to the analysis, or give the line grounds "
                                "{ref, quote} (a loop arrow such as '× N': the sentence that says it repeats)"))
            elif v not in has_kids:  # an operator, junction or port: follow the line through it
                todo.extend((first, w) for w in lines.get(v, ()))
    return out


def check_scene(scene: dict, facts_path=None, text_path=None, analysis_path=None) -> list[tuple[str, str, str]]:
    """(severity, code, message). Errors block delivery: a fact neither drawn nor omitted, a data picture that is not a
    real file nor marked schematic, an illustration without a quote the paper contains, a generated picture at a
    publisher that takes none (policy.py)."""
    from . import policy
    out = policy.picture_problems(scene)
    if text_path and Path(text_path).with_name("notation.json").is_file():  # written by `extract` beside the text
        from . import notation
        out.extend(notation.problems(scene, json.loads(Path(text_path).with_name("notation.json").read_text(
            encoding="utf-8"))["letters"]))
    from .artifacts import source_text
    text = _norm(source_text(text_path)) if text_path else None
    eq_ids = set()
    if analysis_path and Path(analysis_path).is_file():
        try:
            eq_ids = {q.get("id") for q in json.loads(Path(analysis_path).read_text(encoding="utf-8")).get("equations", [])}
        except ValueError:
            pass
    ports = {e["id"]: e for e in scene.get("elements", []) if e.get("kind") == "port"}
    for pid, e in ports.items():
        if e.get("joins") not in ports or e["joins"] == pid:
            out.append(("error", "port-unpaired", f"port '{pid}': `joins` must name its twin port (a matching tag) — "
                        "a lone port is a stub"))
        elif pid < e["joins"]:
            name = lambda t: re.sub(r"<[^>]+>|→|←|⟶|⟵|->|<-|\s", "", str(t or "")).lower()  # noqa: E731
            a, b = e.get("text", ""), ports[e["joins"]].get("text", "")
            if name(a) != name(b):
                # a blind run tagged one end "→ UDCP" and the other "I_in →": the user could not tell what the tag was
                out.append(("error", "port-mismatch", f"ports '{pid}' and '{e['joins']}' read “{a}” and “{b}” — a reader "
                            "pairs tags by their name: give both the same one"))
    for e in scene.get("elements", []):
        if e.get("kind") == "op" and e.get("eq") and e["eq"] in eq_ids:
            pass  # linked to an analysis equation: its verified quote grounds it (and _form_problems checks the form)
        elif e.get("kind") == "op":  # the operator is drawn from the paper's equation, not from the render's symbol
            g = e.get("grounds") or {}
            q = str(g.get("quote", ""))
            if not q.strip() or not str(g.get("ref", "")).strip():
                out.append(("error", "op-grounds", f"op '{e['id']}' ({e.get('symbol', '+')}): give grounds {{ref, quote}} — "
                            "the equation that defines it; draw what it says (a weighted mix is not a sum with a "
                            "third input: a blind run drew w·a + (1 − w)·b as '+' fed by w)"))
            elif text is not None and _norm(q) not in text:
                out.append(("error", "op-grounds", f"op '{e['id']}': the quote is not in the method text: “{q[:80]}”"))
        if e.get("kind") == "stack" and e.get("depicts") == "data" and not e.get("frames") and not any(
                c.get("in") == e["id"] and c.get("kind") == "picture" for c in scene.get("elements", [])):
            out.append(("error", "stack-blank", f"stack '{e['id']}' draws data (frames) with blank sheets — put the frame "
                        "picture in it (it repeats on every sheet) or give `frames`, one file per sheet"))
        if e.get("state") is not None and e.get("state") not in STATES:
            out.append(("error", "state", f"'{e['id']}': state is one of {' | '.join(STATES)}"))
        if e.get("kind") != "picture":
            continue
        d = e.get("depicts")
        if d not in DEPICTS:
            out.append(("error", "picture-depicts", f"'{e['id']}': say what the picture is — depicts: {' | '.join(DEPICTS)}"))
        elif d == "data" and e.get("illustrative") == "computed" and not str(scene.get("computed_with") or "").strip():
            out.append(("error", "picture-settings", f"'{e['id']}' is computed by your script: say in the scene at which values of the method — "
                        "\"computed_with\": \"r = 75%, γ = 1.0, so S_max = 4\". A hyperparameter is the paper's own (search inputs/paper.txt), else the code's default (analysis.code.json): at another "
                        "value the picture shows what the method does not give. No value of the method in it: say that. A crop of a real picture is not computed: leave `illustrative` out"))
        elif d == "data" and not e.get("src") and not e.get("illustrative"):
            out.append(("error", "picture-data-generated", f"'{e['id']}': a data picture cut from the render is generated — "
                        "give the real file (src) or mark it illustrative (the caption then says schematic)"))
        elif d == "data" and not e.get("src"):
            out.append(("warn", "picture-schematic", f"'{e['id']}': schematic stand-in — the caption must say so"))
        elif d == "glyph" and not str(e.get("src", "")).lower().endswith(".svg"):
            out.append(("error", "glyph-raster", f"'{e['id']}': a structure cut from the render (blocks, tensors, sheets, "
                        "bars) is a picture whose lines do not line up and cannot be edited — draw it natively: kind "
                        "\"solid\" (a block, tensor or slab, with its grid), \"stack\" (sheets), \"cells\" (a matrix, mask or tokens), \"graph\", \"curve\", boxes and ops"))
        elif d == "glyph":
            out.append(("info", "glyph-picture", f"'{e['id']}' is one picture in the delivered figure: nothing in it can be edited, and the claim check cannot read it — a mask, "
                        "matrix or token row is kind \"cells\", nodes with lines \"graph\", a signal or schedule \"curve\"; keep the file only for what none of them draws"))
        elif d == "icon" and not e.get("src"):
            out.append(("warn", "icon-raster", f"'{e['id']}': an icon cut from the render is a raster in the figure — "
                        "use a native shape or a vector file (src) where one draws it; parameter states are `state`"))
        elif d == "illustration" and not e.get("src"):
            q = (e.get("grounds") or {}).get("quote", "")
            if not q or not (e.get("grounds") or {}).get("ref"):
                out.append(("error", "illustration-grounds", f"'{e['id']}': an illustration needs grounds {{ref, quote}} "
                            "where the paper describes the scene"))
            elif text is not None and _norm(q) not in text:
                out.append(("error", "illustration-grounds", f"'{e['id']}': the quote is not in the method text: “{q[:80]}”"))
    out.extend(_output_problems(scene, analysis_path))
    out.extend(_state_problems(scene, analysis_path))
    out.extend(_form_problems(scene, analysis_path))
    out.extend(_name_problems(scene, analysis_path))
    out.extend(_legend_problems(scene))
    out.extend(_unstated_problems(scene, analysis_path, facts_path, text))
    if facts_path:
        from .facts import check_facts, load_facts
        facts = load_facts(facts_path)
        decl = scene.get("facts") or {}
        omitted = decl.get("omitted") or {}
        for fid, o in omitted.items():
            if not isinstance(o, dict) or not str(o.get("reason", "")).strip() or not str(o.get("where", "")).strip():
                out.append(("error", "fact-omitted-reason", f"omitted fact '{fid}' needs a reason and where the reader finds it: {{\"{fid}\": {{\"reason\": …, \"where\": …}}}}"))
        known = {f["id"] for f in facts}
        for fid in omitted:
            if fid not in known:
                out.append(("error", "fact-unknown", f"omitted fact '{fid}' is not in {facts_path}"))
        keep = [f for f in facts if f["id"] not in omitted]
        if facts and not keep:
            out.append(("error", "facts-all-omitted", "every fact is omitted — the figure must draw the method"))
        # what the figure draws must be right; what it leaves out is a choice (user, 2026-12-11: a figure that drew
        # 40 of 48 facts read worse than the authors' overview). A fact whose two ends are both drawn must be a
        # path of drawn lines; a fact with an undrawn end is a detail left out — unless an end is in must_draw
        # (the main line and the contribution, from content.md), which must be drawn.
        els = {e["id"] for e in scene.get("elements", [])}
        copies = {}
        for m in decl.get("drawn_as") or []:
            into = m.get("into")
            into = into if isinstance(into, list) else [into]
            if any(x in els for x in into):
                for i in m.get("ids", []):
                    copies[i] = True
        drawn = lambda x: x in els or x in copies  # noqa: E731
        must = set(decl.get("must_draw") or [])
        for m in sorted(must):
            if not drawn(m):
                out.append(("error", "must-draw-missing", f"'{m}' is on the main line or the contribution "
                            "(facts.must_draw) but nothing in the scene draws it"))
        checked, details = [], []
        for f in keep:
            ends = [f["from"], f["to"], *f.get("via", [])]
            if not must or all(drawn(x) for x in ends) or (f["from"] in must and f["to"] in must):
                checked.append(f)  # drawn (or on the main line): it must be a path of drawn lines
            elif "loss" in f.get("kinds", []) and drawn(f["to"]):
                out.append(("error", "loss-input-missing", f"the figure draws the loss '{f['to']}' but nothing for its input "
                            f"'{f['from']}' ({f.get('ref', '')}: “{f.get('quote', '')[:80]}”) — draw it into the loss (a small "
                            "labelled copy is enough), or omit the fact with its reason"))
            else:
                details.append(f)  # an end is not drawn: a detail left out
        keep = checked
        try:
            bp = as_blueprint(scene)
        except Exception as ex:  # noqa: BLE001 — a scene the gate cannot read is an error, never a pass
            out.append(("error", "fact-gate", f"the scene cannot be read as a graph: {ex}"))
        else:
            for f in check_facts(bp, keep, drawn_as=decl.get("drawn_as"),
                                 ops=[e["id"] for e in scene.get("elements", []) if e.get("kind") == "op"]):
                if f.severity in ("error", "warn"):
                    out.append((f.severity, f.code, f.message))
        missing = sum(1 for x in out if x[1] in ("fact-missing", "fact-reversed", "fact-unknown-id"))
        out.append(("info", "facts-covered", f"{len(keep) - missing} of {len(facts)} facts drawn, "
                    f"{len(details)} details left out" + (" (" + ", ".join(f"{f['id']} {f['from']}→{f['to']}" for f in details) + ")" if details else "")
                    + f", {len(omitted)} omitted with a reason"))
        for fid in omitted:
            out.append(("info", "fact-omitted", f"{fid}: {omitted[fid].get('reason', '')} → {omitted[fid].get('where', '')}"
                        if isinstance(omitted[fid], dict) else fid))
    return out


OP_SYMBOLS = {"sum": {"+", "Σ", "∑", "⊕"}, "weighted_sum": {"+", "Σ", "∑", "⊕"}, "difference": {"−", "-", "⊖"},
              "product": {"×", "⊗", "⊙", "·", "*"}, "concat": {"C", "©", "‖"}, "sigmoid": {"σ"}}


def drawio_cells(path) -> dict:
    """{cell id: (style dict, value)} of a .drawio file this module wrote (uncompressed)."""
    import xml.etree.ElementTree as ET
    out = {}
    for c in ET.parse(path).getroot().iter("mxCell"):
        st = {}
        for part in (c.get("style") or "").split(";"):
            k, _, v = part.partition("=")
            if k:
                st[k] = v
        out[c.get("id")] = (st, c.get("value") or "")
    return out


def palette(path) -> list[str]:
    """The colours an earlier figure uses, per element, for a new concept prompt's STYLE paragraph."""
    rows = []
    for cid, (st, val) in drawio_cells(path).items():
        if "." in cid or cid in ("0", "1", "page"):
            continue
        f, k = st.get("fillColor", ""), st.get("strokeColor", "")
        if f.startswith("#") or k.startswith("#"):
            words = " ".join(re.sub(r"<[^>]+>", " ", html.unescape(val)).split())
            rows.append(f"{cid:24s} fill {f or '-':8s} stroke {k or '-':8s} {words[:40]}")
    return rows


def _plain(t) -> str:
    """A label as comparable text: no markup or spaces, one minus sign, lower case."""
    t = re.sub(r"<[^>]+>", "", str(t or "")).replace("&amp;", "&")
    return re.sub(r"[\s·⋅$\\{}_^]", "", t.replace("−", "-").replace("–", "-")).lower()


def _weight_on(label: str, w: str) -> bool:
    """`label` names the weight `w`: "w" is not "1 − w", but "W_j" is in "LN_j W_j"; "× (1 − ω)" names 1 − ω (a
    blind run had to write the ambiguous "× 1−ω" to pass)."""
    if re.search(r"[,:;]", label):  # "λ_t, one per frame": the weight and a word on it
        return any(_weight_on(part, w) for part in re.split(r"[,:;]", re.sub(r"&\w+;|<[^>]+>", " ", label)))
    a, b = (re.sub(r"[()\[\]]", "", _plain(x)) for x in (label, w))
    if not b or b not in a:
        return False
    rest = a.replace(b, "", 1) if a.endswith(b) else a
    return a == b or (a.endswith(b) and not rest.endswith(("-", "+", "1")))


def _name_problems(scene: dict, analysis_path=None) -> list[tuple[str, str, str]]:
    """A new part the paper gives a short name, drawn as another part (`drawn_as`), whose name is nowhere in the figure: a reader who meets
    TGM in the text looks for it here (2026-12-29; the only one of 40 new parts in nine delivered figures). Parts under a plainer name of their own are a choice."""
    if not analysis_path or not Path(analysis_path).is_file():
        return []
    try:
        parts = {c["id"]: c for c in json.loads(Path(analysis_path).read_text(encoding="utf-8")).get("components", [])}
    except (ValueError, KeyError, TypeError):
        return []
    flat = lambda s: re.sub(r"[^a-z0-9]+", " ", html.unescape(re.sub(r"<[^>]+>", " ", str(s or ""))).lower()).strip()  # noqa: E731
    said = f" {flat(' '.join(str(e.get(k) or '') for e in [*scene.get('elements', []), *scene.get('edges', [])] for k in ('text', 'label')))} "
    out = []
    for m in (scene.get("facts") or {}).get("drawn_as") or []:
        into = m.get("into") if isinstance(m.get("into"), list) else [m.get("into")]
        for c in (parts[i] for i in m.get("ids", []) if i in parts and i not in into):
            short = flat(c.get("abbrev"))
            if c.get("role") == "proposed" and short and f" {short} " not in said and f" {flat(c.get('name'))} " not in said:
                out.append(("warn", "name-lost", f"'{c['id']}' is drawn as {', '.join(repr(i) for i in into)} and the paper's name for it, {c['abbrev']} ({c.get('name')}), "
                            "is nowhere in the figure — put the short name into that part's label"))
    return out


def _form_problems(scene: dict, analysis_path=None) -> list[tuple[str, str, str]]:
    """An operator drawn as its equation says (the analysis' `form`): its symbol, every term wired in, each weight
    labelled on its line, detached terms in the scene's stop-gradient style and only those. The MARS blind run drew
    δ = w·sg(δ̃_sem) + (1 − w)·sg(δ̃_res) as a ⊕ fed by w with solid lines, and the facts gate passed it."""
    if not analysis_path or not Path(analysis_path).is_file():
        return []
    try:
        a = json.loads(Path(analysis_path).read_text(encoding="utf-8"))
    except ValueError:
        return []
    eqs = {e["id"]: e for e in a.get("equations", []) if isinstance(e, dict) and e.get("form")}
    els = {e["id"]: e for e in scene.get("elements", [])}
    copies: dict = {}
    for m in (scene.get("facts") or {}).get("drawn_as") or []:
        into = m.get("into") if isinstance(m.get("into"), list) else [m.get("into")]
        for c in m.get("ids", []):
            copies.setdefault(c, set()).update(x for x in into if x in els)
    def drawn(cid):
        return ({cid} if cid in els else set()) | copies.get(cid, set())
    def centre(end):
        if isinstance(end, list):
            return float(end[0]), float(end[1])
        b = els[end].get("box") or [0, 0, 0, 0]
        return b[0] + b[2] / 2, b[1] + b[3] / 2
    def near(edge, box, tol=60.0):  # a label beside the line, or one label on a bundle of lines
        pts = [centre(edge["from"])] + [tuple(map(float, q)) for q in edge.get("via", [])] + [centre(edge["to"])]
        cx, cy = box[0] + box[2] / 2, box[1] + box[3] / 2
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            dx, dy = x1 - x0, y1 - y0
            t = max(0.0, min(1.0, ((cx - x0) * dx + (cy - y0) * dy) / (dx * dx + dy * dy or 1)))
            if math.hypot(cx - (x0 + t * dx), cy - (y0 + t * dy)) <= tol:
                return True
        return False
    texts = [(e.get("box"), e.get("text", "")) for e in scene.get("elements", []) if e.get("kind") == "text" and e.get("box")]
    sg = (scene.get("codes") or {}).get("stop_gradient")
    lines = scene.get("edges", [])
    def of_part(e, src):
        return isinstance(e.get("from"), str) and e["from"] in src or (e.get("of") or [None])[0] in src
    def behind(e):  # a term multiplied in a ⊗ of its own: the lines into that ⊗ (the term's and its weight's)
        x = els.get(e.get("from")) if isinstance(e.get("from"), str) else None
        mul = x is not None and x.get("kind") == "op" and not x.get("eq") and str(x.get("symbol", "+")) in OP_SYMBOLS["product"]
        return [y for y in lines if y.get("to") == x["id"]] if mul else []
    out = []
    for op in [e for e in scene.get("elements", []) if e.get("kind") == "op"]:
        if not op.get("eq"):
            if any(op["id"] in e.get("relates", []) or (e["form"].get("output") == op["id"]) for e in eqs.values()):
                out.append(("warn", "op-form", f"op '{op['id']}': the analysis gives its equation's form — link it with "
                            "\"eq\" so the build can check the operator"))
            continue
        eq = eqs.get(op["eq"])
        if eq is None:
            out.append(("error", "op-form", f"op '{op['id']}': eq '{op['eq']}' is not an analysis equation with a form"))
            continue
        form, sym = eq["form"], str(op.get("symbol", "+"))
        if sym not in OP_SYMBOLS.get(form["op"], {sym}):
            out.append(("error", "op-form", f"op '{op['id']}' draws '{sym}' but {eq['id']} is a {form['op'].replace('_', ' ')} "
                        f"({eq.get('text', '')[:60]}) — draw {' / '.join(sorted(OP_SYMBOLS[form['op']]))}"))
        incoming = [e for e in lines if e.get("to") == op["id"]]
        used: set = set()
        for t in form["terms"]:
            src = drawn(t["from"])
            if not src:
                continue  # a term the figure leaves out (a detail) — the facts gate judges omissions
            cands = [k for k, e in enumerate(incoming) if k not in used and
                     (of_part(e, src) or any(of_part(y, src) for y in behind(e)))]
            if not cands:
                out.append(("error", "op-form", f"op '{op['id']}': the term from '{t['from']}' ({eq['id']}) has no line into it"))
                continue
            if t.get("weight") and _plain(t["weight"]) not in ("1", "1.0"):  # a unit weight is not drawn ("× 1" is clutter)
                hit = [k for k in cands if any(
                    _weight_on(e.get("label", ""), t["weight"]) or
                    any(_weight_on(txt, t["weight"]) and near(e, b) for b, txt in texts)
                    for e in [incoming[k], *behind(incoming[k])])]
                if not hit:
                    out.append(("error", "op-form", f"op '{op['id']}': the term from '{t['from']}' is weighted by "
                                f"{t['weight']} ({eq['id']}) — label its line with the weight"))
                k = (hit or cands)[0]
            else:
                k = cands[0]
            used.add(k)
            own = [y for y in behind(incoming[k]) if of_part(y, src)]  # behind a ⊗, the term's own line carries the style
            line = (own or [incoming[k]])[0].get("line", "solid")
            if t.get("detached"):
                if not sg:
                    out.append(("warn", "op-form", f"op '{op['id']}': {eq['id']} detaches a term — declare the scene's "
                                "\"codes\": {\"stop_gradient\": \"dash\"} and draw detached lines in it"))
                elif line != sg:
                    out.append(("error", "op-form", f"op '{op['id']}': the term from '{t['from']}' is detached in "
                                f"{eq['id']} but its line is {line}, not the stop-gradient {sg}"))
            elif sg and line == sg:
                out.append(("error", "op-form", f"op '{op['id']}': the term from '{t['from']}' is drawn {sg} (stop-gradient) "
                            f"but {eq['id']} does not detach it"))
    return out


def _marks(state) -> tuple:
    """What a state draws on a box: icons for frozen / tuned, a dashed border for parameter-free, nothing for trained."""
    return STATE_ICONS.get(state, ()) + (("dashed",) if state == "none" else ())


def _state_problems(scene: dict, analysis_path=None) -> list[tuple[str, str, str]]:
    """Parameter states. Unmarked means trained (the field's convention), so once the drawn parts mix trained and
    untrained ones, a frozen or tuned part carries its icons and a parameter-free one its dashed border (`state`);
    a part never shows a mark the analysis contradicts. Only the element that carries the component's id is checked
    (copies are outputs, not modules)."""
    out = []
    els = scene.get("elements", [])
    params = {}
    if analysis_path and Path(analysis_path).is_file():
        try:
            a = json.loads(Path(analysis_path).read_text(encoding="utf-8"))
        except ValueError as ex:
            return [("error", "state", f"cannot read {analysis_path}: {ex}")]
        params = {c["id"]: c["params"] for c in a.get("components", []) if isinstance(c, dict) and c.get("params") in STATES}
    drawn = [e for e in els if e["id"] in params and e.get("kind") in ("box", "chip")]  # what draws a mark
    kinds = {params[e["id"]] for e in drawn}
    mixed = "trainable" in kinds and len(kinds) > 1
    for e in drawn:
        want, got = params[e["id"]], e.get("state")
        if _marks(got) != _marks(want) and (got is not None or mixed):
            if got is None:
                out.append(("warn", "state-unmarked", f"'{e['id']}' is {want} in the analysis — set \"state\": \"{want}\" "
                            "(unmarked parts read as trained)"))
            else:
                out.append(("error", "state-wrong", f"'{e['id']}' is drawn {got} but the analysis says {want}"))
    return out


def _output_problems(scene: dict, analysis_path=None) -> list[tuple[str, str, str]]:
    """A generated picture where the method's product stands is a result nobody ran, whatever the caption says. The end
    of the drawn flow (nothing reads it, or only a loss does) is a product; any other generated picture a line enters
    says which it is (`shows`)."""
    els = {e["id"]: e for e in scene.get("elements", [])}
    pics = [e for e in els.values() if e.get("kind") == "picture" and e.get("depicts") == "data"
            and (not e.get("src") or e.get("illustrative"))]
    if not pics:
        return []
    losses = set()
    if analysis_path and Path(analysis_path).is_file():
        try:
            losses = {f.get("to") for f in json.loads(Path(analysis_path).read_text(encoding="utf-8")).get("data_flow", [])
                      if isinstance(f, dict) and f.get("kind") == "loss"}
        except ValueError:
            pass
    ends = []
    for e in scene.get("edges", []):
        of = e.get("of") or [None, None]
        ends.append(tuple(e[k] if isinstance(e.get(k), str) else of[i] for i, k in enumerate(("from", "to"))))
    out = []
    for e in pics:
        frame = els.get(e.get("in"), {})  # the picture's own frame: a box that holds nothing else drawn but text
        alone = frame.get("kind") in ("box", "chip") and not [
            c for c in els.values() if c.get("in") == frame["id"] and c["id"] != e["id"] and c.get("kind") != "text"]
        me = {e["id"], frame["id"]} if alone else {e["id"]}
        enters = any(b in me and a not in me for a, b in ends)
        leaves = [b for a, b in ends if a in me and b not in me]
        shows = e.get("shows")
        if shows == "output" or enters and all(b in losses for b in leaves):
            sure = shows in (None, "output")  # a loop's state redrawn at its end is an intermediate: the review looks at it
            out.append(("error" if sure else "warn", "output-generated", f"'{e['id']}' stands for what the method produces, and its picture is "
                        "generated: a reader takes it for a result. Give the author's real output (`src`), or draw "
                        "what cannot be read as one — an icon or a plain shape of its type with its symbol — and list "
                        "it under the report's Placeholders. (A state the method goes on to use: `shows` \"intermediate\")"))
        elif enters and shows not in SHOWS:
            out.append(("error", "picture-role", f"'{e['id']}' is a generated picture the method computes: say what it "
                        f"shows — shows: {' | '.join(SHOWS)}"))
    return out


def _legend_problems(scene: dict) -> list[tuple[str, str, str]]:
    """Every code the figure uses has a legend entry (`key`): each operator symbol, each line style other than solid,
    each parameter-state mark (user, 2026-12-12: the ⊖ and Σ circles belong in the legend, not only the snowflake)."""
    els = scene.get("elements", [])
    keys = [e for e in els if e.get("kind") == "key"]
    out = []
    used_sym = {str(e.get("symbol", "+")) for e in els if e.get("kind") == "op"}
    for sym in sorted(used_sym - {str(k.get("symbol")) for k in keys if k.get("symbol")}):
        out.append(("warn", "legend-missing", f"the operator '{sym}' is drawn but the legend does not say what it does "
                    f"(a key with \"symbol\": \"{sym}\" beside its word)"))
    used_line = {e.get("line") for e in scene.get("edges", []) if e.get("line") not in (None, "solid")}
    for ln in sorted(used_line - {k.get("line") for k in keys if k.get("line")}):
        out.append(("warn", "legend-missing", f"{ln} lines are drawn but the legend does not say what they mean "
                    f"(a key with \"line\": \"{ln}\")"))
    if any(e.get("kind") == "port" for e in els) and not any(k.get("port") for k in keys):
        out.append(("warn", "legend-missing", "hand-over tags are drawn but the legend does not say what they mean (a key "
                    "with \"port\": true: “continues at the tag of the same name”; user, 2026-12-17: “这个是什么”)"))
    says = {"frozen": r"\bfrozen\b|\bfixed\b|冻结"}  # a block that carries the word explains its own icon
    shown = {m for e in els if e.get("kind") in ("box", "chip") and not re.search(says.get(e.get("state"), r"(?!)"), str(e.get("text") or ""), re.I)
             for m in _marks(e.get("state"))}
    have = {m for k in keys for m in (LEGEND_ICON.get(k.get("state"), ()) + (("dashed",) if k.get("state") == "none" else ()))}
    for m in sorted(shown - have):
        st = "none" if m == "dashed" else next(k for k, v in LEGEND_ICON.items() if m in v)
        out.append(("warn", "legend-missing", f"the {'dashed border' if m == 'dashed' else m + ' icon'} is drawn but the "
                    f"legend does not explain it (a key with \"state\": \"{st}\")"))
    return out


def check_concepts(manifest, style=None, renders: int = 3) -> list[str]:
    """The concept renders' manifest (SKILL ④): three renders, each closing with a STYLE paragraph written from one
    picked style reference — it names that reference (`style_ref`) and at least two of its measured colours. The first
    blind run sent three identical generic style blocks; in the experiment that followed, a concrete description in
    words carried a reference's look over and an attached image did not."""
    try:
        items = json.loads(Path(manifest).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return [f"cannot read {manifest}: {e}"]
    if not isinstance(items, list) or not items:
        return ["the manifest is a JSON list of renders"]
    picked, cands = [], {}
    if style:
        try:
            st = json.loads(Path(style).read_text(encoding="utf-8"))
            cands = {c["n"]: c for c in st.get("candidates", []) if isinstance(c, dict) and "n" in c}
            picked = list(st.get("picked") or [])
        except (OSError, ValueError) as e:
            return [f"cannot read {style}: {e}"]
    probs, styles = [], []
    if len(items) < renders:
        probs.append(f"{len(items)} render(s) — the user chooses among {renders}")
    for i, it in enumerate(items):
        name = it.get("filename", f"item {i}") if isinstance(it, dict) else f"item {i}"
        prompt = it.get("prompt", "") if isinstance(it, dict) else ""
        if not re.fullmatch(r"concept-[a-z]\.png", str(name)):
            probs.append(f"{name}: name the renders concept-a.png, concept-b.png, …")
        if len(prompt) > 6000:
            probs.append(f"{name}: prompt is {len(prompt)} characters (the image script takes 6000)")
        k = prompt.find("STYLE:")
        if k < 0:
            probs.append(f"{name}: no 'STYLE:' paragraph — describe the look of one picked style reference")
            continue
        para = prompt[k:]
        styles.append(" ".join(para.split()))
        if it.get("style_ref") == "family":  # a paper's later figure: the look is the earlier figure's (its palette)
            if len(set(re.findall(r"#[0-9a-fA-F]{6}", para))) < 2:
                probs.append(f"{name}: a family render's STYLE names the earlier figure's colours (rebuild palette) — "
                             "at least two hex colours")
        elif picked:
            ref = it.get("style_ref")
            if ref not in picked:
                probs.append(f"{name}: style_ref {ref!r} is not one of the picked style references {picked}")
            else:
                hexes = {h.lower() for h in cands.get(ref, {}).get("palette", [])}
                used = {h.lower() for h in re.findall(r"#[0-9a-fA-F]{6}", para)}
                if hexes and len(used & hexes) < 2:
                    probs.append(f"{name}: the STYLE paragraph names {len(used & hexes)} of style reference {ref}'s "
                                 f"measured colours ({', '.join(sorted(hexes)[:6])}) — name at least two")
    if len(styles) >= 2 and len(set(styles)) == 1 and len(picked) >= 2:
        probs.append("all renders carry the same STYLE paragraph — give each a different picked reference")
    prompts = [str(it.get("prompt", "")) for it in items if isinstance(it, dict)]
    for it, pr in zip(items, prompts):
        name = it.get("filename", "?")
        # Type: renders came back at 4.5–5.8 pt at print width (MARS blind run) and every label had to be re-fitted.
        if not SHAPE_ASKED.search(pr):
            probs.append(f"{name}: say the figure's shape — 'aspect about 2.4 : 1'; the image model keeps to what the prompt says")
        if not re.search(r"1/\d+ of the image width", pr):
            probs.append(f"{name}: say how large the smallest text is — 'the smallest text at least 1/N of the image "
                         "width tall' (N = 70 for a double-column figure, 33 for a single column: 7 pt in print)")
        # Composition first: with a long shared content block first, two renders of the MARS run came back in the
        # same two-lane layout although their composition paragraphs differed.
        if not pr.lstrip().startswith("COMPOSITION:"):
            probs.append(f"{name}: start the prompt with its 'COMPOSITION:' paragraph — the arrangement comes "
                         "before the content, or the content's order decides the layout")
        # Two-level: its detail panels need content of their own. Both blind losses on two-level figures (2026-12-16)
        # gave the panels the overview's content ("same content, more room"): phrase boxes and an empty area, where the
        # authors' panels drew each module's process step by step.
        comp = pr.lstrip().split("\n\n", 1)[0]
        if it.get("form") != "two-level" and re.search(r"two-level|detail panels?\b", comp, re.I):
            probs.append(f"{name}: its COMPOSITION is two-level — mark the item \"form\": \"two-level\" and add its "
                         "'DETAIL PANELS:' paragraph")
        if it.get("form") == "two-level":
            k = pr.find("DETAIL PANELS:")
            body = pr[k:].split("\n\n", 1)[0] if k >= 0 else ""
            if len(re.findall(r"→|->", body)) < 2:
                probs.append(f"{name}: a two-level render needs a 'DETAIL PANELS:' paragraph — each opened module's rows "
                             "as chains (what the step acts on → the step, in words → what it produces), from content.md's "
                             "Detail panels; without it the panels can only repeat the overview larger")
    if len(prompts) >= 2:
        paras = [{" ".join(x.split()) for x in pr.split("\n\n") if x.strip()} for pr in prompts]
        shared = set.intersection(*paras) - set(styles)
        where = re.compile(r"\b(left|right|top|bottom|above|below|underneath|beside|next to|corner|far (?:left|right))\b", re.I)
        for para in sorted(shared):
            if para.startswith(("STYLE:", "LIMITS", "A method figure")):  # the limits name line shapes ("right-angle elbows"), not places
                continue
            bare = re.sub(r"\"[^\"]*\"|“[^”]*”", " ", para)  # a quoted label ("top-3 slices") is not a position
            bare = re.sub(r"\bright (?:before|after|away)\b|\b(?:is|are|was|were|be) left\b|\bleft (?:out|over|unchanged|untouched|as|to)\b|\btop[- ]?(?:\d|k\b|down)|\bbottom[- ]up\b|\babove all\b", " ", bare, flags=re.I)
            hits = sorted({m.group(0).lower() for m in where.finditer(bare)})
            if hits:
                probs.append(f"the content shared by every prompt places things ({', '.join(hits)}: “{para[:70]}…”) — "
                             "keep the shared content free of positions; only each COMPOSITION paragraph arranges")
    from . import must_show
    ms = must_show.of_run(Path(manifest).resolve().parent.parent)[0]
    if ms is not None:  # the form follows the paper: chosen by comparing three, not settled before any is drawn (2026-12-25)
        got = [it.get("form") for it in items if isinstance(it, dict)]
        if any(f not in must_show.FORMS for f in got):
            probs.append(f"give each render its `form`: one of {', '.join(must_show.FORMS)}")
        if len(set(got)) < len(got):
            probs.append(f"two renders take the same form ({', '.join(map(str, got))}) — three forms, or the pick compares nothing")
        untried = [f for f in must_show.forms(ms) if f not in got]
        if untried:
            probs.append(f"must_show.json asks for {', '.join(untried)}: whoever read only the paper would draw it so — try it")
    arr = Path(style).resolve().parent.parent / "arrangements.json" if style else None
    if arr is not None and arr.is_file():  # compositions taken from published arrangements: three different ones
        refs_ = [it.get("composition_ref") for it in items if isinstance(it, dict)]
        if any(not r for r in refs_):
            probs.append("name the published arrangement each composition follows (`composition_ref`: a card id from "
                         "refs/arrangements.json)")
        else:
            from .kb import load_kb
            cards = set(load_kb().cards) | {p.stem for p in (arr.parent / "cards").glob("*.json")}  # the scout's own cards too
            probs += [f"composition_ref '{r}' is no card of the knowledge base or of refs/cards — copy an id from refs/arrangements.json"
                      for r in refs_ if r not in cards]
        if all(refs_) and len(set(refs_)) < len(refs_):
            probs.append("two renders follow the same arrangement — give each a different composition_ref")
    if style:  # the renders follow the references point: content references shape composition A
        refs = Path(style).resolve().parent.parent / "refs.json"
        try:
            r = json.loads(refs.read_text(encoding="utf-8")) if refs.is_file() else None
        except ValueError:
            r = None
        if r is None or not (r.get("picked") or r.get("offline")):
            probs.append(f"{refs}: no picked content references yet — record the references point (② step 3) "
                         "before writing the render prompts")
    return probs


def compare(render, built, out_path) -> Path:
    """Render | rebuild | difference, at the render's width (the rebuild is scaled to it)."""
    from PIL import ImageChops, ImageDraw, ImageFilter

    r = _open_rgb(render)
    b = _open_rgb(built)
    b = b.resize((r.width, round(b.height * r.width / b.width)))
    h = max(r.height, b.height)
    rb = Image.new("RGB", (r.width, h), "white")
    rb.paste(b, (0, 0))
    rr = Image.new("RGB", (r.width, h), "white")
    rr.paste(r, (0, 0))
    diff = ImageChops.difference(rr.filter(ImageFilter.GaussianBlur(2)), rb.filter(ImageFilter.GaussianBlur(2)))
    diff = Image.eval(diff.convert("L"), lambda v: 255 - min(255, v * 3)).convert("RGB")
    sheet = Image.new("RGB", (r.width, 3 * h + 80), (230, 230, 230))
    d = ImageDraw.Draw(sheet)
    for i, (lab, im) in enumerate((("render", rr), ("rebuild (draw.io)", rb), ("difference", diff))):
        y = i * (h + 26) + 26
        d.text((8, y - 20), lab, fill="black")
        sheet.paste(im, (0, y))
    sheet.save(out_path)
    return Path(out_path)


def combine(top_scene, bottom_scene, out_dir, gap: float = 40.0, title: str | None = None) -> Path:
    """One scene from an accepted overview (top) and a detail row (bottom), so the result is one editable figure,
    one legend and one set of checks (user, 2026-12-15: "more detail" either redraws denser or adds a row of block
    internals under the overview).

    The renders are stacked: the bottom one is scaled to the top's width, and its coordinates, type sizes and line
    widths are scaled with it. A bottom id that the top already uses is renamed `<id>_d`. The scene keeps the
    rename in `facts.drawn_as` (the detail copy still draws its component), so the facts gate and the
    unstated-line check read both rows as one figure. The print width, type and family come from the top.
    """
    import copy

    def load(p):
        p = Path(p)
        try:
            sc = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            raise PaperFigError(f"cannot read the scene {p}: {e}") from e
        r = Path(sc["render"])
        r = r if r.is_absolute() else (p.parent / r)
        if not r.is_file():
            raise PaperFigError(f"render not found: {r}")
        for e in sc.get("elements", []):
            if e.get("src") and not Path(e["src"]).is_absolute():
                e["src"] = str((p.parent / e["src"]).resolve())
        sc.pop("built", None)
        return sc, Image.open(r).convert("RGB")

    def trim(sc, im, m=16.0):
        """Crop a render to what its scene draws (+ m px), shifting the scene with it: a render's own margins would
        otherwise become an empty band between the rows."""
        xs, ys = [], []
        for e in sc.get("elements", []):
            if "box" in e:
                x, y, w, h = e["box"]
                xs += [x, x + w]
                ys += [y, y + h]
        for e in sc.get("edges", []):
            for pt in [e.get("from"), e.get("to"), *e.get("via", [])]:
                if isinstance(pt, list):
                    xs.append(pt[0])
                    ys.append(pt[1])
        if not xs:
            return sc, im
        x0, y0 = max(0, int(min(xs) - m)), max(0, int(min(ys) - m))
        x1, y1 = min(im.width, int(max(xs) + m + 1)), min(im.height, int(max(ys) + m + 1))
        sh = lambda pt: [round(pt[0] - x0, 1), round(pt[1] - y0, 1)]  # noqa: E731
        for e in sc.get("elements", []):
            for key in ("box", "crop", "sample_at"):
                if key in e:
                    e[key] = [round(e[key][0] - x0, 1), round(e[key][1] - y0, 1), e[key][2], e[key][3]]
        for e in sc.get("edges", []):
            for end in ("from", "to"):
                if isinstance(e.get(end), list):
                    e[end] = sh(e[end])
            if e.get("via"):
                e["via"] = [sh(pt) for pt in e["via"]]
            if e.get("label_at"):
                e["label_at"] = sh(e["label_at"])
        return sc, im.crop((x0, y0, x1, y1))

    top, ti = trim(*load(top_scene))
    bot, bi = trim(*load(bottom_scene))
    W = ti.width
    k = W / bi.width
    off = ti.height + gap
    canvas = Image.new("RGB", (W, int(round(off + bi.height * k))), "white")
    canvas.paste(ti, (0, 0))
    canvas.paste(bi.resize((W, int(round(bi.height * k))), Image.LANCZOS), (0, int(round(off))))
    used = {e["id"] for e in top.get("elements", [])}
    rename = {}
    for e in bot.get("elements", []):
        if e["id"] in used:
            new = f"{e['id']}_d"
            while new in used:
                new += "d"
            rename[e["id"]] = new
            used.add(new)
        else:
            used.add(e["id"])
    rn = lambda x: rename.get(x, x) if isinstance(x, str) else x  # noqa: E731
    xy = lambda pt: [round(pt[0] * k, 1), round(pt[1] * k + off, 1)]  # noqa: E731
    els = []
    for e in copy.deepcopy(bot.get("elements", [])):
        e["id"] = rn(e["id"])
        if e.get("in"):
            e["in"] = rn(e["in"])
        if "joins" in e:
            e["joins"] = rn(e["joins"])
        if "box" in e:
            x, y, w, h = e["box"]
            e["box"] = [round(x * k, 1), round(y * k + off, 1), round(w * k, 1), round(h * k, 1)]
        if "region" in e:
            raise PaperFigError(f"bottom scene element '{e['id']}' uses a detected region; give it a box to combine")
        for key in ("crop", "sample_at"):
            if key in e:
                x, y, w, h = e[key]
                e[key] = [round(x * k, 1), round(y * k + off, 1), round(w * k, 1), round(h * k, 1)]
        for key in ("size", "band", "stroke_width", "depth", "offset", "indent"):
            if isinstance(e.get(key), (int, float)):
                e[key] = round(e[key] * k, 2)
        els.append(e)
    edges = []
    for e in copy.deepcopy(bot.get("edges", [])):
        for end in ("from", "to"):
            e[end] = xy(e[end]) if isinstance(e[end], list) else rn(e[end])
        if e.get("of"):
            e["of"] = [rn(x) for x in e["of"]]
        if e.get("via"):
            e["via"] = [xy(p) for p in e["via"]]
        if e.get("label_at"):
            e["label_at"] = xy(e["label_at"])
        for key in ("width", "size"):
            if isinstance(e.get(key), (int, float)):
                e[key] = round(e[key] * k, 2)
        edges.append(e)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    canvas.save(out / "render.png")
    sc = copy.deepcopy(top)
    sc["render"] = "render.png"
    sc["elements"] = list(sc.get("elements", [])) + els
    sc["edges"] = list(sc.get("edges", [])) + edges
    if with_ := [x["computed_with"] for x in (top, bot) if x.get("computed_with")]:
        sc["computed_with"] = "; ".join(dict.fromkeys(with_))
    decl = sc.setdefault("facts", {})
    bdecl = bot.get("facts") or {}
    decl["drawn_as"] = list(decl.get("drawn_as") or []) + [
        dict(m, into=[rn(x) for x in (m.get("into") if isinstance(m.get("into"), list) else [m.get("into")])])
        for m in bdecl.get("drawn_as") or []] + [{"ids": [old], "into": [old, new]} for old, new in rename.items()]
    decl["omitted"] = {**(bdecl.get("omitted") or {}), **(decl.get("omitted") or {})}
    decl["must_draw"] = sorted(set(decl.get("must_draw") or []) | set(bdecl.get("must_draw") or []))
    if title:
        sc["elements"].append({"id": "detail_title", "kind": "text", "box": [0, round(ti.height + 4, 1), W * 0.6, gap - 8],
                               "text": title, "role": "title", "align": "left", "snap": False})
    (out / "scene.json").write_text(json.dumps(sc, indent=1, ensure_ascii=False), encoding="utf-8")
    return out / "scene.json"


def bundle(scene_path, out_dir, inputs=()) -> Path:
    """The scene with every file it draws from, paths relative: it builds the same figure anywhere. ``inputs``: the
    facts, analyses and method text its checks read (those that exist are copied)."""
    import shutil
    scene_path, out = Path(scene_path), Path(out_dir)
    sc = json.loads(scene_path.read_text(encoding="utf-8"))
    sc.pop("built", None)
    out.mkdir(parents=True, exist_ok=True)
    names: dict = {}

    def keep(f: str) -> str:
        src = (scene_path.parent / f).resolve()
        if src not in names:
            name, n = src.name, 1
            while name in names.values():
                n += 1
                name = f"{src.stem}-{n}{src.suffix}"
            names[src] = name
            shutil.copyfile(src, out / name)
        return names[src]
    sc["render"] = keep(sc["render"])
    for e in sc["elements"]:
        if e.get("src"):
            e["src"] = keep(e["src"])
        if e.get("frames"):
            e["frames"] = [keep(f) for f in e["frames"]]
    for f in map(Path, inputs):
        if f.is_file():
            shutil.copyfile(f, out / f.name)
    (out / "scene.json").write_text(json.dumps(sc, indent=1, ensure_ascii=False), encoding="utf-8")
    return out / "scene.json"


def main(argv=None):
    import argparse

    ap = argparse.ArgumentParser(prog="paperfig rebuild")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("detect", help="number the render's enclosed regions (for a scene's \"region\": n)")
    d.add_argument("render")
    d.add_argument("--out", required=True, help="annotated PNG; the regions go beside it as JSON")
    pa = sub.add_parser("palette", help="an earlier figure's colours per element (for a family's STYLE paragraph)")
    pa.add_argument("drawio")
    hu = sub.add_parser("hues", help="N fills, each with an outline, that stay apart for colour-blind readers too (what `cvd-confusable` measures)")
    hu.add_argument("n", type=int)
    hu.add_argument("--keep", default="", help='colours the figure has already, comma-separated: "#f0a050,#dae8fc"')
    fl = sub.add_parser("flatten", help="composite renders onto white in place (originals kept as *.rgba.png)")
    fl.add_argument("renders", nargs="+")
    cb = sub.add_parser("combine", help="an accepted overview (top) and a detail row (bottom) as one scene")
    cb.add_argument("top")
    cb.add_argument("bottom")
    cb.add_argument("--out", required=True, help="folder for the combined scene.json and render.png")
    cb.add_argument("--gap", type=float, default=40.0)
    cb.add_argument("--title", help="a short title above the detail row (e.g. 'Inside the VN-In bridge')")
    tg = sub.add_parser("tag", help="a long or crossing line → a pair of matching tags beside its two ends (scene.json is changed)")
    tg.add_argument("scene")
    tg.add_argument("line", help="its id in the scene or the lint report")
    tg.add_argument("--name", help="what both tags read: what travels along the line (default: the line's label)")
    b = sub.add_parser("build", help="scene JSON → draw.io + PNG/PDF + compare sheet")
    b.add_argument("scene")
    b.add_argument("--out", required=True)
    b.add_argument("--name", default="fig")
    b.add_argument("--facts", help="RUN/facts.json: every fact drawn (a path of lines) or in the scene's facts.omitted")
    b.add_argument("--text", help="RUN/inputs/method.txt: illustration quotes are checked against it")
    b.add_argument("--analysis", help="RUN/analysis.draft.json: each drawn part's parameter state (`params`) is checked")
    b.add_argument("--formats", default="png,pdf")
    a = ap.parse_args(argv)
    if a.cmd == "palette":
        print("\n".join(palette(a.drawio)))
        return
    if a.cmd == "combine":
        print(combine(a.top, a.bottom, a.out, a.gap, a.title))
        return
    if a.cmd == "tag":
        from .tags import tag_line
        done = tag_line(a.scene, a.line, a.name)
        print(f"line {a.line} → tags {' and '.join(done['tags'])}; build again" + ("" if done["legend"] else
              " (a legend entry for the tag, `\"port\": true`, if the figure has a legend)"))
        return
    if a.cmd == "hues":
        from . import color
        keep = [f"#{x.strip().lstrip('#').lower()}" for x in a.keep.split(",") if x.strip()]
        got, least = color.separable(a.n, keep)
        print("\n".join(f"fill {f}  outline {o}" for f, o in got))
        print(f"smallest difference {least:.0f} (ΔE2000; below {TONE_DE:.0f} two of them read as one)"
              + ("" if least >= TONE_DE and len(got) == a.n else ": colour alone does not carry so many, or two kept ones are too close — add the outlines, a letter or a pattern"))
        return 0
    if a.cmd == "flatten":
        for f in a.renders:
            print(("flattened " if flatten(f) else "already flat ") + f + ": " + shape_note(f))
        return
    if a.cmd == "detect":
        regs = detect(a.render)
        annotate(a.render, regs, a.out)
        Path(a.out).with_suffix(".json").write_text(json.dumps(regs, indent=0))
        print(f"{len(regs)} regions → {a.out}")
    else:
        res = Rebuild(a.scene).build(a.out, a.name, formats=tuple(a.formats.split(",")), facts=a.facts, text=a.text,
                                        analysis=a.analysis)
        print(json.dumps(res, indent=1, ensure_ascii=False))
        print((Path(a.out) / f"{a.name}.lint.md").read_text(encoding="utf-8"))
        if not res["ok"]:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
