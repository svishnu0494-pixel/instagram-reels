"""TEMPORARY (never merge): records the porter story's lines and writes down what is heard in each."""
import base64, json, subprocess, time
from pathlib import Path
from .config import ROOT
from .gemini import _post, _text
from .voice import _gemini_take, _split_spread
O = ROOT / "output" / "story"
def go(cfg: dict, lines: list[dict]) -> None:
    O.mkdir(parents=True, exist_ok=True)
    c = {**cfg, "gemini_tts_model": cfg["gemini_tts_backup_model"], "gemini_tts_voice": "Puck", "gemini_tts_style": "", "gemini_tts_styles": None}
    G = [list(range(46, 59)), list(range(59, 76))]; takes = {}   # lines 47-76 are still missing
    for k, g in enumerate(G):
        for n, m in enumerate((cfg["gemini_tts_backup_model"], cfg["gemini_tts_model"])):
            d = O.parent / "takes" / f"g{k}t{n}"; d.mkdir(parents=True, exist_ok=True)
            try:
                out, rates = _gemini_take([lines[i]["text"] for i in g], d, {**c, "gemini_tts_model": m, "gemini_tts_style": "A warm, calm Telugu storyteller, natural pace"})
                takes[k] = [(_split_spread(rates), out)]; print("GROUP", k, m, "spread", round(takes[k][0][0], 2), flush=True); break
            except Exception as e: print("GROUP FAILED", k, m, " ".join(str(e).split())[:900], flush=True)
        time.sleep(15)
    heard = {}
    for k, t in takes.items():
        for i, f in zip(G[k], min(t, key=lambda x: x[0])[1]):
            m = O / f"v{i + 1:02d}.mp3"; subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(f), "-b:a", "160k", str(m)], check=True)
    for m in sorted(O.glob("v*.mp3")):
        try: heard[m.stem] = _text(_post(cfg["gemini_backup_model"], {"contents": [{"parts": [{"inlineData": {"mimeType": "audio/mp3", "data": base64.b64encode(m.read_bytes()).decode()}}, {"text": "Write down exactly the Telugu words spoken in this audio, in Telugu script. Only the words."}]}], "generationConfig": {"temperature": 0}}))
        except Exception as e: heard[m.stem] = "ERROR " + str(e)[:100]
        time.sleep(4)
    (O / "heard.json").write_text(json.dumps(heard, ensure_ascii=False, indent=0), encoding="utf-8")
