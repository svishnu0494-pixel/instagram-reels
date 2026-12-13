"""Subtle sound effects under the voice: a soft hit at the start, a whoosh on every picture change,
a pop on highlighted key words and a ding when the closing share/comment/follow line starts.

The sounds in sfx/ were made once with earshot (https://github.com/Leonxlnx/earshot, MIT; the sounds it
renders belong to whoever makes them), so the GitHub Actions run needs no extra package or model.
If anything here fails, the reel is made without effects.
"""
import random
import re
import subprocess
from pathlib import Path

SFX_DIR = Path(__file__).resolve().parent.parent / "sfx"


def _clean(text: str) -> str:
    return re.sub(r"[{}\\]", "", text)


def key_word_times(lines: list[str], durations: list[float], highlights: list[str] | None,
                   per: int, gap: float) -> list[float]:
    """Start times of the caption chunks that show a highlighted key word (same timing as the captions)."""
    if not highlights:
        return []
    times, t = [], 0.0
    for idx, (line, d) in enumerate(zip(lines, durations)):
        hl = _clean((highlights[idx] if idx < len(highlights) else "") or "").upper().strip()
        words = _clean(line).upper().split()
        chunks = [" ".join(words[i:i + per]) for i in range(0, len(words), per)] or [""]
        total_chars = sum(len(c) for c in chunks) or 1
        ct = t
        for c in chunks:
            if hl and any(w and w in c for w in hl.split()):
                times.append(ct)
                break  # one pop per line is enough
            ct += (d - gap) * len(c) / total_chars
        t += d
    return times


def add_effects(audio: Path, out: Path, lines: list[str], durations: list[float], cfg: dict,
                cta_last: bool = False, highlights: list[str] | None = None, gap: float = 0.18) -> Path:
    """Mixes the effects into `audio` and writes `out`. Returns `out`, or `audio` if effects are off or fail."""
    if not cfg.get("sound_effects", False):
        return audio
    try:
        vol = float(cfg.get("sfx_volume", 0.35))
        whooshes = sorted(SFX_DIR.glob("whoosh_*.wav"))
        events: list[tuple[Path, float, float]] = []  # (file, start seconds, volume)
        if (SFX_DIR / "hit.wav").exists():
            events.append((SFX_DIR / "hit.wav", 0.0, vol * 0.8))
        bounds, t = [], 0.0
        for d in durations[:-1]:
            t += d
            bounds.append(t)
        for b in bounds:  # whoosh peaks right at the cut
            if whooshes:
                events.append((random.choice(whooshes), max(0.0, b - 0.06), vol))
        per = cfg.get("caption_words_per_chunk", 3)
        for kt in key_word_times(lines, durations, highlights, per, gap):
            if kt > 0.4 and all(abs(kt - b) > 0.35 for b in bounds) and (SFX_DIR / "pop.wav").exists():
                events.append((SFX_DIR / "pop.wav", kt, vol * 0.7))
        if cta_last and len(durations) > 1 and (SFX_DIR / "ding.wav").exists():
            events.append((SFX_DIR / "ding.wav", bounds[-1] + 0.25, vol * 0.8))
        if not events:
            return audio

        cmd = ["ffmpeg", "-y", "-i", str(audio)]
        parts, labels = [], ["[0:a]"]
        for i, (f, start, v) in enumerate(events, 1):
            cmd += ["-i", str(f)]
            ms = int(start * 1000)
            parts.append(f"[{i}:a]aresample=48000,volume={v:.3f},adelay={ms}|{ms}[e{i}]")
            labels.append(f"[e{i}]")
        graph = ";".join(parts) + ";" + "".join(labels) + \
            f"amix=inputs={len(labels)}:normalize=0:duration=first:dropout_transition=0,alimiter=limit=0.95[a]"
        cmd += ["-filter_complex", graph, "-map", "[a]", "-ar", "48000", "-ac", "2", str(out)]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        print(f"Sound effects: {len(events)} added")
        return out
    except Exception as e:  # never lose a post over an effect
        print(f"Sound effects skipped: {e}")
        return audio
