"""After the LAST part of a story series posts, joins all its parts into one full-story video
and uploads it to YouTube (Vishnu, 15 Dec: "after all parts post, merge them and post on YouTube").

Where each part comes from:
  1. the Reel folder from this run (the final part is still on disk), else
  2. Instagram: the posted Reel is downloaded through the Graph API (media_url), using the
     media id saved in state when the part posted (config full_story.part_media for older parts,
     then a title match in the posting history).

The "wait for Part N+1 / follow" ending of parts 1..N-1 is cut when its length is known, so the
full video plays straight through. Each part keeps its "Part N" title card, which works as a chapter
marker, and the YouTube description gets chapter timestamps.

Nothing here ever touches the Instagram post: errors are printed, the story stays "pending" in
state, and the next scheduled run tries again (up to full_story.max_attempts times).
"""
import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

import requests

from . import state
from .config import ROOT, env
from .render import duration, run

W, H, FPS = 720, 1280, 30  # long story parts are 720p already; Shorts-style vertical full video
CACHE = ROOT / "full_story_cache"


def _slug(story: dict) -> str:
    t = story["plan"].get("title_en") or story["plan"]["title"]
    return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")[:60] or "story"


def clean_path(story: dict, part: int) -> Path:
    return CACHE / _slug(story) / f"part-{part}.mp4"


def save_clean(story: dict, part: int, video: Path, cta_seconds: float | None) -> None:
    """Keeps a part's caption-free copy (committed with the state) until the full video is uploaded."""
    if not story or not video.exists():
        return
    dst = clean_path(story, part)
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(video, dst)
    dst.with_suffix(".json").write_text(json.dumps({"cta_seconds": cta_seconds}), encoding="utf-8")
    print(f"Full story: saved caption-free Part {part} ({dst.stat().st_size / 1e6:.1f} MB)")


def _settings(cfg: dict) -> dict:
    return cfg.get("full_story", {}) or {}


def _ig_media_url(cfg: dict, media_id: str) -> str:
    version = cfg.get("graph_api_version", "v27.0")
    host = env("IG_GRAPH_HOST", required=False) or "https://graph.facebook.com"
    r = requests.get(f"{host}/{version}/{media_id}", timeout=30,
                     params={"fields": "media_url,media_type", "access_token": env("IG_ACCESS_TOKEN")})
    data = r.json()
    if "error" in data or not data.get("media_url"):
        raise RuntimeError(f"Instagram has no video link for media {media_id}: {data.get('error', data)}")
    return data["media_url"]


def _download(url: str, out: Path) -> Path:
    with requests.get(url, stream=True, timeout=120) as r:
        r.raise_for_status()
        with out.open("wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    return out


def _part_media_from_history(title: str, title_en: str, part: int) -> str | None:
    """Older posts don't have their media id in the series state: match the post title ('<title> part N')."""
    for p in reversed(state.load().get("posts", [])):
        t = (p.get("title") or "").lower()
        if p.get("media_id") and t.endswith(f"part {part}") and (title.lower() in t or title_en.lower() in t):
            return p["media_id"]
    return None


def part_sources(cfg: dict, story: dict) -> list[dict]:
    """[{part, media_id, video, cta_seconds}] for every part of a finished (or running) story."""
    plan = story["plan"]
    known = (_settings(cfg).get("part_media") or {}).get(plan.get("title_en", ""), {}) or {}
    posted = story.get("posted", {}) or {}
    out = []
    for n in range(1, len(plan["parts"]) + 1):
        rec = dict(posted.get(str(n)) or {})
        rec["part"] = n
        k = known.get(n) or known.get(str(n)) or {}
        k = k if isinstance(k, dict) else {"media_id": str(k)}  # "id" or {media_id, cta_seconds}
        for key, val in k.items():
            rec.setdefault(key, str(val) if key == "media_id" else val)
        if not rec.get("media_id"):
            rec["media_id"] = _part_media_from_history(plan["title"], plan.get("title_en", ""), n)
        out.append(rec)
    return out


def _normalise(src: Path, out: Path, keep: float) -> Path:
    """Same size/fps/audio for every part (so they join without re-timing), soft fade at the cut."""
    fade = 0.25
    run(["ffmpeg", "-y", "-i", str(src), "-t", f"{keep:.3f}", "-filter_complex",
         f"[0:v]scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={FPS},"
         f"fade=t=out:st={max(0.0, keep - fade):.3f}:d={fade}[v];"
         f"[0:a]aresample=48000,aformat=channel_layouts=stereo,afade=t=out:st={max(0.0, keep - fade):.3f}:d={fade}[a]",
         "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
         "-c:a", "aac", "-b:a", "160k", "-ar", "48000", str(out)])
    return out


def _clock(t: float) -> str:
    t = int(t)
    return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60}:{t % 60:02d}"


