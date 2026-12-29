"""Colour science for the lint: WCAG contrast, CIEDE2000, colour-vision-deficiency
simulation (Machado, Oliveira & Fernandes 2009, severity 1.0) and grayscale."""
from __future__ import annotations

import math


def hex_rgb(h: str) -> tuple[int, int, int]:
    s = (h or "").strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    if len(s) != 6 or any(c not in "0123456789abcdefABCDEF" for c in s):
        raise ValueError(f"not a hex colour: {h!r}")
    return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)


def _to_hex(rgb) -> str:
    return "#%02x%02x%02x" % tuple(max(0, min(255, round(v))) for v in rgb)


def _lin(c: float) -> float:
    c /= 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _delin(v: float) -> float:
    v = max(0.0, min(1.0, v))
    return 255.0 * (12.92 * v if v <= 0.0031308 else 1.055 * v ** (1 / 2.4) - 0.055)


def luminance(h: str) -> float:
    r, g, b = (_lin(c) for c in hex_rgb(h))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    la, lb = luminance(a), luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def lab(h: str) -> tuple[float, float, float]:
    r, g, b = (_lin(c) for c in hex_rgb(h))
    x = (0.4124564 * r + 0.3575761 * g + 0.1804375 * b) / 0.95047
    y = 0.2126729 * r + 0.7151522 * g + 0.0721750 * b
    z = (0.0193339 * r + 0.1191920 * g + 0.9503041 * b) / 1.08883

    def f(t):
        return t ** (1 / 3) if t > 216 / 24389 else (24389 / 27 * t + 16) / 116

    fx, fy, fz = f(x), f(y), f(z)
    return 116 * fy - 16, 500 * (fx - fy), 200 * (fy - fz)


def de2000_lab(l1, l2) -> float:
    L1, a1, b1 = l1
    L2, a2, b2 = l2
    C1, C2 = math.hypot(a1, b1), math.hypot(a2, b2)
    Cb = (C1 + C2) / 2
    G = 0.5 * (1 - math.sqrt(Cb ** 7 / (Cb ** 7 + 25 ** 7)))
    a1p, a2p = (1 + G) * a1, (1 + G) * a2
    C1p, C2p = math.hypot(a1p, b1), math.hypot(a2p, b2)
    h1p = math.degrees(math.atan2(b1, a1p)) % 360 if C1p else 0.0
    h2p = math.degrees(math.atan2(b2, a2p)) % 360 if C2p else 0.0
    dLp, dCp = L2 - L1, C2p - C1p
    if C1p * C2p == 0:
        dhp = 0.0
    else:
        dhp = h2p - h1p
        if dhp > 180:
            dhp -= 360
        elif dhp < -180:
            dhp += 360
    dHp = 2 * math.sqrt(C1p * C2p) * math.sin(math.radians(dhp) / 2)
    Lbp, Cbp = (L1 + L2) / 2, (C1p + C2p) / 2
    if C1p * C2p == 0:
        hbp = h1p + h2p
    elif abs(h1p - h2p) <= 180:
        hbp = (h1p + h2p) / 2
    else:
        hbp = (h1p + h2p + 360) / 2 if h1p + h2p < 360 else (h1p + h2p - 360) / 2
    T = (1 - 0.17 * math.cos(math.radians(hbp - 30)) + 0.24 * math.cos(math.radians(2 * hbp))
         + 0.32 * math.cos(math.radians(3 * hbp + 6)) - 0.20 * math.cos(math.radians(4 * hbp - 63)))
    dth = 30 * math.exp(-(((hbp - 275) / 25) ** 2))
    Rc = 2 * math.sqrt(Cbp ** 7 / (Cbp ** 7 + 25 ** 7))
    Sl = 1 + 0.015 * (Lbp - 50) ** 2 / math.sqrt(20 + (Lbp - 50) ** 2)
    Sc = 1 + 0.045 * Cbp
    Sh = 1 + 0.015 * Cbp * T
    Rt = -math.sin(math.radians(2 * dth)) * Rc
    return math.sqrt((dLp / Sl) ** 2 + (dCp / Sc) ** 2 + (dHp / Sh) ** 2 + Rt * (dCp / Sc) * (dHp / Sh))


