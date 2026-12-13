"""MR data pictures computed from one real image, never generated (2026-12-13).

An image model draws k-space, aliasing and coil maps that look plausible and mean nothing. A figure about MR
reconstruction shows them computed instead: from one real image, its k-space, a sampling mask, the undersampled
k-space, the zero-filled reconstruction, the mask's point-spread function, error maps and coil images. Whatever is
simulated (the mask, the coil sensitivities) is recorded as simulated in `data.json`, with the caption note the
figure needs. One blind run (MRI reconstruction, 2026-12-12) did this by hand from an IXI slice; this makes it a
command.

Display scaling is recorded per picture: magnitude images are clipped at the reference's 99.5th percentile, k-space
is shown as log(1 + |k|), the point-spread function with a gamma of 0.4, and error maps share one scale so the
zero-filled and the given reconstruction's errors compare.
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
from PIL import Image

from .errors import PaperFigError

PATTERNS = ("random", "equispaced", "radial", "variable-density")
MIN_SIDE = 32


def load(path, slice_index: int | None = None) -> np.ndarray:
    """A 2-D image as float (complex kept): PNG / JPEG / TIFF (colour is converted to grey), .npy (2-D, or 3-D with
    `slice_index` along the last axis), NIfTI when nibabel is installed."""
    p = Path(path)
    if not p.is_file():
        raise PaperFigError(f"no image at {p}")
    name = p.name.lower()
    if name.endswith(".npy"):
        a = np.load(p)
    elif name.endswith((".nii", ".nii.gz")):
        try:
            import nibabel
        except ImportError:
            raise PaperFigError("reading NIfTI needs nibabel (pip install nibabel), or save the slice as .npy / .png") from None
        a = np.asarray(nibabel.load(str(p)).dataobj)
    else:
        try:
            im = Image.open(p)
            if im.mode in ("I;16", "I;16B", "I;16L", "I", "F"):  # 16-bit / float medical PNG, TIFF: keep the range
                a = np.asarray(im, dtype=np.float64)
            else:
                a = np.asarray(im.convert("L"), dtype=np.float64)
        except OSError as e:
            raise PaperFigError(f"cannot read {p} as an image: {e}") from e
    a = np.squeeze(a)
    if a.ndim == 3:
        if slice_index is None:
            raise PaperFigError(f"{p} is a volume {a.shape}: pick a slice with --slice K (along the last axis)")
        if not 0 <= slice_index < a.shape[-1]:
            raise PaperFigError(f"--slice {slice_index} is outside 0..{a.shape[-1] - 1}")
        a = a[..., slice_index]
    if a.ndim != 2:
        raise PaperFigError(f"{p}: need a 2-D image, got shape {a.shape}")
    if min(a.shape) < MIN_SIDE:
        raise PaperFigError(f"{p}: {a.shape} is too small for a k-space picture (at least {MIN_SIDE} px a side)")
    a = a.astype(np.complex128 if np.iscomplexobj(a) else np.float64)
    if not np.isfinite(a).all():
        raise PaperFigError(f"{p}: the image has NaN or infinite values")
    if np.ptp(np.abs(a)) == 0:
        raise PaperFigError(f"{p}: the image is constant — nothing to transform")
    return a


def fft2c(x):
    return np.fft.fftshift(np.fft.fft2(np.fft.ifftshift(x), norm="ortho"))


def ifft2c(k):
    return np.fft.fftshift(np.fft.ifft2(np.fft.ifftshift(k), norm="ortho"))


def mask(shape, pattern: str = "random", accel: float = 4.0, acs: float = 0.08, seed: int = 0) -> np.ndarray:
    """A sampling mask (True = sampled), centred like fft2c's k-space. Cartesian patterns sample whole phase-encode
    lines (columns) with `acs` of them fully sampled at the centre. `radial` rasterises spokes through the centre;
    `variable-density` samples points with a Gaussian density plus a centre disc. The sampled fraction is close to
    1 / accel."""
    if pattern not in PATTERNS:
        raise PaperFigError(f"pattern must be one of {', '.join(PATTERNS)}, got {pattern!r}")
    if not accel > 1:
        raise PaperFigError(f"acceleration must be above 1, got {accel}")
    if not 0 <= acs < 0.5:
        raise PaperFigError(f"the ACS fraction must be in [0, 0.5), got {acs}")
    h, w = shape
    rng = np.random.default_rng(seed)
    m = np.zeros(shape, bool)
    if pattern in ("random", "equispaced"):
        n_acs = int(round(w * acs))
        c = w // 2
        centre = np.zeros(w, bool)
        centre[c - n_acs // 2: c - n_acs // 2 + n_acs] = True
        want = max(int(round(w / accel)), int(centre.sum()) + 1)
        rest = np.flatnonzero(~centre)
        need = min(want - int(centre.sum()), rest.size)
        lines = centre.copy()
        if pattern == "equispaced":
            step = max(1, int(round(rest.size / max(need, 1))))
            lines[rest[::step][:need]] = True
        else:
            lines[rng.choice(rest, need, replace=False)] = True
        m[:, lines] = True
    elif pattern == "radial":
        yy, xx = np.mgrid[:h, :w]
        cy, cx = h / 2, w / 2
        r = np.hypot(yy - cy, xx - cx)
        th = np.arctan2(yy - cy, xx - cx) % np.pi
        n = max(4, int(round(np.pi / 2 * max(h, w) / accel)))
        lo, hi = 1, n * 4  # spokes: the fewest whose union reaches the fraction
        while lo < hi:
            mid = (lo + hi) // 2
            ang = np.arange(mid) * np.pi / mid
            d = np.min(np.abs(((th[..., None] - ang) + np.pi / 2) % np.pi - np.pi / 2), axis=-1)
            frac = ((d * np.maximum(r, 1) <= 0.5) | (r <= 1.5)).mean()
            lo, hi = (mid + 1, hi) if frac < 1 / accel else (lo, mid)
        ang = np.arange(lo) * np.pi / lo
        d = np.min(np.abs(((th[..., None] - ang) + np.pi / 2) % np.pi - np.pi / 2), axis=-1)
        m = (d * np.maximum(r, 1) <= 0.5) | (r <= 1.5)
    else:
        yy, xx = np.mgrid[:h, :w]
        r = np.hypot((yy - h / 2) / (h / 2), (xx - w / 2) / (w / 2))
        centre = r <= max(acs, 0.02) * 2
        dens = np.exp(-(r ** 2) / (2 * 0.3 ** 2))
        target = max(h * w / accel - centre.sum(), 0)
        scale = target / dens[~centre].sum()
        for _ in range(30):  # clipping at 1 loses mass near the centre: raise the scale until the expected count fits
            got = np.clip(dens * scale, 0, 1)[~centre].sum()
            if got >= target * 0.995 or got == (~centre).sum():
                break
            scale *= target / max(got, 1e-9)
        m = centre | (rng.random(shape) < np.clip(dens * scale, 0, 1))
    return m


def coil_maps(shape, n: int = 8) -> np.ndarray:
    """Smooth simulated sensitivities (n, h, w): coils evenly spaced on an ellipse around the field of view, Gaussian
    fall-off and a slow phase ramp, normalised to unit root-sum-of-squares."""
    if not 1 <= n <= 32:
        raise PaperFigError(f"coils must be 1–32, got {n}")
    h, w = shape
    yy, xx = np.mgrid[:h, :w]
    out = []
    for i in range(n):
        a = 2 * np.pi * i / n
        cy, cx = h / 2 + 0.6 * h * np.sin(a), w / 2 + 0.6 * w * np.cos(a)
        d2 = ((yy - cy) / h) ** 2 + ((xx - cx) / w) ** 2
        out.append(np.exp(-d2 / (2 * 0.35 ** 2)) * np.exp(1j * (np.pi * (xx * np.cos(a) / w + yy * np.sin(a) / h))))
    s = np.array(out)
    return s / np.sqrt((np.abs(s) ** 2).sum(0, keepdims=True))


def _png(a, path, lo=None, hi=None):
    a = np.abs(a).astype(np.float64)
    lo = float(a.min()) if lo is None else lo
    hi = float(a.max()) if hi is None else hi
    v = np.clip((a - lo) / (hi - lo if hi > lo else 1.0), 0, 1)
    Image.fromarray((v * 255 + 0.5).astype(np.uint8), "L").save(path)
    return {"lo": round(lo, 6), "hi": round(hi, 6)}


def make(image_path, out_dir, pattern="random", accel=4.0, acs=0.08, coils=0, seed=0, recon=None, zoom=None,
         slice_index=None, source=None) -> dict:
    """Write the pictures and RUN-ready `data.json` (each file: what it shows, how it was computed, what is simulated)."""
    x = load(image_path, slice_index)
    if zoom:  # checked before anything is written: a bad zoom must not leave half an output
        zx, zy, zw, zh = zoom
        H, W = x.shape
        if not (0 <= zx < W and 0 <= zy < H and zw > 4 and zh > 4 and zx + zw <= W and zy + zh <= H):
            raise PaperFigError(f"--zoom {zoom} must lie inside the {W}×{H} image")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    ref = np.abs(x)
    top = float(np.percentile(ref, 99.5)) or float(ref.max())
    k = fft2c(x)
    m = mask(x.shape, pattern, accel, acs, seed)
    ku = k * m
    zf = ifft2c(ku)
    zf_mag = np.abs(zf)
    logk = np.log1p(np.abs(k))
    psf = np.abs(ifft2c(m.astype(np.float64)))
    psf = (psf / psf.max()) ** 0.4
    src = str(Path(image_path).name) + (f" (slice {slice_index})" if slice_index is not None else "")
    by = source or "the given image"
    got = 1 / max(float(m.mean()), 1e-9)  # the acceleration the mask has, which the caption states
    if abs(got - accel) / accel > 0.1:
        r_txt = f"R = {got:.2g}, {m.mean():.1%} sampled (R = {accel:g} asked; the centre region sets a floor)"
    else:
        r_txt = f"R = {accel:g}"
    mask_note = (f"{pattern}, {r_txt}" + (f", {acs:.0%} ACS lines" if pattern in ("random", "equispaced") else "")
                 + f", seed {seed}")
    files = {}

    def put(name, arr, what, computed, simulated=(), **scale):
        files[name] = {"what": what, "computed": computed, "simulated": list(simulated),
                       "scale": _png(arr, out / name, **scale)}

    put("image.png", ref, "the reference image (magnitude)", f"{src}, clipped at its 99.5th percentile", lo=0.0, hi=top)
    put("kspace.png", logk, "its k-space, log(1 + |k|)", "centred 2-D FFT of the image")
    put("mask.png", m.astype(float), "the sampling mask (white = sampled)", "simulated: " + mask_note, ["mask"], lo=0.0, hi=1.0)
    put("kspace_under.png", np.log1p(np.abs(ku)), "the undersampled k-space, log(1 + |k|)", "k-space × mask", ["mask"],
        lo=float(logk.min()), hi=float(logk.max()))
    put("zero_filled.png", zf_mag, "the zero-filled reconstruction", "inverse FFT of the undersampled k-space", ["mask"],
        lo=0.0, hi=top)
    put("psf.png", psf, "the mask's point-spread function (gamma 0.4)", "|inverse FFT of the mask|, peak-normalised",
        ["mask"], lo=0.0, hi=1.0)
    hh, ww = m.shape
    c = max(8, min(hh, ww) // 8)  # the PSF's centre, ×4: a Cartesian PSF is a one-pixel line at full size
    put("psf_centre.png", np.kron(psf[hh // 2 - c: hh // 2 + c, ww // 2 - c: ww // 2 + c], np.ones((4, 4))),
        f"the point-spread function's central {2 * c}×{2 * c} px, ×4", "crop of psf.png", ["mask"], lo=0.0, hi=1.0)
    err_zf = np.abs(zf_mag - ref)
    err_top = float(np.percentile(err_zf, 99.5)) or float(err_zf.max()) or 1.0
    put("error_zero_filled.png", err_zf, "|zero-filled − reference|", f"error map, shared scale 0–{err_top:.4g}",
        ["mask"], lo=0.0, hi=err_top)
    metrics = {"sampled_fraction": round(float(m.mean()), 4),
               "nrmse_zero_filled": round(float(np.linalg.norm(zf_mag - ref) / np.linalg.norm(ref)), 4)}
    if recon is not None:
        r = np.abs(load(recon, slice_index))
        if r.shape != ref.shape:
            raise PaperFigError(f"the reconstruction is {r.shape}, the reference {ref.shape} — they must match")
        rs = r * (ref.mean() / r.mean()) if r.mean() > 0 else r  # same intensity scale as the reference
        put("recon.png", rs, "the given reconstruction", f"{Path(recon).name}, scaled to the reference's mean",
            lo=0.0, hi=top)
        put("error_recon.png", np.abs(rs - ref), "|reconstruction − reference|",
            f"error map, same scale as the zero-filled error (0–{err_top:.4g})", lo=0.0, hi=err_top)
        metrics["nrmse_recon"] = round(float(np.linalg.norm(rs - ref) / np.linalg.norm(ref)), 4)
    if coils:
        s = coil_maps(x.shape, coils)
        for i in range(coils):
            put(f"sens_{i + 1}.png", np.abs(s[i]), f"coil {i + 1} sensitivity (magnitude)", "simulated Gaussian coil",
                ["coil sensitivities"], lo=0.0, hi=1.0)
            put(f"coil_{i + 1}.png", np.abs(s[i] * x), f"coil {i + 1} image", "sensitivity × image",
                ["coil sensitivities"], lo=0.0, hi=top)
    if zoom:
        for name in [n for n in list(files) if n in ("image.png", "zero_filled.png", "recon.png", "error_zero_filled.png",
                                                       "error_recon.png")]:
            im = Image.open(out / name)
            crop = im.crop((zx, zy, zx + zw, zy + zh)).resize((zw * 4, zh * 4), Image.NEAREST)
            z = name.replace(".png", "_zoom.png")
            crop.save(out / z)
            files[z] = dict(files[name], what=files[name]["what"] + f", zoomed ×4 at x {zx}, y {zy}, {zw}×{zh}")
    sim = sorted({s for f in files.values() for s in f["simulated"]})
    parts = (["the sampling mask (" + mask_note + ")"] if "mask" in sim else []) + \
        (["the coil sensitivities"] if "coil sensitivities" in sim else [])
    note = f"MR images computed from {by}" + (f"; {' and '.join(parts)} {'are' if len(parts) > 1 else 'is'} simulated" if parts else "") + "."
    data = {"source": by, "image": src, "metrics": metrics, "caption_note": note, "files": files}
    (out / "data.json").write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    return data
