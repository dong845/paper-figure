"""Mechanical lint (spec §4 ⑥, layer 1). Reads the emitted .drawio and the exported
PNG — the real artifacts — and reports findings. Thresholds without a published
source are marked provisional and must be calibrated in phase 1 (spec §6.1)."""
from __future__ import annotations

import json
import math
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import color
from .blueprint import Blueprint, name_shown, plain_text
from .drawio import Cell, parse_cells
from .geometry import Box, segment_crosses_interior
from .markup import SMALL_SCALE
from .measure import SCRIPT_SCALE, measure
from .styles import Recipe

MIN_FONT_PT = 7.0  # \scriptsize of the 10pt templates (NeurIPS/ICML/ICLR/CVPR kits); heuristic, see kb/formats.json
MIN_FONT_HARD_PT = 6.0  # heuristic hard floor: below this is an error, between this and MIN_FONT_PT a warning
# a full-width overview carries a whole method; dense published ones print at 5.5-6 pt (VERA, arXiv 2611.22815, Fig. 2,
# measured from its crop) — the user (2026-11-24) set the hard floor for them to 5.5 pt; 7 pt stays the warning line
MIN_FONT_HARD_OVERVIEW_PT = 5.5


def hard_floor(figure, print_width_in: float) -> float:
    full = print_width_in >= 6.0  # a text-width figure (two-column templates: ~6.75-7 in)
    return MIN_FONT_HARD_OVERVIEW_PT if getattr(figure, "type", "") == "overview" and full else MIN_FONT_HARD_PT
EXPORT_BORDER = 12
GAP_CV_MAX = 0.25  # provisional
DENSITY_RANGE = (0.15, 0.60)  # provisional
TONE_DE_MIN = 10.0  # provisional
JOG_MIN = 8.0  # provisional: inner segments shorter than this read as kinks
LABEL_SPACING = 2.0  # drawio default label spacing
CHECKS = frozenset({
    "pdf-fallback-font",
    "matrix-pairing-unnamed",
    "formula-in-block",
    "near-aligned",
    "panel-sparse",
    "hole",
    "key-long",
    "title-long",
    "matrix-unkeyed",
    "ring-hue-reused",
    "through-offset",
    "page-overflow",
    "page-share",
    "asset-pending",
    "badge-overlaps-text",
    "bracket-coverage",
    "bracket-spans-uncovered",
    "callout-crosses-node",
    "callout-crosses-title",
    "step-sequence",
    "callout-missing",
    "child-outside-parent",
    "coverage-extra",
    "coverage-missing",
    "density",
    "edge-crossings",
    "edge-diagonal",
    "edge-head-run",
    "edge-heads-crowded",
    "edge-hugs-border",
    "edge-jog",
    "edge-kind-color-only",
    "edge-label-overlap",
    "edge-overlap",
    "edge-parallel",
    "edge-short",
    "edge-through-annotation",
    "edge-through-label",
    "edge-through-legend",
    "edge-through-node",
    "edge-through-title",
    "gap-uneven",
    "gray-confusable",
    "min-font",
    "max-font",
    "overlap",
    "png-mismatch",
    "png-margin",
    "proposed-name-missing",
    "text-contrast",
    "text-overflow",
    "tone-confusable",
})  # every finding id this module can emit (kept in sync by tests/test_kb.py)
SCRIPT_SCALE_RENDER = SCRIPT_SCALE
PNG_SLACK_PX = 30  # drawio export bounds exceed the predicted bbox by up to ~14px (shadows, strokes, edge bounds)
EDGE_BOUNDS_PAD = 11.0  # measured 2026-11-12 (draw.io 30.3.14): export bounds extend ~11px around edge paths


@dataclass
class Finding:
    code: str
    severity: str  # error | warn | info
    ids: list[str]
    message: str
    provisional: bool = False


@dataclass
class Report:
    findings: list[Finding] = field(default_factory=list)
    stats: dict = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not any(f.severity == "error" for f in self.findings)

    def add(self, code, severity, ids, message, provisional=False):
        self.findings.append(Finding(code, severity, list(ids), message, provisional))

    def counts(self) -> dict:
        c = {"error": 0, "warn": 0, "info": 0}
        for f in self.findings:
            c[f.severity] += 1
        return c

    def to_json(self) -> str:
        return json.dumps({"ok": self.ok, "counts": self.counts(), "stats": self.stats,
                           "findings": [asdict(f) for f in self.findings]}, indent=2, ensure_ascii=False)

    def to_summary(self, width: int = 220) -> str:
        """What a build prints: the verdict, the smallest printed text, and one line per error and warning. The
        stats table and the info findings stay in the lint file — printing them too put the whole report into the
        run's context on every build, beside the copy SKILL.md ⑦ reads from the file."""
        c = self.counts()
        head = f"lint {'PASS' if self.ok else 'FAIL'}: errors {c['error']} · warnings {c['warn']} · info {c['info']}"
        if self.stats.get("smallest_text_pt") is not None:
            head += f" · smallest text {self.stats['smallest_text_pt']} pt"
        lines = [head]
        for f in self.findings:
            if f.severity in ("error", "warn"):
                ids = f" [{', '.join(f.ids[:4])}{', …' if len(f.ids) > 4 else ''}]" if f.ids else ""
                msg = f"{f.severity:5s} {f.code}{ids}: {f.message}"
                lines.append(msg if len(msg) <= width else msg[:width - 1] + "…")
        return "\n".join(lines)

    def to_markdown(self) -> str:
        c = self.counts()
        lines = [f"# Lint report — {'PASS' if self.ok else 'FAIL'}", "",
                 f"errors: {c['error']} · warnings: {c['warn']} · info: {c['info']}", ""]
        if self.stats:
            lines += ["| stat | value |", "|---|---|"] + [f"| {k} | {v} |" for k, v in self.stats.items()] + [""]
        for sev in ("error", "warn", "info"):
            items = [f for f in self.findings if f.severity == sev]
            if items:
                lines.append(f"## {sev}")
                for f in items:
                    prov = " *(provisional threshold)*" if f.provisional else ""
                    ids = f" `{', '.join(f.ids)}`" if f.ids else ""
                    lines.append(f"- **{f.code}**{ids}: {f.message}{prov}")
                lines.append("")
        return "\n".join(lines)


def _bold(cell: Cell) -> bool:
    try:
        return int(cell.style.get("fontStyle", "0")) & 1 == 1
    except ValueError:
        return False


def _font(cell: Cell, recipe: Recipe) -> float:
    try:
        return float(cell.style.get("fontSize", recipe["typography"]["size"]))
    except ValueError:
        return float(recipe["typography"]["size"])


def _outside_label(cell: Cell) -> bool:
    """The cell's text is drawn outside its shape: below it, or beside it."""
    return cell.style.get("verticalLabelPosition") in ("bottom", "top") or (
        cell.style.get("labelPosition") in ("right", "left") and cell.style.get("verticalLabelPosition") == "middle")


def _label_box(cell: Cell, recipe: Recipe) -> Box | None:
    """Where drawio draws an outside label: below the shape (verticalLabelPosition=bottom) or beside it
    (labelPosition right/left with verticalLabelPosition=middle — layout label_side)."""
    if not plain_text(cell.value):
        return None
    side = cell.style.get("labelPosition")
    if side in ("right", "left") and cell.style.get("verticalLabelPosition") == "middle":
        tw, th = measure(cell.value, _font(cell, recipe), _bold(cell), _fam(cell, recipe))
        b = cell.box
        try:
            sp = float(cell.style.get("spacingLeft" if side == "right" else "spacingRight", 0))
        except ValueError:
            sp = 0.0
        x = b.right + sp if side == "right" else b.x - sp - tw
        return Box(x, b.cy - th / 2, tw, th)
    if cell.style.get("verticalLabelPosition") == "top":
        tw, th = measure(cell.value, _font(cell, recipe), _bold(cell), _fam(cell, recipe))
        b = cell.box
        try:
            sp = float(cell.style.get("spacingBottom", LABEL_SPACING))
        except ValueError:
            sp = LABEL_SPACING
        return Box(b.cx - tw / 2, b.y - sp - th, tw, th)
    if cell.style.get("verticalLabelPosition") != "bottom":
        return None
    tw, th = measure(cell.value, _font(cell, recipe), _bold(cell), _fam(cell, recipe))
    b = cell.box
    try:
        dx = float(cell.style.get("pflabeldx", 0))  # a name the layout moved along the bottom (pair-matrix)
    except ValueError:
        dx = 0.0
    return Box(b.cx + dx - tw / 2, b.bottom + LABEL_SPACING, tw, th)


def _polyline(cell: Cell, cells: dict[str, Cell]) -> list[tuple[float, float]]:
    pts = []
    for key, term in (("exit", cell.source), ("entry", cell.target)):
        tb = cells[term].box if term in cells and cells[term].box else None
        if tb is None:
            pts.append(None)
            continue
        if f"{key}X" in cell.style:
            from .shapes import from_constraint
            fx, fy = from_constraint(cells[term].style, float(cell.style[f"{key}X"]), float(cell.style[f"{key}Y"]))
            x = tb.x + fx * tb.w + float(cell.style.get(f"{key}Dx", 0))
            y = tb.y + fy * tb.h + float(cell.style.get(f"{key}Dy", 0))
        else:
            x, y = tb.cx, tb.cy
        pts.append((x, y))
    if pts[0] is None or pts[1] is None:
        return []
    return [pts[0]] + list(cell.points) + [pts[1]]


from .geometry import END_RUN as HEAD_RUN, PARALLEL_HEADS  # noqa: E402 — one copy (geometry): straight line
# before a head (drawn head + shaft), and lines closer than this many arrowheads read as one thick line


