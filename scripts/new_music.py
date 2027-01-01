"""Swap the built-in tune of a finished Reel for its own new piece; picture is copied, voices and sounds stay.
python3 new_music.py reel.mp4 music.mp3 out.mp4 "AT:FROM:GAIN" ...   each cue: from second AT of the Reel play the music from
second FROM, loudness GAIN, until the next cue (0.35 s blend). GAIN 0 = silence. Old tune is found and subtracted by old_tune.py."""
import sys, subprocess, wave, numpy as np
from pathlib import Path
sys.argv, A = [sys.argv[0], sys.argv[1]], sys.argv
sys.path.insert(0, str(Path(__file__).resolve().parent))
import old_tune as c
MIX = f"/tmp/mix{__import__('os').getpid()}.wav"; SR = c.SR; x = c.x; N = len(x); score, kind, bpm, lag = c.best[0]; assert score > .2, c.best[:3]
t = Path(f"/tmp/old{__import__('os').getpid()}.wav"); v = c.remove(x, c.tune(t, round(N / SR, 2), kind, bpm, lag), lag); print("old tune", kind, bpm, score)

if len(A) < 5: import soundfile as sf; sf.write(A[3], v.astype(np.float32), SR); sys.exit()     # no cues: only the voices, as a wav
m = c.rd(A[2], 2); out = np.zeros((N, 2)); cues = [tuple(map(float, q.split(":"))) for q in A[4:]]; B = int(.35 * SR)
for i, (at, fr, g) in enumerate(cues):
    a = int(at * SR); b = min(N, int(cues[i + 1][0] * SR) + B if i + 1 < len(cues) else N)
    if g <= 0: continue
    y = m[int(fr * SR):int(fr * SR) + b - a] * g; n = len(y); k = np.arange(n)
    y = y * np.minimum(1, np.minimum(k / (B if at > 0 else 400), (n - k) / B))[:, None]; out[a:a + n] += y
e = np.sqrt(np.convolve(v ** 2, np.ones(4410) / 4410, "same")); on = (e > .035).astype(float)
d = np.convolve(on, np.ones(13230) / 13230, "same").clip(0, 1)                     # music steps down while they speak
k = np.arange(N); out *= (1 - .5 * d)[:, None] * np.minimum(1, (N - k) / (1.2 * SR))[:, None]
z = np.tanh((v[:, None] * 1.0 + out)); z = z / np.abs(z).max() * .9
w = wave.open(MIX, "wb"); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((z * 32767).astype(np.int16).tobytes()); w.close()
p = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", MIX, "-af", "ebur128", "-f", "null", "-"], capture_output=True, text=True).stderr
I = float(p[p.rindex("I:") + 2:].split()[0]); gain = -16 - I
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", A[1], "-i", MIX, "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-af", f"volume={gain}dB,aresample=48000,alimiter=limit=0.7:attack=2:release=80:level=0", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", A[3]], check=True)
print("was", round(I, 1), "LUFS; music under voices", round(20 * np.log10(np.sqrt((out ** 2).mean()) + 1e-9), 1), "voice", round(20 * np.log10(np.sqrt((v[e > .035] ** 2).mean())), 1))
