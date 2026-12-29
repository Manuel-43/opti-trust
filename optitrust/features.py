"""Turn the photos of one part into a set of numbers (features).

Each part folder can hold up to four photos, named by lighting mode:
    brightfield.*  diffuse white light (overall look, marking)
    raking.*       light skimming the surface at a low angle (texture, sanding marks)
    crosspol.*     crossed polarizers on light and lens (removes glare, shows the coating itself)
    uv.*           365 nm UV light (re-coating materials often glow differently)
Missing modes are allowed; their features come back as NaN.

Calibration: a part folder may contain session.txt naming its photo session. If
<data>/sessions/<session>/<mode>.* exists (a photo of a gray card under that light),
each image is scaled so the card reads 0.5. This cancels lighting drift between sessions.
"""
from pathlib import Path

import cv2
import numpy as np
from skimage.feature import graycomatrix, graycoprops

MODES = ("brightfield", "raking", "crosspol", "uv")
IMG_EXT = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".bmp"}
EPS = 1e-6
CARD_TARGET = 0.5


def find_mode_file(folder: Path, mode: str):
    if not folder.is_dir():
        return None
    for f in sorted(folder.iterdir()):
        if f.stem.lower() == mode and f.suffix.lower() in IMG_EXT:
            return f
    return None


def load_gray(path: Path, size: int = 512, crop: float = 0.8, gain: float = 1.0) -> np.ndarray:
    img = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if img is None:
        raise ValueError(f"Could not read {path}")
    h, w = img.shape
    s = int(min(h, w) * crop)
    y0, x0 = (h - s) // 2, (w - s) // 2
    img = img[y0:y0 + s, x0:x0 + s]
    out = cv2.resize(img, (size, size), interpolation=cv2.INTER_AREA).astype(np.float32) / 255.0
    return out * gain


def card_levels(session_dir: Path) -> dict:
    """Mean brightness of the gray-card photo for each lighting mode in one session."""
    levels = {}
    for mode in MODES:
        f = find_mode_file(session_dir, mode)
        if f is not None:
            levels[mode] = float(load_gray(f, size=256, crop=0.5).mean())
    return levels


def session_gains(data_root: Path, part_dir: Path) -> dict:
    """Per-mode brightness correction for this part, or {} if no calibration is available."""
    tag = part_dir / "session.txt"
    if not tag.is_file():
        return {}
    text = tag.read_text().strip()
    session = text.splitlines()[0].strip() if text else ""
    if not session:
        return {}
    levels = card_levels(data_root / "sessions" / session)
    return {m: CARD_TARGET / v for m, v in levels.items() if v > 0.02}


def orientation_coherence(g: np.ndarray) -> float:
    """0 = texture points every direction (moulded), 1 = all one direction (sanding scratches)."""
    gx = cv2.Sobel(g, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(g, cv2.CV_32F, 0, 1, ksize=3)
    jxx, jyy, jxy = float((gx * gx).sum()), float((gy * gy).sum()), float((gx * gy).sum())
    return float(np.sqrt((jxx - jyy) ** 2 + 4 * jxy ** 2) / (jxx + jyy + EPS))


def sharpness(g: np.ndarray) -> float:
    """Fine-detail energy (variance of the Laplacian)."""
    return float(cv2.Laplacian(g, cv2.CV_32F).var())


def local_roughness(g: np.ndarray) -> float:
    mu = cv2.GaussianBlur(g, (0, 0), 3)
    return float(np.sqrt(np.maximum(cv2.GaussianBlur(g * g, (0, 0), 3) - mu * mu, 0)).mean())


def glcm_props(g: np.ndarray) -> dict:
    q = np.clip(g * 31, 0, 31).astype(np.uint8)
    m = graycomatrix(q, distances=[1, 3], angles=[0, np.pi / 4, np.pi / 2, 3 * np.pi / 4],
                     levels=32, symmetric=True, normed=True)
    return {p: float(graycoprops(m, p).mean()) for p in ("contrast", "homogeneity", "energy")}


def part_features(part_dir: Path, gains: dict = None) -> dict:
    gains = gains or {}
    imgs = {}
    for mode in MODES:
        f = find_mode_file(part_dir, mode)
        imgs[mode] = load_gray(f, gain=gains.get(mode, 1.0)) if f else None

    nan = float("nan")
    feats = {}

    r = imgs["raking"]
    if r is not None:
        feats["raking_coherence"] = orientation_coherence(r)
        feats["raking_sharpness"] = sharpness(r)
        feats["raking_roughness"] = local_roughness(r)
        for k, v in glcm_props(r).items():
            feats[f"raking_glcm_{k}"] = v
    else:
        for k in ("coherence", "sharpness", "roughness", "glcm_contrast", "glcm_homogeneity", "glcm_energy"):
            feats[f"raking_{k}"] = nan

    b, c = imgs["brightfield"], imgs["crosspol"]
    feats["bright_mean"] = float(b.mean()) if b is not None else nan
    feats["bright_std"] = float(b.std()) if b is not None else nan
    feats["crosspol_mean"] = float(c.mean()) if c is not None else nan
    # Glare removed by crossed polarizers = how glossy the top coating is.
    feats["gloss_ratio"] = float(b.mean() / (c.mean() + EPS)) if (b is not None and c is not None) else nan

    u = imgs["uv"]
    feats["uv_mean"] = float(u.mean()) if u is not None else nan
    feats["uv_patchiness"] = float(cv2.GaussianBlur(u, (0, 0), 8).std()) if u is not None else nan
    return feats