def build(cfg: dict, story: dict, out_dir: Path, allow_missing: bool = False) -> tuple[Path, list[float]]:
    """Joins the parts; returns (video, start time of each part). allow_missing = preview with what's posted."""
    st = _settings(cfg)
    work = out_dir / "_work"
    work.mkdir(parents=True, exist_ok=True)
    sources = part_sources(cfg, story)
    last = len(sources)
    pieces, starts, t = [], [], 0.0
    for s in sources:
        n = s["part"]
        clean = clean_path(story, n)
        local = ROOT / s["video"] / "reel.mp4" if s.get("video") else None
        if clean.exists():  # caption-free copy (Vishnu: no Telugu captions in the YouTube video)
            src = clean
            meta = json.loads(clean.with_suffix(".json").read_text(encoding="utf-8")) if clean.with_suffix(".json").exists() else {}
            if meta.get("cta_seconds"):
                s["cta_seconds"] = meta["cta_seconds"]
        elif st.get("require_clean", True) and not allow_missing:
            raise RuntimeError(f"Part {n} has no caption-free copy ({clean.relative_to(ROOT)}); "
                               "run workflow kind story-clean while the series is still running")
        elif local and local.exists():
            src = local
        elif s.get("media_id"):
            print(f"Full story: downloading Part {n} from Instagram (media {s['media_id']})")
            src = _download(_ig_media_url(cfg, s["media_id"]), work / f"src{n:02d}.mp4")
        elif allow_missing:
            print(f"Full story: Part {n} not posted yet; preview stops at Part {n - 1}")
            break
        else:
            raise RuntimeError(f"Part {n}: no saved video and no Instagram media id")
        full = duration(src)
        keep = full
        cta = float(s.get("cta_seconds") or 0)
        if n < last and st.get("trim_part_endings", True) and 0 < cta < full / 2:
            keep = full - cta  # drop "wait for Part N+1 / follow" so the story runs on
        print(f"Full story: Part {n}: {full:.1f} s, using {keep:.1f} s")
        pieces.append(_normalise(src, work / f"p{n:02d}.mp4", keep))
        starts.append(t)
        t += duration(pieces[-1])
    if not pieces:
        raise RuntimeError("No parts to join")
    (work / "list.txt").write_text("".join(f"file '{p.name}'\n" for p in pieces), encoding="utf-8")
    video = out_dir / "reel.mp4"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "list.txt", "-c", "copy",
         "-movflags", "+faststart", str(video.resolve())], cwd=work)
    shutil.rmtree(work, ignore_errors=True)
    print(f"Full story: {len(pieces)} parts, {duration(video):.0f} s -> {video}")
    return video, starts


def title_for(cfg: dict, plan: dict) -> str:
    fmt = _settings(cfg).get("title", "{title} | పూర్తి కథ | {title_en} Full Story")
    title = re.sub(r"[<>]", "", fmt.format(title=plan["title"], title_en=plan.get("title_en", ""))).strip()
    return title if len(title) <= 100 else title[:99].rstrip() + "…"


