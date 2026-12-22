"""Rebuild the README's banner, animation and pipeline picture from what is kept in the repository.

    PYTHONPATH=. python3 docs/readme/src/build.py [pipeline] [gif] [banner]      (all three by default)

pipeline.png  pipeline/scene.json (the skill's own concept render, rebuilt natively)
editable.gif  panel (b) of bench/scenes/instantprotect, exported by draw.io before and after real edits of its cells
banner.png    banner.html around bench/scenes/udela: its concept render and its figure

They show the gallery's scenes, so a corrected scene reaches them too: run this after changing one."""
import colorsys
import re
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

from paperfig import rebuild as RB
from paperfig.export import export

HERE = Path(__file__).resolve().parent
OUT, SCENES = HERE.parent, HERE.parents[2] / "bench" / "scenes"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


def build(scene: Path, out: Path, formats=("png",)) -> Path:
    given = {k: scene.parent / f for k, f in (("facts", "facts.json"), ("analysis", "analysis.draft.json"))
             if (scene.parent / f).is_file()}
    RB.Rebuild(scene).build(out, "fig", formats=formats, **given)
    return out / "fig.drawio"


def pipeline(tmp: Path):
    build(HERE / "pipeline" / "scene.json", tmp / "pipeline")
    im = Image.open(tmp / "pipeline" / "fig.png").convert("RGB")
    im.resize((2000, round(im.height * 2000 / im.width)), Image.LANCZOS).save(OUT / "pipeline.png", optimize=True)


# ---- the animation: three edits a user can make in draw.io, each made in the file and exported

PANEL, GRID = "lisg_panel", "eps_base_c"
EDGE = 20  # white around the export, in drawing units, so a view may reach past it
CELLS = [f"{GRID}.f{r}_{c}" for r, c in ((0, 0), (1, 2), (1, 3), (2, 3), (3, 0), (3, 1))]  # its filled cells


def restyle(cell, **kw):
    s = cell.get("style")
    for k, v in kw.items():
        s, n = re.subn(rf"(?<=\b{k}=)[^;]*", v, s)
        assert n == 1, (cell.get("id"), k)
    cell.set("style", s)


def violet(hexa: str) -> str:
    """The panel's yellows in violet; every other hue stays (orange is the target, blue the source)."""
    r, g, b = (int(hexa[i:i + 2], 16) / 255 for i in (1, 3, 5))
    h, li, s = colorsys.rgb_to_hls(r, g, b)
    if s < 0.05 or not 38 <= h * 360 <= 60:
        return hexa
    return "#" + "".join(f"{round(v * 255):02x}" for v in colorsys.hls_to_rgb(262 / 360, li, s))