def _line_reading(rep, bp, cells, polys, recipe, fam):
    """The user's reading checks for lines (2026-11-14, round 2): every arrowhead has a straight run behind it (not
    just a head, not a head butting its label); no two lines run side by side or on top of each other (they read as
    one thick line); no text is struck — by another edge, out of a name below a shape, or by a frame border."""
    eby = {e.id: e for e in bp.edges}
    texts = []  # (box, owner edge id or None, what)
    for k, c in cells.items():
        if k.startswith("pfdeco-stub-") and k.endswith("-label") and c.vertex and c.box is not None:
            texts.append((c.box, None, f"the stub label of '{k[12:-6]}'"))  # drawn after routing (DreamerV3 run)
            continue
        if not k.startswith("pf-") or not c.vertex or c.box is None:
            continue
        lb = _label_box(c, recipe)
        if lb is not None:
            texts.append((lb, None, f"the name of '{k[3:]}'"))
    for eid, poly in polys.items():
        c = cells.get(f"pf-{eid}")
        if c is None or not poly or not plain_text(c.value):
            continue
        mx, my = _label_point(c, poly)
        tw, th = measure(c.value, _font(c, recipe), _bold(c), _fam(c, recipe))
        texts.append((Box(mx - tw / 2, my - th / 2, tw, th), eid, f"the label of {eid}"))
        beside = any(abs(v) > 1e-6 for v in (getattr(c, "label_off", None) or (0.0, 0.0)))
        if c.style.get("endArrow", "none") != "none" and len(poly) >= 2 and not beside:  # beside: line shows whole
            head = _num_style(c.style.get("endSize"), 6.0)
            lens = [math.dist(a, b) for a, b in zip(poly, poly[1:])]
            along = tw if abs(poly[-2][1] - poly[-1][1]) < 0.5 else th  # (measured with its no-break spaces)
            after = sum(lens) * (1 - (max(-1.0, min(1.0, c.label_x)) + 1) / 2) - along / 2
            if after < HEAD_RUN * head - 0.5:
                rep.add("edge-head-run", "warn", [eid], f"edge {eid}: {after:.0f}px of line between its label and its "
                        f"arrowhead ({head:.0f}px) — the head butts the text; move the label or give the gap room")
    frames = [c.box for k, c in cells.items() if k.startswith("pf-") and c.vertex and c.box is not None
              and c.style.get("container") == "1" and c.style.get("strokeColor", "none") != "none"]
    for eid, poly in polys.items():
        c = cells.get(f"pf-{eid}")
        if c is None or len(poly) < 2:
            continue
        head = _num_style(c.style.get("endSize"), 6.0)
        need = HEAD_RUN * head
        for key, (a, b) in (("endArrow", (poly[-2], poly[-1])), ("startArrow", (poly[1], poly[0]))):
            if c.style.get(key, "none") != "none" and math.dist(a, b) < need - 0.5:
                rep.add("edge-head-run", "warn", [eid], f"edge {eid}: only {math.dist(a, b):.0f}px of straight line "
                        f"into its arrowhead ({head:.0f}px) — a connection shows a short straight run, not just a head")
        e = eby.get(eid)
        for tb, owner, what in texts:
            if owner == eid:
                continue
            if any(segment_crosses_interior(a, b, tb, eps=1.0) for a, b in zip(poly, poly[1:])):
                rep.add("edge-through-label", "error", [eid], f"edge {eid} runs through {what}")
        for term, pt in ((e.src if e else None, poly[0]), (e.dst if e else None, poly[-1])):
            tc = cells.get(f"pf-{term}") if term else None
            lb = _label_box(tc, recipe) if tc is not None and tc.box is not None else None
            if lb is not None and lb.y >= tc.box.bottom - 0.5 and pt[1] > tc.box.bottom + 1 and lb.x - 1 < pt[0] < lb.right + 1:
                # (a name above the shape is not under a bottom line — GraphSAINT blind run: false error on a bundle)
                rep.add("edge-through-label", "error", [eid, term], f"edge {eid} grows out of the name below '{term}'")
    for tb, owner, what in texts:
        if owner is None:
            continue
        for fb in frames:
            sides = [((fb.x, fb.y), (fb.right, fb.y)), ((fb.x, fb.bottom), (fb.right, fb.bottom)),
                     ((fb.x, fb.y), (fb.x, fb.bottom)), ((fb.right, fb.y), (fb.right, fb.bottom))]
            if any(segment_crosses_interior(a, b, tb, eps=1.0) for a, b in sides):
                rep.add("edge-through-label", "error", [owner], f"a frame border runs through {what}")
                break
    tips = []  # arrowheads of different edges arriving almost together read as one smudge (GraphSAGE blind run)
    for eid, poly in polys.items():
        c = cells.get(f"pf-{eid}")
        if c is None or len(poly) < 2:
            continue
        h = _num_style(c.style.get("endSize"), 6.0)
        if c.style.get("endArrow", "none") != "none":
            tips.append((eid, poly[-1], h))
        if c.style.get("startArrow", "none") != "none":
            tips.append((eid, poly[0], h))
    for i, (ea, pa, ha) in enumerate(tips):
        for eb, pb, hb in tips[i + 1:]:
            d = math.dist(pa, pb)
            if ea != eb and 0.5 <= d < 1.6 * max(ha, hb):
                rep.add("edge-heads-crowded", "warn", [ea, eb], f"the arrowheads of {ea} and {eb} arrive {d:.0f}px "
                        "apart — they read as one; give them separate sides or more room")
    items = list(polys.items())
    for i, (ea, pa) in enumerate(items):
        ca = cells.get(f"pf-{ea}")
        head = _num_style(ca.style.get("endSize"), 6.0) if ca is not None else 6.0
        for eb, pb in items[i + 1:]:
            run = 0.0
            for a, b in zip(pa, pa[1:]):
                for c2, d in zip(pb, pb[1:]):
                    if abs(a[1] - b[1]) < 0.5 and abs(c2[1] - d[1]) < 0.5 and abs(a[1] - c2[1]) < PARALLEL_HEADS * head:
                        run += max(0.0, min(max(a[0], b[0]), max(c2[0], d[0])) - max(min(a[0], b[0]), min(c2[0], d[0])))
                    elif abs(a[0] - b[0]) < 0.5 and abs(c2[0] - d[0]) < 0.5 and abs(a[0] - c2[0]) < PARALLEL_HEADS * head:
                        run += max(0.0, min(max(a[1], b[1]), max(c2[1], d[1])) - max(min(a[1], b[1]), min(c2[1], d[1])))
            if run > 2 * head:
                rep.add("edge-parallel", "warn", [ea, eb], f"edges {ea} and {eb} run side by side (or on top of each "
                        f"other) for {run:.0f}px — they read as one thick line; give them separate ports or channels")


def _label_point(cell, poly):
    """Where drawio draws the edge label: fraction (x+1)/2 of the path length, plus its offset (beside the line)."""
    x, y = _point_at(poly, (max(-1.0, min(1.0, cell.label_x)) + 1) / 2)
    dx, dy = getattr(cell, "label_off", (0.0, 0.0)) or (0.0, 0.0)
    return x + dx, y + dy


def _point_at(poly, frac):
    lens = [math.dist(a, b) for a, b in zip(poly, poly[1:])]
    half, acc = sum(lens) * frac, 0.0
    for (a, b), L in zip(zip(poly, poly[1:]), lens):
        if acc + L >= half and L > 0:
            t = (half - acc) / L
            return a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
        acc += L
    return poly[0]


def _bg_for(cell: Cell, cells: dict[str, Cell]) -> str:
    c = cell
    while c is not None:
        f = c.style.get("fillColor")
        if f and f not in ("none",) and f.startswith("#"):
            return f
        c = cells.get(c.parent) if c.parent not in (None, "0", "1") else None
    return "#ffffff"


HUG_PX = 3.0  # provisional


def _hugging(poly, e, bp, foot):
    """id of a box/frame (not an endpoint) that a segment runs alongside within HUG_PX for >10px."""
    for a, b in zip(poly, poly[1:]):
        vert = abs(a[0] - b[0]) < 0.5
        if not vert and abs(a[1] - b[1]) > 0.5:
            continue
        coord = a[0] if vert else a[1]
        lo, hi = sorted((a[1], b[1]) if vert else (a[0], b[0]))
        for el_id, fb in foot.items():
            el = bp.index[el_id]
            if el_id in (e.src, e.dst) or (el.is_group and el.frame == "none") or el is bp.root:
                continue
            sides = (fb.x, fb.right) if vert else (fb.y, fb.bottom)
            span = (fb.y, fb.bottom) if vert else (fb.x, fb.right)
            if any(abs(coord - sd) < HUG_PX for sd in sides) and min(hi, span[1]) - max(lo, span[0]) > 10:
                return el_id
    return None


def figure_bbox(cells: dict[str, Cell], recipe: Recipe) -> Box:
    """What drawio exports: top-level vertices, below-shape labels and edge polylines."""
    def invisible(c):  # a frameless container: draw.io's export bounds skip its empty padding
        return (c.style.get("container") == "1" and c.style.get("fillColor", "none") == "none"
                and c.style.get("strokeColor") == "none" and not plain_text(c.value))

    def top(c):
        while c.parent not in (None, "0", "1") and c.parent in cells:
            p = cells[c.parent]
            if not invisible(p):
                return False
            c = p
        return c.parent == "1"

    boxes = [c.box for c in cells.values() if c.vertex and c.box is not None and top(c) and not invisible(c)]
    for c in cells.values():
        if c.vertex and c.box is not None:
            lb = _label_box(c, recipe)
            if lb:
                boxes.append(lb)
        if c.edge and c.source and c.target:
            poly = _polyline(c, cells)
            if poly:
                xs, ys = [p[0] for p in poly], [p[1] for p in poly]
                boxes.append(Box(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)).inflate(EDGE_BOUNDS_PAD))
    if not boxes:
        return Box(0, 0, 1, 1)
    bb = boxes[0]
    for b in boxes[1:]:
        bb = bb.union(b)
    return bb


