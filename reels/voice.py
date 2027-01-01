"""Turns each script line into a voiceover clip."""
import subprocess
import sys
import time
from pathlib import Path

import requests

from .config import env


def _elevenlabs(text: str, out: Path, cfg: dict) -> Path:
    model = cfg.get("elevenlabs_model", "eleven_v3")
    body = {"text": text, "model_id": model}
    if cfg.get("elevenlabs_language"):
        body["language_code"] = cfg["elevenlabs_language"]
    if model == "eleven_v3":
        body["voice_settings"] = {"stability": 0.5, "similarity_boost": 0.8}  # v3: 0.0 / 0.5 / 1.0 only
    else:
        body["voice_settings"] = {"stability": 0.45, "similarity_boost": 0.8, "style": 0.35}
    r = requests.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{env('ELEVENLABS_VOICE_ID')}",
        params={"output_format": "mp3_44100_128"},
        headers={"xi-api-key": env("ELEVENLABS_API_KEY"), "Content-Type": "application/json"},
        json=body,
        timeout=180,
    )
    if not r.ok:
        raise RuntimeError(f"ElevenLabs error {r.status_code}: {r.text[:300]}")
    out.write_bytes(r.content)
    return out


def _edge(text: str, out: Path, cfg: dict) -> Path:
    cmd = [sys.executable, "-m", "edge_tts", "--voice", cfg["edge_voice"],
           f"--rate={cfg.get('edge_rate', '+8%')}", f"--pitch={cfg.get('edge_pitch', '+0Hz')}",
           "--text", text, "--write-media", str(out)]
    for wait in (5, 20, 45, None):  # the free voice service sometimes answers 503 for a moment (23 Dec)
        try:
            subprocess.run(cmd, check=True)
            return out
        except subprocess.CalledProcessError:
            if wait is None:
                raise
            print(f"WARNING: the free voice service refused a line; trying again in {wait} s.")
            time.sleep(wait)


def _gemini(text: str, out: Path, cfg: dict) -> Path:
    from .gemini import tts
    pcm = tts(cfg.get("gemini_tts_model", "gemini-3.8-flash-tts"), cfg.get("gemini_tts_voice", "Kore"), text,
              "clear, energetic, natural Telugu storyteller")
    raw = out.with_suffix(".pcm")
    raw.write_bytes(pcm)
    wav = out.with_suffix(".wav")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "s16le", "-ar", "24000", "-ac", "1", "-i", str(raw), str(wav)], check=True)
    return wav


# Rumble cut, less boxiness, more presence/clarity, gentle compression, broadcast loudness.
CLEANUP = ("highpass=f=80,equalizer=f=250:t=q:w=1.2:g=-2.5,equalizer=f=3200:t=q:w=1.0:g=3,"
           "equalizer=f=9000:t=q:w=1.5:g=1.5,acompressor=threshold=-20dB:ratio=3:attack=5:release=80:makeup=2,"
           "loudnorm=I=-14:TP=-1.5:LRA=7")


def cleanup(src: Path, out: Path) -> Path:
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-af", CLEANUP, "-ar", "48000", str(out)], check=True)
    return out


def synthesize(text: str, out: Path, cfg: dict) -> Path:
    provider = cfg.get("voice_provider", "elevenlabs")
    if provider == "elevenlabs":
        return _elevenlabs(text, out, cfg)
    if provider == "edge":
        return _edge(text, out, cfg)
    if provider == "gemini":
        return _gemini(text, out, cfg)
    if provider == "espeak":  # offline smoke tests only
        wav = out.with_suffix(".wav")
        subprocess.run(["espeak-ng", "-s", "170", "-w", str(wav), text], check=True)
        return wav
    raise SystemExit(f"Unknown voice_provider: {provider}")


