"""TEMPORARY (never merge): records the Hindi and English voices of the Ayyappa full story."""
import base64, subprocess, time
from concurrent.futures import ThreadPoolExecutor
from . import gemini as G
from .config import ROOT
from .dub_lines import EN, HI
O = ROOT / "output" / "story"
GROUPS = [((1, 14), "starting with wonder and mystery, then epic and dark, then tender"), ((15, 28), "warm and tender, close to tears, then joyful wonder"), ((29, 38), "quiet tension, scheming, then brave and sad"), ((39, 54), "suspense and power, then triumphant, then full of love and awe"), ((55, 64), "majestic, devotional, slower and peaceful at the end")]
def raw(code, name, lines, model, a, b, style):
    import wave, io
    text = "\n\n".join(lines[a - 1:b])
    body = {"contents": [{"parts": [{"text": f"Read this {name} story aloud. Style: warm deep male storyteller of a big cinematic devotional film, natural, real feeling, clear words, lively pace; {style}. Pause two full seconds between paragraphs:\n\n{text}"}]}],
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": "Puck"}}}}}
    for k in range(2):
        try:
            pcm = base64.b64decode(G._post(model, body)["candidates"][0]["content"]["parts"][0]["inlineData"]["data"]); break
        except Exception as e:
            print("FAILED", code, a, b, k, repr(e)[:250], flush=True)
            if k or "429" in str(e): return
            time.sleep(15)
    p = O / f"raw-{code}-{a:02d}-{b:02d}.mp3"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "s16le", "-ar", "24000", "-ac", "1", "-i", "-", "-b:a", "160k", str(p)], input=pcm, check=True)
    print("RAW", p.name, round(len(pcm) / 48000, 1), flush=True)
def lang(x):
    for (a, b), s in GROUPS: raw(*x, a, b, s); time.sleep(10)
def go(cfg):
    O.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(2) as e: list(e.map(lang, [("hi", "Hindi", HI, "gemini-2.5-flash-preview-tts"), ("en", "English (natural Indian accent)", EN, "gemini-3.1-flash-tts-preview")]))
