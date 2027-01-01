"""Full-length stories made ONLY for YouTube (Vishnu, 23 Dec): widescreen, narrated, no captions on screen.

One folder per story: youtube_queue/NNN-name/story.json (title, description, lines) + clips/shot-NN.mp4, one
clip per line. A story already rendered elsewhere has video.mp4 (and "chapters") instead of clips; an optional
thumbnail.jpg, "playlist" and a first "comment" are set after the upload, and "made_for_kids": true marks children's stories. Nothing uploads until every clip is there AND story.json says "approved": true, and it only
runs when started by hand (workflow kind `youtube-story`). The same video then goes to the
Facebook Page (unless story.json says "facebook": false). Never posted to Instagram.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

from . import state
from .config import ROOT
from .render import duration, run

QUEUE = ROOT / "youtube_queue"
W, H, FPS = 1920, 1080, 30
GAP, CHAPTER_GAP = 0.45, 1.1  # silence after a line / after the last line of a chapter
MAX_SLOW = 1.6                # a 4 s clip is stretched to 6.4 s at most, then its last frame holds
MAX_FAST = 0.65               # under a short line it plays up to 1.5x faster, so the end of the action still shows
END_HOLD = 3.0                # the closing scene stays this long after the last word


def _load(folder: Path) -> dict:
    return json.loads((folder / "story.json").read_text(encoding="utf-8"))


def clip(folder: Path, n: int) -> Path:
    return folder / "clips" / f"shot-{n:02d}.mp4"


def next_story() -> Path | None:
    """Oldest story not uploaded yet."""
    done = state.youtube_stories()
    return next((d for d in sorted(QUEUE.glob("[0-9]*")) if (d / "story.json").exists() and d.name not in done), None)


def _voices(lines: list[dict], work: Path, cfg: dict, kept: list[Path]) -> list[Path]:
    """Uses the story's own voice/line-NN.mp3 when they are all there, so the upload sounds exactly like the
    checked preview. Otherwise voiced chapter by chapter: short takes split into lines far more reliably than one 4-minute take."""
    if len(kept) == len(lines) and all(v.exists() for v in kept):
        return kept
    from .voice import synthesize_all
    groups: list[list[str]] = []
    for ln in lines:
        if "chapter" in ln or not groups:
            groups.append([])
        groups[-1].append(ln["text"])
    out = []
    for i, texts in enumerate(groups):
        d = work / f"chapter{i:02d}"
        d.mkdir(parents=True, exist_ok=True)
        out += synthesize_all(texts, d, cfg)
    return out


def _segment(src: Path, voice: Path, secs: float, out: Path) -> None:
    frames = round(secs * FPS)
    slow = min(MAX_SLOW, max(MAX_FAST, secs / duration(src)))
    run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-i", str(voice), "-filter_complex",
         f"[0:v]setpts=(PTS-STARTPTS)*{slow:.4f},scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,"
         f"crop={W}:{H},setsar=1,fps={FPS},tpad=stop_mode=clone:stop_duration=30,unsharp=5:5:0.5[v];"
         f"[1:a]aresample=48000,aformat=channel_layouts=stereo,apad[a]",
         "-map", "[v]", "-map", "[a]", "-frames:v", str(frames), "-t", f"{frames / FPS:.4f}",
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-maxrate", "8M", "-bufsize", "16M", "-pix_fmt", "yuv420p", "-c:a", "pcm_s16le", str(out)])


def build(cfg: dict, folder: Path, out_dir: Path, partial: bool = False) -> tuple[Path, list[tuple[float, str]]]:
    """Returns (video, chapters as (start second, name)). partial = preview with only the scenes that have a clip."""
    lines = _load(folder)["lines"]
    gone = [n for n in range(1, len(lines) + 1) if not clip(folder, n).exists()]
    if gone and (not partial or len(gone) == len(lines)):
        raise RuntimeError(f"{folder.name}: clips missing for shots {gone}")
    if gone:
        print(f"Preview without shots {gone}")
    shots = [n for n in range(1, len(lines) + 1) if n not in gone]
    lines = [lines[n - 1] for n in shots]
    shutil.rmtree(out_dir, ignore_errors=True)
    work = out_dir / "_work"
    work.mkdir(parents=True)
    voices = _voices(lines, work, cfg, [folder / "voice" / f"line-{n:02d}.mp3" for n in shots])
    keep = out_dir / "voice"  # goes out with the preview; copy it into the story folder once it is checked
    keep.mkdir()
    for n, v in zip(shots, voices, strict=True):
        run(["ffmpeg", "-y", "-v", "error", "-i", str(v), "-c:a", "libmp3lame", "-b:a", "128k", str(keep / f"line-{n:02d}.mp3")])
    chapters, t, names = [], 0.0, []
    for i, (ln, voice) in enumerate(zip(lines, voices, strict=True)):
        if ln.get("chapter"):
            chapters.append((t, ln["chapter"]))
        ends = i + 1 == len(lines) or "chapter" in lines[i + 1]
        gap = END_HOLD if i + 1 == len(lines) else CHAPTER_GAP if ends else GAP
        secs = round((duration(voice) + gap) * FPS) / FPS
        seg = work / f"s{i:03d}.mov"
        _segment(clip(folder, shots[i]), voice, secs, seg)
        names.append(seg.name)
        t += secs
    (work / "list.txt").write_text("".join(f"file '{n}'\n" for n in names), encoding="utf-8")
    sys.path.insert(0, str(ROOT / "scripts"))
    from family_render import soft_music
    soft_music(work / "music.wav", t)
    video = out_dir / "reel.mp4"
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(work / "list.txt"),
         "-i", str(work / "music.wav"), "-filter_complex",
         "[0:a]asplit[say][key];[1:a]aresample=48000,aformat=channel_layouts=stereo,volume=0.4[m];"
         "[m][key]sidechaincompress=threshold=0.05:ratio=4:attack=60:release=600[mu];"
         "[say][mu]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]",
         "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
         "-movflags", "+faststart", str(video)])
    shutil.rmtree(work, ignore_errors=True)
    print(f"YouTube story {folder.name}: {len(lines)} scenes, {t:.0f} s")
    return video, chapters


def description(story: dict, chapters: list[tuple[float, str]]) -> str:
    from .fullstory import _clock
    out = [story["description"], ""]
    if story.get("playlist"):
        out += [f"అన్ని కథలు / All stories: https://www.youtube.com/playlist?list={story['playlist']}", ""]
    if len(chapters) >= 3:  # YouTube needs three or more to show chapters
        out += [f"{_clock(s)} {name}" for s, name in chapters] + [""]
    return "\n".join(out + ["కథ నచ్చితే Like, Share చేయండి, ఇలాంటి కథల కోసం Subscribe చేయండి!", "",
                            " ".join("#" + t for t in story.get("hashtags", []))])


def check_long(video: Path) -> None:
    """Stops an upload YouTube would treat as a Short (upright or square, up to 3 minutes): Shorts earn no watch hours."""
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", str(video)],
                         capture_output=True, text=True, check=True).stdout
    w, h = (int(x) for x in out.strip().strip(",").split(",")[:2])
    secs = duration(video)
    if w <= h or secs <= 180:
        raise SystemExit(f"Not uploaded: {w}x{h}, {secs:.0f} s would not count as a long video (needs landscape and over 3 minutes)")


def make(cfg: dict, dry_run: bool) -> None:
    folder = next_story()
    if not folder:
        print("No YouTube story waiting")
        return
    story = _load(folder)
    if dry_run and folder.name.startswith("014"):
        from . import tmp_voice
        return tmp_voice.go(cfg, story["lines"])
    if not dry_run and not story.get("approved"):
        raise SystemExit(f'{folder.name} is not approved yet (story.json "approved")')
    out = ROOT / "output" / "youtube-story"
    ready = folder / "video.mp4"
    if ready.exists():
        shutil.rmtree(out, ignore_errors=True)
        out.mkdir(parents=True)
        video, chapters = Path(shutil.copy(ready, out / "reel.mp4")), [(float(t), name) for t, name in story.get("chapters", [])]
    else:
        video, chapters = build(cfg, folder, out, partial=dry_run)
    desc = description(story, chapters)
    (out / "caption.txt").write_text(story["title"] + "\n\n" + desc, encoding="utf-8")
    if dry_run:
        small = out / "small.mp4"  # the preview branch refuses files over 100 MB
        run(["ffmpeg", "-y", "-v", "error", "-i", str(video), "-vf", "scale=1280:720", "-c:v", "libx264", "-preset", "veryfast",
             "-crf", "23", "-maxrate", "2000k", "-bufsize", "4000k", "-c:a", "copy", "-movflags", "+faststart", str(small)])
        small.replace(video)
        print("Dry run: not uploaded")
        return
    check_long(video)
    from . import youtube
    from .links import with_links
    yt = youtube.upload_video(video, story["title"], with_links(desc, cfg, "youtube"), cfg,
                              tags=story.get("tags"), short=False, made_for_kids=bool(story.get("made_for_kids")),
                              translations=story.get("translations"))
    state.record_youtube_story(folder.name, yt)
    if (folder / "thumbnail.jpg").exists():
        try:
            youtube.set_thumbnail(yt, folder / "thumbnail.jpg")
        except Exception as e:  # noqa: BLE001 - the video is already up; only its cover is missing
            print(f"WARNING: {e}")
    if story.get("playlist"):
        try:
            youtube.add_to_playlist(yt, story["playlist"])
        except Exception as e:  # noqa: BLE001 - the video is already up; only the playlist is missing
            print(f"WARNING: {e}")
    if story.get("comment") and not story.get("made_for_kids"):  # children's videos have no comments
        try:
            youtube.add_comment(yt, story["comment"])
        except Exception as e:  # noqa: BLE001 - the video is already up; only the comment is missing
            print(f"WARNING: {e}")
    print(f"YouTube story uploaded: https://youtu.be/{yt}")
    if story.get("facebook", True):
        from .crosspost import long_to_facebook
        fb = long_to_facebook(cfg, video, story["title"], desc, folder / "thumbnail.jpg")
        if fb:
            state.note_youtube_story(folder.name, {"facebook_id": fb})
    youtube.wait_processed(yt)
    problem = youtube.not_counted(yt)
    if problem:
        raise SystemExit(f"https://youtu.be/{yt} will not count toward watch hours: {problem}")
    print("Checked: public and long, so its watch hours count")