def _best_cuts(gaps: list[tuple[float, float]], weights: list[int], total: float) -> list[float] | None:
    """Pick one pause per line break so every line is spoken at about the same speed (characters per
    second), preferring the long pauses Gemini is asked to leave between lines over short dramatic ones.
    Chosen together for the whole reel, so one wrong pick early can't push every later line (and its
    shot) out of sync, which the old nearest-pause rule did (Part 1, 14 Dec: lines at 25/10 and 32/11 cps)."""
    import math
    n, W = len(weights), sum(weights)
    pts = sorted(gaps, key=lambda g: g[1])
    m = len(pts)
    if m < n - 1:
        return None
    pos = [0.0] + [mid for _, mid in pts] + [total]
    bonus = [0.0] + [min(length, 1.2) for length, _ in pts] + [0.0]

    def cost(i, a, b):  # line i spoken from pos[a] to pos[b]
        d = pos[b] - pos[a]
        if d < 0.3:
            return math.inf
        return math.log(d / (total * weights[i] / W)) ** 2

    INF = math.inf
    # best[k][b]: lowest cost for lines 0..k-1 with line k-1 ending at point b
    best = [[INF] * (m + 2) for _ in range(n + 1)]
    back = [[-1] * (m + 2) for _ in range(n + 1)]
    best[0][0] = 0.0
    for k in range(1, n + 1):
        ends = [m + 1] if k == n else range(k, m - (n - 1 - k) + 1)
        for b in ends:
            for a in range(k - 1, b):
                if best[k - 1][a] == INF:
                    continue
                c = best[k - 1][a] + cost(k - 1, a, b) - (0.3 * bonus[b] if k < n else 0)
                if c < best[k][b]:
                    best[k][b], back[k][b] = c, a
    if best[n][m + 1] == INF:
        return None
    cuts, b = [], m + 1
    for k in range(n, 1, -1):
        b = back[k][b]
        cuts.append(pos[b])
    return cuts[::-1]