PNG_MARGIN_MAX = 48  # px at print width; a delivered figure's blank margins run 9–31 px (corpus of 21 runs)
PNG_MARGIN_UNITS = 20  # ...and beyond the export border, in diagram units (a tiny figure printed large has big px)


def _pattern_class(dash: str) -> str:
    """What a print shows of a dash pattern: solid, dashed, dotted or dash-dot (dash lengths are not a meaning)."""
    n = [float(x) for x in str(dash or "").split() if x.replace(".", "", 1).isdigit()]
    if not n:
        return "solid"
    return "dash-dot" if len(n) >= 4 else ("dotted" if n[0] <= 2.5 else "dashed")


def check_pdf_fonts(pdf_path, rep) -> None:
    """Type 3 fonts in the exported PDF: a system fallback for a character the figure font lacks (arrows such as
    ↓ → in a label, or symbols). ICML accepts Type-1 fonts only ("Other fonts (like Type-3) might come from
    graphics files imported into the document", ICML 2025/2026 kit); TeX math renders as paths and is safe."""
    import shutil
    import subprocess
    exe = shutil.which("pdffonts")
    if not exe:
        rep.stats["pdf_fonts"] = "not checked (pdffonts missing: install poppler)"
        return
    r = subprocess.run([exe, str(pdf_path)], capture_output=True, text=True, timeout=60)
    rows = [ln.split() for ln in r.stdout.splitlines()[2:] if ln.strip()]
    t3 = sorted({row[0].split("+", 1)[-1] for row in rows if "Type" in row and row[row.index("Type") + 1:row.index("Type") + 2] == ["3"]})
    rep.stats["pdf_fonts"] = sorted({row[0].split("+", 1)[-1] for row in rows})
    if t3:
        rep.add("pdf-fallback-font", "warn", [], f"the PDF embeds Type 3 font(s) {', '.join(t3)} — a fallback for "
                "characters the figure font lacks (often arrows or symbols typed into labels). ICML accepts Type-1 "
                "fonts only: write such symbols as TeX ($\\downarrow$, $\\rightarrow$), which renders as paths")


def png_margins(png_path) -> tuple[int, int, int, int]:
    """Blank (near-white) margins of an exported PNG: left, top, right, bottom in px."""
    from PIL import Image, ImageOps

    with Image.open(png_path) as im:
        g = im.convert("L")
        W, H = g.size
        bb = ImageOps.invert(g.point(lambda v: 255 if v >= 245 else v)).getbbox()
    if bb is None:
        return (W, H, W, H)
    return (bb[0], bb[1], W - bb[2], H - bb[3])


def pt_per_px(bbox: Box, print_width_in: float) -> float:
    # drawio's --border is in OUTPUT pixels: the diagram fills (print px - 2*border) of the image width
    return (print_width_in - 2 * EXPORT_BORDER / 300.0) * 72.0 / max(1.0, bbox.w)


def _legend_hits(el, footprint: Box, legend: Box, title_h: float) -> bool:
    """A legend may sit in a frameless group's empty space; only visible things (leaves, framed groups, any title)
    count as an overlap."""
    if el.is_group and el.frame == "none":
        return bool(el.title) and Box(footprint.x, footprint.y, footprint.w, title_h).intersects(legend, eps=0.5)
    return footprint.intersects(legend, eps=0.5)


EDGE_SHORT_HEADS = 2.2  # an arrow shorter than this many arrowhead lengths shows no shaft


def _num_style(v, default: float) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def text_floor(venue) -> float:
    """The smallest printed text a venue accepts: its own stated minimum (kb/formats.json figure_text_pt), else
    the 7 pt template heuristic. One floor for the fit, the split advice and the lint (Nature states 5 pt)."""
    rng = _venue_text_range(venue or "")
    return float(rng["min"]) if rng and rng.get("min") else MIN_FONT_PT


def largest_text(cells: dict, recipe, scale: float):
    """Largest printed text, operator glyphs left out: ⊕ ⊗ ⊙ are drawn as text cells sized to their ring
    (2x the body), so they set the maximum though they are symbols, not text (Nature max-font, review 2026-11-16)."""
    return max(((_font(c, recipe) * scale, cid) for cid, c in cells.items()
                if plain_text(c.value) and c.style.get("pfop") != "1"), default=None)


def _venue_text_range(venue: str) -> dict | None:
    """A venue's own printed text range (kb/formats.json `figure_text_pt`: min / max), when it states one."""
    try:
        import json as _json
        v = _json.loads((Path(__file__).resolve().parent.parent / "kb" / "formats.json").read_text(encoding="utf-8"))
        return (v.get("venues", {}).get(str(venue).lower(), {}) or {}).get("figure_text_pt")
    except (OSError, ValueError):
        return None


# Page height. kb/formats.json records no text heights yet; common Letter / A4 templates have a text block of about
# 9 in or more, so these are engineering thresholds, not venue facts. A figure over PAGE_MAX_IN fits no page;
# over PAGE_SHARE_IN it takes most of one (the author's two-stream figure that set this: ~4.8 in at 6.875 in wide).
PAGE_MAX_IN = 8.5
PAGE_SHARE_IN = 6.0


def page_height_findings(print_height_in: float, venue: str = "") -> list[tuple[str, str, str]]:
    """(code, severity, message) for a figure's printed height (user 2026-11-15: size is not the limit — but the
    page is; grow by rearranging, never by an unprintable tower)."""
    h = float(print_height_in)
    tip = ("rearrange before cutting detail: matrices in a row under a horizontal text-encoder bar (CLIP's and the "
           "author's form), parallel units side by side, or split into an overview and a module figure "
           "(`paperfig split`) — references/layout.md § 0")
    if h > PAGE_MAX_IN:
        return [("page-overflow", "error", f"the figure prints {h:.1f} in tall — taller than any page's text block "
                 f"(~{PAGE_MAX_IN} in) at {venue or 'this'} width; {tip}")]
    if h > PAGE_SHARE_IN:
        return [("page-share", "warn", f"the figure prints {h:.1f} in tall — most of a page; {tip}")]
    return []


def smallest_text(cells: dict[str, Cell], recipe: Recipe, scale: float):
    """Smallest printed base text size. Sub/superscript runs are typeset at SCRIPT_SCALE of their label on purpose
    (as in the body text, where a 10 pt line carries 7 pt subscripts), so a label is judged by its base size."""
    smallest = None
    for cid, c in cells.items():
        if c.style.get("pfglyphfont"):  # text drawn inside a glyph (a matrix's z_1 / t_1 headers)
            pt = float(c.style["pfglyphfont"]) * scale
            if smallest is None or pt < smallest[0]:
                smallest = (pt, cid)
        if not plain_text(c.value):
            continue
        pt = _font(c, recipe) * scale * (SMALL_SCALE if "font-size:80%" in (c.value or "").replace(" ", "") else 1.0)
        if smallest is None or pt < smallest[0]:  # <small> secondary text prints smaller: it is held to the floor too
            smallest = (pt, cid)
    return smallest


def _merge_own_labels(cells: dict) -> None:
    """A formula below a shape is drawn in its own text cell ('<id>--label'); judge it as the shape's label."""
    for cid, c in list(cells.items()):
        if cid.endswith("--label") and cid[:-7] in cells and not cells[cid[:-7]].value:
            cells[cid[:-7]].value = c.value
            del cells[cid]


_GREEK = "αβγδεζηθικλμνξοπρστυφχψωΓΔΘΛΞΠΣΦΨΩ"


def _mathy(tok: str) -> bool:
    """A math operand: a symbol of one or two letters (an accent or bar allowed), a Greek letter, a call f(·), a TeX
    command, a norm bar — not a word."""
    t = tok.strip("[]{},.;:")
    if not t:
        return False
    if "(" in t or ")" in t or "‖" in t or "|" in t or t.startswith("\\"):
        return True
    letters = [ch for ch in t if ch.isalpha()]
    return 0 < len(letters) <= 2 or any(ch in _GREEK for ch in t)


def formula_in_label(label: str | None) -> bool:
    """A block label that is a formula — an equation (an '=' whose right side is not a plain number) or a binary
    operator (+, −, ∘, ⊙, ⊗, a spaced '-', TeX \\cdot …) between math operands — rather than a name and, at most, the
    variable it produces. Not formulas: sizes and repeats (×), index arithmetic in sub/superscripts (t−1), settings
    (K = 1024), word joins (local + global), arrows (→), the middle dot as a separator."""
    if not label:
        return False
    text = re.sub(r"<(su[bp])>.*?</\1>", "", label, flags=re.I | re.S)  # sub/superscripts: index arithmetic
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"[_^]\{[^{}]*\}|[_^]\S", "", text)  # TeX sub/superscripts
    if re.search(r"\\(cdot|circ|odot|otimes|sum|prod|frac|leftarrow|gets)\b|←", text):  # ← : an update rule
        return True
    for m in re.finditer(r"=", text):
        rhs = text[m.end():].strip().split()
        if rhs and not re.fullmatch(r"[\d.,]+[kKMG%]?", rhs[0]):
            return True
    for m in re.finditer(r"\s*([+−∘⊙⊗]|\s-\s)\s*", text):
        left = text[:m.start()].split()
        right = text[m.end():].split()
        if left and right and (_mathy(left[-1]) or _mathy(right[0])) and not (left[-1].isalpha() and len(left[-1]) > 2
                                                                            and right[0].isalpha() and len(right[0]) > 2):
            return True
    return False


TITLE_MAX = 64  # characters on a title's longest line: the author's read "(a) Base Stream"; v7's (95, 100) carried the
# loss sums and were the widest lines in the figure


