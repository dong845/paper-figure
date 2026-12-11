"""Rebuild a concept render as an editable draw.io figure.

The render (a Codex image of the whole figure) carries the composition and the look; this module carries the truth
and the editability. A scene file — written by the agent while looking at the render and the paper's facts — lists
every element with its place in render pixels and its text from the facts; the builder

  * snaps each box to the edges actually drawn in the render (the agent's estimate is only a start),
  * samples fill, stroke and band colours from the render's pixels (the palette is the render's, exactly),
  * crops pictures out of the render with their background made transparent (or embeds a real file),
  * writes native draw.io: header-band panels (containers), boxes, op circles, text, connectors attached to the
    elements they join — so a box dragged in draw.io keeps its lines,
  * exports PNG / PDF at print width and a side-by-side + difference sheet against the render.

Text never comes from the render: the image model misspells and invents; every string is in the scene.

Scene (JSON; coordinates in render pixels, [x, y, w, h]):
  {"render": "concept.png", "print_width_in": 7.16,
   "type": {"family": "Helvetica", "title_family": "Nunito", "title": 30, "label": 24, "small": 20},
   "elements": [ {"id", "kind": panel|lane|box|chip|op|picture|text, "box": [..] or "region": n, "in": parent id,
                  "crop": [..] (picture: its place in the render when it moves), "vertical" (text runs upward),
                  "text", "role": title|label|small, "bold", "align", "band": px (panel header), "fill"/"stroke"/
                  "color" overrides, "src": file (picture), "snap": false, "symbol" (op)}, ...],
   "edges": [ {"from": id or [x, y], "to": id or [x, y], "via": [[x, y], ...], "line": solid|dash|dashdot|dot,
               "color", "width", "arrow": end|both|none, "label", "label_at": [x, y]}, ...]}
"""
from __future__ import annotations

import base64
import html
import io
import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image

from .errors import PaperFigError
from .measure import measure

SNAP_PX = 12  # how far an estimated box side may move to meet a drawn edge
EDGE_T = 22  # colour step (max channel) that counts as a drawn edge
LINE_COLOR = "#374151"
TEXT_COLOR = "#1f2937"
DASH = {"solid": None, "dash": "8 5", "dashdot": "10 4 2 4", "dot": "2 4"}


# ---------------------------------------------------------------- render analysis

def _load(path) -> np.ndarray:
    return np.asarray(Image.open(path).convert("RGB")).astype(int)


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

    im = Image.open(render).convert("RGB")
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
            if 0 <= col < W:
                ring.append(a[ys, col])
        for row in (ya, yb):
            if 0 <= row < H:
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
    mime = "image/png" if str(path).lower().endswith(".png") else "image/jpeg"
    return f"data:{mime}," + base64.b64encode(raw).decode("ascii")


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


def _style(d: dict) -> str:
    return ";".join(f"{k}={v}" for k, v in d.items() if v is not None) + ";"


def _font_keys(fam: str, size: float, bold: bool, color: str) -> dict:
    from .styles import DISPLAY_FONTS, _font_source

    st = {"fontFamily": fam, "fontSize": f"{size:.2f}", "fontColor": color, "fontStyle": 1 if bold else 0}
    if fam in DISPLAY_FONTS:
        st["fontSource"] = _font_source(fam)
    return st


