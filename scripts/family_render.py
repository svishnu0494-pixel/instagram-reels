"""Render a 2 PM family Reel from 4+ Google Flow clips (360x640, 4 s each).

  python scripts/family_render.py OUT_DIR "hook line 1\\Nline 2" "end line 1\\Nline 2" shot1.mp4 shot2.mp4 ... [--crop 2]

Writes OUT_DIR/reel.mp4 (720x1280): clips upscaled, the clips' own sounds + an original playful
marimba tune, a Telugu hook at the top for the first 3 s and a share/follow line for the last 3 s.
--vintage 2,3 gives those shots a faded 90s film look (flashbacks).
--talk lines.txt: the characters speak (Vishnu, 23 Dec: not only music). One subtitle per shot in the file, an empty
line = nobody speaks. Voices are levelled and the tune stays far behind them.
--soft plays a slow flute-like tune instead, for emotional Reels.
--trim N:START:END keeps only that part of shot N (seconds), e.g. --trim 1:0:1.6.
--crop N zooms shot N (1-based) on the centre-left, to hide a continuity slip in the background.
--zoom N:1.12 zooms shot N on the centre, to hide a rough paper edge around a retro drawing.
caption.txt is written by hand next to it."""
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

SR = 44100


def playful_music(path: Path, secs: float) -> None:
    """Original bouncy marimba + bass loop (C major pentatonic), generated from scratch."""
    rng, beat, n = np.random.default_rng(3), 60 / 112, int(secs * SR)
    out = np.zeros(n)

    def note(f, d, amp, kind):
        t = np.arange(int(d * SR)) / SR
        if kind == "mar":
            s = (np.sin(2 * np.pi * f * t) + 0.35 * np.sin(8 * np.pi * f * t) * np.exp(-t * 30)) * np.exp(-t * 7)
        elif kind == "pluck":
            s = (np.sin(2 * np.pi * f * t) + 0.3 * np.sin(4 * np.pi * f * t)) * np.exp(-t * 12)
        else:
            s = np.sin(2 * np.pi * f * t) * np.exp(-t * 4)
        s[:200] *= np.linspace(0, 1, 200)
        return amp * s

    def put(s, at):
        i = int(at * SR)
        if i < n:
            e = min(n, i + len(s))
            out[i:e] += s[:e - i]

    c = 261.63
    pent = [1, 9 / 8, 5 / 4, 3 / 2, 5 / 3, 2, 9 / 4, 5 / 2]
    roots = [1, 5 / 6, 2 / 3, 3 / 4]  # C Am F G
    mel = [0, 2, 4, 2, 5, 4, 2, 1, 0, 2, 4, 5, 7, 5, 4, 2, 3, 4, 5, 4, 2, 1, 2, 0, 4, 5, 7, 6, 5, 4, 2, 4]
    t, i = 0.0, 0
    while t < secs:
        r = c / 2 * roots[int(t / (4 * beat)) % 4]
        put(note(r, beat * 0.9, 0.35, "bass"), t)
        if i % 2 == 0:
            put(note(r * 2, beat * 0.5, 0.12, "pluck"), t + beat / 2)
        if rng.random() > 0.15:
            put(note(c * 2 * pent[mel[i % len(mel)]], beat * 0.9, 0.22, "mar"), t)
        t += beat / 2
        i += 1
    f = int(1.5 * SR)
    out[-f:] *= np.linspace(1, 0, f)
    out = out / np.abs(out).max() * 0.7
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((out * 32767).astype(np.int16).tobytes())


