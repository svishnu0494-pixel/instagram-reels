"""Assembles footage, voice, music and animated captions into a 9:16 Reel with ffmpeg."""
import random
import re
import subprocess
from pathlib import Path

GAP = 0.18  # breath between lines (seconds)


def run(cmd: list[str], cwd: Path | None = None) -> None:
    subprocess.run(cmd, check=True, cwd=cwd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "default=nw=1:nk=1", str(path)],
                         check=True, capture_output=True, text=True).stdout
    return float(out.strip())


def _ts(t: float) -> str:
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def _clean(text: str) -> str:
    return re.sub(r"[{}\\]", "", text)


def build_captions(lines: list[str], durations: list[float], cfg: dict, out: Path,
                   badge: str | None = None) -> Path:
    w, h = cfg["width"], cfg["height"]
    story = cfg.get("caption_style") == "story"
    font = cfg.get('caption_font', 'DejaVu Sans')
    per = cfg.get("caption_words_per_chunk", 3)
    hi = cfg.get("caption_highlight_color", "&H0000FFFF")
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{font},{int(w * 0.085)},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,{int(w * 0.008)},3,5,80,80,0,1
Style: Story,{font},{int(w * 0.06)},&H00FFFFFF,&H00FFFFFF,&H00101010,&H80000000,-1,0,0,0,100,100,0,0,1,{int(w * 0.006)},2,2,90,90,{int(h * 0.2)},1
Style: Badge,{font},{int(w * 0.04)},&H00FFFFFF,&H00FFFFFF,&H301D6FE0,&H00000000,-1,0,0,0,100,100,2,0,3,{int(w * 0.012)},0,8,0,0,{int(h * 0.07)},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events, t = [], 0.0
    for idx, (line, d) in enumerate(zip(lines, durations)):
        words = (_clean(line) if story else _clean(line).upper()).split()
        chunks = [" ".join(words[i:i + per]) for i in range(0, len(words), per)] or [""]
        speak = d - GAP
        total_chars = sum(len(c) for c in chunks) or 1
        ct = t
        for c in chunks:
            cd = speak * len(c) / total_chars
            color = f"\\c{hi}" if idx == 0 else ""  # hook in highlight colour
            if story:  # calm subtitle line in the lower third, soft fade instead of a pop
                events.append(f"Dialogue: 0,{_ts(ct)},{_ts(ct + cd)},Story,,0,0,0,,{{\\fad(80,0){color}}}{c}")
            else:
                pop = "\\fscx118\\fscy118\\t(0,90,\\fscx100\\fscy100)"
                events.append(f"Dialogue: 0,{_ts(ct)},{_ts(ct + cd)},Cap,,0,0,0,,{{\\pos({w // 2},{int(h * 0.62)}){pop}{color}}}{c}")
            ct += cd
        t += d
    if badge:
        events.append(f"Dialogue: 1,{_ts(0)},{_ts(min(3.5, t))},Badge,,0,0,0,,{{\\fad(200,300)}} {badge} ")
    out.write_text(header + "\n".join(events) + "\n", encoding="utf-8")
    return out


DRONE = ("0.30*sin(2*PI*69.3*t)"  # low Sa
         "+0.28*sin(2*PI*138.6*t)*(0.75+0.25*sin(2*PI*0.23*t))"
         "+0.18*sin(2*PI*207.9*t)*(0.6+0.4*sin(2*PI*0.17*t+1))"  # Pa
         "+0.14*sin(2*PI*277.2*t)*(0.6+0.4*sin(2*PI*0.11*t+2))"
         "+0.05*sin(2*PI*415.8*t)*(0.5+0.5*sin(2*PI*0.31*t))")


def make_drone(seconds: float, out: Path) -> Path:
    """Soft tanpura-style drone synthesized here: no third-party audio, so nothing to license."""
    run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"aevalsrc='{DRONE}':s=48000:d={seconds + 1:.2f}",
         "-af", "lowpass=f=1800,aecho=0.8:0.7:60|140:0.25|0.18,pan=stereo|c0=c0|c1=c0,"
                "afade=t=in:d=1.5", str(out)])
    return out


