"""TEMPORARY (never merge): records the Hindi and English voices into output/voices/."""
import base64, subprocess, sys
from pathlib import Path
import reels.gemini as G
from reels.config import ROOT
from reels.voice import _gemini_take
from scripts.dub_lines import EN, HI
O = ROOT / "output" / "voices"; O.mkdir(parents=True, exist_ok=True)
MODEL = "gemini-3.1-flash-tts-preview"
bad = 0
for code, name, lines in (("en", "Indian English", EN),):
    style = f"cute, playful, very expressive {name} storyteller for small children, acting out each character, lively and quick but clear, finishing every word"
    def one(model, v, text, *_a, **_k):
        d = G._post(model, {"contents": [{"parts": [{"text": f"Read this {name} story aloud as a {style}. Pause two full seconds between paragraphs:\n\n" + text.replace("<long pause>", "\n")}]}],
            "generationConfig": {"responseModalities": ["AUDIO"], "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": v}}}}})
        return base64.b64decode(d["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
    G.tts = one
    for a, b in ((26, 29), (30, 33)):
        w = ROOT / "output" / f"take-{code}{a}"; w.mkdir(parents=True, exist_ok=True)
        out = None
        for _t in range(3):
            try:
                out, _ = _gemini_take(lines[a - 1:b], w, {"gemini_tts_model": MODEL, "gemini_tts_voice": "Leda"}); break
            except Exception as e:
                print("FAILED", code, a, repr(e)[:300])
        if not out:
            bad += 1; continue
        for n, f in enumerate(out, a):
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(f), "-b:a", "160k", str(O / f"{code}{n:02d}.mp3")], check=True)
        full = O / f"{code}-take{a}.mp3"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(w / "gemini_all.wav"), "-b:a", "96k", str(full)], check=True)
        try:
            print("HEARD", code, a, " ".join(G._text(G._post("gemini-3.5-flash-lite", {"contents": [{"parts": [
                {"text": f"Transcribe this {name} audio exactly as spoken. Output only the words."},
                {"inlineData": {"mimeType": "audio/mp3", "data": base64.b64encode(full.read_bytes()).decode()}}]}]})).split()))
        except Exception as e:
            print("HEARD FAILED", str(e)[:150])
sys.exit(bad == 2)