def gif(tmp: Path):
    dio = build(SCENES / "instantprotect" / "scene.json", tmp / "ip", ())
    tree = ET.parse(dio)
    cells = {c.get("id"): c for c in tree.iter("mxCell")}

    def inside(c):
        while c is not None and c.get("id") != PANEL:
            c = cells.get(c.get("parent"))
        return c is not None

    def box(i):
        x = y = 0.0
        g = cells[i].find("mxGeometry")
        w, h = float(g.get("width")), float(g.get("height"))
        while i in cells and (g := cells[i].find("mxGeometry")) is not None:
            x, y, i = x + float(g.get("x", 0)), y + float(g.get("y", 0)), cells[i].get("parent")
        return x, y, x + w, y + h

    names = []

    def keep():
        names.append(tmp / f"s{len(names) + 1}")
        tree.write(names[-1].with_suffix(".drawio"), encoding="utf-8")

    keep()
    for i in CELLS:
        restyle(cells[i], fillColor="#14b8a6")
    keep()
    for c in filter(inside, cells.values()):
        if c.get("id") not in CELLS:
            c.set("style", re.sub(r"#[0-9a-fA-F]{6}", lambda m: violet(m[0]), c.get("style") or ""))
    keep()
    renamed = [c for c in filter(inside, cells.values()) if c.get("value") == "Subtract"]
    assert len(renamed) == 2
    for c in renamed:
        c.set("value", "Difference")
    keep()
    with ThreadPoolExecutor(4) as ex:
        shots = list(ex.map(lambda p: export(p.with_suffix(".drawio"), "png", p.with_suffix(".png"), scale=4, border=0), names))
    states = [ImageOps.expand(Image.open(p).convert("RGB"), 4 * EDGE, "white") for p in shots]

    ids = [i for i, c in cells.items() if c.get("vertex") == "1" and c.get("parent") == "1"]
    x0, y0 = (min(box(i)[k] for i in ids) - EDGE for k in (0, 1))  # the export starts at the drawing's top-left corner
    W, bar = 1200, 56
    a, b, c, d = box(PANEL)
    full = (a - 8, b - 6, c + 8, d + 8)
    gx0, gy0, gx1, gy1 = box(GRID)
    ratio = (full[2] - full[0]) / (full[3] - full[1])
    zw = 330.0
    near = (gx0 - 212, (gy0 + gy1) / 2 - zw / ratio / 2, gx0 - 212 + zw, (gy0 + gy1) / 2 + zw / ratio / 2)
    H = round(W / ratio)
    font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 27)

    def frame(state, view, text, marks=(), cells_done=None):
        im = states[state].copy() if cells_done is not None else states[state]
        if cells_done is not None:  # the cells edited so far, from the edited export
            for i in CELLS[:cells_done]:
                q = [round((v - o) * 4) for v, o in zip(box(i), (x0, y0, x0, y0))]
                im.paste(states[1].crop(q), q[:2])
        px = [(v - o) * 4 for v, o in zip(view, (x0, y0, x0, y0))]
        im = im.resize((W, H), Image.LANCZOS, box=tuple(px))
        s = W / (view[2] - view[0])
        page = Image.new("RGB", (W, H + bar), "#111a30")
        page.paste(im, (0, bar))
        dr = ImageDraw.Draw(page)
        dr.text((22, bar / 2), text, font=font, fill="white", anchor="lm")
        for i in marks:
            m = box(i)
            dr.rounded_rectangle([(m[0] - view[0]) * s - 7, (m[1] - view[1]) * s - 7 + bar,
                                  (m[2] - view[0]) * s + 7, (m[3] - view[1]) * s + 7 + bar], 14, outline="#2563eb", width=4)
        return page

    def between(t):
        t = t * t * (3 - 2 * t)
        return tuple(p + (q - p) * t for p, q in zip(full, near))

    t1, t2 = "1/4  fig.drawio: every part is a native shape", "2/4  Recolour single cells"
    t3, t4 = "3/4  Retheme a panel", "4/4  Retype labels: they are text, not pixels"
    n = 7
    film = [(frame(0, full, t1), 1800)]
    film += [(frame(0, between(k / n), t2), 70) for k in range(1, n)]
    film += [(frame(0, near, t2, cells_done=k), 1300 if k == len(CELLS) else 260) for k in range(len(CELLS) + 1)]
    film += [(frame(1, between(1 - k / n), t2), 70) for k in range(1, n)]
    film += [(frame(1, full, t2), 700), (frame(2, full, t3), 2000)]
    film += [(frame(3, full, t4, [c.get("id") for c in renamed]), 1400), (frame(3, full, t4), 1400)]
    pages = [p.quantize(256, kmeans=2, dither=Image.Dither.NONE) for p, _ in film]
    pages[0].save(OUT / "editable.gif", save_all=True, append_images=pages[1:], duration=[ms for _, ms in film], loop=0,
                  optimize=True)


def banner(tmp: Path):
    dio = build(SCENES / "udela" / "scene.json", tmp / "udela")
    n = sum("1" in (c.get("vertex"), c.get("edge")) for c in ET.parse(dio).iter("mxCell"))
    html = (HERE / "banner.html").read_text(encoding="utf-8")
    for k, v in {"CONCEPT": (SCENES / "udela" / "concept-b.png").as_uri(), "FIGURE": (tmp / "udela" / "fig.png").as_uri(),
                 "SHAPES": str(n)}.items():
        assert f"{{{{{k}}}}}" in html
        html = html.replace(f"{{{{{k}}}}}", v)
    (tmp / "banner.html").write_text(html, encoding="utf-8")
    shot = tmp / "banner.png"
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
                    f"--user-data-dir={tmp / 'chrome'}", "--window-size=2400,610", "--virtual-time-budget=4000",
                    f"--screenshot={shot}", (tmp / "banner.html").as_uri()], capture_output=True, timeout=90)
    Image.open(shot).convert("RGB").save(OUT / "banner.png", optimize=True)  # Chrome's exit code says nothing: open it


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        for name in sys.argv[1:] or ("pipeline", "gif", "banner"):
            {"pipeline": pipeline, "gif": gif, "banner": banner}[name](Path(t))
            print(name)