def finish_findings(bp: Blueprint, recipe: Recipe) -> list[tuple[str, str, list[str], str]]:
    """Finishing checks from v7 vs the author's draft (references/layout.md § 0b / § 9)."""
    out = []
    long = [g.id for g in bp.index.values() if g.is_group and g.title
            and max(len(plain_text(ln)) for ln in re.split(r"<br\s*/?>", g.title, flags=re.I)) > TITLE_MAX]
    if long:
        out.append(("title-long", "warn", long, f"{', '.join(long)}: a panel title over {TITLE_MAX} characters — name the "
                    "unit as the text does (\"(a) Base stream\", \"· training only\"); equations and data notes belong "
                    "in the caption or on the element they describe"))
    if bp.figure.legend == "none" and any(getattr(n, "glyph", None) == "pair-matrix" for n in bp.leaves()):
        out.append(("matrix-unkeyed", "warn", [], "the figure draws pair-matrices but has no key — keep the key (it "
                    "lists positive / negative pair by itself, at the edge) or the reader must guess what a blue cell is"))
    # a text card too (user, 2026-11-24: no formulas) — except one tidy line, as VERA does: a block's name with its
    # update rule on one line under it, or one line of text set apart
    def too_much_math(n) -> bool:
        lines = re.split(r"<br\s*/?>", n.label or "", flags=re.I)
        math = [ln for ln in lines if formula_in_label(ln)]
        named = len(lines) > len(math) or n.visual in ("textcard", "text")
        return len(math) > 1 or (len(math) == 1 and not named)
    formulas = [n.id for n in bp.leaves() if formula_in_label(n.label) and too_much_math(n)]
    if formulas:
        out.append(("formula-in-block", "warn", formulas, f"{', '.join(formulas[:6])}: a formula inside a block — "
                    "published figures name the block and, at most, the variable it produces (≈2 % of 366 put a "
                    "formula in a block); the equation belongs to the paper and the caption (references/derive.md, 3)"))
    hi = getattr(bp.figure, "highlight", None) or recipe.data.get("highlight")
    ring = recipe["palette"]["roles"]["proposed"]["tone"]
    if hi in ("ring", "outline"):
        same = [n.id for n in bp.leaves() if n.role != "proposed" and getattr(n, "tone", None) == ring
                and not any(bp.index[a].role == "proposed" for a in bp.ancestors(n.id) if a in bp.index)]
        if same:
            out.append(("ring-hue-reused", "warn", same, f"{', '.join(same)}: filled in '{ring}', the hue that rings the "
                        "contribution — one colour, one meaning: give them another tone (colour = kind of embedding, "
                        "layout.md § 0b)"))
    return out


KEY_MAX = 8  # colour entries a reader holds in a key; the author's two-stream figure keys 6, v8 keyed 11


def key_findings(cells: dict) -> list[tuple[str, str, list[str], str]]:
    """A key with more entries than a reader holds usually means a channel carries two meanings (one colour for the
    kind of text on the cards and another for the kind of embedding on the boxes) — references/derive.md, 2."""
    n = sum(1 for k in cells if re.fullmatch(r"pfdeco-legend-\d+-(tone|cell)", k))  # colour entries only:
    if n > KEY_MAX:  # an operator-symbol key (Restormer's ten glyphs) is a vocabulary, not an overloaded channel
        return [("key-long", "warn", [], f"the key has {n} colour entries; a reader holds about {KEY_MAX} — give each channel "
                 "one meaning (merge tones that mean the same kind of thing, label the rest directly) "
                 "(references/derive.md, principle 2)")]
    return []


def widest_lines(cells: dict, recipe: Recipe, n: int = 4) -> list[tuple[str, float]]:
    """The n cells whose longest single text line is widest (px) — the labels to break when the figure is too wide
    for its text to reach the floor."""
    w = []
    for cid, c in cells.items():
        if not plain_text(c.value):
            continue
        lines = re.split(r"<br\s*/?>", c.value, flags=re.I)
        lw = max(measure(ln, _font(c, recipe), _bold(c), _fam(c, recipe))[0] for ln in lines if plain_text(ln)) \
            if any(plain_text(ln) for ln in lines) else 0.0
        w.append((cid, lw))
    return sorted(w, key=lambda t: -t[1])[:n]


THROUGH_OFFSET_MAX = 30.0  # px: a line out of an element this close beside the line in reads as a broken line


def through_offsets(polys: dict, ends: dict) -> list[tuple[str, str, float]]:
    """(a, b, offset) for a line into an element and a line out of its opposite side that nearly continue each
    other: both end straight on the element, 0.5–30 px apart along it (user, 2026-11-15: "确保一些线的对齐").
    polys: {edge: [points]}; ends: {edge: (src, dst, src_side, dst_side)}."""
    opp = {"top": "bottom", "bottom": "top", "left": "right", "right": "left"}
    at: dict = {}
    for eid, pts in polys.items():
        if eid not in ends or len(pts) < 2:
            continue
        src, dst, ss, ds = ends[eid]
        for elem, side, p, q in ((src, ss, pts[0], pts[1]), (dst, ds, pts[-1], pts[-2])):
            k = 0 if side in ("top", "bottom") else 1
            if abs(p[k] - q[k]) < 0.5:  # the end segment runs straight into the side
                at.setdefault(elem, []).append((eid, side, p[k]))
    out = []
    for elem, lst in at.items():
        for i, (a, sa, va) in enumerate(lst):
            for b, sb, vb in lst[i + 1:]:
                d = abs(va - vb)
                if a != b and opp[sa] == sb and 0.5 <= d <= THROUGH_OFFSET_MAX:
                    out.append((a, b, round(d, 1)))
    return out


def _side_of(pt, box) -> str:
    d = {"top": abs(pt[1] - box.y), "bottom": abs(pt[1] - box.bottom), "left": abs(pt[0] - box.x),
         "right": abs(pt[0] - box.right)}
    return min(d, key=d.get)


def matrix_label_findings(bp: Blueprint) -> list[tuple[str, str, list[str], str]]:
    """A pair-matrix's name says what it pairs (the author's "image ↔ own caption · 1:1"), not only which loss it is:
    "L_cap 1:1" sends the reader to the text to find out what the rows and columns are."""
    out = []
    for n in bp.leaves():
        if getattr(n, "glyph", None) != "pair-matrix":
            continue
        if not re.search("↔|→|←|⇄|<->|->|vs\\.?\\s", plain_text(n.label or "")):
            out.append(("matrix-pairing-unnamed", "warn", [n.id],
                        f"'{n.id}': the matrix is named by its loss only — add what it pairs on a second line, "
                        "e.g. \"image ↔ own caption · 1:1\" (references/layout.md § 9)"))
    return out


NEAR_ALIGN_PX = 6.0  # edges this close but not equal read as a mistake, not a choice (user, 2026-11-24)


def near_aligned(g, cells) -> list:
    """Sibling panels (or sibling boxes) whose left / right / top / bottom edges miss each other by a few px: the
    reader sees an almost-line, which looks careless. Measured on the drawn file, so hand edits are judged too."""
    kinds = {"panel": [], "box": []}
    for c in g.children:
        cell = cells.get(f"pf-{c.id}")
        if cell is None or cell.box is None or getattr(c, "place", "") == "free":
            continue
        if c.is_group and c.frame != "none":
            kinds["panel"].append((c.id, cell.box))
        elif not c.is_group and c.visual == "box":
            kinds["box"].append((c.id, cell.box))
    out = []
    for kind, items in kinds.items():
        bad, sides = set(), set()
        for i, (a, ba) in enumerate(items):
            for b, bb in items[i + 1:]:
                for side, va, vb in (("left", ba.x, bb.x), ("right", ba.right, bb.right),
                                     ("top", ba.y, bb.y), ("bottom", ba.bottom, bb.bottom)):
                    if 0.5 < abs(va - vb) <= NEAR_ALIGN_PX:
                        bad |= {a, b}
                        sides.add(side)
        if bad:
            out.append((sorted(bad), f"{kind}s in '{g.id}' almost share their {'/'.join(sorted(sides))} edges (within "
                        f"{NEAR_ALIGN_PX:.0f}px) — align them exactly or offset them clearly"))
    return out


SPARSE_SHARE = 0.35  # a panel whose lower third and more is empty: its band's height comes from somewhere else


def sparse_panels(g, cells) -> list:
    """Panels side by side share one height (the engine); when one has far less to show, its foot stays empty —
    a composition to rebalance (move content in, or make the panel that sets the height shorter), not to pad."""
    ps = [(c, cells.get(f"pf-{c.id}")) for c in g.children if c.is_group and c.frame != "none"]
    ps = [(c, cell) for c, cell in ps if cell is not None and cell.box is not None]
    if len(ps) < 2:
        return []
    out = []
    tallest = max(ps, key=lambda x: max((cells[f"pf-{k.id}"].box.bottom for k in x[0].children
                                         if f"pf-{k.id}" in cells and cells[f"pf-{k.id}"].box is not None), default=0)
                  - x[1].box.y)[0]
    def empty(c, cell):
        bottoms = [cells[f"pf-{k.id}"].box.bottom for k in c.children
                   if f"pf-{k.id}" in cells and cells[f"pf-{k.id}"].box is not None]
        return (cell.box.bottom - max(bottoms)) / cell.box.h if bottoms else 0.0

    full = next(cell for c, cell in ps if c is tallest)
    outside = empty(tallest, full) > SPARSE_SHARE / 2  # even the fullest panel is loose: the band is set elsewhere
    for c, cell in ps:
        e = empty(c, cell)
        if c is tallest or e <= SPARSE_SHARE:
            continue
        why = (f"the row in '{g.id}' is taller than any of its panels needs — its height comes from a neighbour of "
               f"'{g.id}'; make that neighbour more compact or move content into these panels") if outside else (
               f"it shares its height with '{tallest.id}' — give it more of the method or make '{tallest.id}' "
               "more compact")
        out.append(([c.id, tallest.id], f"'{c.id}' is {e:.0%} empty at its foot: {why}"))
    return out


