"""TEMPORARY (never merge): records the Hanuman fire story's lines into output/voices/vNN.mp3."""
import json, subprocess, time
from .config import ROOT
from .voice import _gemini_take, _split_spread
O = ROOT / "output" / "voices"
GROUPS = [("Charon", "a warm, deep, intimate Telugu storyteller, dramatic but calm, unhurried", g) for g in
          (list(range(1, 14)), list(range(14, 23)), [24, 26, 28, 29, 30, 31, 32, 33], [36, 37, 38, 39, 40, 42, 43, 45, 46, 47, 48])]
GROUPS += [("Orus", "a strong young hero who is close to tears, trembling with fear and love", [23, 25, 27, 34, 35, 41]),
           ("Sulafat", "a gentle mother praying softly, almost whispering, full of love", [44])]
def go(cfg):
    O.mkdir(parents=True, exist_ok=True); L = json.loads((ROOT / "youtube_queue/015-hanuman-fire/lines.json").read_text(encoding="utf-8"))
    for k, (who, style, g) in enumerate(GROUPS):
        for model in (cfg["gemini_tts_model"], cfg["gemini_tts_backup_model"]):
            d = ROOT / "output" / "takes" / f"{k}-{model}"; d.mkdir(parents=True, exist_ok=True)
            c = {**cfg, "gemini_tts_model": model, "gemini_tts_voice": who, "gemini_tts_style": style, "gemini_tts_styles": None}
            try:
                out, rates = _gemini_take([L[i - 1] for i in g], d, c)[:2]
                for i, f in zip(g, out, strict=True): subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(f), "-b:a", "160k", str(O / f"v{i:02d}.mp3")], check=True)
                print("GROUP", k, who, model, "spread", round(_split_spread(rates), 2) if len(g) > 1 else "-", flush=True); break
            except Exception as e: print("GROUP FAILED", k, model, str(e)[:250], flush=True)
        time.sleep(8)
