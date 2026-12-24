"""Sunday noon "best of the week": a countdown (3, 2, 1) made from short openings of the week's most viewed Reels.

Nobody has to do anything: views come from Instagram and YouTube, the videos are read back from Instagram
(or from the queue folders in this repo), and everything is a new edit, never a re-upload of a whole Reel.
"""
import re
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import requests

from . import state, youtube
from .config import ROOT
from .instagram import InstagramPublisher
from .render import duration, run

IST = ZoneInfo("Asia/Kolkata")
TEASE = 2.0             # seconds of No. 1 shown first, to raise the question
BIT = (6.5, 9.5)        # length of each bit; it is cut at the quietest moment in this range
DEVOTIONAL_START = (0.3, 0.42)  # devotional Reels open with "good morning, today is Wednesday...": start later, in the story
W, H = 720, 1280
CLIP_W, CLIP_H, CLIP_Y = 562, 1000, 200  # the old Reel sits in a frame, the countdown is written above it


def week(now: datetime) -> tuple[datetime, datetime]:
    """Seven whole days ending two days ago (on a Sunday: Saturday to Friday), so every Reel had time to get views."""
    end = now.astimezone(IST).replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=1)
    return end - timedelta(days=7), end


def candidates(posts: list[dict], now: datetime) -> list[dict]:
    start, end = week(now)
    return [p for p in posts if p.get("media_id") and start <= datetime.fromisoformat(p["at"]) < end
            and not p["title"].startswith(("Weekly:", "Market"))]


def youtube_views(ids: list[str]) -> dict[str, int]:
    if not ids or not youtube.configured():
        return {}
    try:
        r = requests.get("https://www.googleapis.com/youtube/v3/videos", timeout=30,
                         params={"part": "statistics", "id": ",".join(ids[:50])},
                         headers={"Authorization": f"Bearer {youtube.access_token()}"})
        r.raise_for_status()
        return {v["id"]: int(v["statistics"].get("viewCount", 0)) for v in r.json().get("items", [])}
    except Exception as e:  # noqa: BLE001 - Instagram views alone are enough to rank
        print(f"WARNING: no YouTube views ({type(e).__name__}); ranking by Instagram only")
        return {}


def ranked(cfg: dict, now: datetime) -> list[dict]:
    """The week's Reels, most viewed first. A Reel deleted from Instagram is left out."""
    ig, out = InstagramPublisher(cfg), []
    posts = candidates(state.load()["posts"], now)
    yt = youtube_views([p["youtube_id"] for p in posts if p.get("youtube_id")])
    for p in posts:
        try:
            media = ig._check(requests.get(ig._url(p["media_id"]), timeout=30, params={
                "fields": "caption,media_url", "access_token": ig.token}))
            stats = ig._check(requests.get(ig._url(f"{p['media_id']}/insights"), timeout=30, params={
                "metric": "views", "access_token": ig.token}))
            views = int(stats["data"][0]["values"][0]["value"])
        except RuntimeError as e:
            print(f"Skipping {p['title']}: {e}")
            continue
        out.append({**p, "caption": media.get("caption") or "", "media_url": media.get("media_url"),
                    "views": views + yt.get(p.get("youtube_id"), 0)})
    out.sort(key=lambda p: -p["views"])
    for p in out:
        print(f"{p['views']:>7} views  {p['title']}")
    return out