def description_for(cfg: dict, plan: dict, starts: list[float]) -> str:
    """Moral, chapter timestamps (YouTube turns 3+ of them into chapters) and hashtags."""
    chap = cfg.get("cover_part", "పార్ట్ {part}")
    lines = [plan["title"], plan.get("title_en", ""), "",
             _settings(cfg).get("intro", "అన్ని భాగాలు ఒకే వీడియోలో! Full story, all parts in one video."), ""]
    if len(starts) >= 3:
        lines += [f"{_clock(s)} {chap.format(part=i + 1)}" for i, s in enumerate(starts)] + [""]
    if plan.get("moral"):
        lines += [f"నీతి: {plan['moral']}", ""]
    lines.append(_settings(cfg).get("cta", "కథ నచ్చితే Like, Share చేయండి, ఇలాంటి కథల కోసం Subscribe చేయండి!"))
    tenali = "తెనాలి" in plan["title"] or "Tenali" in plan.get("title_en", "")
    tags = (cfg.get("story_hashtags_tenali") if tenali else cfg.get("story_hashtags")) or []
    tags = list(dict.fromkeys(list(tags) + ["telugustories", "fullstory"]))
    lines += ["", " ".join("#" + re.sub(r"[^\w]", "", t) for t in tags)]
    return "\n".join(lines)


def publish_pending(cfg: dict) -> None:
    """Uploads every finished story still waiting for its full video. Never raises."""
    st = _settings(cfg)
    if not st.get("enabled", True):
        return
    from . import youtube
    from .crosspost import alert
    from .links import with_links
    for story in state.pending_full_stories(max_attempts=int(st.get("max_attempts", 4))):
        title = story["plan"].get("title_en") or story["plan"]["title"]
        state.update_full_story(story["plan"]["title"], {"attempts": story.get("attempts", 0) + 1})
        try:
            if not youtube.configured():
                raise RuntimeError("YouTube secrets not set")
            out = ROOT / "output" / "full-story"
            shutil.rmtree(out, ignore_errors=True)
            video, starts = build(cfg, story, out)
            desc = with_links(description_for(cfg, story["plan"], starts), cfg, "youtube")
            (out / "caption.txt").write_text(desc, encoding="utf-8")
            yt = youtube.upload_video(video, title_for(cfg, story["plan"]), desc, cfg,
                                      tags=["telugu stories", "telugu kathalu", title], short=False)
            state.update_full_story(story["plan"]["title"], {
                "youtube_id": yt, "status": "posted",
                "posted_at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
            print(f"Full story on YouTube: https://youtu.be/{yt}")
            shutil.rmtree(CACHE / _slug(story), ignore_errors=True)  # the saved copies aren't needed any more
        except Exception as e:  # noqa: BLE001 - never break the Reel post
            print(f"WARNING: full-story video for '{title}' failed: {e}")
            if story.get("attempts", 0) + 1 >= int(st.get("max_attempts", 4)):
                alert(f"Full story video not uploaded: {title}",
                      f"The joined video of all parts could not go to YouTube after several tries.\n\nLast error: {e}\n\n"
                      "Retry from Actions > post-reel > Run workflow, kind `full-story`, dry run off "
                      "(after fixing the cause, e.g. the YouTube sign-in).")


def preview(cfg: dict) -> Path:
    """Dry run: joins the parts posted so far (the running series, else the last finished one). Uploads nothing."""
    story = state.series() or (state.load().get("full_stories") or [None])[-1]
    if not story:
        raise SystemExit("No story series to join")
    out = ROOT / "output" / "full-story"
    shutil.rmtree(out, ignore_errors=True)
    video, starts = build(cfg, story, out, allow_missing=True)
    (out / "caption.txt").write_text(title_for(cfg, story["plan"]) + "\n\n" + description_for(cfg, story["plan"], starts),
                                     encoding="utf-8")
    (out / "parts.json").write_text(json.dumps(part_sources(cfg, story), indent=2, ensure_ascii=False), encoding="utf-8")
    return video
