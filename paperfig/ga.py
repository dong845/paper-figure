"""Graphical abstracts: the publishers' own rules, as the rebuild enforces them (2026-12-15).

A graphical abstract is a teaser with a publisher's format. Each profile below holds only what that publisher's page
states, quoted. A rule a page does not state is left out: Elsevier gives no font size, and JCB gives no image size.
Where publishers disagree, the profile decides: Elsevier and Cell Press forbid a "graphical abstract" heading, while
JCB asks for that label.
"""
from __future__ import annotations

import re

from .errors import PaperFigError

PROFILES = {
    "elsevier": {
        "source": "https://www.elsevier.com/researcher/author/tools-and-resources/graphical-abstract (read 2026-12-15)",
        "min_px": (1328, 531),
        "ratio": 500 / 200,
        "width_in": 1328 / 300,
        "min_pt": None,  # "with a large enough font size": no number given
        "fonts": ("Arial", "Times", "Times New Roman", "Courier", "Courier New", "Symbol"),
        "heading": "forbid",
        "data": None,
        "quotes": ["a minimum of 1328 x 531 pixels (w x h) using a minimum resolution of 300 dpi. If you are submitting a "
                   "larger image, please use the same ratio (500 wide x 200 high)",
                   "Times, Arial, Courier or Symbol with a large enough font size",
                   "Please do not use unnecessary white space or a heading 'graphical abstract' within the image file",
                   "scaled proportionally to fit in the available window on ScienceDirect: a 500 by 200-pixel rectangle"],
    },
    "cell": {
        "source": "https://crosstalk.cell.com/blog/attract-readers-at-a-glance-with-your-graphical-abstract (read "
                  "2026-12-15; the linked author guide PDF answered 403)",
        "min_px": (1200, 1200),
        "ratio": 1.0,
        "width_in": 1200 / 300,
        "min_pt": 12.0,
        "fonts": ("Arial",),
        "heading": "forbid",
        "data": "forbid",
        "quotes": ["A one panel 1200 pixel square at 300 dpi", "Arial, 12–16 points. Smaller fonts will not be legible online",
                   "Include data items of any type", "a white border or too much white space within the image"],
    },
    "jcb": {
        "source": "https://rupress.org/jcb/pages/graphical-abstract (read 2026-12-15)",
        "min_px": None,  # no size stated: the scene gives print_width_in
        "ratio": None,
        "width_in": None,
        "min_pt": 8.0,
        "fonts": ("Arial", "Helvetica", "Symbol"),
        "heading": "require",
        "data": "forbid",
        "quotes": ["Please use Arial, Helvetica, or Symbol font in 8 pt, with 5 pt for sub- and superscript. Lines and "
                   "strokes should be between 0.5 and 1 pt.", "Label the graphic 'Graphical Abstract'",
                   "no more than 2 bullet points of 10–12 words each", "Data"],
    },
}
HEADING = re.compile(r"graphical\s+abstract", re.I)


def profile(name):
    if name is None:
        return None
    if name not in PROFILES:
        raise PaperFigError(f"unknown graphical-abstract profile {name!r} (one of: {', '.join(PROFILES)})")
    return PROFILES[name]


def text_problems(name: str, texts: list[str], data_pictures: list[str]) -> list[tuple[str, str, str]]:
    """The heading rule and, where the publisher forbids data, data pictures."""
    p = profile(name)
    out = []
    has = [t for t in texts if HEADING.search(re.sub(r"<[^>]+>", " ", t or ""))]
    if p["heading"] == "forbid" and has:
        out.append(("error", "ga-heading", f"{name}: no 'graphical abstract' heading inside the image (the publisher "
                    "says so)"))
    if p["heading"] == "require" and not has:
        out.append(("error", "ga-heading", f"{name}: label the graphic 'Graphical Abstract' (the publisher asks for it)"))
    if p["data"] == "forbid" and data_pictures:
        out.append(("warn", "ga-data", f"{name} asks for no data in a graphical abstract: "
                    + ", ".join(data_pictures[:4]) + " — keep a picture only if it shows the setting, not a result"))
    return out


def fit(png_path, name) -> tuple[int, int, float]:
    """Pad the exported PNG with white to the publisher's ratio; it was exported at the minimum width. Returns
    (width, height, fraction of the canvas that is padding). A large padding means the composition has the wrong
    aspect, and the build warns."""
    from PIL import Image

    p = profile(name)
    im = Image.open(png_path).convert("RGB")
    w, h = im.size
    if p["ratio"]:
        tw, th = (w, round(w / p["ratio"])) if w / h >= p["ratio"] else (round(h * p["ratio"]), h)
        canvas = Image.new("RGB", (tw, th), "white")
        canvas.paste(im, ((tw - w) // 2, (th - h) // 2))
        pad = 1 - (w * h) / (tw * th)
        im, w, h = canvas, tw, th
    else:
        pad = 0.0
    if p["min_px"] and (w < p["min_px"][0] or h < p["min_px"][1]):  # exported at the minimum width, padding alone
        raise PaperFigError(f"{png_path}: {w}×{h} px is below {name}'s minimum {p['min_px'][0]}×{p['min_px'][1]} — "
                            "export it wider (never scale a raster up)")
    im.save(png_path, dpi=(300, 300))
    return w, h, pad
