"""Google Gemini API (free tier) over plain REST: JSON text generation, search-grounded lookups, and TTS."""
import base64
import json
import time

import requests

from .config import env

API = "https://generativelanguage.googleapis.com/v1beta/models"


def _post(model: str, body: dict, timeout: int = 180) -> dict:
    for attempt in range(4):
        r = requests.post(f"{API}/{model}:generateContent", json=body, timeout=timeout,
                          headers={"x-goog-api-key": env("GEMINI_API_KEY"), "Content-Type": "application/json"})
        if r.status_code in (429, 500, 503) and attempt < 3:  # free tier: brief rate limits / overload
            time.sleep(20 * (attempt + 1))
            continue
        if not r.ok:
            raise RuntimeError(f"Gemini error {r.status_code}: {r.text[:400]}")
        return r.json()
    raise RuntimeError("Gemini kept refusing the request")


def _text(data: dict) -> str:
    try:
        parts = data["candidates"][0]["content"]["parts"]
    except (KeyError, IndexError):
        raise RuntimeError(f"Gemini returned no content: {json.dumps(data)[:400]}")
    return "".join(p.get("text", "") for p in parts if not p.get("thought"))


def ask_json(model: str, system: str, prompt: str, schema: dict) -> dict:
    body = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "responseJsonSchema": schema, "temperature": 0.9},
    }
    return json.loads(_text(_post(model, body)))


def ask_text(model: str, prompt: str) -> str:
    """Plain answer, JSON mode on (used to repair almost-JSON)."""
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0}}
    return _text(_post(model, body))


def search(model: str, prompt: str) -> str:
    """Answer using Grounding with Google Search."""
    body = {"contents": [{"role": "user", "parts": [{"text": prompt}]}], "tools": [{"google_search": {}}]}
    return _text(_post(model, body))


def tts(model: str, voice: str, text: str, style: str = "") -> bytes:
    """Returns 24 kHz mono 16-bit PCM."""
    body = {
        "contents": [{"parts": [{"text": f"{style}\n{text}" if style else text}]}],
        "generationConfig": {"responseModalities": ["AUDIO"],
                             "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}},
    }
    data = _post(model, body)
    try:
        return base64.b64decode(data["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
    except (KeyError, IndexError):
        raise RuntimeError(f"Gemini TTS returned no audio: {json.dumps(data)[:400]}")


def image(model: str, prompt: str, aspect: str = "9:16") -> bytes:
    """Generates one image; returns its bytes (PNG/JPEG)."""
    body = {"contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": aspect}}}
    data = _post(model, body)
    for part in data.get("candidates", [{}])[0].get("content", {}).get("parts", []):
        if "inlineData" in part:
            return base64.b64decode(part["inlineData"]["data"])
    raise RuntimeError(f"Gemini returned no image: {json.dumps(data)[:300]}")
