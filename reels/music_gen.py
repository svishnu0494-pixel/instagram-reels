"""Original, copyright-free background music for story Reels: a soft tanpura drone with a slow
bansuri-like flute melody in raga Mohanam (S R G P D). Generated from scratch with numpy."""
import wave
from pathlib import Path

import numpy as np

SR = 44100


def _env(n: int, attack: float, release: float) -> np.ndarray:
    e = np.ones(n)
    a, r = int(attack * SR), int(release * SR)
    e[:a] = np.linspace(0, 1, a)
    e[-r:] *= np.linspace(1, 0, r)
    return e


def _tanpura(seconds: float, sa: float, rng) -> np.ndarray:
    n = int(seconds * SR)
    out = np.zeros(n)
    pluck = [sa * 1.5 / 2, sa, sa, sa / 2]  # Pa (low), Sa, Sa, Sa (low)
    t_step, t = 1.1, 0.0
    i = 0
    while t < seconds:
        f = pluck[i % 4]
        L = int(4.0 * SR)
        tt = np.arange(L) / SR
        tone = sum((0.6 ** k) * np.sin(2 * np.pi * f * (k + 1) * tt + rng.uniform(0, 6)) for k in range(8))
        tone *= np.exp(-tt / 2.2) * _env(L, 0.01, 0.5)
        s = int(t * SR)
        e = min(n, s + L)
        out[s:e] += tone[:e - s]
        t += t_step
        i += 1
    return out / (np.abs(out).max() + 1e-9)


def _flute_note(f: float, dur: float, rng) -> np.ndarray:
    L = int(dur * SR)
    tt = np.arange(L) / SR
    vib = 1 + 0.006 * np.sin(2 * np.pi * 5.2 * tt) * np.clip(tt / 0.4, 0, 1)
    phase = 2 * np.pi * np.cumsum(f * vib) / SR
    tone = np.sin(phase) + 0.18 * np.sin(2 * phase) + 0.05 * np.sin(3 * phase)
    breath = np.convolve(rng.standard_normal(L), np.ones(30) / 30, "same") * 0.05
    return (tone + breath) * _env(L, min(0.12, dur / 3), min(0.35, dur / 2))


def make_track(out: Path, seconds: float = 100, seed: int = 7) -> Path:
    rng = np.random.default_rng(seed)
    sa = 196.0  # G3 as Sa
    ratios = [1, 9 / 8, 5 / 4, 3 / 2, 5 / 3]  # Mohanam
    scale = [sa * r * o for o in (1, 2) for r in ratios] + [sa * 4]
    n = int(seconds * SR)
    flute = np.zeros(n)
    t, idx = 1.5, 5
    while t < seconds - 2:
        phrase = rng.integers(3, 7)
        for _ in range(phrase):
            idx = int(np.clip(idx + rng.choice([-2, -1, -1, 1, 1, 2]), 2, len(scale) - 1))
            dur = float(rng.choice([0.45, 0.6, 0.9, 1.2]))
            note = _flute_note(scale[idx], dur * 1.15, rng)
            s = int(t * SR)
            if s >= n:  # a phrase can run past the end
                break
            e = min(n, s + len(note))
            flute[s:e] += note[:e - s]
            t += dur
        t += float(rng.uniform(1.5, 3.0))  # breathe between phrases
        idx = 5 if rng.random() < 0.5 else idx
    # simple room: a few echoes
    wet = flute.copy()
    for d, g in ((0.11, 0.35), (0.23, 0.22), (0.41, 0.12)):
        k = int(d * SR)
        wet[k:] += flute[:-k] * g
    mix = 0.55 * _tanpura(seconds, sa / 2, rng) + 0.45 * wet / (np.abs(wet).max() + 1e-9)
    mix *= _env(n, 2.0, 3.0)
    mix = (mix / (np.abs(mix).max() + 1e-9) * 0.8 * 32767).astype(np.int16)
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(mix.tobytes())
    return out