def fetch(post: dict, out: Path) -> Path | None:
    local = ROOT / post["video"]
    if local.is_file():
        return local
    if not post["media_url"]:
        return None
    with requests.get(post["media_url"], timeout=120, stream=True) as r:
        if not r.ok:
            return None
        with open(out, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    return out


def bit(video: Path, devotional: bool = False) -> tuple[float, float]:
    """Start and end of the part to show, both at quiet moments, so a word is not cut in the middle."""
    total, start = duration(video), 0.0
    if devotional:
        start = _quietest(video, *(total * x for x in DEVOTIONAL_START))
    return start, _quietest(video, start + BIT[0], min(start + BIT[1], total))


def _quietest(video: Path, lo: float, hi: float) -> float:
    rate = 8000
    if hi <= lo:
        return hi
    with tempfile.TemporaryDirectory() as tmp:
        raw = Path(tmp) / "a.raw"
        run(["ffmpeg", "-y", "-v", "error", "-ss", str(lo), "-t", str(hi - lo), "-i", str(video), "-map", "0:a:0",
             "-af", "highpass=f=200,lowpass=f=3000", "-ac", "1", "-ar", str(rate), "-f", "s16le", str(raw)])
        a = np.frombuffer(raw.read_bytes(), np.int16).astype(np.float64)
    win = rate // 4
    if len(a) <= win:
        return hi
    energy = np.convolve(a * a, np.ones(win), "valid")
    return round(lo + (int(energy.argmin()) + win / 2) / rate, 2)


ASS = """[Script Info]
ScriptType: v4.00+
PlayResX: 720
PlayResY: 1280

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Head,Noto Sans Telugu,62,&H00FFFFFF,&H00FFFFFF,&H00000000,&H80000000,1,0,0,0,100,100,0,0,1,5,2,5,20,20,0,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
YELLOW, WHITE = r"{\c&H00E5FF&}", r"{\c&HFFFFFF&}"


def _ts(t: float) -> str:
    return f"0:{int(t // 60):02d}:{t % 60:05.2f}"


def render(videos: list[Path], out: Path, devotional: tuple[bool, ...] = ()) -> Path:
    """videos: No. 1 first; devotional: which of them are devotional Reels. Shows a flash of No. 1, then the openings of No. 3, 2 and 1."""
    top = videos[0]
    mid = duration(top) * 0.65
    parts = [(top, mid, mid + TEASE, f"{YELLOW}ఈ వారం నంబర్ 1 ఏది?\\N{WHITE}మీరు మిస్ అయ్యారా?")]
    for n in range(len(videos), 0, -1):
        parts.append((videos[n - 1], *bit(videos[n - 1], any(devotional[n - 1:n])), f"{WHITE}ఈ వారం టాప్ {len(videos)}\\N{YELLOW}నంబర్ {n}"))
    ass, t, inputs, chains, cat = ASS, 0.0, [], [], ""
    for i, (video, a, b, text) in enumerate(parts):
        d = b - a
        heads = [(t, t + d, text)]
        if i == len(parts) - 1:
            end = min(3.0, d / 2)
            heads = [(t, t + d - end, text), (t + d - end, t + d, f"{YELLOW}పూర్తి వీడియోలు ప్రొఫైల్‌లో\\N{WHITE}ఫాలో అవ్వండి")]
        for s, e, words in heads:
            ass += f"Dialogue: 0,{_ts(s)},{_ts(e)},Head,,0,0,0,,{{\\pos(360,112)}}{words}\n"
        t += d
        inputs += ["-ss", f"{a:.2f}", "-t", f"{d:.2f}", "-i", str(video.resolve())]
        chains.append(
            f"[{i}:v]fps=30,setsar=1,split[b{i}][f{i}];"
            f"[b{i}]scale=180:320,boxblur=8:2,eq=brightness=-0.18,scale={W}:{H}[bg{i}];"
            f"[f{i}]scale={CLIP_W}:{CLIP_H}:flags=lanczos[fg{i}];"
            f"[bg{i}][fg{i}]overlay=(W-w)/2:{CLIP_Y},setsar=1,format=yuv420p,trim=0:{d:.2f},setpts=PTS-STARTPTS[v{i}];"
            f"[{i}:a]aresample=44100,aformat=channel_layouts=stereo,loudnorm=I=-15:TP=-1.5,aresample=44100,apad,"
            f"atrim=0:{d:.2f},afade=t=in:d=0.05,afade=t=out:st={d - 0.25:.2f}:d=0.25[a{i}]")
        cat += f"[v{i}][a{i}]"
    with tempfile.TemporaryDirectory() as tmp:
        subs = Path(tmp) / "t.ass"
        subs.write_text(ass, encoding="utf-8")
        run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex",
             ";".join(chains) + f";{cat}concat=n={len(parts)}:v=1:a=1[v][a];[v]ass={subs.name}[vo]",
             "-map", "[vo]", "-map", "[a]", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-maxrate", "3M",
             "-bufsize", "6M", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart",
             str(out.resolve())], cwd=Path(tmp))
    return out


def first_line(caption: str, limit: int = 110) -> str:
    return re.sub(r"\s*#Shorts$", "", youtube.make_title(caption, limit))


def caption(top: list[dict]) -> str:
    lines = "\n".join(f"{n}. {first_line(p['caption'])}" for n, p in enumerate(top, 1))
    return (f"ఈ వారం మీరు ఎక్కువగా చూసిన టాప్ {len(top)} రీల్స్! మీరు ఏది మిస్ అయ్యారు? 👀\n\n{lines}\n\n"
            "👉 పూర్తి వీడియోలు మా ప్రొఫైల్‌లో ఉన్నాయి. మీకు నచ్చిన నంబర్ కామెంట్ చేయండి, మీ వాళ్లకి Share చేయండి! "
            "రోజూ కొత్త రీల్స్ కోసం @vishnus_talks ని Follow అవ్వండి.\n\n"
            "#telugureels #bestoftheweek #top3 #telugu #trendingreels\n")


def make(cfg: dict, now: datetime | None = None, count: int = 3) -> Path:
    """Writes output/<date>-weekly/ (reel.mp4, caption.txt, youtube_title.txt) and returns the folder."""
    now = now or datetime.now(IST)
    folder = ROOT / "output" / f"{now:%Y%m%d-%H%M}-weekly"
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        top, videos = [], []
        for p in ranked(cfg, now):
            video = fetch(p, Path(tmp) / f"{p['media_id']}.mp4")
            if not video:
                print(f"No video file for {p['title']}; taking the next one")
                continue
            top.append(p)
            videos.append(video)
            if len(top) == count:
                break
        if len(top) < count:
            raise RuntimeError(f"Only {len(top)} usable Reels this week; no best-of-the-week Reel.")
        render(videos, folder / "reel.mp4", tuple(p["title"].startswith("Devotional") for p in top))
    (folder / "caption.txt").write_text(caption(top), encoding="utf-8")
    (folder / "youtube_title.txt").write_text(
        f"ఈ వారం నంబర్ 1 ఏది? టాప్ {count} | Best of the week Telugu {now.day} {now:%b}\n", encoding="utf-8")
    print(f"Best of the week: {folder / 'reel.mp4'} ({duration(folder / 'reel.mp4'):.1f} s)")
    return folder
