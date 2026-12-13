"""MR data pictures computed from a real image (2026-12-13): masks hit their rate, the maths is the textbook one,
and data.json says what is simulated."""
import json

import numpy as np
import pytest
from PIL import Image

from paperfig import mri as M
from paperfig.errors import PaperFigError


def _phantom(h=96, w=128):
    yy, xx = np.mgrid[:h, :w]
    a = ((yy - h / 2) / (0.4 * h)) ** 2 + ((xx - w / 2) / (0.4 * w)) ** 2 < 1
    b = ((yy - h / 2) / (0.15 * h)) ** 2 + ((xx - w / 2.5) / (0.1 * w)) ** 2 < 1
    return a * 0.6 + b * 0.4


@pytest.mark.parametrize("pattern", M.PATTERNS)
@pytest.mark.parametrize("shape", [(96, 128), (128, 64)])  # landscape and portrait, not square
def test_masks_sample_about_one_over_r_and_keep_the_centre(pattern, shape):
    for accel in (2, 4, 8):
        m = M.mask(shape, pattern, accel, 0.08, seed=1)
        assert m.shape == shape
        assert abs(m.mean() - 1 / accel) < 0.25 / accel, (pattern, accel, m.mean())
        assert m[shape[0] // 2, shape[1] // 2]  # the k-space centre is always sampled
    if pattern in ("random", "equispaced"):
        m = M.mask(shape, pattern, 4, 0.1, seed=1)
        c = shape[1] // 2
        assert m[:, c - 2: c + 3].all()  # ACS lines
        assert (m == m[0]).all()  # whole phase-encode lines


def test_masks_are_deterministic_per_seed():
    a, b = M.mask((64, 64), "random", 4, seed=3), M.mask((64, 64), "random", 4, seed=3)
    assert (a == b).all() and not (a == M.mask((64, 64), "random", 4, seed=4)).all()


def test_full_sampling_gives_the_image_back_and_the_psf_peaks_at_the_centre(tmp_path):
    x = _phantom()
    assert np.allclose(M.ifft2c(M.fft2c(x)).real, x, atol=1e-9)
    np.save(tmp_path / "x.npy", x)
    d = M.make(tmp_path / "x.npy", tmp_path / "o", "equispaced", accel=4, coils=2)
    psf = np.asarray(Image.open(tmp_path / "o" / "psf.png"))
    assert np.unravel_index(psf.argmax(), psf.shape) == (x.shape[0] // 2, x.shape[1] // 2)
    assert 0 < d["metrics"]["nrmse_zero_filled"] < 1
    for name in d["files"]:
        assert (tmp_path / "o" / name).is_file()
        if name != "psf_centre.png":  # every full picture keeps the image's size
            assert Image.open(tmp_path / "o" / name).size[::-1] == x.shape, name


def test_data_json_says_what_is_simulated(tmp_path):
    Image.fromarray((_phantom() * 255).astype(np.uint8)).convert("RGB").save(tmp_path / "x.png")  # colour → grey
    d = M.make(tmp_path / "x.png", tmp_path / "o", "radial", 4, coils=3, source="a phantom")
    assert d["files"]["image.png"]["simulated"] == []
    assert d["files"]["mask.png"]["simulated"] == ["mask"]
    assert d["files"]["sens_1.png"]["simulated"] == ["coil sensitivities"]
    assert "a phantom" in d["caption_note"] and "mask" in d["caption_note"] and "coil" in d["caption_note"]
    assert json.loads((tmp_path / "o" / "data.json").read_text())["caption_note"] == d["caption_note"]
    d2 = M.make(tmp_path / "x.png", tmp_path / "o2", "random", 4)
    assert "coil" not in d2["caption_note"] and " is simulated" in d2["caption_note"]


def test_a_given_reconstruction_shares_the_error_scale_and_must_match(tmp_path):
    x = _phantom()
    np.save(tmp_path / "x.npy", x)
    np.save(tmp_path / "good.npy", x * 2.0 + 0.01 * np.random.default_rng(0).standard_normal(x.shape))
    d = M.make(tmp_path / "x.npy", tmp_path / "o", recon=tmp_path / "good.npy", zoom=(10, 10, 30, 20))
    f = d["files"]
    assert f["error_recon.png"]["scale"] == f["error_zero_filled.png"]["scale"]
    assert d["metrics"]["nrmse_recon"] < d["metrics"]["nrmse_zero_filled"]  # rescaled to the reference first
    assert Image.open(tmp_path / "o" / "recon_zoom.png").size == (120, 80)
    np.save(tmp_path / "bad.npy", np.ones((10, 10)))
    with pytest.raises(PaperFigError, match="too small"):
        M.make(tmp_path / "x.npy", tmp_path / "o3", recon=tmp_path / "bad.npy")
    with pytest.raises(PaperFigError, match="inside"):
        M.make(tmp_path / "x.npy", tmp_path / "o4", zoom=(120, 10, 30, 20))


def test_bad_inputs_fail_loudly(tmp_path):
    np.save(tmp_path / "flat.npy", np.ones((64, 64)))
    np.save(tmp_path / "vol.npy", np.random.default_rng(0).random((64, 64, 5)))
    np.save(tmp_path / "nan.npy", np.full((64, 64), np.nan))
    with pytest.raises(PaperFigError, match="constant"):
        M.load(tmp_path / "flat.npy")
    with pytest.raises(PaperFigError, match="--slice"):
        M.load(tmp_path / "vol.npy")
    assert M.load(tmp_path / "vol.npy", 2).shape == (64, 64)
    with pytest.raises(PaperFigError, match="outside"):
        M.load(tmp_path / "vol.npy", 9)
    with pytest.raises(PaperFigError, match="NaN"):
        M.load(tmp_path / "nan.npy")
    with pytest.raises(PaperFigError, match="no image"):
        M.load(tmp_path / "missing.png")
    with pytest.raises(PaperFigError, match="above 1"):
        M.mask((64, 64), "random", 1.0)
    with pytest.raises(PaperFigError, match="pattern"):
        M.mask((64, 64), "spiral", 4)


def test_complex_input_keeps_its_phase(tmp_path):
    x = _phantom() * np.exp(1j * np.linspace(0, np.pi, 128))[None, :]
    np.save(tmp_path / "c.npy", x)
    d = M.make(tmp_path / "c.npy", tmp_path / "o", "random", 2)
    assert np.allclose(M.ifft2c(M.fft2c(M.load(tmp_path / "c.npy"))), x)
    assert d["metrics"]["sampled_fraction"] == pytest.approx(0.5, abs=0.05)


def test_review_fixes_16_bit_achieved_r_recon_slice_and_zoom_first(tmp_path):
    a = (_phantom() * 60000).astype(np.uint16)
    Image.fromarray(a).save(tmp_path / "x16.png")
    assert M.load(tmp_path / "x16.png").max() > 50000  # not clipped to 255
    np.save(tmp_path / "x.npy", _phantom())
    d = M.make(tmp_path / "x.npy", tmp_path / "o", "equispaced", accel=1000, acs=0.08)
    assert "R = 1000 asked" in d["caption_note"]  # the caption states what the mask has
    assert "R = 4," in M.make(tmp_path / "x.npy", tmp_path / "o1", "random", accel=4)["caption_note"]
    vol = np.stack([_phantom()] * 3, -1)
    np.save(tmp_path / "v.npy", vol)
    np.save(tmp_path / "rv.npy", vol * 1.1)
    assert "nrmse_recon" in M.make(tmp_path / "v.npy", tmp_path / "o2", recon=tmp_path / "rv.npy", slice_index=1)["metrics"]
    with pytest.raises(PaperFigError, match="inside"):
        M.make(tmp_path / "x.npy", tmp_path / "o3", zoom=(500, 0, 10, 10))
    assert not (tmp_path / "o3").exists()