HOLE_GRID = 96  # raster cells along the figure's longer side
HOLE_SHARE = 0.10  # corpus: visible blank regions measure 0.11-0.21, balanced figures 0.05-0.10
HOLE_MIN_UNITS = 40.0  # ...and at least a box tall: a 14-unit strip under a one-row figure is margin, not a hole
HOLE_SIDE = 0.15  # ...and are not a thin band along an edge (short side vs the figure's short side)


def largest_hole(occupied: list, lines: list, bbox: Box) -> Box | None:
    """The largest axis-aligned rectangle of the figure that holds no element, title or line — what a reader sees as
    a blank region (the padding of a frame counts as blank: an empty panel reads empty however tinted it is)."""
    if bbox.w <= 0 or bbox.h <= 0:
        return None
    step = max(bbox.w, bbox.h) / HOLE_GRID
    nx, ny = max(1, round(bbox.w / step)), max(1, round(bbox.h / step))
    sx, sy = bbox.w / nx, bbox.h / ny
    busy = [[False] * nx for _ in range(ny)]

    def mark(x0, y0, x1, y1):
        i0, i1 = max(0, int((x0 - bbox.x) / sx)), min(nx - 1, int((x1 - bbox.x) / sx))
        j0, j1 = max(0, int((y0 - bbox.y) / sy)), min(ny - 1, int((y1 - bbox.y) / sy))
        for j in range(j0, j1 + 1):
            row = busy[j]
            for i in range(i0, i1 + 1):
                row[i] = True
    for b in occupied:
        mark(b.x, b.y, b.right, b.bottom)
    for poly in lines:
        for (ax, ay), (bx, by) in zip(poly, poly[1:]):
            mark(min(ax, bx), min(ay, by), max(ax, bx), max(ay, by))
    best, best_box = 0.0, None
    heights = [0] * nx
    for j in range(ny):  # maximal empty rectangle: a histogram of empty runs per column, one stack pass per row
        for i in range(nx):
            heights[i] = 0 if busy[j][i] else heights[i] + 1
        stack = []
        for i in range(nx + 1):
            h = heights[i] if i < nx else 0
            start = i
            while stack and stack[-1][1] >= h:
                s, sh = stack.pop()
                area = sh * (i - s)
                if area > best:
                    best = area
                    best_box = Box(bbox.x + s * sx, bbox.y + (j - sh + 1) * sy, (i - s) * sx, sh * sy)
                start = s
            stack.append((start, h))
    return best_box


def _fam(cell, recipe) -> str:
    """The face a cell is drawn in: a shipped display face (group titles) is measured as itself."""
    from .styles import DISPLAY_FONTS
    f = cell.style.get("fontFamily")
    return f if f in DISPLAY_FONTS else recipe["typography"]["family"]


