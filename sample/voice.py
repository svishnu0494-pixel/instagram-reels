"""One-off: record the shadow-puppet sample line (Gemini Puck, fallback Microsoft Mohan)."""
import subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import yaml
from reels.voice import cleanup, synthesize
TEXT = "అర్ధరాత్రి... విజయనగరంలో దొంగల అలికిడి! కానీ, తెనాలి రామకృష్ణుడి దగ్గర ఒక తెలివైన ఉపాయం ఉంది!"
cfg = yaml.safe_load(open("config.yaml"))
out = Path("sample"); 
for name, opts in [("puck", {"voice_provider": "gemini", "gemini_tts_voice": "Puck",
                   "gemini_tts_style": "Read like a dramatic Telugu village storyteller, with suspense."}),
                   ("mohan", {"voice_provider": "edge", "edge_voice": "te-IN-MohanNeural", "edge_rate": "+0%"})]:
    try:
        raw = synthesize(TEXT, out / f"{name}-raw.mp3", {**cfg, **opts})
        clean = cleanup(raw, out / f"{name}.wav")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(clean), "-b:a", "192k", str(out / f"{name}.mp3")], check=True)
        print("ok", name)
    except Exception as e:
        print("fail", name, e)
