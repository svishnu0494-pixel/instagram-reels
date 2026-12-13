"""Turns each script line into a voiceover clip."""
import subprocess
import sys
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
    subprocess.run([sys.executable, "-m", "edge_tts", "--voice", cfg["edge_voice"],
                    f"--rate={cfg.get('edge_rate', '+8%')}", f"--pitch={cfg.get('edge_pitch', '+0Hz')}",
                    "--text", text, "--write-media", str(out)], check=True)
    return out


def _gemini(text: str, out: Path, cfg: dict) -> Path:
    from .gemini import tts
    pcm = tts(cfg.get("gemini_tts_model", "gemini-3.8-flash-tts"), cfg.get("gemini_tts_voice", "Kore"), text,
              "Say this in clear, energetic, natural Telugu, like a popular Telugu YouTuber:")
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


def synthesize_all(lines: list[str], work: Path, cfg: dict) -> list[Path]:
    """Voices every line with one voice. If ElevenLabs fails (e.g. credits used up), the whole
    reel is re-voiced with the fallback provider so the scheduled post still goes out."""
    try:
        return [synthesize(t, work / f"voice{i:02d}.mp3", cfg) for i, t in enumerate(lines)]
    except Exception as e:
        fallback = cfg.get("fallback_voice_provider")
        if cfg.get("voice_provider") != "elevenlabs" or not fallback:
            raise
        print(f"WARNING: {e}\nVoicing this reel with the fallback voice ({fallback}) instead.")
        cfg = {**cfg, "voice_provider": fallback}
        return [synthesize(t, work / f"voice{i:02d}.mp3", cfg) for i, t in enumerate(lines)]
