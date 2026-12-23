import base64, json, sys
sys.path.insert(0, ".")
from pathlib import Path
from reels.config import ROOT
from reels.gemini import _post, _text
d = ROOT / "youtube_queue/001-ayyappa-full-story/voice"
out = ROOT / "output/voices"; out.mkdir(parents=True, exist_ok=True)
res = {}
for a in range(1, 65, 16):
    parts = [{"text": "Each audio clip below is one separate line. Transcribe each clip exactly as spoken in Telugu script, only what is heard, including cut-off words. Do not correct or complete. Reply as JSON: {\"<clip number>\": \"text\"}."}]
    for n in range(a, a + 16):
        parts += [{"text": f"Clip {n}:"}, {"inlineData": {"mimeType": "audio/mp3", "data": base64.b64encode((d / f"line-{n:02d}.mp3").read_bytes()).decode()}}]
    body = {"contents": [{"role": "user", "parts": parts}], "generationConfig": {"responseMimeType": "application/json", "temperature": 0}}
    for m in ("gemini-3.5-flash-lite", "gemini-3.8-flash"):
        try:
            res.update(json.loads(_text(_post(m, body)))); break
        except Exception as e:
            print(m, a, str(e)[:200])
(out / "transcript.mp3").write_text(json.dumps(res, ensure_ascii=False, indent=0), encoding="utf-8")
print(len(res), "lines")
