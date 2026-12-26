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


def tts(model: str, voice: str, text: str, style: str = "", parts: list[tuple[str, str]] | None = None) -> bytes:
    """Returns 24 kHz mono 16-bit PCM of `text` only.

    Gemini 3.8 TTS reads the whole text field out loud as a transcript, so a style instruction written in
    front of the text gets SPOKEN (Part 1 and 2 of the 14/15 Dec story began with "...like a popular Telugu
    YouTuber..." and every shot lagged behind the voice). The style therefore goes in the Interactions API's
    speech_metadata annotation; if that call fails, the text is voiced with no style rather than risk it.

    parts = [(text, style), ...]: the same text cut into pieces that each have their own delivery (hook, middle, end)."""
    if not model.startswith("gemini-3.8"):  # older models take the style as an instruction in front of the text
        how = (parts[len(parts) // 2][1] if parts else style) or "clear, natural Telugu storyteller"
        text = (f"Read this Telugu text aloud. Voice style: {how}. Pause two full seconds between paragraphs. "
                f"Say only the text below:\n\n" + text.replace("<long pause>", "\n"))
    elif parts or style:
        try:
            return _tts_interactions(model, voice, parts or [(text, style)])
        except Exception as e:  # noqa: BLE001
            if "per day" in str(e):
                raise
            print(f"WARNING: Gemini TTS with a style annotation failed ({e}); voicing without the style")
    body = {
        "contents": [{"parts": [{"text": text}]}],
        "generationConfig": {"responseModalities": ["AUDIO"],
                             "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}},
    }
    data = _post(model, body)
    try:
        return base64.b64decode(data["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
    except (KeyError, IndexError):
        raise RuntimeError(f"Gemini TTS returned no audio: {json.dumps(data)[:400]}")


def _tts_interactions(model: str, voice: str, parts: list[tuple[str, str]]) -> bytes:
    import io
    import wave
    body = {
        "model": model,
        "input": [{"type": "user_input", "content": [
            {"type": "text", "text": text, "annotations": [{"type": "speech_metadata", "style": style}]}
            for text, style in parts]}],
        "response_format": {"type": "audio"},
        "generation_config": {"speech_config": [{"voice": voice}]},
    }
    for attempt in range(4):
        r = requests.post("https://generativelanguage.googleapis.com/v1beta/interactions", json=body, timeout=240,
                          headers={"x-goog-api-key": env("GEMINI_API_KEY"), "Content-Type": "application/json"})
        if r.status_code in (429, 500, 503) and attempt < 3 and "per day" not in r.text:  # waiting can't fix a daily limit
            time.sleep(20 * (attempt + 1))
            continue
        if not r.ok:
            raise RuntimeError(f"Gemini error {r.status_code}: {r.text[:300]}")
        break
    data = r.json()
    audio = None
    for step in data.get("steps", []):
        if step.get("type") != "model_output":
            continue
        for c in step.get("content", []):
            if c.get("type") == "audio" and c.get("data"):
                audio = c["data"]
    if not audio:
        raise RuntimeError(f"no audio in the reply: {json.dumps(data)[:300]}")
    raw = base64.b64decode(audio)
    if raw[:4] != b"RIFF":
        return raw  # already raw 16-bit PCM
    with wave.open(io.BytesIO(raw)) as w:
        if w.getframerate() != 24000 or w.getnchannels() != 1 or w.getsampwidth() != 2:
            raise RuntimeError(f"unexpected audio format {w.getframerate()} Hz x{w.getnchannels()}")
        return w.readframes(w.getnframes())


def image(model: str, prompt: str, aspect: str = "9:16") -> bytes:
    """Generates one image; returns its bytes (PNG/JPEG)."""
    body = {"contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseModalities": ["IMAGE"], "imageConfig": {"aspectRatio": aspect}}}
    data = _post(model, body)
    for part in data.get("candidates", [{}])[0].get("content", {}).get("parts", []):
        if "inlineData" in part:
            return base64.b64decode(part["inlineData"]["data"])
    raise RuntimeError(f"Gemini returned no image: {json.dumps(data)[:300]}")
