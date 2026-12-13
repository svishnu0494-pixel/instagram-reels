#!/usr/bin/env python3
"""Viral-style faceless Reels: write -> voice -> footage -> captions -> render -> post.

  python main.py make            # build one reel into output/ (no posting)
  python main.py post <folder>   # post a reel you already built
  python main.py run             # build + post (what the scheduler runs)
  python main.py run --series    # build + post the next part of the daily story series
  python main.py make --series   # build the next story part without posting
  python main.py run --market    # build + post the morning stocks / gold / silver update
  python main.py check           # verify Instagram credentials and posting quota
  python main.py make --demo     # offline smoke test, no API keys needed
  python main.py make --sample   # built-in sample script (skips Claude), real footage + voice
  python main.py make --script output/<folder>/script.json   # re-render an existing script
  python main.py make --voice edge   # override the voice provider (edge = free, testing only)
"""
import argparse
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from reels import state
from reels.config import ROOT, load_config

DEMO_SCRIPT = {
    "title": "Octopus has three hearts",
    "hook": "This animal has three hearts and blue blood.",
    "lines": [
        {"text": "This animal has three hearts and blue blood.", "footage_query": "octopus ocean"},
        {"text": "Two hearts pump blood to the gills.", "footage_query": "underwater coral"},
        {"text": "The third one pumps it to the rest of the body.", "footage_query": "deep sea"},
        {"text": "And when it swims, that third heart stops beating.", "footage_query": "octopus swimming"},
        {"text": "Follow for a fact that rewires your brain every day.", "footage_query": "ocean waves"},
    ],
    "caption": "Nature really said: why have one heart when you can have three? Which animal fact should we cover next?",
    "hashtags": ["octopus", "animalfacts", "didyouknow", "oceanlife", "sciencefacts"],
    "sources": ["Smithsonian Ocean", "National Geographic"],
}


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40]


def build_caption(script: dict, n_tags: int) -> str:
    tags = " ".join("#" + re.sub(r"[^\w]", "", t) for t in script["hashtags"][:n_tags])
    credit = f"\n\n{script['photo_credit']}" if script.get("photo_credit") else ""
    return f"{script['caption']}{credit}\n\n{tags}"


def demo_clip(i: int, out: Path) -> Path:
    colors = ["0x1d3557", "0x2a9d8f", "0x6a4c93", "0xe76f51", "0x264653", "0x8338ec"]
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i",
                    f"gradients=s=720x1280:c0={colors[i % 6]}:c1=black:speed=0.02:d=8",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(out)],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return out


def series_script(cfg: dict) -> dict:
    from reels.script_gen import generate_series_part, generate_series_plan
    cur = state.series()
    if not cur:
        print("Planning a new story series...")
        plan = generate_series_plan(cfg, cfg.get("series_min_parts", 6), cfg.get("series_max_parts", 10),
                                    state.finished_series())
        state.start_series(plan)
        cur = state.series()
    part = cur["next_part"]
    print(f"Writing {cur['plan']['title']} part {part}/{len(cur['plan']['parts'])}...")
    return generate_series_part(cfg, cur["plan"], part)


