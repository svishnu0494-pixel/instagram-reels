"""TEMPORARY (never merge): transcribes the sample's voice clips, one per request."""
import base64
from concurrent.futures import ThreadPoolExecutor
from reels.config import ROOT
from reels.gemini import _post, _text


def go(cfg):
    def one(p):
        for m in (cfg.get("gemini_model"), "gemini-3.8-flash-lite", "gemini-flash-lite-latest", "gemini-flash-latest"):
            try:
                return p.stem + ": " + _text(_post(m, {"contents": [{"parts": [
                    {"text": "Transcribe this Telugu audio exactly as spoken, in Telugu script. Output only the words."},
                    {"inlineData": {"mimeType": "audio/mp3", "data": base64.b64encode(p.read_bytes()).decode()}}]}]}))
            except Exception as e:
                err = str(e)[:150]
        return p.stem + " FAILED " + err
    with ThreadPoolExecutor(3) as e:
        for r in e.map(one, sorted((ROOT / "tmp_voice").glob("*.mp3"))):
            print("HEARD", r)
