"""Magical background effects for story Reels: floating golden light particles drifting up, twinkling
star sparkles and a warm glow at the bottom. Rendered once as a seamless transparent loop (numpy),
overlaid on the whole Reel."""
import subprocess
from pathlib import Path

import numpy as np


def _blob(r: int, soft: float) -> np.ndarray:
    y, x = np.mgrid[-r:r + 1, -r:r + 1]
    d = np.sqrt(x * x + y * y) / r
    return np.clip(1 - d, 0, 1) ** soft


def _star(r: int) -> np.ndarray:
    y, x = np.mgrid[-r:r + 1, -r:r + 1].astype(float)
    cross = np.exp(-np.abs(x) / 1.2) * np.exp(-np.abs(y) / (r / 2.5)) + np.exp(-np.abs(y) / 1.2) * np.exp(-np.abs(x) / (r / 2.5))
    core = np.exp(-(x * x + y * y) / 4)
    return np.clip(cross * 0.8 + core, 0, 1)


def _stamp(img: np.ndarray, patch: np.ndarray, cx: float, cy: float, color, alpha: float) -> None:
    H, W = img.shape[:2]
    r = patch.shape[0] // 2
    x0, y0 = int(cx) - r, int(cy) - r
    xs, ys = max(0, x0), max(0, y0)
    xe, ye = min(W, x0 + patch.shape[1]), min(H, y0 + patch.shape[0])
    if xs >= xe or ys >= ye:
        return
    p = patch[ys - y0:ye - y0, xs - x0:xe - x0] * alpha
    a = img[ys:ye, xs:xe, 3]
    for c in range(3):
        img[ys:ye, xs:xe, c] = img[ys:ye, xs:xe, c] * (1 - p) + color[c] * p
    img[ys:ye, xs:xe, 3] = a + p * (1 - a)


def build_loop(out: Path, w: int, h: int, fps: int, seconds: int = 12, seed: int = 3) -> Path:
    W, H = w // 2, h // 2  # drawn at half size, scaled up when overlaid (particles are soft anyway)
    rng = np.random.default_rng(seed)
    n = seconds * fps
    motes = [dict(x=rng.uniform(0, W), y=rng.uniform(0, H), r=int(rng.integers(3, 9)), sway=rng.uniform(4, 14),
                  ph=rng.uniform(0, 6.28), tw=int(rng.integers(1, 4)), a=rng.uniform(0.35, 0.8),
                  col=(255, int(rng.integers(190, 235)), int(rng.integers(90, 160)))) for _ in range(38)]
    stars = [dict(x=rng.uniform(0, W), y=rng.uniform(0, H * 0.55), r=int(rng.integers(5, 10)),
                  tw=int(rng.integers(2, 6)), ph=rng.uniform(0, 6.28)) for _ in range(18)]
    blobs = {r: _blob(r, 1.6) for r in range(3, 9)}
    sparks = {r: _star(r) for r in range(5, 10)}
    glow_y = np.linspace(0, 1, H)[:, None] ** 3 * 0.22  # warm diya-like glow rising from the bottom
    proc = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{W}x{H}",
                             "-r", str(fps), "-i", "-", "-c:v", "qtrle", "-pix_fmt", "argb", str(out)], stdin=subprocess.PIPE)
    for f in range(n):
        t = f / n  # 0..1 over the loop, every motion is periodic in t
        img = np.zeros((H, W, 4), np.float32)
        img[..., 0], img[..., 1], img[..., 2] = 255, 150, 50
        img[..., 3] = np.broadcast_to(glow_y, (H, W))
        for m in motes:
            y = (m["y"] - t * (H + 40)) % (H + 40) - 20
            x = m["x"] + m["sway"] * np.sin(2 * np.pi * 2 * t + m["ph"])
            a = m["a"] * (0.6 + 0.4 * np.sin(2 * np.pi * m["tw"] * t + m["ph"]))
            _stamp(img, blobs[m["r"]], x, y, m["col"], a)
        for s in stars:
            a = max(0.0, np.sin(2 * np.pi * s["tw"] * t + s["ph"])) ** 3
            if a > 0.02:
                _stamp(img, sparks[s["r"]], s["x"], s["y"], (255, 250, 230), a)
        img[..., 3] *= 255
        proc.stdin.write(np.clip(img, 0, 255).astype(np.uint8).tobytes())
    proc.stdin.close()
    if proc.wait():
        raise RuntimeError("particle loop encode failed")
    return out