def _split_spread(rates: list[float]) -> float:
    """How uneven the speaking speed of the split lines is: the worst line's ratio to the median speed
    (1.0 = every line at the same speed). A line far faster or slower than the rest means a cut landed
    inside a sentence, so the caption and shot change before or after the voice does."""
    if not rates:
        return float("inf")
    med = sorted(rates)[len(rates) // 2]
    return max(max(r / med, med / r) for r in rates if r > 0)


def _gemini_reel(lines: list[str], work: Path, cfg: dict) -> list[Path]:
    """Gemini TTS for the whole reel, split into lines. If the split is uneven (some line far faster or
    slower than the rest, as on the 19 Dec devotional test: 29 and 7 characters a second against ~16),
    the voice is recorded again, up to gemini_tts_retakes more times, and the most even take is kept."""
    import shutil
    limit = float(cfg.get("gemini_tts_max_spread", 1.6))
    best = None
    for n in range(1 + int(cfg.get("gemini_tts_retakes", 2))):
        d = work / f"take{n}"
        d.mkdir(parents=True, exist_ok=True)
        try:
            out, rates, clear = _gemini_take(lines, d, cfg)
        except Exception as e:
            backup = cfg.get("gemini_tts_backup_model")
            if best is None and backup and backup != cfg.get("gemini_tts_model"):
                # same voice from an older Gemini model with its own daily limit, before the Microsoft voice
                print(f"WARNING: {e}\nVoicing with {backup} instead.")
                return _gemini_reel(lines, work, {**cfg, "gemini_tts_model": backup, "gemini_tts_retakes": min(1, int(cfg.get("gemini_tts_retakes", 2)))})
            if best is None:  # the first take failing goes to the fallback voice, as before
                raise
            print(f"WARNING: voice retake failed ({e}); keeping the best take so far")
            break
        spread = _split_spread(rates)
        print(f"Voice take {n + 1}: speed spread {spread:.2f}{'' if clear else ', guessed cuts'}")
        if not clear:  # guessed cuts always look even, so a take with real pauses wins over them
            spread += 10
        if best is None or spread < best[0]:
            best = (spread, out)
        if spread <= limit:
            break
    if best[0] > limit:
        print(f"WARNING: no voice take split evenly (best spread {best[0]:.2f}); using the best one")
    final = []
    for i, o in enumerate(best[1]):
        f = work / f"voice{i:02d}{o.suffix}"
        shutil.copy(o, f)
        final.append(f)
    return final


PAUSE = "\n<long pause>\n"


def _styled(lines: list[str], styles: dict | None) -> list[tuple[str, str]] | None:
    """Hook, middle and ending each with their own delivery, so the voice doesn't stay flat."""
    if not styles or len(lines) < 4:
        return None
    end = len(lines) - 2  # the last line and the call to action
    return [(lines[0] + PAUSE, styles["hook"]), (PAUSE.join(lines[1:end]) + PAUSE, styles["middle"]),
            (PAUSE.join(lines[end:]), styles["end"])]


def _gemini_take(lines: list[str], work: Path, cfg: dict) -> tuple[list[Path], list[float], bool]:
    """Gemini TTS for the whole reel in ONE request (free-tier limits are per request), then split into
    lines at the pauses. Falls back to splitting by text length if the pauses can't be found.
    The last value is False when a clear pause was missing, so some cut is a guess (31 Dec: 6 pauses for 8 lines)."""
    import re
    from .gemini import tts
    style = cfg.get("gemini_tts_style") or ("Read this in clear, energetic, natural Telugu, like a popular "
                                           "Telugu YouTuber telling a story.")
    pcm = tts(cfg.get("gemini_tts_model", "gemini-3.8-flash-tts"), cfg.get("gemini_tts_voice", "Puck"), PAUSE.join(lines), style,
              parts=_styled(lines, cfg.get("gemini_tts_styles")))
    raw = work / "gemini_all.pcm"
    raw.write_bytes(pcm)
    full = work / "gemini_all.wav"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "s16le", "-ar", "24000", "-ac", "1", "-i", str(raw), str(full)], check=True)
    total = len(pcm) / 2 / 24000

    def pauses(shortest: float) -> list[tuple[float, float]]:
        det = subprocess.run(["ffmpeg", "-i", str(full), "-af", f"silencedetect=noise=-38dB:d={shortest}", "-f", "null", "-"],
                             capture_output=True, text=True).stderr
        starts = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", det)]
        ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", det)]
        return [(e - st, (st + e) / 2) for st, e in zip(starts, ends) if 0.2 < st and e < total - 0.2]

    gaps = pauses(0.3)
    clear = len(gaps) >= len(lines) - 1
    for shortest in (0.15, 0.08):  # a short gap between two words is still a far better cut than the middle of a word
        if len(gaps) < len(lines) - 1:
            gaps = pauses(shortest)
    if not clear:
        print(f"WARNING: too few clear pauses for {len(lines)} lines; looking at shorter ones")
    weights = [max(1, len(l)) for l in lines]
    acc, expected = 0, []
    for w in weights[:-1]:  # where each line should end if speech speed were even
        acc += w
        expected.append(total * acc / sum(weights))
    cuts = _best_cuts(gaps, weights, total) if len(gaps) >= len(lines) - 1 else None
    if cuts is None:  # too few pauses: fall back to snapping each expected boundary to the nearest pause
        mids = sorted(mid for _, mid in gaps)
        cuts, j = [], 0
        for k, e in enumerate(expected):
            left = len(expected) - k - 1
            cand = [m for m in mids[j:len(mids) - left] if not cuts or m > cuts[-1] + 0.4] if len(mids) - j > left else []
            if cand:
                best = min(cand, key=lambda m: abs(m - e))
                if abs(best - e) < 0.35 * total / len(lines) + 1.0:
                    cuts.append(best)
                    j = mids.index(best) + 1
                    continue
            cuts.append(max(e, (cuts[-1] + 0.4) if cuts else e))
    if len(gaps) < len(lines) - 1:
        print(f"WARNING: found {len(gaps)} pauses for {len(lines)} lines; some cuts are by text length")

    def split(bounds: list[float]) -> list[Path]:
        out = []
        for i in range(len(lines)):
            o = work / f"voice{i:02d}.wav"
            trim = (f"atrim={bounds[i]:.3f}:{bounds[i + 1]:.3f},asetpts=PTS-STARTPTS,"
                    "silenceremove=start_periods=1:start_threshold=-45dB,areverse,"
                    "silenceremove=start_periods=1:start_threshold=-45dB,areverse")
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(full), "-af", trim, str(o)], check=True)
            d = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(o)],
                               capture_output=True, text=True).stdout.strip()
            try:
                ok = float(d) >= 0.3
            except ValueError:
                ok = False
            if not ok:
                return []
            out.append(o)
        return out

    out = split([0.0] + cuts + [total]) or split([0.0] + expected + [total])
    if not out:
        raise RuntimeError("could not split the Gemini voice into lines")
    rates = []  # speaking rate per line, so a mis-split line stands out in the run log
    for o, l in zip(out, lines):
        d = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(o)],
                           capture_output=True, text=True).stdout.strip()
        rates.append(len(l) / max(float(d), 0.1))
    print("Voice split, characters per second by line: " + " ".join(f"{r:.0f}" for r in rates))
    return out, rates, clear


def synthesize_all(lines: list[str], work: Path, cfg: dict) -> list[Path]:
    """Voices every line with one voice. If the main voice fails (e.g. free-tier limit or credits used up),
    the whole reel is re-voiced with the fallback provider so the scheduled post still goes out."""
    try:
        if cfg.get("voice_provider") == "gemini":
            return _gemini_reel(lines, work, cfg)
        return [synthesize(t, work / f"voice{i:02d}.mp3", cfg) for i, t in enumerate(lines)]
    except Exception as e:
        fallback = cfg.get("fallback_voice_provider")
        if cfg.get("voice_provider") == "edge" or not fallback or fallback == cfg.get("voice_provider"):
            raise
        print(f"WARNING: {e}\nVoicing this reel with the fallback voice ({fallback}) instead.")
        cfg = {**cfg, "voice_provider": fallback}
        return [synthesize(t, work / f"voice{i:02d}.mp3", cfg) for i, t in enumerate(lines)]
