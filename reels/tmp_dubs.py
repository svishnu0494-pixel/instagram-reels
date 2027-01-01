"""TEMPORARY (never merge): records the Hindi and English voices of the Ayyappa secret story."""
import base64, json, subprocess, time
from . import gemini as G
from .config import ROOT
from .voice import _gemini_take, _split_spread
from .dub_lines import EN, HI
O = ROOT / "output" / "story"; MODEL = "gemini-3.1-flash-tts-preview"
CHILD = [25, 49, 55]
STYLE = {1: "starting urgent, then tender and soft with wonder", 14: "gentle and full of hope, close to tears, then joyful wonder", 27: "worried and tense, heartbroken, then quiet and lonely", 42: "rising excitement, triumphant, then at the end very soft, slow and peaceful like a prayer"}
def take(code, name, lines, nums, voice, style, pre):
    def one(model, v, text, *_a, **_k):
        d = G._post(model, {"contents": [{"parts": [{"text": f"Read this {name} story aloud. Style: {style}. Pause two full seconds between paragraphs:\n\n" + text.replace("<long pause>", "\n")}]}],
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": v}}}}})
        return base64.b64decode(d["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
    G.tts = one; w = ROOT / "output" / f"take-{code}{pre}{nums[0]}{time.time():.0f}"; w.mkdir(parents=True, exist_ok=True)
    try: out, r = _gemini_take([lines[i - 1] for i in nums], w, {"gemini_tts_model": MODEL, "gemini_tts_voice": voice})
    except Exception as e: print("FAILED", code, nums[0], nums[-1], repr(e)[:250], flush=True); return "429" in str(e)
    print("GROUP", code, nums[0], nums[-1], "spread", round(_split_spread(r), 2), flush=True)
    for i, f in zip(nums, out): subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(f), "-b:a", "160k", str(O / f"{pre}{code}{i:02d}.mp3")], check=True)
    return True
def go(cfg):
    O.mkdir(parents=True, exist_ok=True); N = "Warm deep male storyteller of a big cinematic devotional film, natural, real feeling, clear words, never flat; "
    for code, name, lines in (("hi", "Hindi", HI), ("en", "English (natural Indian accent)", EN)):
        for a, b in ((1, 13), (14, 26), (27, 41), (42, 58)):
            g = list(range(a, b + 1)); s = N + STYLE[a]
            if not take(code, name, lines, g, "Puck", s, ""):
                m = len(g) // 2; take(code, name, lines, g[:m], "Puck", s, ""); take(code, name, lines, g[m:], "Puck", s, "")
            time.sleep(8)
        take(code, name, lines, CHILD, "Leda", "a 10-year-old boy, innocent, overwhelmed with emotion and love, calling out from the heart", "c"); time.sleep(8)
