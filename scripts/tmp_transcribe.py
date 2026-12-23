import base64, json, sys, time
sys.path.insert(0, ".")
from concurrent.futures import ThreadPoolExecutor
from reels.config import ROOT
from reels.gemini import _post, _text
d = ROOT / "youtube_queue/001-ayyappa-full-story/voice"
out = ROOT / "output/voices"; out.mkdir(parents=True, exist_ok=True)
def one(n):
    time.sleep((n % 4) * 1.5)
    body = {"contents": [{"role": "user", "parts": [{"text": "Transcribe this audio clip exactly as spoken, in Telugu script. Only what is heard, including cut-off words at the start or end. Reply with the transcript only."},
            {"inlineData": {"mimeType": "audio/mp3", "data": base64.b64encode((d / f"line-{n:02d}.mp3").read_bytes()).decode()}}]}], "generationConfig": {"temperature": 0}}
    for m in ("gemini-3.5-flash-lite", "gemini-3.8-flash"):
        try:
            return n, _text(_post(m, body)).strip()
        except Exception as e:
            print(m, n, str(e)[:150])
    return n, ""
with ThreadPoolExecutor(4) as p:
    res = dict(p.map(one, range(1, 65)))
(out / "transcript.mp3").write_text(json.dumps(res, ensure_ascii=False), encoding="utf-8")
print(len(res), "lines")