def de2000(a: str, b: str) -> float:
    return de2000_lab(lab(a), lab(b))


_MACHADO = {
    "protan": ((0.152286, 1.052583, -0.204868), (0.114503, 0.786281, 0.099216), (-0.003882, -0.048116, 1.051998)),
    "deutan": ((0.367322, 0.860646, -0.227968), (0.280085, 0.672501, 0.047413), (-0.011820, 0.042940, 0.968881)),
    "tritan": ((1.255528, -0.076749, -0.178779), (-0.078411, 0.930809, 0.147602), (0.004733, 0.691367, 0.303900)),
}


def simulate(h: str, kind: str) -> str:
    lin = [_lin(c) for c in hex_rgb(h)]
    if kind == "gray":
        y = 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]
        v = _delin(y)
        return _to_hex((v, v, v))
    m = _MACHADO[kind]
    out = [sum(m[i][j] * lin[j] for j in range(3)) for i in range(3)]
    return _to_hex(_delin(v) for v in out)


def _lch(L: float, C: float, h: float) -> str | None:
    """The sRGB colour at this lightness, chroma and hue; None when the screen cannot show it."""
    a, b = C * math.cos(math.radians(h)), C * math.sin(math.radians(h))
    fy = (L + 16) / 116
    inv = lambda t: t ** 3 if t ** 3 > 216 / 24389 else (116 * t - 16) / (24389 / 27)  # noqa: E731
    x, y, z = 0.95047 * inv(fy + a / 500), inv(fy), 1.08883 * inv(fy - b / 200)
    rgb = (3.2404542 * x - 1.5371385 * y - 0.4985314 * z, -0.9692660 * x + 1.8760108 * y + 0.0415560 * z, 0.0556434 * x - 0.2040259 * y + 1.0572252 * z)
    return _to_hex(_delin(v) for v in rgb) if all(-0.002 <= v <= 1.002 for v in rgb) else None


SIGHT = ("normal", "protan", "deutan", "tritan")


def apart(a: str, b: str) -> float:
    """The smallest difference (ΔE2000) between two colours over normal sight and the three colour-vision deficiencies."""
    return min(de2000(a, b) if k == "normal" else de2000(simulate(a, k), simulate(b, k)) for k in SIGHT)


# Fills made for colour-blind readers and soft enough to carry dark text: Paul Tol's "light" scheme, then three of Okabe and Ito's.
SAFE = ("#77aadd", "#ee8866", "#eedd88", "#ffaabb", "#99ddff", "#44bb99", "#bbcc33", "#aaaa00", "#e69f00", "#cc79a7", "#56b4e9")


def separable(n: int, keep=()) -> tuple[list[tuple[str, str]], float]:
    """`n` fills that stay apart for every reader, `keep` first and the others out of SAFE, each with a darker outline of its hue;
    and their smallest difference. A run spent seven turns writing this search by hand after `cvd-confusable` (2026-12-29)."""
    from itertools import combinations
    pool = [c for c in SAFE if c not in keep]
    d = {frozenset(x): apart(*x) for x in combinations([*keep, *pool], 2)}
    least = lambda got: min((d[frozenset(x)] for x in combinations(got, 2)), default=99.0)  # noqa: E731
    best = max(([*keep, *more] for more in combinations(pool, min(max(n - len(keep), 0), len(pool)))), key=least)
    return [(c, _darker(c)) for c in best], least(best)


def _darker(c: str) -> str:
    L, a, b = lab(c)
    C, h = math.hypot(a, b), math.degrees(math.atan2(b, a))
    return next(x for k in range(0, 80, 4) if (x := _lch(max(L - 34, 24), max(C * 1.1 - k, 0), h)))