class Rebuild:
    def __init__(self, scene_path):
        self.path = Path(scene_path)
        self.s = json.loads(self.path.read_text())
        self.render = (self.path.parent / self.s["render"]).resolve()
        if not self.render.is_file():
            raise PaperFigError(f"render not found: {self.render}")
        self.img = Image.open(self.render).convert("RGB")
        self.a = np.asarray(self.img).astype(int)
        self.W, self.H = self.img.size
        self.t = {"family": "Helvetica", "title_family": "Helvetica", "title": 30, "label": 24, "small": 20}
        self.t.update(self.s.get("type", {}))  # before the elements: text boxes are measured with it
        self.notes: list[str] = []
        self.els: dict[str, El] = {}
        regions = None
        for e in self.s["elements"]:
            if e["id"] in self.els:
                raise PaperFigError(f"duplicate element id '{e['id']}'")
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
                    box = _snap(self.a, box)
            else:
                raise PaperFigError(f"'{e['id']}': give a box or a region")
            if e.get("kind") == "text" and e.get("text") and e.get("tight", True):
                role = e.get("role", "label")
                fam = self.t["title_family"] if role == "title" else self.t["family"]
                tw, th = measure(e["text"], float(e.get("size", self.t.get(role, self.t["label"]))),
                                 e.get("bold", role == "title"), fam)
                tw, th = tw + 4, th + 2
                if e.get("vertical"):
                    tw, th = th, tw
                al = e.get("align", "center")
                nx = box[0] if al == "left" else (box[0] + box[2] - tw if al == "right" else box[0] + (box[2] - tw) / 2)
                box = [nx, box[1] + (box[3] - th) / 2, tw, th]
            el = El(e["id"], e.get("kind", "box"), box, e, parent=e.get("in"))
            if el.kind in ("panel", "lane", "box", "chip", "op"):
                f, s = _colors(self.a, box)
                if el.kind == "lane":  # content covers a lane's middle: its tint is in the margin
                    f = self._margin_color(box, 0)
                el.fill, el.stroke = e.get("fill", f), e.get("stroke", s)
            self.els[el.id] = el
        for el in self.els.values():
            if el.parent:
                if el.parent not in self.els:
                    raise PaperFigError(f"'{el.id}' is in unknown '{el.parent}'")
                self.els[el.parent].children.append(el.id)
        for el in self.els.values():  # a container's middle is its content: its tint is in the margin
            if el.children and el.kind in ("box", "chip") and "fill" not in el.spec:
                el.fill = self._margin_color(el.box, 0)
        self.k = self.s.get("print_width_in", 7.16) * 72.0 / self.W  # pt per render px
        self.cells: list[str] = []
        self.min_pt: list[tuple[float, str]] = []

    # -- helpers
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
        sz = float(el_spec.get("size", self.t[role if role in self.t else "label"]))
        return sz

    def _text_html(self, text):
        from .markup import to_html
        return to_html(text)

    def _fit(self, el: El, text: str, size: float, bold: bool, fam: str, pad_x: float, pad_y: float) -> float:
        """The largest size ≤ the asked one at which the text fits the box; note any shrink."""
        if not text:
            return size
        w, h = el.box[2] - 2 * pad_x, el.box[3] - 2 * pad_y
        s = size
        while s > 6:
            tw, th = measure(text, s, bold, fam)
            if tw <= w + 0.5 and th <= h + 0.5:
                break
            s -= 0.5
        if s < size:
            self.notes.append(f"'{el.id}': text shrunk {size:.1f} → {s:.1f} px to fit")
        self.min_pt.append((s * self.k, el.id))
        return s

    def _margin_color(self, box, band) -> str:
        """A panel's body tint: the pixels 5-9 px inside its left, right and bottom borders (its content covers
        the middle)."""
        x, y, w, h = (int(round(v)) for v in box)
        a = self.a
        y0, y1 = y + int(band) + 10, y + h - 12
        strips = [a[y0:y1, x + 5:x + 9], a[y0:y1, x + w - 9:x + w - 5], a[y + h - 9:y + h - 5, x + 12:x + w - 12]]
        px = np.concatenate([s_.reshape(-1, 3) for s_ in strips if s_.size])
        return _hex(np.median(px, axis=0))

    # -- emitters
    def _panel(self, el: El):
        sp = el.spec
        band = float(sp.get("band", 0))
        fam = self.t["title_family"]
        size = self._size("title", sp)
        r = sp.get("radius", 14)
        if band:
            bx = [el.box[0], el.box[1], el.box[2], band]
            bf, _ = _colors(self.a, [bx[0] + 4, bx[1] + 3, bx[2] - 8, max(6, band - 6)])
            of = self._margin_color(el.box, band)
            st = {"swimlane": None, "rounded": 1, "arcSize": r, "absoluteArcSize": 1, "startSize": f"{band:.1f}",
                  "fillColor": sp.get("band_fill", bf), "swimlaneFillColor": sp.get("fill", of),
                  "strokeColor": el.stroke, "strokeWidth": sp.get("stroke_width", 1.6), "horizontal": 1,
                  "align": sp.get("align", "left"), "spacingLeft": sp.get("indent", 18), "verticalAlign": "middle",
                  "html": 1, "collapsible": 0, "container": 1, "swimlaneLine": 0, "shadow": 0}
            st["swimlane"] = None
            style = "swimlane;" + _style({k: v for k, v in st.items() if k != "swimlane"})
            self.min_pt.append((size * self.k, el.id))
        else:
            style = _style({"rounded": 1, "arcSize": r, "absoluteArcSize": 1, "fillColor": el.fill,
                            "strokeColor": el.stroke, "strokeWidth": sp.get("stroke_width", 1.4), "container": 1,
                            "html": 1, "align": "left", "verticalAlign": "top", "spacingLeft": 12, "spacingTop": 4})
        fk = _font_keys(fam, size, sp.get("bold", True), sp.get("color", TEXT_COLOR))
        self._cell(el.id, self._text_html(sp.get("text", "")), style + _style(fk), el)

    def _box(self, el: El):
        sp = el.spec
        role = sp.get("role", "label")
        fam = self.t["title_family"] if role == "title" else self.t["family"]
        bold = sp.get("bold", role == "title")
        vertical = sp.get("vertical", False)
        if vertical:  # fit against the swapped box: the text runs bottom-to-top
            el.box = [el.box[0], el.box[1], el.box[3], el.box[2]]
        size = self._fit(el, sp.get("text", ""), self._size(role, sp), bold, fam, 6 + sp.get("indent", 0) / 2, 3)
        if vertical:
            el.box = [el.box[0], el.box[1], el.box[3], el.box[2]]
        st = {"rounded": 1, "arcSize": sp.get("radius", 10), "absoluteArcSize": 1, "whiteSpace": "wrap", "html": 1,
              "fillColor": el.fill, "strokeColor": el.stroke, "strokeWidth": sp.get("stroke_width", 1.4),
              "align": sp.get("align", "center"), "verticalAlign": sp.get("valign", "middle"),
              "spacingLeft": sp.get("indent", 0)}
        if sp.get("dashed"):
            st["dashed"] = 1
        if vertical:
            st["horizontal"] = 0
        if el.children:
            st["container"] = 1
        st.update(_font_keys(fam, size, bold, sp.get("color", TEXT_COLOR)))
        self._cell(el.id, self._text_html(sp.get("text", "")), _style(st), el)

    def _op(self, el: El):
        sp = el.spec
        size = float(sp.get("size", self.t["label"]))
        st = {"ellipse": None, "whiteSpace": "wrap", "html": 1, "fillColor": sp.get("fill", "#ffffff"),
              "strokeColor": sp.get("stroke", LINE_COLOR), "strokeWidth": sp.get("stroke_width", 1.6),
              "aspect": "fixed"}
        st.update(_font_keys(self.t["family"], size, True, sp.get("color", TEXT_COLOR)))
        self.min_pt.append((size * self.k, el.id))
        self._cell(el.id, sp.get("symbol", "+"), "ellipse;" + _style({k: v for k, v in st.items() if k != "ellipse"}), el)

    def _picture(self, el: El, assets: Path):
        sp = el.spec
        if sp.get("src"):
            p = (self.path.parent / sp["src"]).resolve()
            if not p.is_file():
                raise PaperFigError(f"'{el.id}': picture file not found: {p}")
        else:
            src = sp.get("crop", el.box)  # where the picture is in the render; "box" is where it goes
            p = _crop(self.img, src, assets / f"{el.id}.png", clear_bg=sp.get("clear_bg", True))
        st = {"shape": "image", "imageAspect": 0, "image": _data_uri(p), "html": 1}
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
        self._cell(el.id, self._text_html(sp.get("text", "")), "text;" + _style({k: v for k, v in st.items() if k != "text"}), el)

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
        if x <= ox <= x + w:
            py = y if oy < y else y + h
            return el.id, (ox, py), ((ox - x) / w, 0 if oy < y else 1)
        if y <= oy <= y + h:
            px = x if ox < x else x + w
            return el.id, (px, oy), (0 if ox < x else 1, (oy - y) / h)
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

    def _edge(self, i, e):
        via = [tuple(map(float, p)) for p in e.get("via", [])]
        first = via[0] if via else self._center(e["to"])
        last = via[-1] if via else self._center(e["from"])
        sid, sp, sc = self._attach(e["from"], first)
        tid, tp, tc = self._attach(e["to"], last)
        if not via:  # a straight run when the two ends share a span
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
            if abs(p[0] - q[0]) < 10:
                p = (q[0], p[1])
            elif abs(p[1] - q[1]) < 10:
                p = (p[0], q[1])
            fixed.append(p)
        # the end point is on the target: pull the last via onto its axis instead
        if len(fixed) >= 3:
            a2, b2 = fixed[-2], tp
            if abs(a2[0] - b2[0]) < 10:
                fixed[-2] = (b2[0], a2[1])
            elif abs(a2[1] - b2[1]) < 10:
                fixed[-2] = (a2[0], b2[1])
        inner = fixed[1:-1]
        line = e.get("line", "solid")
        col = e.get("color", LINE_COLOR)
        st = {"edgeStyle": "none", "rounded": 1, "html": 1, "strokeColor": col, "strokeWidth": e.get("width", 1.8),
              "endArrow": "block" if e.get("arrow", "end") in ("end", "both") else "none",
              "startArrow": "block" if e.get("arrow") == "both" else "none", "endFill": 1, "startFill": 1,
              "endSize": e.get("head", 7), "startSize": e.get("head", 7), "jettySize": "auto",
              "jumpStyle": "arc", "jumpSize": 10}
        if DASH.get(line):
            st["dashed"] = 1
            st["dashPattern"] = DASH[line]
        if sc:
            st.update(exitX=f"{sc[0]:.4f}", exitY=f"{sc[1]:.4f}", exitDx=0, exitDy=0, exitPerimeter=0)
        if tc:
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
            lx, ly = e.get("label_at", ((sp[0] + tp[0]) / 2, (sp[1] + tp[1]) / 2 - 14))
            size = float(e.get("size", self.t["small"] if e.get("role") == "small" else self.t["label"]))
            tw, th = measure(e["label"], size, False, self.t["family"])
            self.min_pt.append((size * self.k, cid))
            fk = _font_keys(self.t["family"], size, e.get("bold", False), e.get("label_color", TEXT_COLOR))
            st2 = {"html": 1, "align": "center", "verticalAlign": "middle", "strokeColor": "none",
                   "fillColor": e.get("label_fill", "none")}
            st2.update(fk)
            self._cell(cid + "-label", self._text_html(e["label"]), "text;" + _style(st2),
                       geo=(lx - tw / 2 - 3, ly - th / 2 - 1, tw + 6, th + 2))

    def build(self, out_dir, name="fig", formats=("png", "pdf")) -> dict:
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
            {"panel": self._panel, "lane": self._box, "box": self._box, "chip": self._box, "op": self._op,
             "text": self._text}.get(el.kind, lambda x: self._picture(x, assets))(el)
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
        from .export import export
        from .pipeline import scale_pdf_to_width
        if "png" in formats:
            png = export(dio, "png", out / f"{name}.png", scale=2, border=8)
            res["png"] = str(png)
            ov = export(anchored, "png", out / f".{name}.anchored.png", width_px=self.W, border=0)
            res["compare"] = str(compare(self.render, ov, out / f"{name}.compare.png"))
        if "pdf" in formats:
            pdf = export(dio, "pdf", out / f"{name}.pdf", border=4)
            scale_pdf_to_width(pdf, self.s.get("print_width_in", 7.16) * 72.0)
            res["pdf"] = str(pdf)
        if self.min_pt:
            pt, who = min(self.min_pt)
            res["min_text_pt"] = round(pt, 2)
            res["min_text_at"] = who
        return res


