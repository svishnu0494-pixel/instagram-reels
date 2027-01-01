"""Assembles footage, voice, music and animated captions into a 9:16 Reel with ffmpeg."""
import json
import random
import re
import subprocess
import time
from pathlib import Path

GAP = 0.18  # breath between lines (seconds)


def run(cmd: list[str], cwd: Path | None = None) -> None:
    subprocess.run(cmd, check=True, cwd=cwd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def duration(path: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                          "-of", "default=nw=1:nk=1", str(path)],
                         check=True, capture_output=True, text=True).stdout
    return float(out.strip())


def presenter_photo(cfg: dict) -> Path | None:
    """Vishnu's cut-out photo. It is never in this public repo: the workflow puts the file there just before a real post."""
    p = Path(cfg.get("presenter_photo") or "")
    return p.resolve() if p.is_file() else None


def _ts(t: float) -> str:
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    return f"{int(h)}:{int(m):02d}:{s:05.2f}"


def _clean(text: str) -> str:
    return re.sub(r"[{}\\]", "", text)


def build_captions(lines: list[str], durations: list[float], cfg: dict, out: Path, cta_last: bool = False,
                   highlights: list[str] | None = None) -> Path:
    w, h = cfg["width"], cfg["height"]
    per = cfg.get("caption_words_per_chunk", 3)
    hi = cfg.get("caption_highlight_color", "&H0000FFFF")
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Cap,{cfg.get('caption_font', 'DejaVu Sans')},{int(w * 0.085)},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,{int(w * 0.008)},3,5,80,80,0,1
Style: Badge,{cfg.get('caption_font', 'DejaVu Sans')},{int(w * 0.06)},&H00FFFFFF,&H00FFFFFF,&H00B0306E,&H80000000,-1,0,0,0,100,100,0,0,3,{int(w * 0.02)},0,7,40,40,0,1
Style: Cover,{cfg.get('caption_font', 'DejaVu Sans')},{int(w * 0.115)},&H0000E5FF,&H0000E5FF,&H00000000,&H96000000,-1,0,0,0,100,100,0,0,1,{int(w * 0.014)},6,5,50,50,0,1
Style: CoverPart,{cfg.get('caption_font', 'DejaVu Sans')},{int(w * 0.075)},&H00FFFFFF,&H00FFFFFF,&H002020D0,&H80000000,-1,0,0,0,100,100,0,0,3,{int(w * 0.025)},0,5,60,60,0,1
Style: Cta,{cfg.get('caption_font', 'DejaVu Sans')},{int(w * 0.075)},&H00FFFFFF,&H00FFFFFF,&H003030E0,&H80000000,-1,0,0,0,100,100,0,0,3,{int(w * 0.03)},0,5,60,60,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    cap_y = int(h * (cfg.get("presenter_photo_caption_y", 0.46) if cfg.get("presenter", True) and presenter_photo(cfg)
                     else cfg.get("caption_y", 0.62)))  # never over his face
    highlights = highlights or [""] * len(lines)
    events, t = [], 0.0
    for idx, (line, d) in enumerate(zip(lines, durations)):
        hl = _clean(highlights[idx] or "").upper().strip()
        words = _clean(line).upper().split()
        chunks = [" ".join(words[i:i + per]) for i in range(0, len(words), per)] or [""]
        speak = d - GAP - (float(cfg.get("end_hold_seconds", 0.6)) if cta_last and idx == len(lines) - 1 else 0)
        total_chars = sum(len(c) for c in chunks) or 1
        ct = t
        for c in chunks:
            cd = speak * len(c) / total_chars
            key = bool(hl) and any(word and word in c for word in hl.split())
            color = f"\\c{hi}" if idx == 0 or key else ""  # hook and key word/number in highlight colour
            if key:  # key word: bigger, with a punchy pop
                pop = "\\fscx150\\fscy150\\t(0,120,\\fscx125\\fscy125)"
            else:
                pop = "\\fscx118\\fscy118\\t(0,90,\\fscx100\\fscy100)"
            events.append(f"Dialogue: 0,{_ts(ct)},{_ts(ct + cd)},Cap,,0,0,0,,{{\\pos({w // 2},{cap_y}){pop}{color}}}{c}")
            ct += cd
        if cta_last and idx == len(lines) - 1 and cfg.get("cta_screen"):
            # big "share / comment / follow" banner for the whole closing line
            pulse = "\\t(0,250,\\fscx112\\fscy112)\\t(250,500,\\fscx100\\fscy100)"
            events.append(f"Dialogue: 1,{_ts(t)},{_ts(t + d)},Cta,,0,0,0,,{{\\pos({w // 2},{int(h * 0.3)}){pulse}}}{_clean(cfg['cta_screen'])}")
            if cfg.get("cta_screen_sub"):  # e.g. "watch Part 1 on our profile", smaller, under the banner
                events.append(f"Dialogue: 1,{_ts(t)},{_ts(t + d)},Cta,,0,0,0,,{{\\pos({w // 2},{int(h * 0.38)})\\fscx72\\fscy72}}{_clean(cfg['cta_screen_sub'])}")
        t += d
    if cfg.get("cover_title"):  # thumbnail: big title (+ part) on the opening frames; the cover is taken from here
        end = _ts(cfg.get("cover_seconds", 1.4))
        events.append(f"Dialogue: 3,{_ts(0)},{end},Cover,,0,0,0,,{{\\pos({w // 2},{int(h * 0.3)})\\fad(0,300)}}{_clean(cfg['cover_title'])}")
        if cfg.get("cover_part"):
            events.append(f"Dialogue: 3,{_ts(0)},{end},CoverPart,,0,0,0,,{{\\pos({w // 2},{int(h * 0.44)})\\fad(0,300)}}{_clean(cfg['cover_part'])}")
    if cfg.get("badge"):  # e.g. "Part 2/7", top-left for the whole reel
        events.append(f"Dialogue: 2,{_ts(cfg.get('cover_seconds', 0) if cfg.get('cover_title') else 0)},{_ts(t)},Badge,,0,0,0,,{{\\pos({int(w * 0.05)},{int(h * 0.1)})}}{_clean(cfg['badge'])}")
    out.write_text(header + "\n".join(events) + "\n", encoding="utf-8")
    return out


