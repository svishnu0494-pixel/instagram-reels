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
    subprocess.run([sys.executable, "-m", "edge_tts", "--voice", cfg["edge_voice"], "--rate", "+8%",
                    "--text", text, "--write-media", str(out)], check=True)
    return out


def synthesize(text: str, out: Path, cfg: dict) -> Path:
    provider = cfg.get("voice_provider", "elevenlabs")
    if provider == "elevenlabs":
        return _elevenlabs(text, out, cfg)
    if provider == "edge":
        return _edge(text, out, cfg)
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
