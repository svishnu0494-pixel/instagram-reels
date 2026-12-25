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


# ---------- 5 PM facts Reel: a curious, suspenseful beat ----------
def _pluck(f: float, dur: float = 0.9) -> np.ndarray:
    """Marimba-like note: a soft body with a quick bright tap."""
    tt = np.arange(int(dur * SR)) / SR
    tone = (np.sin(2 * np.pi * f * tt) * np.exp(-tt * 6) + 0.35 * np.sin(2 * np.pi * 4 * f * tt) * np.exp(-tt * 22)
            + 0.2 * np.sin(2 * np.pi * 2 * f * tt) * np.exp(-tt * 9))
    return tone * _env(len(tt), 0.003, 0.1)


def _pad(freqs: list[float], dur: float) -> np.ndarray:
    tt = np.arange(int(dur * SR)) / SR
    tone = sum(np.sin(2 * np.pi * f * d * tt) + 0.3 * np.sin(4 * np.pi * f * d * tt) for f in freqs for d in (0.997, 1.003))
    return tone / (2.6 * len(freqs)) * _env(len(tt), min(0.4, dur / 3), min(0.5, dur / 3))


def _kick() -> np.ndarray:
    tt = np.arange(int(0.35 * SR)) / SR
    return np.sin(2 * np.pi * np.cumsum(48 + 80 * np.exp(-tt * 35)) / SR) * np.exp(-tt * 11) * _env(len(tt), 0.002, 0.05)


def make_suspense(out: Path, durations: list[float], reveal: int, seed: int = 1) -> Path:
    """Original music that follows the script: a sparse heartbeat under the hook, one more layer as the question
    grows, a rise and a breath of silence just before line `reveal` (the answer), then a brighter, open ending.
    The seed (the date) changes the key, speed and pattern, so two days never sound the same."""
    rng = np.random.default_rng(seed)
    total = sum(durations)
    n = int(total * SR)
    mix = np.zeros(n)
    hook_end, answer = durations[0], sum(durations[:reveal])
    beat = 60 / float(rng.integers(98, 113))
    root = 220.0 * 2 ** (int(rng.integers(-3, 4)) / 12)
    note = lambda semis: root * 2 ** (semis / 12)  # noqa: E731
    dark = [[0, 3, 7], [-4, 0, 3], [5, 8, 12], [-5, -1, 2]]     # minor: i VI iv V
    bright = [[-4, 0, 3], [3, 7, 10], [-2, 2, 5], [3, 7, 10]]   # its relative major: VI III VII III
    pattern = rng.permutation([0, 1, 2, 1, 3, 2, 1, 2])

    def add(sound: np.ndarray, at: float, gain: float) -> None:
        s = int(at * SR)
        if 0 <= s < n:
            e = min(n, s + len(sound))
            mix[s:e] += gain * sound[:e - s]

    kick = _kick()

    def section(start: float, end: float, chords: list, opening: bool) -> None:
        t, step = start, 0
        while t < end - 0.05:
            chord = chords[(step // 8) % 4]
            progress = (t - start) / max(end - start, 0.1)
            hook = opening and t < hook_end
            if step % 8 == 0:
                length = min(beat * 4.2, end - t)
                add(_pad([note(c) for c in chord], length), t, 0.16 if opening else 0.26)
                add(_pad([note(chord[0] - 12)], length), t, 0.2)
            if step % 8 in ((0, 1) if hook else (0, 4)):  # heartbeat under the hook, then a steady pulse
                add(kick, t, 0.5)
            if not hook:
                tones = [*chord, chord[0] + 12]
                add(_pluck(note(tones[pattern[step % 8]] + 12)), t, 0.24 + 0.1 * progress)
                if not opening or progress > 0.45:
                    L = int(0.05 * SR)
                    tick = np.diff(rng.standard_normal(L + 1)) * np.exp(-np.arange(L) / SR * 90)
                    add(tick, t + beat / 4, 0.035)
            t += beat / 2
            step += 1

    section(0.0, answer - 0.3, dark, True)
    rise = min(1.8, answer - hook_end)
    if rise > 0.5:  # air and pitch climbing into the answer
        L = int((rise - 0.3) * SR)
        ramp = np.linspace(0, 1, L) ** 2
        air = np.diff(rng.standard_normal(L + 1)) * 0.06
        tone = 0.12 * np.sin(2 * np.pi * np.cumsum(np.linspace(note(0), note(12), L)) / SR)
        add((air + tone) * ramp * _env(L, 0.05, 0.03), answer - rise, 1.0)
    cut = slice(max(0, int((answer - 0.3) * SR)), max(0, int(answer * SR)))
    mix[cut] *= np.linspace(1, 0, len(mix[cut])) ** 2
    section(answer, total, bright, False)

    wet = mix.copy()  # small room
    for d, g in ((0.13, 0.22), (0.29, 0.12)):
        k = int(d * SR)
        wet[k:] += mix[:-k] * g
    wet[-int(1.2 * SR):] *= np.linspace(1, 0, int(1.2 * SR))
    wet = np.tanh(wet / (np.sqrt(np.mean(wet ** 2)) + 1e-9) * 0.14)  # even loudness from day to day
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((wet * 0.95 * 32767).astype(np.int16).tobytes())
    return out