def render_reel(lines: list[str], voice_files: list[Path], clips: list[Path],
                cfg: dict, work: Path, out: Path, cta_last: bool = False,
                highlights: list[str] | None = None, cards: list[Path | None] | None = None) -> Path:
    w, h, fps = cfg["width"], cfg["height"], cfg["fps"]
    # Instagram's API refuses Reels longer than about 45 s, so speed the voice up a little if needed.
    limit = cfg.get("max_seconds", 44)
    hold = float(cfg.get("end_hold_seconds", 0.6)) if cta_last else 0.0  # the closing banner stays a moment after the voice
    fade = float(cfg.get("transition_seconds") or 0)  # soft dissolve between shots (0 = hard cuts)
    total = sum(duration(v) + GAP for v in voice_files) + hold
    if total > limit:
        tempo = (total - GAP * len(voice_files)) / (limit - (hold or 0.6) - GAP * len(voice_files) - 0.3)
        if tempo > cfg.get("max_speedup", 1.25):
            raise RuntimeError(f"Script is {total:.0f} s; too long to fit Instagram's limit. The next try writes a new one.")
        print(f"Speeding voice up x{tempo:.2f} to fit {limit} s")
        sped = []
        for v in voice_files:
            o = work / f"fast_{Path(v).stem}.wav"
            run(["ffmpeg", "-y", "-i", str(v), "-af", f"atempo={tempo:.3f}", str(o)])
            sped.append(o)
        voice_files = sped
    durations = [duration(v) + GAP for v in voice_files]
    if cta_last:
        durations[-1] += hold

    vlist, alist = [], []
    for i, (v, c, d) in enumerate(zip(voice_files, clips, durations)):
        seg_a = work / f"a{i:02d}.wav"
        run(["ffmpeg", "-y", "-i", str(v), "-af", "apad", "-t", f"{d:.3f}",
             "-ar", "48000", "-ac", "2", str(seg_a)])
        alist.append(seg_a)

        seg_v = work / f"v{i:02d}.mp4"
        if fade and i < len(voice_files) - 1:
            d += fade  # the next shot dissolves in over these extra frames, so voice and captions keep their times
        src_len = duration(c)
        start = random.uniform(0, max(0.0, src_len - d - 0.5)) if src_len > d + 1 else 0
        # slow push-in on every shot keeps motion going even on static footage
        zoom = f"scale={int(w * 1.08)}:{int(h * 1.08)}:force_original_aspect_ratio=increase,crop={int(w * 1.08)}:{int(h * 1.08)}," \
               f"crop={w}:{h}:'(iw-{w})/2*(1-t/{d:.3f})':'(ih-{h})/2*(1-t/{d:.3f})'"
        base = f"{zoom},fps={fps},setsar=1,eq=contrast=1.05:saturation=1.12"
        if cfg.get("fit_clips") and src_len < d:  # short animated clip: slow it to fill the line, no looping jump
            start = 0
            base = f"setpts=PTS*{d / src_len:.4f}," + base.replace("eq=contrast=1.05:saturation=1.12", "eq=contrast=1.02")
        punch = float(cfg.get("punch_in_after_seconds") or 0)
        if punch and d > punch and not cfg.get("fit_clips"):  # long line: switch between wide and close every ~2.5 s
            step = d / max(2, round(d / punch))
            base += (f",split[wide][near];[near]scale={int(w * 1.2) // 2 * 2}:-2,crop={w}:{h}[close];"
                     f"[wide][close]overlay=0:0:enable='mod(floor(t/{step:.3f}),2)'")
        card = cards[i] if cards and i < len(cards) else None
        if card:  # info card slides in from the top and stays for the line
            cy = int(h * cfg.get("card_y", 0.1))
            # first line: wait until the cover title (thumbnail) has gone, so they don't overlap
            t0 = float(cfg.get("cover_seconds", 0)) if i == 0 and cfg.get("cover_title") else 0.0
            run(["ffmpeg", "-y", "-ss", f"{start:.2f}", "-stream_loop", "-1", "-i", str(c), "-loop", "1", "-i", str(card),
                 "-t", f"{d:.3f}", "-filter_complex",
                 f"[0:v]{base}[bg];[1:v]format=rgba[cd];"
                 f"[bg][cd]overlay=x=(W-w)/2:y='if(lt(t,{t0:.2f}),-h,if(lt(t,{t0 + 0.3:.2f}),-h+(h+{cy})*(t-{t0:.2f})/0.3,{cy}))':shortest=1",
                 "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", str(seg_v)])
        else:
            run(["ffmpeg", "-y", "-ss", f"{start:.2f}", "-stream_loop", "-1", "-i", str(c), "-t", f"{d:.3f}",
                 "-vf", base,
                 "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", str(seg_v)])
        vlist.append(seg_v)

    (work / "v.txt").write_text("".join(f"file '{p.name}'\n" for p in vlist))
    (work / "a.txt").write_text("".join(f"file '{p.name}'\n" for p in alist))
    if fade and len(vlist) > 1:
        chain, last, at = [], "0:v", 0.0
        for k in range(1, len(vlist)):
            at += durations[k - 1]
            chain.append(f"[{last}][{k}:v]xfade=transition=fade:duration={fade}:offset={at:.3f}[x{k}]")
            last = f"x{k}"
        run(["ffmpeg", "-y", *[a for p in vlist for a in ("-i", p.name)], "-filter_complex", ";".join(chain), "-map", f"[{last}]",
             "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "video.mp4"], cwd=work)
    else:
        run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "v.txt", "-c", "copy", "video.mp4"], cwd=work)
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "a.txt", "-c", "copy", "voice.wav"], cwd=work)

    if cfg.get("voice_cleanup", True):
        from .voice import cleanup
        cleanup(work / "voice.wav", work / "voice_clean.wav")
        (work / "voice_clean.wav").replace(work / "voice.wav")
    audio = work / "voice.wav"
    music_dir = Path(cfg.get("music_dir") or "")
    tracks = [p for p in music_dir.glob("*") if p.suffix.lower() in {".mp3", ".wav", ".m4a"}] if music_dir.is_dir() else []
    if cfg.get("music_track"):  # e.g. the generated flute + tanpura track for stories
        tracks = [Path(cfg["music_track"])]
    duck = ""
    if cfg.get("music_style") == "suspense":  # made for this script: builds up to the answer, dips under the voice
        from .music_gen import make_suspense
        tracks = [make_suspense(work / "suspense.wav", durations, max(1, len(durations) - (3 if cta_last else 2)),
                                seed=int(time.strftime("%Y%m%d")))]
        duck = "sidechaincompress=threshold=0.03:ratio=3:attack=15:release=350"
    if tracks:
        track = random.choice(tracks)
        run(["ffmpeg", "-y", "-i", "voice.wav", "-stream_loop", "-1", "-i", str(track.resolve()),
             "-filter_complex",
             f"[1:a]volume={cfg.get('music_volume', 0.12)},afade=t=in:d={0.05 if duck else 0.5},aresample=48000[m{0 if duck else ''}];"
             + (f"[0:a]asplit[v][key];[m0][key]{duck}[m];[v]" if duck else "[0:a]") +
             "[m]amix=inputs=2:duration=first:dropout_transition=0:normalize=0,alimiter=limit=0.95[a]",  # normalize=0: amix would halve the voice
             "-map", "[a]", "-ar", "48000", "mixed.wav"], cwd=work)
        audio = work / "mixed.wav"
    from .sfx import add_effects, add_ambience
    audio = add_ambience(audio, work / "with_ambience.wav", lines, durations, cfg)
    audio = add_effects(audio, work / "with_sfx.wav", lines, durations, cfg, cta_last, highlights, GAP)

    build_captions(lines, durations, cfg, work / "captions.ass", cta_last, highlights)
    if cfg.get("presenter", True):  # cartoon presenter talking along with the voice, bottom-left
        from .mascot import build_track
        photo = presenter_photo(cfg)
        pw = int(w * cfg.get("presenter_photo_width" if photo else "presenter_width", 0.34))
        track = build_track(work / "voice.wav", work, pw, fps, photo)
        py = int(h * cfg.get("presenter_photo_y" if photo else "presenter_y", 0.6))
        run(["ffmpeg", "-y", "-i", "video.mp4", "-i", track.name, "-filter_complex",
             f"[1:v]format=rgba[m];[0:v][m]overlay=x=24:y={py}:eof_action=repeat",
             "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "video_p.mp4"], cwd=work)
        (work / "video_p.mp4").replace(work / "video.mp4")
    if cfg.get("particles"):  # floating lights, twinkling sparkles, warm glow (story Reels)
        from .particles import build_loop
        loop = build_loop(work / "particles.mov", w, h, fps)
        run(["ffmpeg", "-y", "-i", "video.mp4", "-stream_loop", "-1", "-i", loop.name, "-filter_complex",
             f"[1:v]scale={w}:{h},format=rgba[p];[0:v][p]overlay=0:0:shortest=1",
             "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "video_p.mp4"], cwd=work)
        (work / "video_p.mp4").replace(work / "video.mp4")
    # Instagram's API refuses Reels over ~45 s at 1080p (720p works up to 90 s+, tested 13 Dec),
    # so longer Reels are exported at 720x1280. Bitrate is capped to keep uploads quick.
    total = sum(durations)
    hd = total <= cfg.get("hd_max_seconds", 44)
    vf = "ass=captions.ass" if hd else "ass=captions.ass,scale=720:1280:flags=lanczos"
    kbps = int(cfg.get("video_kbps", 3500)) if hd else 2000  # 2.5 Mbps 87 s story reel was refused 3x by Instagram (ProcessingFailedError, 14 Dec); 2 Mbps + 48 kHz went through
    end_fade = float(cfg.get("end_fade_seconds") or 0)  # picture and sound fade out together: a real ending
    af = []
    if end_fade:
        vf += f",fade=t=out:st={total - end_fade:.2f}:d={end_fade}"
        af = ["-af", f"afade=t=out:st={total - end_fade:.2f}:d={end_fade}"]
    if not hd:
        print(f"Reel is {total:.0f} s: exporting at 720x1280 (Instagram's API limit for longer Reels)")
    run(["ffmpeg", "-y", "-i", "video.mp4", "-i", audio.name, "-vf", vf, *af,
         "-c:v", "libx264", "-preset", "medium", "-b:v", f"{kbps}k", "-maxrate", f"{int(kbps * 1.3)}k",
         "-bufsize", f"{kbps * 2}k", "-profile:v", "high" if hd else "main", "-pix_fmt", "yuv420p",
         "-r", str(fps), "-c:a", "aac", "-b:a", "192k" if hd else "128k", "-ar", "44100" if hd else "48000",
         "-movflags", "+faststart", "-shortest", str(out.resolve())], cwd=work)
    if cfg.get("clean_out"):  # same Reel with NO on-screen text, for the full-story YouTube video (Vishnu, 15 Dec)
        try:  # never let the extra copy stop the Reel itself
            run(["ffmpeg", "-y", "-i", "video.mp4", "-i", audio.name, "-vf", "scale=720:1280:flags=lanczos",
                 "-c:v", "libx264", "-preset", "medium", "-crf", "23", "-pix_fmt", "yuv420p", "-r", str(fps),
                 "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-movflags", "+faststart", "-shortest",
                 str(Path(cfg["clean_out"]).resolve())], cwd=work)
        except Exception as e:  # noqa: BLE001
            print(f"WARNING: caption-free copy failed: {e}")
    # the closing call-to-action's length, so the full-story video can cut "wait for Part N+1" endings
    (out.parent / "timing.json").write_text(json.dumps({"total": round(total, 3),
                                                        "cta_seconds": round(durations[-1], 3) if cta_last else 0}))
    return out