def mix_music(work: Path, total: float, cfg: dict) -> str:
    """Puts a music bed under voice.wav; returns the audio file name to use."""
    music_dir = Path(cfg.get("music_dir") or "")
    if music_dir and not music_dir.is_absolute():
        music_dir = Path(__file__).resolve().parent.parent / music_dir
    tracks = [p for p in music_dir.glob("*") if p.suffix.lower() in {".mp3", ".wav", ".m4a"}] if music_dir.is_dir() else []
    if tracks:
        track = random.choice(tracks).resolve()
    elif cfg.get("music_fallback") == "drone":
        track = make_drone(total, work / "drone.wav")
    else:
        return "voice.wav"
    below = cfg.get("music_db_below_voice")
    lufs = cfg.get("loudness_lufs")
    if below is None:  # original behaviour for the mixed-topic reels
        graph = (f"[1:a]volume={cfg.get('music_volume', 0.12)},afade=t=in:d=0.5[m];"
                 f"[0:a][m]amix=inputs=2:duration=first:dropout_transition=0[a]")
    else:
        # voice to -16 LUFS, music bed `below` dB under it, ducked a little more while someone speaks
        graph = (f"[0:a]loudnorm=I=-16:TP=-2,aresample=48000,asplit[v][sc];"
                 f"[1:a]loudnorm=I={-16 - below}:TP=-9,aresample=48000,afade=t=in:d=1[m0];"
                 f"[m0][sc]sidechaincompress=threshold=0.05:ratio=3:attack=40:release=600[m];"
                 f"[v][m]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[a]")
    if lufs is not None:
        graph = graph[:-3] + f"[mx];[mx]loudnorm=I={lufs}:TP=-1.5:LRA=11,aresample=48000[a]"
    run(["ffmpeg", "-y", "-i", "voice.wav", "-stream_loop", "-1", "-i", str(track),
         "-filter_complex", graph, "-map", "[a]", "-ar", "48000", "mixed.wav"], cwd=work)
    return "mixed.wav"


def render_reel(lines: list[str], voice_files: list[Path], clips: list[Path],
                cfg: dict, work: Path, out: Path, badge: str | None = None) -> Path:
    w, h, fps = cfg["width"], cfg["height"], cfg["fps"]
    durations = [duration(v) + GAP for v in voice_files]

    grade = ("eq=contrast=1.07:saturation=1.22:gamma=0.98,colorbalance=rm=0.05:gm=0.01:bm=-0.05:rh=0.03:bh=-0.03"
             if cfg.get("grade") == "warm" else "eq=contrast=1.05:saturation=1.12")
    vlist, alist = [], []
    for i, (v, c, d) in enumerate(zip(voice_files, clips, durations)):
        seg_a = work / f"a{i:02d}.wav"
        run(["ffmpeg", "-y", "-i", str(v), "-af", "apad", "-t", f"{d:.3f}",
             "-ar", "48000", "-ac", "2", str(seg_a)])
        alist.append(seg_a)

        seg_v = work / f"v{i:02d}.mp4"
        src_len = duration(c)
        start = random.uniform(0, max(0.0, src_len - d - 0.5)) if src_len > d + 1 else 0
        # slow push-in on every shot keeps motion going even on static footage
        zoom = f"scale={int(w * 1.08)}:{int(h * 1.08)}:force_original_aspect_ratio=increase,crop={int(w * 1.08)}:{int(h * 1.08)}," \
               f"crop={w}:{h}:'(iw-{w})/2*(1-t/{d:.3f})':'(ih-{h})/2*(1-t/{d:.3f})'"
        run(["ffmpeg", "-y", "-ss", f"{start:.2f}", "-stream_loop", "-1", "-i", str(c), "-t", f"{d:.3f}",
             "-vf", f"{zoom},fps={fps},setsar=1,{grade}",
             "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", str(seg_v)])
        vlist.append(seg_v)

    (work / "v.txt").write_text("".join(f"file '{p.name}'\n" for p in vlist))
    (work / "a.txt").write_text("".join(f"file '{p.name}'\n" for p in alist))
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "v.txt", "-c", "copy", "video.mp4"], cwd=work)
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "a.txt", "-c", "copy", "voice.wav"], cwd=work)

    total = sum(durations)
    audio = mix_music(work, total, cfg)

    build_captions(lines, durations, cfg, work / "captions.ass", badge=badge)
    vf, af = "ass=captions.ass", []
    fade = cfg.get("fade_seconds")
    if fade:
        vf += f",fade=t=in:d={fade},fade=t=out:st={total - fade:.3f}:d={fade}"
        af = ["-af", f"afade=t=out:st={total - fade:.3f}:d={fade}"]
    run(["ffmpeg", "-y", "-i", "video.mp4", "-i", audio, "-vf", vf, *af,
         "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-profile:v", "high", "-pix_fmt", "yuv420p",
         "-r", str(fps), "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
         "-movflags", "+faststart", "-shortest", str(out.resolve())], cwd=work)
    return out
