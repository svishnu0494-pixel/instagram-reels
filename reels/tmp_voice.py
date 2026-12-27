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
    ch: list[list[int]] = []
    for i, l in enumerate(lines):
        if "chapter" in l: ch.append([])
        ch[-1].append(i)
    G: list[list[int]] = []
    for g in ch:                                   # small chapters go together: fewer requests, limit is 10 a day
        if G and len(G[-1]) + len(g) <= 14: G[-1] += g
        else: G.append(list(g))
    print("groups", [len(g) for g in G]); left = 9 - len(G); takes = {}
    def take(k, n):
        d = O.parent / "takes" / f"g{k}t{n}"; d.mkdir(parents=True, exist_ok=True)
        out, rates = _gemini_take([lines[i]["text"] for i in G[k]], d, c); takes.setdefault(k, []).append((_split_spread(rates), out)); print("GROUP", k, "take", n, "spread", round(takes[k][-1][0], 2), flush=True)
    for k in range(len(G)):
        try: take(k, 0)
        except Exception as e: print("GROUP FAILED", k, str(e)[:200], flush=True)
        time.sleep(15)
    for k in sorted(range(len(G)), key=lambda k: -min((s for s, _ in takes.get(k, [])), default=99)):
        if left and min((s for s, _ in takes.get(k, [])), default=99) > 1.6:
            left -= 1
            try: take(k, 1)
            except Exception as e: print("GROUP FAILED", k, str(e)[:200], flush=True)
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