def make(cfg: dict, demo: bool = False, sample: bool = False, script_file: Path | None = None,
         series: bool = False, market: bool = False) -> Path:
    from reels.render import render_reel
    from reels.voice import synthesize

    if demo:
        script, cfg = DEMO_SCRIPT, {**cfg, "voice_provider": "espeak"}
    elif sample:
        script = json.loads(json.dumps(DEMO_SCRIPT))
    elif series:
        script = series_script(cfg)
        cfg = {**cfg, **(cfg.get("series_overrides") or {})}
    elif market:
        from reels.script_gen import generate_market_script
        print("Looking up today's market numbers...")
        script = generate_market_script(cfg, f"{datetime.now():%A %d %B %Y}")
    elif script_file:
        script = json.loads(script_file.read_text(encoding="utf-8"))
        script.pop("photo_credit", None)
        if script.get("series"):
            cfg = {**cfg, **(cfg.get("series_overrides") or {})}
    else:
        from reels.script_gen import generate_script
        pillar = state.next_pillar(cfg["pillars"])
        print(f"Writing script ({pillar})...")
        script = generate_script(cfg, pillar, state.recent_titles())

    folder = ROOT / "output" / f"{datetime.now():%Y%m%d-%H%M}-{slugify(script['title'])}"
    work = folder / "work"
    work.mkdir(parents=True, exist_ok=True)
    (folder / "script.json").write_text(json.dumps(script, indent=2), encoding="utf-8")
    print(f"Title: {script['title']}")

    lines = [l["text"] for l in script["lines"]]
    print("Recording voiceover...")
    voices = [synthesize(t, work / f"voice{i:02d}.mp3", cfg) for i, t in enumerate(lines)]

    print("Fetching footage...")
    clips = []
    if demo:
        clips = [demo_clip(i, work / f"clip{i:02d}.mp4") for i in range(len(lines))]
    else:
        from reels.footage import fetch_clip
        used: set[str] = set()
        credits, photographers = [], []
        for i, l in enumerate(script["lines"]):
            clip, credit, name = fetch_clip(l["footage_query"], used, cfg, work / f"clip{i:02d}.mp4")
            clips.append(clip)
            credits.append(credit)
            if name and name not in photographers:
                photographers.append(name)
        (folder / "footage_credits.txt").write_text("\n".join(credits) + "\n", encoding="utf-8")
        if photographers:  # Unsplash attribution in the post itself
            script["photo_credit"] = "Photos: " + ", ".join(photographers) + " on Unsplash"

    (folder / "script.json").write_text(json.dumps(script, indent=2), encoding="utf-8")
    print("Rendering...")
    s = script.get("series")
    badge = f"PART {s['part']}/{s['total']}" if s and cfg.get("part_badge") else None
    video = render_reel(lines, voices, clips, cfg, work, folder / "reel.mp4", badge=badge)
    (folder / "caption.txt").write_text(build_caption(script, cfg["hashtag_count"]), encoding="utf-8")
    shutil.rmtree(work, ignore_errors=True)
    print(f"Done: {video}")
    return folder


def post(cfg: dict, folder: Path) -> str:
    from reels.instagram import InstagramPublisher
    script = json.loads((folder / "script.json").read_text(encoding="utf-8"))
    caption = (folder / "caption.txt").read_text(encoding="utf-8")
    print("Uploading to Instagram...")
    media_id = InstagramPublisher(cfg).publish_reel(folder / "reel.mp4", caption)
    state.record(script["title"], str(folder.relative_to(ROOT)), media_id)
    if script.get("series"):
        state.advance_series()
    print(f"Published Reel, media id {media_id}")
    return media_id


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("make"); m.add_argument("--demo", action="store_true")
    m.add_argument("--sample", action="store_true"); m.add_argument("--voice")
    m.add_argument("--script", type=Path); m.add_argument("--series", action="store_true")
    m.add_argument("--market", action="store_true")
    ps = sub.add_parser("post"); ps.add_argument("folder", type=Path)
    r = sub.add_parser("run"); r.add_argument("--series", action="store_true"); r.add_argument("--market", action="store_true")
    sub.add_parser("check")
    args = p.parse_args()
    cfg = load_config()

    if args.cmd == "make":
        if args.voice:
            cfg["voice_provider"] = args.voice
        make(cfg, demo=args.demo, sample=args.sample, script_file=args.script, series=args.series, market=args.market)
    elif args.cmd == "post":
        post(cfg, args.folder.resolve())
    elif args.cmd == "run":
        post(cfg, make(cfg, series=args.series, market=args.market))
    elif args.cmd == "check":
        from reels.instagram import InstagramPublisher
        ig = InstagramPublisher(cfg)
        print(json.dumps({"account": ig.whoami(), "quota": ig.quota()}, indent=2))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
