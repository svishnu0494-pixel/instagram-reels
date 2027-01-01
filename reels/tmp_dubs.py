"""TEMPORARY (never merge): records the Hindi and English voices of the Ayyappa secret story; keeps every raw take."""
import base64, io, os, shutil, subprocess, time, zipfile, requests
from . import gemini as G
from .config import ROOT, env
from .voice import _gemini_take, _split_spread
from .dub_lines import EN, HI
O = ROOT / "output" / "story"; CHILD = [25, 49, 55]; OLD = "53128598196"
STYLE = {1: "starting urgent, then tender and soft with wonder", 14: "gentle and full of hope, close to tears, then joyful wonder", 27: "worried and tense, heartbroken, then quiet and lonely", 42: "rising excitement, triumphant, then at the end very soft, slow and peaceful like a prayer"}
DEAD = set()
def take(model, code, name, lines, nums, voice, style, pre):
    def one(m, v, text, *_a, **_k):
        r = requests.post(f"{G.API}/{m}:generateContent", timeout=240, headers={"x-goog-api-key": env("GEMINI_API_KEY")}, json={"contents": [{"parts": [{"text": f"Read this {name} story aloud. Style: {style}. Pause two full seconds between paragraphs:\n\n" + text.replace("<long pause>", "\n")}]}],
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": v}}}}})
        if r.status_code == 429 and ("PerDay" in r.text or "per day" in r.text or "limit: 0" in r.text): DEAD.add(m)
        if not r.ok: raise RuntimeError(f"{r.status_code} {r.text[:160]}")
        c = r.json()["candidates"][0]
        if "content" not in c: raise RuntimeError("empty answer " + str(c.get("finishReason")))
        return base64.b64decode(c["content"]["parts"][0]["inlineData"]["data"])
    G.tts = one; w = ROOT / "output" / f"t-{pre}{code}{nums[0]:02d}-{nums[-1]}-{time.time():.0f}"; w.mkdir(parents=True, exist_ok=True)
    try: res = _gemini_take([lines[i - 1] for i in nums], w, {"gemini_tts_model": model, "gemini_tts_voice": voice})
    except Exception as e: print("FAILED", model, code, nums[0], nums[-1], repr(e)[:250], flush=True); return False
    finally:
        if (w / "gemini_all.wav").exists(): subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(w / "gemini_all.wav"), "-b:a", "128k", str(O / f"raw-{pre}{code}-{nums[0]:02d}-{nums[-1]:02d}.mp3")])
    print("GROUP", model, code, nums[0], nums[-1], "spread", [round(x) for x in res[1]], "clear", res[2], flush=True)
    for i, f in zip(nums, res[0]): subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(f), "-b:a", "160k", str(O / f"{pre}{code}{i:02d}.mp3")], check=True)
    return True
def go(cfg):
    O.mkdir(parents=True, exist_ok=True); M = "gemini-3.8-flash-lite-tts"; N = "Warm deep male storyteller of a big cinematic devotional film, natural, real feeling, clear words, never flat; "
    nm = "English (natural Indian accent)"
    for a, b in ((1, 13), (14, 26), (27, 41), (42, 58)):
        g = list(range(a, b + 1)); s = N + STYLE[a]
        if not take(M, "en", nm, EN, g, "Puck", s, "") and M not in DEAD: m = len(g) // 2; time.sleep(21); take(M, "en", nm, EN, g[:m], "Puck", s, ""); time.sleep(21); take(M, "en", nm, EN, g[m:], "Puck", s, "")
        time.sleep(21)
    boy = "a 10-year-old boy, innocent, voice breaking with happy tears and love"
    for code, name, lines in (("hi", "Hindi", HI), ("en", nm, EN)): take(M, code, name, lines, [55], "Leda", boy, "c"); time.sleep(21)
