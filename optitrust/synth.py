"""Synthetic chip-top photos for testing the pipeline before real parts arrive.

These are NOT real data. They only check that the code runs end to end.

Groups written by generate():
    authorized/   clean parts (fine random moulding texture, glossy coating, crisp marking)
    tampered/     positive controls: authorized parts deliberately sanded, re-coated, or both
    unverified/   marketplace parts: a mix, including untouched ones (unverified is not fake)
    sessions/     gray-card photos per session; parts carry session.txt
    repeat/       three authorized parts photographed again in a second session
Two sessions with different light levels mimic lighting drift, so calibration matters.
"""
from pathlib import Path

import cv2
import numpy as np

SIZE = 512
SESSIONS = {"s1": 1.0, "s2": 0.82}


def _texture(rng, sigma, amp):
    return cv2.GaussianBlur(rng.normal(0, 1, (SIZE, SIZE)).astype(np.float32), (0, 0), sigma) * amp


def _scratches(rng, n=180):
    img = np.zeros((SIZE, SIZE), np.float32)
    theta = rng.uniform(0, np.pi)
    for _ in range(n):
        t = theta + rng.normal(0, 0.05)
        cx, cy = rng.uniform(0, SIZE, 2)
        L = rng.uniform(60, 260)
        dx, dy = np.cos(t) * L / 2, np.sin(t) * L / 2
        cv2.line(img, (int(cx - dx), int(cy - dy)), (int(cx + dx), int(cy + dy)), float(rng.uniform(0.5, 1)), 1)
    return cv2.GaussianBlur(img, (0, 0), 0.8)


def _marking(blur, offset):
    m = np.zeros((SIZE, SIZE), np.uint8)
    cv2.putText(m, "IC 328P", (110 + offset, 230), cv2.FONT_HERSHEY_SIMPLEX, 2.2, 255, 5, cv2.LINE_AA)
    cv2.putText(m, "2614", (170 + offset, 320), cv2.FONT_HERSHEY_SIMPLEX, 1.6, 255, 4, cv2.LINE_AA)
    m = m.astype(np.float32) / 255.0
    return cv2.GaussianBlur(m, (0, 0), blur) if blur > 0 else m


def make_part(part_seed: int, kind: str, noise_seed: int, gain: float = 1.0) -> dict:
    """kind: clean | sanded | recoated | both. The part's surface comes from part_seed;
    each photo session adds its own noise (noise_seed) and light level (gain)."""
    rng = np.random.default_rng(part_seed)
    nr = np.random.default_rng(noise_seed)
    sanded, recoated = kind in ("sanded", "both"), kind in ("recoated", "both")

    height = _texture(rng, 1.5, 0.6)
    scr = _scratches(rng)
    if sanded:
        height = height + scr * 0.9
    gloss = rng.normal(0.08 if recoated else 0.22, 0.03)
    uv = rng.normal(0.22 if recoated else 0.06, 0.03)
    patch = _texture(rng, 25, 0.8 if recoated else 0.15)
    albedo = 0.16 + 0.03 * height
    mark = _marking(blur=1.6 if (sanded or recoated) else 0.0, offset=int(rng.integers(-6, 7)))
    noise = lambda: nr.normal(0, 0.015, (SIZE, SIZE)).astype(np.float32)

    gy, gx = np.gradient(height)
    raking = 0.35 + 0.9 * gx + 0.2 * gy + 0.4 * mark + noise()
    crosspol = albedo + 0.55 * mark + noise()
    bright = crosspol + max(gloss, 0.01) + noise()
    uvimg = max(uv, 0.0) * (1 + patch) + 0.1 * mark + noise()
    return {k: np.clip(v * gain, 0, 1) for k, v in
            dict(brightfield=bright, raking=raking, crosspol=crosspol, uv=uvimg).items()}


def _write(folder: Path, imgs: dict, session: str):
    folder.mkdir(parents=True, exist_ok=True)
    for mode, img in imgs.items():
        cv2.imwrite(str(folder / f"{mode}.png"), (img * 255).astype(np.uint8))
    (folder / "session.txt").write_text(session + "\n")


def generate(root: Path, n_auth: int = 20, n_tamper: int = 10, n_unver: int = 20, seed: int = 7) -> Path:
    root = Path(root)
    rng = np.random.default_rng(seed)
    for s, gain in SESSIONS.items():
        d = root / "sessions" / s
        d.mkdir(parents=True, exist_ok=True)
        for mode in ("brightfield", "raking", "crosspol", "uv"):
            card = np.clip(0.5 * gain + rng.normal(0, 0.01, (SIZE, SIZE)), 0, 1)
            cv2.imwrite(str(d / f"{mode}.png"), (card * 255).astype(np.uint8))

    sess = list(SESSIONS)
    plan = ([("authorized", "clean")] * n_auth
            + [("tampered", ["sanded", "recoated", "both"][i % 3]) for i in range(n_tamper)]
            + [("unverified", str(rng.choice(["clean", "sanded", "recoated", "both"], p=[.4, .2, .2, .2])))
               for _ in range(n_unver)])
    counters = {}
    for idx, (group, kind) in enumerate(plan):
        counters[group] = counters.get(group, 0) + 1
        part_id = f"{group[:4]}{counters[group]:02d}"
        part_seed = seed * 1000 + idx
        s = sess[idx % 2]
        _write(root / group / part_id, make_part(part_seed, kind, part_seed + 1, SESSIONS[s]), s)
        if group == "authorized" and counters[group] <= 3:
            for j, rs in enumerate(sess):
                _write(root / "repeat" / part_id / f"shoot{j + 1}",
                       make_part(part_seed, kind, part_seed + 100 + j, SESSIONS[rs]), rs)
    return root
