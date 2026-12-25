"""Rebuild the README's pictures from what is kept in the repository, in English and in Chinese (`<name>.zh.png`).

    PYTHONPATH=. python3 docs/readme/src/build.py [pipeline] [gif] [banner] [checked] [how]      (all by default)

banner.png    banner.html around the figure of bench/scenes/swiftwam
checked.png   checked.html: three mistakes in the draft of bench/scenes/trace-eeg beside the same places in its figure
how.png       how.html: the three drafts of the swiftwam run (drafts/, and the scene's own render) and its figure
editable.gif  panel (b) of bench/scenes/instantprotect, exported by draw.io before and after real edits
pipeline.png  pipeline/scene.json (the skill's own concept render, rebuilt natively), for docs/how-it-works.md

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


# ---- the animation: four edits a user can make in draw.io, each made in the file and exported

PANEL, GRID = "lisg_panel", "eps_base_c"
EDGE = 20  # white around the export, in drawing units, so a view may reach past it
LABEL, MOVE = "eps_base_l", 190  # the grid moves with its name, so many drawing units to the right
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

    names, at = [], []

    def keep():
        at.append([box(GRID), box(LABEL)])
        names.append(tmp / f"s{len(names) + 1}")
        tree.write(names[-1].with_suffix(".drawio"), encoding="utf-8")

    keep()
    moves = 6
    for _ in range(moves):  # exported at every step: draw.io itself draws the lines that follow
        for i in (GRID, LABEL):
            g = cells[i].find("mxGeometry")
            g.set("x", f"{float(g.get('x')) + MOVE / moves:.2f}")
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
    with ThreadPoolExecutor(3) as ex:  # more draw.io at once time out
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
    M = moves  # states[0..M]: the move; then cells, panel, labels

    def frame(state, view, text, marks=(), cells_done=None):
        im = states[state].copy() if cells_done is not None else states[state]
        if cells_done is not None:  # the cells edited so far, from the edited export
            for i in CELLS[:cells_done]:
                q = [round((v - o) * 4) for v, o in zip(box(i), (x0, y0, x0, y0))]
                im.paste(states[M + 1].crop(q), q[:2])
        px = [(v - o) * 4 for v, o in zip(view, (x0, y0, x0, y0))]
        im = im.resize((W, H), Image.LANCZOS, box=tuple(px))
        s = W / (view[2] - view[0])
        page = Image.new("RGB", (W, H + bar), "#172033")
        page.paste(im, (0, bar))
        dr = ImageDraw.Draw(page)
        dr.text((22, bar / 2), text, font=font, fill="white", anchor="lm")
        for m in marks:
            dr.rounded_rectangle([(m[0] - view[0]) * s - 7, (m[1] - view[1]) * s - 7 + bar,
                                  (m[2] - view[0]) * s + 7, (m[3] - view[1]) * s + 7 + bar], 14, outline="#2563eb", width=4)
        return page

    def between(t):
        t = t * t * (3 - 2 * t)
        return tuple(p + (q - p) * t for p, q in zip(full, near))

    def around(k):  # the grid and its name, one selection
        q = list(zip(*at[k]))
        return min(q[0]), min(q[1]), max(q[2]), max(q[3])

    n = 7
    for lang, face in (("en", "/System/Library/Fonts/Helvetica.ttc"), ("zh", "/System/Library/Fonts/Hiragino Sans GB.ttc")):
        font = ImageFont.truetype(face, 27)
        t1, t2, t3, t4 = EDITS[lang]
        film = [(frame(0, full, t1), 900), (frame(0, full, t1, [around(0)]), 800)]
        film += [(frame(k, full, t1, [around(k)]), 110) for k in range(1, M)]
        film += [(frame(M, full, t1, [around(M)]), 1000), (frame(M, full, t1), 500)]
        film += [(frame(M, between(k / n), t2), 70) for k in range(1, n)]
        film += [(frame(M, near, t2, cells_done=k), 1100 if k == len(CELLS) else 240) for k in range(len(CELLS) + 1)]
        film += [(frame(M + 1, between(1 - k / n), t2), 70) for k in range(1, n)]
        film += [(frame(M + 1, full, t2), 500), (frame(M + 2, full, t3), 1700)]
        film += [(frame(M + 3, full, t4, [box(c.get("id")) for c in renamed]), 1300), (frame(M + 3, full, t4), 1300)]
        pages = [p.quantize(256, kmeans=2, dither=Image.Dither.NONE) for p, _ in film]
        pages[0].save(OUT / f"editable{'' if lang == 'en' else '.' + lang}.gif", save_all=True, append_images=pages[1:],
                      duration=[ms for _, ms in film], loop=0, optimize=True)


EDITS = {"en": ("1/4  Move a part: its lines follow", "2/4  Recolour single cells", "3/4  Retheme a panel",
                "4/4  Retype labels: they are text, not pixels"),
         "zh": ("1/4  拖动一个部件，连线跟着走", "2/4  给单个小格改色", "3/4  给整个面板换配色", "4/4  直接改字：标签是文字，不是像素")}

TEXT = {
    "en": {
        "H1": "Your method section in.", "H2": "A camera-ready figure out.", "NAME": "a Claude Code skill",
        "DRAFT": "The image model's draft", "FINAL": "What you get", "MID1": "Looks finished.<br>Is wrong.",
        "MID2": "Three of the mistakes the check found in this draft:",
        "ROWS": [("The viewed image feeds an EEG encoder.", "The encoder reads the EEG and nothing else."),
                 ("The loss compares the EEG with itself.", "It compares the EEG with the image."),
                 ("The decoder is steered by the image it should reconstruct.", "It is steered by the EEG.")],
        "T1": "Reads", "S1": "your method section, and your code", "T2": "You pick", "S2": "one of three drafts",
        "T3": "Rebuilds and checks", "S3": "as native draw.io shapes, every statement judged against the paper",
        "FIXH": "Corrected from draft B",
        "FIXES": [("", "7", "8 near frames"), ("", "11", "16 actions"), ("Flow-IDM reads", "the near and far plan", "the near plan only"),
                  ("The robot state enters", "both models", "Flow-IDM only")],
        "FILES": [("fig.drawio", "editable"), ("fig.pdf", "vector"), ("fig.png", "300 dpi"), ("report.md", "caption, sources")],
    },
    "zh": {
        "H1": "放入方法章节，", "H2": "得到可直接投稿的方法图。", "NAME": "一个 Claude Code skill",
        "DRAFT": "图像模型的草图", "FINAL": "你拿到的图", "MID1": "看着画好了，<br>其实画错了。",
        "MID2": "核对找到的错误，举三处：",
        "ROWS": [("看到的图像接进了脑电编码器。", "编码器只读脑电信号。"),
                 ("损失函数拿脑电和它自己比。", "比较的是脑电和图像。"),
                 ("解码器由它要重建的那张图来引导。", "由脑电来引导。")],
        "T1": "读论文", "S1": "你的方法章节，有代码也读代码", "T2": "你来挑", "S2": "三张草图选一张",
        "T3": "重画并核对", "S3": "全部是 draw.io 原生形状，每条陈述都对照论文判定",
        "FIXH": "相对草图 B 改正了",
        "FIXES": [("", "7", "8 个近期帧"), ("", "11", "16 个动作"), ("Flow-IDM 读入", "近期和远期计划", "只有近期计划"),
                  ("机器人状态进入", "两个模型", "只进入 Flow-IDM")],
        "FILES": [("fig.drawio", "可编辑"), ("fig.pdf", "矢量"), ("fig.png", "300 dpi"), ("report.md", "图注与出处")],
    },
}
# the same place in the draft (left) and in the figure (right): x0, y0, x1, y1 in each picture's own pixels
PLACES = [((170, 400, 861, 780), (0, 472, 724, 870)),
          ((440, 598, 910, 856), (662, 537, 1250, 860)),
          ((925, 126, 1405, 390), (850, 92, 1396, 392))]
SPOTS = [((236, 596), (80, 800)), ((905, 626), (780, 778)), ((1160, 282), (1082, 62))]  # their numbers on the whole pictures


def shoot(tmp: Path, name: str, height: int, lang: str, **values):
    html = (HERE / f"{name}.html").read_text(encoding="utf-8")
    values = {"STYLE": (HERE / "style.css").read_text(encoding="utf-8"), "LANG": lang,
              **{k: v for k, v in TEXT[lang].items() if isinstance(v, str)}, **values}
    for k in set(re.findall(r"{{(\w+)}}", html)):
        html = html.replace(f"{{{{{k}}}}}", values[k])
    page, shot = tmp / f"{name}.{lang}.html", tmp / f"{name}.{lang}.png"
    page.write_text(html, encoding="utf-8")
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=1",
                    f"--user-data-dir={tmp / 'chrome'}", f"--window-size=1800,{height}", "--virtual-time-budget=4000",
                    f"--screenshot={shot}", page.as_uri()], capture_output=True, timeout=90)
    Image.open(shot).convert("RGB").save(OUT / f"{name}{'' if lang == 'en' else '.' + lang}.png", optimize=True)  # Chrome's exit code says nothing: open it


def banner(tmp: Path):
    build(SCENES / "swiftwam" / "scene.json", tmp / "swiftwam")
    for lang in TEXT:
        shoot(tmp, "banner", 1160, lang, FIGURE=(tmp / "swiftwam" / "fig.png").as_uri())


def checked(tmp: Path):
    build(SCENES / "trace-eeg" / "scene.json", tmp / "trace-eeg")
    before, after = SCENES / "trace-eeg" / "concept-a.png", tmp / "trace-eeg" / "fig.png"
    W, H = 600, 330

    def crop(src: Path, box, kind, n):
        im = Image.open(src)
        s = W / (box[2] - box[0])
        assert abs((box[3] - box[1]) * s - H) < 2, (box, (box[3] - box[1]) * s)  # both crops fill the same frame
        return (f'<div class="hold"><div class="crop {kind}"><img src="{src.as_uri()}" style="width:{im.width * s:.1f}px;left:{-box[0] * s:.1f}px;'
                f'top:{-box[1] * s:.1f}px"></div><i class="n {"r" if kind == "bad" else "g"} at">{n}</i></div>')

    def marks(src, side):
        im = Image.open(src)
        s = 576 / im.width
        return "".join(f'<i class="n {"rg"[side]}" style="left:{12 + s * p[side][0]:.0f}px;'
                       f'top:{12 + s * p[side][1]:.0f}px">{n}</i>' for n, p in enumerate(SPOTS, 1))

    for lang, t in TEXT.items():
        rows = "".join(f'<div class="row">{crop(before, b, "bad", n)}<div class="say"><p class="no">{no}</p>'
                       f'<p class="yes">{yes}</p></div>{crop(after, a, "good", n)}</div>'
                       for n, ((b, a), (no, yes)) in enumerate(zip(PLACES, t["ROWS"]), 1))
        shoot(tmp, "checked", 1682, lang, BEFORE=before.as_uri(), AFTER=after.as_uri(), ROWS=rows,
              MARKS_B=marks(before, 0), MARKS_A=marks(after, 1))


def how(tmp: Path):
    build(SCENES / "swiftwam" / "scene.json", tmp / "swiftwam")
    for lang, t in TEXT.items():
        shoot(tmp, "how", 1032, lang, FIGURE=(tmp / "swiftwam" / "fig.png").as_uri(),
              A=(HERE / "drafts" / "swiftwam-a.webp").as_uri(), C=(HERE / "drafts" / "swiftwam-c.webp").as_uri(),
              B=(SCENES / "swiftwam" / "concept-b.png").as_uri(),
              FIXES="".join(f"<p>{who} <s>{no}</s><b>{yes}</b></p>" for who, no, yes in t["FIXES"]),
              FILES="".join(f'<div class="card f"><b>{a}</b>{b}</div>' for a, b in t["FILES"]))


STEPS = {"pipeline": pipeline, "gif": gif, "banner": banner, "checked": checked, "how": how}

if __name__ == "__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        for name in sys.argv[1:] or STEPS:
            STEPS[name](Path(t))
            print(name)
