"""TEMPORARY (never merge): records the lines and writes down what is heard in each."""
import base64, json, subprocess, time
from .config import ROOT
from .gemini import _post, _text
from .voice import _gemini_take, _split_spread
O = ROOT / "output" / "story"
BASE = "Telugu storyteller of a big cinematic devotional film, warm deep voice, natural clear Telugu, real feeling, never flat, never rushed. "
STYLE = ["Strong and urgent at first but every word very clearly pronounced, then hushed like sharing a secret.", "Tender and soft, a little sad, wonder when the prince arrives.",
         "Gentle and full of hope, voice close to tears, then joyful wonder.", "Worried and tense, holding something back, heartbroken at the end.",
         "Quiet and lonely at first, then rising excitement, loud and triumphant at the end.", "Very soft, intimate and peaceful, slow, like a prayer."]
CHILD = [24, 48, 54]
def hear(m, cfg):
    return _text(_post(cfg["gemini_backup_model"], {"contents": [{"parts": [{"inlineData": {"mimeType": "audio/mp3", "data": base64.b64encode(m.read_bytes()).decode()}}, {"text": "Write down exactly the Telugu words spoken in this audio, in Telugu script. Only the words."}]}], "generationConfig": {"temperature": 0}}))
def go(cfg, lines):
    O.mkdir(parents=True, exist_ok=True); G = []
    for i, l in enumerate(lines):
        if "chapter" in l: G.append([])
        G[-1].append(i)
    jobs = [(f"g{k}", g, "Puck", BASE + STYLE[k], "v") for k, g in enumerate(G)] + [("kid", CHILD, "Leda", "A 10-year-old Indian boy, innocent, overwhelmed with emotion and love, voice breaking with happy tears, calling out from the heart.", "c")]
    jobs = [j for j in jobs if j[0] in ("g4", "g0", "g5")]; jobs.sort(key=lambda j: ("g4", "g5", "g0").index(j[0]))
    heard = {}
    for name, g, voice, style, pre in jobs:
        best = None
        for model in (cfg["gemini_tts_model"], cfg["gemini_tts_model"]):
            d = O.parent / "takes" / (name + str(time.time())); d.mkdir(parents=True, exist_ok=True)
            try: out, r = _gemini_take([lines[i]["text"] for i in g], d, {**cfg, "gemini_tts_model": model, "gemini_tts_voice": voice, "gemini_tts_style": style, "gemini_tts_styles": None})
            except Exception as e: print("FAILED", name, model, str(e)[:200], flush=True); continue
            s = _split_spread(r); print("GROUP", name, model, "spread", round(s, 2), flush=True)
            if best is None or s < best[0]: best = (s, out)
            if s <= 1.7: break
            time.sleep(10)
        for i, f in zip(g, best[1] if best else []):
            m = O / f"{pre}{i + 1:02d}.mp3"; subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(f), "-b:a", "160k", str(m)], check=True)
        time.sleep(10)
    for m in sorted(O.glob("[vc]*.mp3")):
        try: heard[m.stem] = hear(m, cfg)
        except Exception as e: heard[m.stem] = "ERROR " + str(e)[:100]
        time.sleep(4)
    (O / "heard.json").write_text(json.dumps(heard, ensure_ascii=False, indent=0), encoding="utf-8")