def compare(render, built, out_path) -> Path:
    """Render | rebuild | difference, at the render's width (the rebuild is scaled to it)."""
    from PIL import ImageChops, ImageDraw, ImageFilter

    r = Image.open(render).convert("RGB")
    b = Image.open(built).convert("RGB")
    bg = Image.new("RGB", b.size, "white")
    b = Image.alpha_composite(Image.new("RGBA", b.size, "white"), Image.open(built).convert("RGBA")).convert("RGB")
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


def main(argv=None):
    import argparse

    ap = argparse.ArgumentParser(prog="paperfig rebuild")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("detect", help="number the render's enclosed regions (for a scene's \"region\": n)")
    d.add_argument("render")
    d.add_argument("--out", required=True, help="annotated PNG; the regions go beside it as JSON")
    b = sub.add_parser("build", help="scene JSON → draw.io + PNG/PDF + compare sheet")
    b.add_argument("scene")
    b.add_argument("--out", required=True)
    b.add_argument("--name", default="fig")
    a = ap.parse_args(argv)
    if a.cmd == "detect":
        regs = detect(a.render)
        annotate(a.render, regs, a.out)
        Path(a.out).with_suffix(".json").write_text(json.dumps(regs, indent=0))
        print(f"{len(regs)} regions → {a.out}")
    else:
        res = Rebuild(a.scene).build(a.out, a.name)
        print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
