"""Turns each script line into a voiceover clip."""
import subprocess
import sys
from pathlib import Path

import requests

from .config import env


def synthesize(text: str, out: Path, cfg: dict) -> Path:
    provider = cfg.get("voice_provider", "elevenlabs")
    if provider == "elevenlabs":
        voice_id = env("ELEVENLABS_VOICE_ID")
        r = requests.post(
            f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}",
            params={"output_format": "mp3_44100_128"},
            headers={"xi-api-key": env("ELEVENLABS_API_KEY"), "Content-Type": "application/json"},
            json={"text": text, "model_id": "eleven_multilingual_v2",
                  "voice_settings": {"stability": cfg.get("voice_stability", 0.45), "similarity_boost": 0.8,
                                     "style": cfg.get("voice_style", 0.35)}},
            timeout=120,
        )
        if not r.ok:
            raise RuntimeError(f"ElevenLabs error {r.status_code}: {r.text[:300]}")
        out.write_bytes(r.content)
    elif provider == "edge":
        subprocess.run([sys.executable, "-m", "edge_tts", "--voice", cfg["edge_voice"], "--rate", cfg.get("edge_rate", "+8%"),
                        "--text", text, "--write-media", str(out)], check=True)
    elif provider == "espeak":  # offline smoke tests only
        wav = out.with_suffix(".wav")
        subprocess.run(["espeak-ng", "-s", "170", "-w", str(wav), text], check=True)
        return wav
    else:
        raise SystemExit(f"Unknown voice_provider: {provider}")
    return out