def soft_music(path: Path, secs: float) -> None:
    """Original slow flute-like tune over warm held chords (C major pentatonic), for emotional Reels."""
    beat, n = 60 / 66, int(secs * SR)
    out = np.zeros(n + SR * 6)

    def tone(f, at, d, amp, attack, vibrato=0.0):
        t = np.arange(int(d * SR)) / SR
        phase = 2 * np.pi * f * t + vibrato * np.sin(2 * np.pi * 5 * t) * np.minimum(t, 1)
        s = np.sin(phase) + 0.25 * np.sin(2 * phase) + 0.08 * np.sin(3 * phase)
        i = int(at * SR)
        out[i:i + len(s)] += amp * s * np.minimum(1, t / attack) * np.minimum(1, (d - t) / (0.4 * d))

    c = 261.63
    chords = [(1, 5 / 4, 3 / 2), (5 / 6, 1, 5 / 4), (2 / 3, 5 / 6, 1), (3 / 4, 9 / 8, 3 / 2)]  # C Am F G
    tune = [3 / 2, 5 / 3, 3 / 2, 5 / 4, 9 / 8, 5 / 4, 1, None, 5 / 4, 3 / 2, 5 / 3, 2, 5 / 3, 3 / 2, 9 / 8, None]
    t, i = 0.0, 0
    while t < secs:
        if i % 2 == 0:
            for m in chords[i // 2 % 4]:
                tone(c / 2 * m, t, 4.4 * beat, 0.10, 0.5)
        f = tune[i % len(tune)]
        if f:
            tone(2 * c * f, t, 2.2 * beat, 0.16, 0.12, 0.25)
        t += 2 * beat
        i += 1
    out = out[:n]
    f = int(1.5 * SR)
    out[-f:] *= np.linspace(1, 0, f)
    out = out / np.abs(out).max() * 0.7
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((out * 32767).astype(np.int16).tobytes())


ASS = """[Script Info]
ScriptType: v4.00+
PlayResX: 720
PlayResY: 1280

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Top,Noto Sans Telugu,52,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,1,0,0,0,100,100,0,0,1,5,2,8,40,40,110,1
Style: Say,Noto Sans Telugu,50,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,1,0,0,0,100,100,0,0,1,5,2,2,40,40,330,1
Style: End,Noto Sans Telugu,46,&H0000FFFF,&H00FFFFFF,&H00000000,&H80000000,1,0,0,0,100,100,0,0,1,5,2,2,40,40,170,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.00,0:00:03.20,Top,,0,0,0,,{{\\fad(150,250)}}{hook}
Dialogue: 0,{end_start},{end_end},End,,0,0,0,,{{\\fad(250,0)}}{end}\\N{{\\c&HFFFFFF&}}మీ వాళ్లకి పంపండి • ఫాలో అవ్వండి
{says}"""


def ts(s: float) -> str:
    return f"0:{int(s // 60):02d}:{s % 60:05.2f}"


def main() -> None:
    args = sys.argv[1:]
    crop, vintage, trim, zoom, says = set(), set(), {}, {}, None
    music = soft_music if "--soft" in args else playful_music
    args = [a for a in args if a != "--soft"]
    if "--talk" in args:
        k = args.index("--talk"); says = Path(args[k + 1]).read_text(encoding="utf-8").splitlines(); del args[k:k + 2]
    while "--trim" in args:
        k = args.index("--trim"); n, a, b = args[k + 1].split(":"); trim[int(n)] = (float(a), float(b)); del args[k:k + 2]
    while "--crop" in args:
        k = args.index("--crop"); crop.add(int(args[k + 1])); del args[k:k + 2]
    while "--zoom" in args:
        k = args.index("--zoom"); n, z = args[k + 1].split(":"); zoom[int(n)] = float(z); del args[k:k + 2]
    while "--vintage" in args:  # flashback shots (90s episodes): warm faded film look
        k = args.index("--vintage"); vintage |= {int(x) for x in args[k + 1].split(",")}; del args[k:k + 2]
    out_dir, hook, end, shots = Path(args[0]), args[1], args[2], args[3:]
    out_dir.mkdir(parents=True, exist_ok=True)
    if says is not None and len(says) != len(shots):
        sys.exit(f"--talk has {len(says)} lines for {len(shots)} shots")
    total, subs, cuts = 0.0, "", []
    for i, s in enumerate(shots):
        # the video stream's own length: Flow's sound runs ~0.03 s longer, which would push later shots out of sync
        a, b = trim.get(i + 1) or (0.0, float(subprocess.check_output(
            ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=duration", "-of", "csv=p=0", s]).strip()))
        cuts.append((a, b))
        if says and says[i].strip():
            subs += f"Dialogue: 0,{ts(total + 0.1)},{ts(total + b - a - 0.1)},Say,,0,0,0,,{says[i].strip()}\n"
        total += b - a
    tmp = Path(tempfile.mkdtemp())
    music(tmp / "music.wav", total)
    (tmp / "t.ass").write_text(ASS.format(hook=hook, end=end, end_start=ts(total - 3.1), end_end=ts(total), says=subs), encoding="utf-8")
    inputs, chains, cat = [], [], ""
    for i, s in enumerate(shots):
        inputs += ["-i", s]
        pre = "crop=270:480:30:150," if (i + 1) in crop else ""
        if i + 1 in zoom:
            pre = f"crop=iw/{zoom[i + 1]}:ih/{zoom[i + 1]},"
        post = (",colorchannelmixer=.80:.30:.10:0:.25:.75:.10:0:.20:.30:.55,eq=contrast=0.95:brightness=0.02,"
                "noise=alls=8:allf=t,vignette=PI/5" if (i + 1) in vintage else "")
        chains.append(f"[{i}:v]trim={cuts[i][0]}:{cuts[i][1]},setpts=PTS-STARTPTS,{pre}scale=720:1280:flags=lanczos,setsar=1,fps=30{post}[v{i}]")
        a, b = cuts[i]
        level = "dynaudnorm=f=250:g=15:p=0.9:m=8," if says else ""
        chains.append(f"[{i}:a]atrim={a}:{b},asetpts=PTS-STARTPTS,{level}aresample=44100,aformat=channel_layouts=stereo,"
                      f"apad,atrim=0:{b - a},afade=t=in:d=0.02,afade=t=out:st={b - a - 0.04}:d=0.04[a{i}]")
        cat += f"[v{i}][a{i}]"
    m = len(shots)
    fc = (";".join(chains) + f";{cat}concat=n={m}:v=1:a=1[v][a];"
          f"[v]unsharp=5:5:0.6,eq=saturation=1.05,ass={tmp / 't.ass'}[vo];"
          f"[a]volume=0.85,aresample=44100[ca];[{m}:a]volume={0.10 if says else 0.4}[mu];"
          "[ca][mu]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[ao]")
    subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-i", str(tmp / "music.wav"), "-filter_complex", fc,
                    "-map", "[vo]", "-map", "[ao]", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-maxrate", "3M", "-bufsize", "6M",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart",
                    str(out_dir / "reel.mp4")], check=True)
    print(f"Wrote {out_dir / 'reel.mp4'} ({total:.1f} s)")


if __name__ == "__main__":
    main()