def check(drawio_path, bp: Blueprint, recipe: Recipe, png_path, print_width_in: float) -> Report:
    rep = Report()
    drawio_path = Path(drawio_path)
    xml = drawio_path.read_text(encoding="utf-8")
    cells = parse_cells(xml)
    _merge_own_labels(cells)
    fam = recipe["typography"]["family"]

    # ---------------- coverage
    want = {f"pf-{el.id}": el for el in bp.index.values() if not (el is bp.root and el.frame == "none")}
    want_edges = {f"pf-{e.id}": e for e in bp.edges}
    for cid, el in want.items():
        if cid not in cells:
            rep.add("coverage-missing", "error", [el.id], "blueprint element is not drawn")
    for cid, e in want_edges.items():
        if cid not in cells:
            rep.add("coverage-missing", "error", [e.id], f"edge {e.src}->{e.dst} is not drawn")
        else:
            c = cells[cid]
            if c.source != f"pf-{e.src}" or c.target != f"pf-{e.dst}":
                rep.add("coverage-missing", "error", [e.id], f"edge drawn between {c.source}->{c.target}, blueprint says {e.src}->{e.dst}")
    for cid, c in cells.items():
        if cid in ("0", "1") or cid.startswith("pfdeco-"):
            continue
        if cid not in want and cid not in want_edges:
            rep.add("coverage-extra", "error", [cid], f"cell not in the blueprint ({plain_text(c.value)!r})")

    # ---------------- names of proposed elements
    for el in bp.index.values():
        if el.role != "proposed":
            continue
        c = cells.get(f"pf-{el.id}")
        if c is None:
            continue
        shown = [c.value] + [a.label for a in bp.annotations if el.is_group and el.id in a.covers]  # or its bracket
        if el.is_group:  # or a text element inside the region
            shown += [cells[f"pf-{k.id}"].value for k in el.children
                      if not k.is_group and k.visual == "text" and f"pf-{k.id}" in cells]
        if not any(name_shown(v, el.full_name) or name_shown(v, el.abbrev) for v in shown):
            rep.add("proposed-name-missing", "error", [el.id],
                    f"proposed element shows {plain_text(c.value)!r}, must contain {el.full_name or ''} {('/ ' + el.abbrev) if el.abbrev else ''}".strip())

    # ---------------- geometry: footprints
    foot: dict[str, Box] = {}
    for cid, el in want.items():
        c = cells.get(cid)
        if c is None or c.box is None:
            continue
        lb = _label_box(c, recipe)
        foot[el.id] = c.box.union(lb) if (lb and not el.is_group) else c.box
    for cid, c in cells.items():  # deco label cells for pending assets join their owner's footprint
        if cid.startswith("pfdeco-") and cid.endswith("-label") and c.box:
            owner = cid[len("pfdeco-"):-len("-label")]
            if owner in foot:
                foot[owner] = foot[owner].union(c.box)

    # text fit
    for cid, el in want.items():
        c = cells.get(cid)
        if c is None or c.box is None or not plain_text(c.value):
            continue
        size = _font(c, recipe)
        if el.is_group:
            tw, th = measure(c.value, size, _bold(c), _fam(c, recipe))
            lead = max(0.0, float(c.style.get("spacingLeft", 0) or 0) - recipe["spacing"]["group_pad"])  # a disc
            if tw > c.box.w - 4 - lead:
                rep.add("text-overflow", "error", [el.id], f"title is {tw:.0f}px wide, container {c.box.w:.0f}px")
            continue
        if _outside_label(c) or c.style.get("pfasset") == "pending" or c.style.get("pfop") == "1":
            continue  # below-labels, placeholders and operator glyphs (sized to their measured ring) are checked elsewhere
        tw, th = measure(c.value, size, _bold(c), _fam(c, recipe))
        led = f"pfdeco-{el.id}-marker" in cells or f"pfdeco-{el.id}-icon" in cells  # an icon / disc before the name
        avail_w, avail_h = c.box.w - (float(c.style.get("spacingLeft", 0) or 0) if led else 0.0), c.box.h
        if led:  # a tile's icon sits above the name
            avail_h -= float(c.style.get("spacingTop", 0) or 0)
        if c.style.get("horizontal") == "0":  # rotated label
            avail_w, avail_h = c.box.h, c.box.w
        if c.style.get("shape") == "rhombus":  # a diamond is as wide as its text only along its middle
            avail_w = c.box.w * (1 - th / c.box.h) if c.box.h else avail_w
        if c.style.get("shape") == "trapezoid":
            avail_h = c.box.h * (1 - 2 * float(c.style.get("size", 0.2)))
        if tw > avail_w - 2 * LABEL_SPACING + 0.5 or th > avail_h - 2 * LABEL_SPACING + 0.5:
            rep.add("text-overflow", "error", [el.id], f"label needs {tw:.0f}x{th:.0f}px, box is {c.box.w:.0f}x{c.box.h:.0f}px (drawio would wrap or spill)")

    # overlaps: siblings within each group, and child containment
    for g in bp.groups():
        gbox = foot.get(g.id)
        kids = [c for c in g.children if c.id in foot]
        for i, a in enumerate(kids):
            if gbox is not None and not (g is bp.root and g.frame == "none") and not gbox.contains(foot[a.id], eps=0.5):
                rep.add("child-outside-parent", "error", [a.id, g.id], "element sticks out of its container")
            for b in kids[i + 1:]:
                if foot[a.id].intersects(foot[b.id], eps=0.5):
                    rep.add("overlap", "error", [a.id, b.id], "elements overlap")
    for g in bp.groups():  # alignment: siblings of one kind either share an edge or clearly do not
        for msg in near_aligned(g, cells):
            rep.add("near-aligned", "warn", msg[0], msg[1])
        for msg in sparse_panels(g, cells):
            rep.add("panel-sparse", "warn", msg[0], msg[1])
    leaves = [n for n in bp.leaves() if n.id in foot]
    for i, a in enumerate(leaves):  # cross-group leaf overlaps (e.g. hand-moved cells)
        for b in leaves[i + 1:]:
            if bp.parent[a.id] != bp.parent[b.id] and foot[a.id].intersects(foot[b.id], eps=0.5):
                rep.add("overlap", "error", [a.id, b.id], "elements overlap")
    legend = cells.get("pfdeco-legend")
    if legend is not None and legend.box is not None:
        for el_id, fb in foot.items():
            if not (bp.index[el_id] is bp.root) and _legend_hits(bp.index[el_id], fb, legend.box, recipe["spacing"]["title_h"]):
                rep.add("overlap", "error", [el_id, "legend"], "legend overlaps the figure")
        for a in bp.annotations:
            lab = cells.get(f"pfdeco-ann-{a.id}-label")
            line = cells.get(f"pfdeco-ann-{a.id}-line")
            hit = lab is not None and lab.box is not None and lab.box.intersects(legend.box, eps=0.5)
            if not hit and line is not None:
                poly = _polyline(line, cells)
                hit = any(Box(min(p[0], q[0]), min(p[1], q[1]), abs(p[0] - q[0]), abs(p[1] - q[1])).intersects(legend.box, eps=0.5)
                          for p, q in zip(poly, poly[1:]))
            if hit:
                rep.add("overlap", "error", [a.id, "legend"], f"legend overlaps the bracket '{plain_text(a.label)}'")
        for cid, c in cells.items():  # stubs point into free space — where a legend also goes
            if not cid.startswith("pfdeco-stub-"):
                continue
            if c.box is not None:
                hit = c.box.intersects(legend.box, eps=0.5)
            elif c.sp is not None and c.tp is not None:
                hit = Box(min(c.sp[0], c.tp[0]) - 1, min(c.sp[1], c.tp[1]) - 1, abs(c.sp[0] - c.tp[0]) + 2,
                          abs(c.sp[1] - c.tp[1]) + 2).intersects(legend.box, eps=0.5)
            else:
                hit = False
            if hit:
                owner = cid[len("pfdeco-stub-"):].removesuffix("-label")
                rep.add("overlap", "error", [owner, "legend"], f"legend overlaps the stub of '{owner}'")

    # ---------------- badges must not sit on their node's label
    for cid, c in cells.items():
        if not (cid.startswith("pfdeco-") and "-badge" in cid) or c.box is None:
            continue
        owner = cells.get(c.parent)
        if owner is None or owner.box is None or not plain_text(owner.value):
            continue
        tw, th = measure(owner.value, _font(owner, recipe), _bold(owner), _fam(owner, recipe))
        tbox = Box(owner.box.cx - tw / 2, owner.box.cy - th / 2, tw, th)
        if c.box.intersects(tbox, eps=0.5):
            rep.add("badge-overlaps-text", "error", [owner.id[3:] if owner.id.startswith("pf-") else owner.id],
                    "badge icon sits on the node's label")

    # ---------------- detail callouts
    for g in bp.groups():
        if not g.detail_of or g.callout == "none":
            continue
        inside = {g.id} | {x for x in bp.index if g.id in bp.ancestors(x)}
        for k in (0, 1):
            z = cells.get(f"pfdeco-callout-{g.id}-zoom{k}")
            if z is None or z.sp is None or z.tp is None:
                rep.add("callout-missing", "error", [g.id], "detail panel has no zoom line to its source")
                continue
            for el_id, fb in foot.items():
                el = bp.index[el_id]
                if el.is_group or el_id == g.detail_of or el_id in inside:
                    continue
                if segment_crosses_interior(z.sp, z.tp, fb, eps=1.0):
                    rep.add("callout-crosses-node", "warn", [g.id, el_id], f"zoom line of '{g.id}' passes behind '{el_id}' — move the panel")
                    break
            for og in bp.groups():
                if og.id in inside or not og.title:
                    continue
                oc = cells.get(f"pf-{og.id}")
                if oc is None or oc.box is None:
                    continue
                tw, th = measure(oc.value, _font(oc, recipe), _bold(oc), _fam(oc, recipe))
                left = oc.style.get("align") == "left"
                tx = oc.box.x + float(oc.style.get("spacingLeft", 0)) if left else oc.box.cx - tw / 2
                tbox = Box(tx, oc.box.y + 4, tw, th)
                if segment_crosses_interior(z.sp, z.tp, tbox, eps=0.5):
                    rep.add("callout-crosses-title", "warn", [g.id, og.id], f"zoom line of '{g.id}' crosses the title of '{og.id}'")
                    break

    # ---------------- numbered steps (node markers and arrow steps read as one sequence)
    nums = [(str(el.marker), el.id) for el in bp.index.values() if str(getattr(el, "marker", "") or "").isdigit()]
    nums += [(str(e.step), e.id) for e in bp.edges if str(getattr(e, "step", "") or "").isdigit()]
    if nums:
        got = sorted(int(v) for v, _ in nums)
        if got != list(range(1, len(got) + 1)):
            rep.add("step-sequence", "warn", [i for _, i in nums],
                    f"numbered steps read {', '.join(map(str, got))} — a reader follows 1, 2, 3 …: number every step "
                    "once, without gaps (letters mark modules, digits mark order)")

    # ---------------- annotations (brackets)
    labs = [(a, cells.get(f"pfdeco-ann-{a.id}-label")) for a in bp.annotations]
    labs = [(a, c) for a, c in labs if c is not None and c.box is not None]
    for i, (a, ca) in enumerate(labs):  # two bracket labels printed over each other (I-FP-INR run: unreported)
        for b, cb in labs[i + 1:]:
            if ca.box.intersects(cb.box, eps=0.5):
                rep.add("overlap", "error", [a.id, b.id], f"bracket labels '{plain_text(a.label)}' and "
                        f"'{plain_text(b.label)}' print over each other — break them over two lines or move one")
    for a in bp.annotations:
        line = cells.get(f"pfdeco-ann-{a.id}-line")
        lab = cells.get(f"pfdeco-ann-{a.id}-label")
        if line is None or line.sp is None or line.tp is None:
            rep.add("bracket-coverage", "error", [a.id], "bracket is not drawn")
            continue
        x0, x1 = min(line.sp[0], line.tp[0]), max(line.sp[0], line.tp[0])
        short = [c for c in a.covers if c in foot and (foot[c].x < x0 - 1 or foot[c].right > x1 + 1)]
        if short:
            rep.add("bracket-coverage", "error", [a.id] + short, f"bracket '{plain_text(a.label)}' does not span {', '.join(short)}")
        if lab is not None and lab.box is not None:
            for el_id, fb in foot.items():
                if not bp.index[el_id].is_group and fb.intersects(lab.box, eps=0.5):
                    rep.add("overlap", "error", [a.id, el_id], "bracket label overlaps an element")
            for og in bp.groups():
                oc = cells.get(f"pf-{og.id}")
                if og.title and oc is not None and oc.box is not None:
                    tw, th = measure(oc.value, _font(oc, recipe), _bold(oc), _fam(oc, recipe))
                    tx = oc.box.x + float(oc.style.get("spacingLeft", 0)) if oc.style.get("align") == "left" else oc.box.cx - tw / 2
                    if Box(tx, oc.box.y + 4, tw, th).intersects(lab.box, eps=0.5):
                        rep.add("overlap", "error", [a.id, og.id], "bracket label overlaps a container title")
        # an uncovered node inside the span, nearer the bracket than every covered node, reads as a member
        line_y = line.points[0][1] if line.points else line.sp[1]
        covered = set()
        for c in a.covers:
            covered |= {c} | {x for x in bp.index if c in bp.ancestors(x)}
        def dist(fb):
            return (fb.y - line_y) if a.side == "top" else (line_y - fb.bottom)
        cov_d = [dist(foot[c]) for c in covered if c in foot and not bp.index[c].is_group]
        if cov_d:
            near = min(cov_d)
            for n in bp.leaves():
                if n.id in covered or n.id not in foot:
                    continue
                fb = foot[n.id]
                if x0 <= fb.cx <= x1 and 0 <= dist(fb) < near - 1:  # only on the bracket's content side
                    rep.add("bracket-spans-uncovered", "warn", [a.id, n.id],
                            f"'{n.id}' sits inside the span of bracket '{plain_text(a.label)}' (closer than its members) but is not covered")

    # ---------------- edges
    title_band = {}
    for g in bp.groups():
        c = cells.get(f"pf-{g.id}")
        if c is not None and c.box is not None and g.title:
            tw, th = measure(c.value, _font(c, recipe), _bold(c), _fam(c, recipe))  # only the title text blocks edges, not the band
            align_left = getattr(g, "title_align", "center") == "left"
            tx = c.box.x + recipe["spacing"]["group_pad"] if align_left else c.box.cx - tw / 2
            title_band[g.id] = Box(tx - 3, c.box.y + 1, tw + 6, th + 6)
    for gid, tb in title_band.items():  # an element moved onto a container's title (an align pulled an op into a
        tight = Box(tb.x + 3, tb.y + 1, tb.w - 6, tb.h - 6)  # band's three-line title, I-FP-INR run: unreported)
        for n in bp.leaves():
            if gid in bp.ancestors(n.id) and n.id in foot and foot[n.id].intersects(tight, eps=1.0):
                rep.add("overlap", "error", [n.id, gid], f"'{n.id}' sits on the title of '{gid}' — give the title "
                        "room (a row above, a shorter title) or move the element")
    polys = {}
    for cid, e in want_edges.items():
        c = cells.get(cid)
        if c is None:
            continue
        poly = _polyline(c, cells)
        if not poly:
            rep.add("coverage-missing", "error", [e.id], "edge terminals missing")
            continue
        polys[e.id] = poly
        if any(abs(a[0] - b[0]) > 0.5 and abs(a[1] - b[1]) > 0.5 for a, b in zip(poly, poly[1:])):
            rep.add("edge-diagonal", "warn", [e.id], "edge has a diagonal segment")
        segl = [math.dist(a, b) for a, b in zip(poly, poly[1:])]
        head = _num_style(c.style.get("endSize"), 6.0) if c.style.get("endArrow", "none") != "none" else 0.0
        if head and sum(segl) < EDGE_SHORT_HEADS * head:
            rep.add("edge-short", "warn", [e.id], f"edge {e.src}->{e.dst} is {sum(segl):.0f}px long with a {head:.0f}px "
                    "arrowhead — no shaft shows and the head touches what is above it; give that gap more room")
        if len(segl) >= 3 and min(segl[1:-1]) < JOG_MIN:
            rep.add("edge-jog", "warn", [e.id], f"edge has a {min(segl[1:-1]):.1f}px jog (reads as a kink; align the ports)", True)
        hug = _hugging(poly, e, bp, foot)
        if hug:
            rep.add("edge-hugs-border", "warn", [e.id, hug], f"edge runs within {HUG_PX:.0f}px of '{hug}' — looks attached to it", True)
        ends = {e.src, e.dst}
        anc = set(bp.ancestors(e.src)) | set(bp.ancestors(e.dst))
        hit = set()
        for a, b in zip(poly, poly[1:]):
            for el_id, fb in foot.items():
                el = bp.index[el_id]
                if el_id in ends or el_id in anc or el_id in hit:
                    continue
                if el.is_group and (el.frame == "none" or any(el_id in bp.ancestors(x) for x in ends)):
                    continue
                if segment_crosses_interior(a, b, fb, eps=1.0):
                    hit.add(el_id)
                    rep.add("edge-through-node", "error", [e.id, el_id], f"edge {e.src}->{e.dst} passes through '{el_id}'")
            for gid in anc:
                tb = title_band.get(gid)
                if tb is not None and segment_crosses_interior(a, b, tb, eps=1.0) and ("title", gid) not in hit:
                    hit.add(("title", gid))
                    rep.add("edge-through-title", "error", [e.id, gid], f"edge {e.src}->{e.dst} crosses the title of '{gid}'")
        if legend is not None and legend.box is not None:
            if any(segment_crosses_interior(a, b, legend.box.inflate(2), eps=0.0) for a, b in zip(poly, poly[1:])):
                rep.add("edge-through-legend", "error", [e.id], f"edge {e.src}->{e.dst} runs through the legend")
        if c.value and plain_text(c.value):
            mx, my = _label_point(c, poly)
            tw, th = measure(c.value, _font(c, recipe), _bold(c), _fam(c, recipe))
            lb = Box(mx - tw / 2, my - th / 2, tw, th)
            for el_id, fb in foot.items():
                el = bp.index[el_id]
                if el.is_group:
                    continue
                if lb.intersects(fb, eps=0.5):
                    rep.add("edge-label-overlap", "warn", [e.id, el_id], f"edge label overlaps '{el_id}'")
    for a in bp.annotations:
        lab = cells.get(f"pfdeco-ann-{a.id}-label")
        if lab is None or lab.box is None:
            continue
        for eid, poly in polys.items():
            if any(segment_crosses_interior(p0, p1, lab.box, eps=0.5) for p0, p1 in zip(poly, poly[1:])):
                rep.add("edge-through-annotation", "error", [eid, a.id], f"edge runs through the bracket label '{plain_text(a.label)}'")
    # crossings / collinear overlaps between different edges
    crossings = 0
    items = list(polys.items())
    eby = {e.id: e for e in bp.edges}

    def overlap_sev(ea, eb):
        a, b = eby[ea], eby[eb]
        if getattr(a, "bundle", None) and a.bundle == getattr(b, "bundle", None) and (a.src == b.src or a.dst == b.dst):
            return None  # one bundle's trunk: drawn shared on purpose
        pa, pb = polys[ea], polys[eb]
        if a.kind == b.kind and ((a.dst == b.dst and math.dist(pa[-1], pb[-1]) < 0.5)
                                 or (a.src == b.src and math.dist(pa[0], pb[0]) < 0.5)):
            return None  # merged arrowheads (route._merge_crowded): one shared segment into the same port
        shared = {a.src, a.dst} & {b.src, b.dst}
        return "warn" if shared else "error"  # unrelated edges drawn on top of each other read as one
    for i, (ea, pa) in enumerate(items):
        for eb, pb in items[i + 1:]:
            for a, b in zip(pa, pa[1:]):
                for c2, d in zip(pb, pb[1:]):
                    ha, hb = abs(a[1] - b[1]) < 0.5, abs(c2[1] - d[1]) < 0.5
                    if ha and hb and abs(a[1] - c2[1]) < 0.5:
                        ov = min(max(a[0], b[0]), max(c2[0], d[0])) - max(min(a[0], b[0]), min(c2[0], d[0]))
                        if ov > 1 and overlap_sev(ea, eb):
                            rep.add("edge-overlap", overlap_sev(ea, eb), [ea, eb], f"edges run on top of each other for {ov:.0f}px")
                    elif not ha and not hb and abs(a[0] - c2[0]) < 0.5:
                        ov = min(max(a[1], b[1]), max(c2[1], d[1])) - max(min(a[1], b[1]), min(c2[1], d[1]))
                        if ov > 1 and overlap_sev(ea, eb):
                            rep.add("edge-overlap", overlap_sev(ea, eb), [ea, eb], f"edges run on top of each other for {ov:.0f}px")
                    elif ha != hb:
                        h1, h2, v1, v2 = (a, b, c2, d) if ha else (c2, d, a, b)
                        if min(h1[0], h2[0]) + 0.5 < v1[0] < max(h1[0], h2[0]) - 0.5 and min(v1[1], v2[1]) + 0.5 < h1[1] < max(v1[1], v2[1]) - 0.5:
                            crossings += 1
    rep.stats["edge_crossings"] = crossings
    if crossings:
        rep.add("edge-crossings", "warn", [], f"{crossings} edge crossing(s) — the router could not avoid them; consider reordering or moving nodes")
    _line_reading(rep, bp, cells, polys, recipe, fam)

    # ---------------- print size
    bbox = figure_bbox(cells, recipe)
    scale = pt_per_px(bbox, print_width_in)
    rep.stats["figure_px"] = f"{bbox.w:.0f}x{bbox.h:.0f}"
    rep.stats["print_width_in"] = print_width_in
    rep.stats["print_height_in"] = round(bbox.h * scale / 72.0 + 2 * EXPORT_BORDER / 300.0, 2)
    for code, sev, msg in page_height_findings(rep.stats["print_height_in"], getattr(bp.figure, "venue", "")):
        if code == "page-overflow":
            rep.add("page-overflow", sev, [], msg)
        else:
            rep.add("page-share", sev, [], msg)
    polys, ends = {}, {}
    for cid, c in cells.items():
        if c.edge and c.source in cells and c.target in cells and cells[c.source].box and cells[c.target].box:
            pts = _polyline(c, cells)
            if len(pts) >= 2:
                polys[cid] = pts
                ends[cid] = (c.source, c.target, _side_of(pts[0], cells[c.source].box),
                             _side_of(pts[-1], cells[c.target].box))
    for a, b, d in through_offsets(polys, ends):
        rep.add("through-offset", "warn", [a, b], f"{a} and {b} meet {ends[a][1] if ends[a][1] in (ends[b][0], ends[b][1]) else ends[a][0]} "
                f"from opposite sides {d:.0f}px apart — they read as one broken line; put them on one line "
                "(the engine moves a line when both its ends allow it; when each is already straight through another block, line "
                "those blocks up — the same row, the same centre — or widen the narrower end)")
    for _code, sev, ids, msg in key_findings(cells):
        rep.add("key-long", sev, ids, msg)
    for code, sev, ids, msg in finish_findings(bp, recipe):
        if code == "title-long":
            rep.add("title-long", sev, ids, msg)
        elif code == "matrix-unkeyed":
            rep.add("matrix-unkeyed", sev, ids, msg)
        elif code == "formula-in-block":
            rep.add("formula-in-block", sev, ids, msg)
        else:
            rep.add("ring-hue-reused", sev, ids, msg)
    for _code, sev, ids, msg in matrix_label_findings(bp):
        rep.add("matrix-pairing-unnamed", sev, ids, msg)
    smallest = smallest_text(cells, recipe, scale)
    scripts = [_font(c, recipe) * scale * SCRIPT_SCALE for c in cells.values()
               if plain_text(c.value) and re.search(r"<su[bp]>", c.value, re.I)]
    if scripts:  # informational: sub/superscripts print at SCRIPT_SCALE of their label, as in the body text
        rep.stats["smallest_script_pt"] = round(min(scripts), 2)
    rng = _venue_text_range(getattr(bp.figure, "venue", ""))
    if smallest:
        rep.stats["smallest_text_pt"] = round(smallest[0], 2)
        floor, hard = (rng["min"], rng["min"]) if rng and rng.get("min") else (MIN_FONT_PT, hard_floor(bp.figure, print_width_in))
        why = (f"the venue's own minimum ({bp.figure.venue}, kb/formats.json)" if rng and rng.get("min")
               else "template \\scriptsize; heuristic")
        if smallest[0] < floor:
            sev = "error" if smallest[0] < hard else "warn"
            wide = ", ".join(f"{k.removeprefix('pf-')} ({w:.0f}px)" for k, w in widest_lines(cells, recipe, 4))
            try:  # where the width comes from (paperfig budget): the one chain worth narrowing
                from .budget import budget, hint
                where = hint(budget(bp, recipe, print_width_in))
            except Exception:  # noqa: BLE001 — a hint, never a reason for the lint to fail
                where = ""
            rep.add("min-font", sev, [smallest[1]],
                    f"smallest text prints at {smallest[0]:.1f}pt at {print_width_in}in width (< {floor}pt = {why}; "
                    f"error below {hard}pt) — the figure must get ~{100 * (1 - smallest[0] / floor):.0f}% narrower at "
                    f"this text size: {where + '; elsewhere ' if where else ''}break the widest one-line labels over "
                    f"two lines ({wide}), then use fewer columns (`paperfig budget` shows the whole chain)", True)
    largest = largest_text(cells, recipe, scale)
    if largest:
        rep.stats["largest_text_pt"] = round(largest[0], 2)
        if rng and rng.get("max") and largest[0] > rng["max"] + 0.05:
            rep.add("max-font", "warn", [largest[1]], f"the largest text prints at {largest[0]:.1f}pt; "
                    f"{bp.figure.venue} asks for text of at most {rng['max']}pt (kb/formats.json) — the fit could not "
                    "bring both ends into the range: use fewer type sizes (titles at the body size)")

    # ---------------- spacing and density
    labelled_pairs = set()
    for e in bp.edges:
        if e.label:
            for a in [e.src] + bp.ancestors(e.src):
                for b in [e.dst] + bp.ancestors(e.dst):
                    labelled_pairs.add(frozenset((a, b)))
    for g in bp.groups():
        if g.layout.type not in ("row", "column") or len(g.children) < 3:
            continue
        kids = sorted((c for c in g.children if c.id in foot),
                      key=lambda c: foot[c.id].x if g.layout.type == "row" else foot[c.id].y)
        gaps = []
        for a, b in zip(kids, kids[1:]):
            if frozenset((a.id, b.id)) in labelled_pairs:
                continue  # widened on purpose to fit an edge label
            A, B = foot[a.id], foot[b.id]
            gaps.append(B.x - A.right if g.layout.type == "row" else B.y - A.bottom)
        if len(gaps) < 2:
            continue
        mean = sum(gaps) / len(gaps)
        if mean >= 1.0 and g.layout.gap != "none":  # glued children (gap none) have no gaps to compare
            cv = math.sqrt(sum((x - mean) ** 2 for x in gaps) / len(gaps)) / mean
            if cv > GAP_CV_MAX:
                rep.add("gap-uneven", "warn", [g.id], f"gaps between children vary (CV={cv:.2f}: {', '.join('%.0f' % x for x in gaps)})", True)
    root_box = bbox
    leaf_area = sum(foot[n.id].area for n in bp.leaves() if n.id in foot)
    dens = leaf_area / root_box.area if root_box.area else 0
    rep.stats["density"] = round(dens, 3)
    frames = {f"pf-{g.id}" for g in bp.groups()}
    occupied = [c.box for cid, c in cells.items() if c.vertex and c.box is not None and cid not in frames
                and not cid.startswith("pfdeco-callout")]
    occupied += list(title_band.values())
    hole = largest_hole(occupied, list(polys.values()), bbox)
    if hole is not None:
        share = hole.area / bbox.area
        rep.stats["hole"] = round(share, 3)
        rep.stats["hole_box"] = [round(hole.x), round(hole.y), round(hole.w), round(hole.h)]
        if share > HOLE_SHARE and min(hole.w, hole.h) > max(HOLE_SIDE * min(bbox.w, bbox.h), HOLE_MIN_UNITS):
            col = "left" if hole.cx < bbox.x + bbox.w / 3 else "right" if hole.cx > bbox.x + 2 * bbox.w / 3 else "centre"
            row = "top" if hole.cy < bbox.y + bbox.h / 3 else "bottom" if hole.cy > bbox.y + 2 * bbox.h / 3 else "middle"
            near = sorted((n for n in bp.leaves() if n.id in foot),
                          key=lambda n: math.dist((foot[n.id].cx, foot[n.id].cy), (hole.cx, hole.cy)))[:3]
            rep.add("hole", "warn", [n.id for n in near],
                    f"an empty region of {hole.w:.0f}×{hole.h:.0f} ({share:.0%} of the figure) at the {row} {col}, next to "
                    f"{', '.join(n.id for n in near)} — the composition is unbalanced: move a panel, an inset or the key "
                    "into it, give the neighbouring data / the contribution that room, or rearrange so the rows close "
                    "up (design.md § Space)")
    if not DENSITY_RANGE[0] <= dens <= DENSITY_RANGE[1]:
        rep.add("density", "warn", [], f"leaf area / figure area = {dens:.2f}, outside {DENSITY_RANGE}", True)

    # ---------------- colour
    for cid, c in cells.items():
        if not plain_text(c.value) or "fontColor" not in c.style:
            continue
        fg = c.style["fontColor"]
        bg = c.style.get("labelBackgroundColor") if c.edge else _bg_for(c, cells)
        if not bg or bg == "none" or _outside_label(c):
            parent = cells.get(c.parent)
            bg = _bg_for(parent, cells) if parent is not None and parent.id not in ("0", "1") else "#ffffff"
        try:
            cr = color.contrast(fg, bg)
        except ValueError:
            continue
        if cr < 3.0:
            rep.add("text-contrast", "error", [cid], f"text {fg} on {bg}: contrast {cr:.2f} < 3")
        elif cr < 4.5:
            rep.add("text-contrast", "warn", [cid], f"text {fg} on {bg}: contrast {cr:.2f} < 4.5")
    strokes = {}
    for n in bp.leaves():
        c = cells.get(f"pf-{n.id}")
        s = c.style.get("strokeColor") if c else None
        if s and s.startswith("#") and n.visual in ("box", "tensor", "op", "tokens"):
            strokes.setdefault(s, n.id)
    sl = list(strokes.items())
    gray_pairs, cvd_pairs = [], []
    for i, (s1, id1) in enumerate(sl):
        for s2, id2 in sl[i + 1:]:
            if color.de2000(s1, s2) < TONE_DE_MIN:
                continue
            bad = [(k, color.de2000(color.simulate(s1, k), color.simulate(s2, k))) for k in ("protan", "deutan", "tritan")]
            bad = [(k, d) for k, d in bad if d < TONE_DE_MIN]
            if bad:
                cvd_pairs.append(((id1, id2), f"{id1} {s1} vs {id2} {s2} (" + ", ".join(f"{k} ΔE00={d:.1f}" for k, d in bad) + ")"))
            if color.de2000(color.simulate(s1, "gray"), color.simulate(s2, "gray")) < TONE_DE_MIN:
                gray_pairs.append(f"{id1}/{id2}")
    if cvd_pairs:  # one finding per figure: the pairs are one question (does colour alone carry a distinction?)
        ids = list(dict.fromkeys(i for pair, _ in cvd_pairs for i in pair))
        rep.add("tone-confusable", "warn", ids, f"{len(cvd_pairs)} tone pair(s) become hard to tell apart with colour "
                "vision deficiency: " + "; ".join(t for _, t in cvd_pairs) + " — make sure labels or shape, not colour "
                "alone, carry each distinction", True)
    if gray_pairs:
        rep.add("gray-confusable", "info", [], "in grayscale print these tone pairs look alike: " + ", ".join(gray_pairs), True)
    sigs = {}
    kind_pairs: set = set()
    for e in bp.edges:
        c = cells.get(f"pf-{e.id}")
        if c is None:
            continue
        # the pattern (solid / dashed / dotted / dash-dot) is the signature; arrowheads are too small to carry meaning
        sig = _pattern_class(c.style.get("dashPattern", "") if c.style.get("dashed") == "1" else "")
        if sig in sigs and sigs[sig][0] != e.kind and frozenset((sigs[sig][0], e.kind)) not in kind_pairs:
            k0, id0, col0 = sigs[sig]
            kind_pairs.add(frozenset((k0, e.kind)))  # one finding per pair of kinds, not per edge
            col = c.style.get("strokeColor", "")
            try:
                dl = abs(color.lab(color.simulate(col0, "gray"))[0] - color.lab(color.simulate(col, "gray"))[0])
                de = color.de2000(col0, col)
            except (ValueError, TypeError, KeyError):
                dl = de = 0.0
            if de < 20:
                rep.add("edge-kind-color-only", "warn", [id0, e.id], f"edge kinds {k0} and {e.kind} are drawn alike — "
                        "give one another pattern (solid / dashed / dotted / dash-dot) or a clearly different colour")
            elif dl < 12:
                rep.add("edge-kind-color-only", "warn", [id0, e.id], f"edge kinds {k0} and {e.kind} share a pattern and "
                        f"differ by colour only, which merges in grayscale print (ΔL*={dl:.0f}) — give one another pattern")
            else:
                rep.add("edge-kind-color-only", "info", [id0, e.id], f"edge kinds {k0} and {e.kind} share a pattern and "
                        "differ by colour (clear in colour and in grayscale); the legend names both")
        sigs.setdefault(sig, (e.kind, e.id, c.style.get("strokeColor", "")))

    # ---------------- assets
    pend = [cid[3:] for cid, c in cells.items() if cid.startswith("pf-") and c.style.get("pfasset") == "pending"]
    if pend:
        rep.add("asset-pending", "warn", pend, "placeholder assets still need real files (ask the user / run the code)")

    # ---------------- png consistency
    if png_path is None:
        rep.add("png-mismatch", "info", [], "no PNG supplied; export consistency not checked")
    else:
        png_path = Path(png_path)
        if not png_path.is_file():
            rep.add("png-mismatch", "error", [], f"PNG not found: {png_path}")
        else:
            from PIL import Image

            if png_path.stat().st_mtime + 1 < drawio_path.stat().st_mtime:
                rep.add("png-mismatch", "error", [], "PNG is older than the .drawio (stale export)")
            with Image.open(png_path) as im:
                pw, ph = im.size
            got = (pw - 2 * EXPORT_BORDER) / max(1, ph - 2 * EXPORT_BORDER)
            # drawio's bounds run up to ~14px beyond ours (shadows, strokes); allow that per dimension, in px
            lo = bbox.w / (bbox.h + PNG_SLACK_PX)
            hi = (bbox.w + PNG_SLACK_PX) / bbox.h
            expect = min(max(got, lo), hi)
            if abs(got - expect) / expect > 0.03:
                rep.add("png-mismatch", "error", [], f"PNG aspect {got:.3f} differs from diagram {expect:.3f}")
            rep.stats["png_px"] = f"{pw}x{ph}"
            m = png_margins(png_path)
            rep.stats["png_margins_px"] = list(m)
            side = max(range(4), key=lambda i: m[i])
            px_unit = (pw - 2 * EXPORT_BORDER) / max(1.0, bbox.w)
            if m[side] > PNG_MARGIN_MAX and (m[side] - EXPORT_BORDER) / px_unit > PNG_MARGIN_UNITS:
                rep.add("png-margin", "warn", [], f"the exported PNG has a {m[side]} px blank margin on the "
                        f"{('left', 'top', 'right', 'bottom')[side]} (others {sorted(m)[:3]}): draw.io's bounds run "
                        "past the drawing — usually a no-wrap label measured from its raw TeX, or a hidden cell")
    return rep
