"""Contact sheet: labelled panels (e.g. Original | B | C) for side-by-side review."""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .errors import PaperFigError

GUTTER, LABEL_H = 30, 44


def _font(size):
    for p in ("/System/Library/Fonts/Helvetica.ttc", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "C:/Windows/Fonts/arial.ttf"):
        try:
            return ImageFont.truetype(p, size)
        except OSError:
            continue
    return ImageFont.load_default()


def compose(panels: list[tuple[str, Path]], out, width: int = 1600, height: int = 700) -> Path:
    ims = []
    for label, p in panels:
        p = Path(p)
        if not p.is_file():
            raise PaperFigError(f"contact sheet panel not found: {p}")
        im = Image.open(p).convert("RGB")
        ims.append((label, im))
    mean_aspect = sum(im.width / im.height for _, im in ims) / len(ims)
    font = _font(26)
    if mean_aspect > 1.6:  # wide figures: stack, equal width
        scaled = [(l, im.resize((width, max(1, round(im.height * width / im.width))), Image.LANCZOS)) for l, im in ims]
        W = width + 2 * GUTTER
        H = GUTTER + sum(LABEL_H + im.height + GUTTER for _, im in scaled)
        sheet = Image.new("RGB", (W, H), "white")
        d = ImageDraw.Draw(sheet)
        y = GUTTER
        for l, im in scaled:
            d.text((GUTTER, y + 6), l, fill="#111827", font=font)
            sheet.paste(im, (GUTTER, y + LABEL_H))
            d.rectangle([GUTTER - 1, y + LABEL_H - 1, GUTTER + im.width, y + LABEL_H + im.height], outline="#d1d5db")
            y += LABEL_H + im.height + GUTTER
    else:
        scaled = [(l, im.resize((max(1, round(im.width * height / im.height)), height), Image.LANCZOS)) for l, im in ims]
        W = GUTTER + sum(im.width + GUTTER for _, im in scaled)
        H = GUTTER + LABEL_H + height + GUTTER
        sheet = Image.new("RGB", (W, H), "white")
        d = ImageDraw.Draw(sheet)
        x = GUTTER
        for l, im in scaled:
            d.text((x, GUTTER + 6), l, fill="#111827", font=font)
            sheet.paste(im, (x, GUTTER + LABEL_H))
            d.rectangle([x - 1, GUTTER + LABEL_H - 1, x + im.width, GUTTER + LABEL_H + im.height], outline="#d1d5db")
            x += im.width + GUTTER
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    return out


def zoom(png, out_dir, tiles: int = 3, view_px: int = 1500, overlap: float = 0.08) -> list[Path]:
    """The figure cut into overlapping tiles along its long side, each enlarged to about `view_px`: the 100 % pass a
    reviewer and the drawing agent's own audit look at (2026-12-15). Read whole, a 2,000 px figure is shrunk to fit,
    and a line 2 px from a border, a fork with no stem or a label crowding an arrowhead does not show; the user saw
    all three, the reviewer none. For looking only: never delivered."""
    im = Image.open(png).convert("RGB")
    W, H = im.size
    if tiles < 1:
        raise ValueError("tiles must be at least 1")
    horiz = W >= H
    long_side = W if horiz else H
    step = long_side / tiles
    pad = step * overlap
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    paths = []
    for i in range(tiles):
        a, b = max(0, int(i * step - pad)), min(long_side, int((i + 1) * step + pad))
        t = im.crop((a, 0, b, H) if horiz else (0, a, W, b))
        k = min(3.0, max(1.0, view_px / max(t.size)))
        t = t.resize((round(t.width * k), round(t.height * k)), Image.LANCZOS)
        p = out / f"tile-{i + 1}.png"
        t.save(p)
        paths.append(p)
    return paths


def grid(pictures: list[tuple[str, Path]], out, cell: int = 300, columns: int = 5) -> Path:
    """Small pictures, each in one square cell with its id: what a reviewer compares."""
    rows = -(-len(pictures) // columns)
    step, font = cell + 24, _font(20)
    sheet = Image.new("RGB", (24 + step * min(columns, len(pictures)), 24 + rows * (step + 28)), "white")
    d = ImageDraw.Draw(sheet)
    for i, (label, p) in enumerate(pictures):
        x, y = 24 + step * (i % columns), 24 + (step + 28) * (i // columns)
        im = Image.open(p).convert("RGBA")
        k = min(cell / im.width, cell / im.height)
        im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
        d.text((x, y), label, fill="#111827", font=font)
        sheet.paste(im, (x, y + 28), im)
        d.rectangle([x - 1, y + 27, x + im.width, y + 28 + im.height], outline="#d1d5db")
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    return Path(out)
