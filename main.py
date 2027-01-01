#!/usr/bin/env python3
"""Viral-style faceless Reels: write -> voice -> footage -> captions -> render -> post.

  python main.py make            # build one reel into output/ (no posting)
  python main.py post <folder>   # post a reel you already built
  python main.py run             # build + post (what the scheduler runs)
  python main.py run --series    # build + post the next part of the daily story series
  python main.py make --series   # build the next story part without posting
  python main.py run --market    # build + post the morning stocks / gold / silver update
  python main.py run --devotional  # build + post the 8 AM devotional Reel (story / temple / season + panchangam)
  python main.py scheduled      # what the GitHub schedule runs: works out the IST slot, skips if already posted
  python main.py check           # verify Instagram credentials and posting quota
  python main.py cross-check     # verify YouTube + Facebook cross-posting setup (posts nothing)
  python main.py story-clean     # caption-free copies of the story parts already posted (for the full video)
  python main.py full-story --dry-run  # join the story parts posted so far into one video (no upload)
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
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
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


def build_caption(script: dict, cfg: dict) -> str:
    hashtags = list(script["hashtags"][:cfg["hashtag_count"]])
    se = script.get("series")
    if se:  # "Title | Part N", the hook, "Watch till the end!" (like popular story pages)
        body = re.sub(r"^.*?\(Part \d+/\d+\)[.:]?\s*", "", script["caption"], count=1)
        script = dict(script, caption=f"{se['title']} | Part {se['part']}\n\n{body}\n\nపూర్తిగా చూడండి! Watch till the end! 👀")
        hashtags = hashtags[:3]  # room for the story tags within the limit
        extra = cfg.get("story_hashtags_tenali", []) if "తెనాలి" in se["title"] or "Tenali" in se["title"] else cfg.get("story_hashtags", [])
        hashtags = (hashtags + [t for t in extra if t not in hashtags])[:cfg["hashtag_count"]]
    tags = " ".join("#" + re.sub(r"[^\w]", "", t) for t in hashtags)
    cta_text = script.get("cta_caption", cfg.get("cta_caption"))
    cta = f"\n\n{cta_text}" if cta_text else ""
    credit = f"\n\n{script['photo_credit']}" if script.get("photo_credit") else ""
    return f"{script['caption']}{cta}{credit}\n\n{tags}"


def add_cta(script: dict, cfg: dict) -> dict:
    """Every reel ends with the same share / comment / follow line (voice + screen)."""
    s = script.get("series")
    if s and s["part"] < s["total"] and cfg.get("cta_series_line"):
        nxt = s["part"] + 1
        line = cfg["cta_series_line"].format(next=nxt)
        script["cta_screen"] = cfg.get("cta_series_screen", "").format(next=nxt) or cfg.get("cta_screen")
        script["cta_caption"] = cfg.get("cta_series_caption", "").format(next=nxt) or cfg.get("cta_caption")
    elif s and cfg.get("cta_series_final_line"):  # finale
        line = cfg["cta_series_final_line"]
        script["cta_screen"] = cfg.get("cta_series_final_screen") or cfg.get("cta_screen")
        script["cta_caption"] = cfg.get("cta_series_final_caption") or cfg.get("cta_caption")
    else:
        line = script.get("cta_line") or cfg.get("cta_line")  # devotional Reels bring their own (mantra in comments)
        if script.get("devotional") and line:  # scripts prepared before 22 Dec still have the old general ask
            line = line.replace("షేర్ చేయండి, ఫాలో అవ్వండి!", "ఈ వీడియో మీ అమ్మానాన్నలకు పంపండి!")
            script["cta_screen"] = "అమ్మానాన్నలకు పంపండి"
    if s and s["part"] > 1 and cfg.get("cta_series_back_line"):  # Part 2+: point new viewers to the earlier parts
        earlier = f"పార్ట్ 1" if s["part"] == 2 else f"పార్ట్ 1 నుంచి {s['part'] - 1}"
        if line:
            line = cfg["cta_series_back_line"].format(earlier=earlier) + " " + line
        script["cta_screen_sub"] = cfg.get("cta_series_back_screen", "").format(earlier=earlier)
        back = cfg.get("cta_series_back_caption", "").format(earlier=earlier)
        if back:
            script["cta_caption"] = back + "\n" + (script.get("cta_caption") or cfg.get("cta_caption", ""))
    if line and not script.get("cta_added"):
        query = (cfg.get("cta_series_footage_query", "ancient temple oil lamp") if s or script.get("devotional")
                 else cfg.get("cta_footage_query", "smartphone social media"))
        extra = {"scene": script["cta_scene"]} if script.get("cta_scene") else {}
        script["lines"].append({"text": line, "footage_query": query, **extra})
        script["cta_added"] = True
    return script


def demo_clip(i: int, out: Path) -> Path:
    colors = ["0x1d3557", "0x2a9d8f", "0x6a4c93", "0xe76f51", "0x264653", "0x8338ec"]
    subprocess.run(["ffmpeg", "-y", "-f", "lavfi", "-i",
                    f"gradients=s=720x1280:c0={colors[i % 6]}:c1=black:speed=0.02:d=8",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", str(out)],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return out


def current_series(cfg: dict) -> dict:
    from reels.script_gen import generate_series_plan
    cur = state.series()
    if not cur and state.start_queued_series():
        cur = state.series()
        print(f"Starting the queued story: {cur['plan']['title']}")
    if not cur:
        print("Planning a new story series...")
        plan = generate_series_plan(cfg, cfg.get("series_min_parts", 6), cfg.get("series_max_parts", 10),
                                    state.finished_series())
        state.start_series(plan, cfg.get("next_series_target_seconds"))
        cur = state.series()
    return cur


def series_cfg(cfg: dict) -> dict:
    """A series started with its own part length (e.g. 40 s cliffhanger parts) keeps it for all its parts."""
    target = (state.series() or {}).get("target_seconds")
    if not target:
        return cfg
    return {**cfg, "series_target_seconds": target, "series_max_seconds": min(target + 15, cfg.get("reel_max_seconds", 85))}  # Instagram Reels API: 90 s max


def series_script(cfg: dict) -> dict:
    from reels.script_gen import generate_series_part
    cur = current_series(cfg)
    part = cfg.get("_series_part") or cur["next_part"]  # _series_part: re-render a posted part (story-clean)
    cfg = series_cfg(cfg)
    saved = (cur.get("scripts") or {}).get(str(part))
    if saved:  # written in advance (`main.py story`) so the reviewed text is what gets posted
        print(f"Using the pre-written {cur['plan']['title']} part {part}/{len(cur['plan']['parts'])}")
        saved = json.loads(json.dumps(saved))
        if part > 1 and saved["lines"]:  # hook first, "Part N." after it (Part 1 of the running story was approved as is)
            first = saved["lines"][0]
            m = re.match(r"(పార్ట్ [^.\s]+\.)\s*(.+)", first["text"], re.S)
            if m:
                first["text"] = f"{m[2]} {m[1]}"
        return saved
    print(f"Writing {cur['plan']['title']} part {part}/{len(cur['plan']['parts'])}...")
    return generate_series_part(cfg, cur["plan"], part)


def story_text(cfg: dict) -> Path:
    """Write every remaining part of the current story now, save them for posting, and export story.md."""
    from reels.script_gen import generate_series_part
    cur = current_series(cfg)
    cfg = series_cfg(cfg)
    plan, total = cur["plan"], len(cur["plan"]["parts"])
    scripts = dict(cur.get("scripts") or {})
    target = cfg.get("series_target_seconds", 35)
    for part in range(cur["next_part"], total + 1):
        old = scripts.get(str(part))
        if old and old.get("target_seconds") != target:
            print(f"Part {part} was written for another length; rewriting it for about {target} s")
            old = None
        if not old:
            print(f"Writing part {part}/{total}...")
            scripts[str(part)] = generate_series_part(cfg, plan, part)
            scripts[str(part)]["target_seconds"] = target
            state.save_series_scripts(scripts)
    out = Path("output/story"); out.mkdir(parents=True, exist_ok=True)
    md = [f"# {plan['title']}" + (f" ({plan['title_en']})" if plan.get("title_en") else ""), "",
          f"**Moral:** {plan['moral']}", "", f"**Characters:** {plan['characters']}", "", "## Outline", ""]
    for i, p in enumerate(plan["parts"], 1):
        md.append(f"{i}. {p.get('summary_en') or p['summary']}")
    for part in range(1, total + 1):
        sc = scripts.get(str(part))
        if not sc:
            continue
        md += ["", f"## Part {part}/{total}", ""] + [l["text"] for l in sc["lines"]]
    (out / "story.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    (out / "story.json").write_text(json.dumps({"plan": plan, "scripts": scripts}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"Story written: {out / 'story.md'}")
    return out


def _flow_clips(cfg: dict, script: dict) -> list[Path] | None:
    """Animated clips made by hand (e.g. Google Flow) for this story part:
    story_clips/<story-slug>/part-N/shot-01.mp4 ... The folder is named after the running story (same slug
    as story_cache), so one story's clips can never be used with another story's voice.
    One clip per script line, in order. Missing or too few clips = None (photos as usual)."""
    from reels.illustrate import cache_dir
    se = script.get("series")
    base = cfg.get("story_clips_dir")
    cur = state.series()
    if not se or not base or not cur:
        return None
    slug = cache_dir(cur).parent.name
    d = ROOT / base / slug / f"part-{se['part']}"
    if not d.is_dir():
        print(f"No hand-made clips in {d}; using pictures.")
        return None
    shots = sorted(d.glob("shot-*.mp4")) if d.is_dir() else []
    n = len(script["lines"])
    if len(shots) < n - (1 if script.get("cta_added") else 0):
        if shots:
            print(f"WARNING: only {len(shots)} clips in {d} for {n} lines; using photos instead.")
        return None
    return [shots[min(i, len(shots) - 1)] for i in range(n)]  # the closing call-to-action line reuses the last shot


def devotional_visuals(cfg: dict, script: dict, work: Path) -> tuple[list[Path], int]:
    """One painted devotional scene per line (free Cloudflare FLUX, then Pollinations); a temple / diya photo
    from Unsplash for any line that can't be drawn."""
    from reels.illustrate import illustrate
    from reels.footage import fetch_clip
    icfg = {**cfg, "story_image_providers": cfg.get("devotional_image_providers", ["cloudflare", "pollinations"])}
    clips, drawn, failed, used, photographers = [], 0, set(), set(), []
    from reels.devotional import cache_dir, fetch_clips
    dev = script.get("devotional") or {"key": "facts-" + script["ready"]}  # a temple question Short has its own scenes
    key = dev.get("key") or dev["topic"]
    fetch_clips(key)
    cache = cache_dir(key)
    scenes = work.parent / "scenes"  # every painting is kept with the Reel (to pin or animate later)
    scenes.mkdir(exist_ok=True)
    for i, l in enumerate(script["lines"]):
        out = work / f"clip{i:02d}.mp4"
        anim, still = cache / f"anim{i:02d}.mp4", cache / f"{i:02d}.jpg"
        made = sorted(cache.glob("anim*.mp4"))
        if not anim.exists() and len(made) >= 3:  # fully animated: each Gemini clip also covers the lines after it
            earlier = [m for m in made if int(m.stem[4:]) <= i]
            anim = earlier[-1] if earlier else made[0]
        if anim.exists():  # a real animated shot (Kling / Meta AI)
            print(f"Line {i + 1}: animated shot {anim.name}")
            clips.append(anim)
            drawn += 1
            continue
        try:
            clip = illustrate(l.get("scene") or l["footage_query"], out, icfg, failed, still if still.exists() else None)
            if out.with_suffix(".jpg").exists():
                shutil.copy(out.with_suffix(".jpg"), scenes / f"{i:02d}.jpg")
            clips.append(clip)
            drawn += 1
            continue
        except Exception as e:
            print(f"WARNING: no painting for line {i + 1} ({e}); using a photo.")
        try:
            clip, _credit, name = fetch_clip(l["footage_query"], used, cfg, out)
            clips.append(clip)
            if name and name not in photographers:
                photographers.append(name)
        except Exception as e:
            print(f"WARNING: no photo for line {i + 1} ({e}).")
            clips.append(None)
    drawn_now = sorted(int(p.stem) for p in scenes.glob("*.jpg"))
    n_anim = cfg.get("devotional_animated_shots", 3)
    if n_anim and drawn_now:  # bring a few key paintings to life (free Wan 2.2 on Hugging Face ZeroGPU)
        from reels.animate import key_scenes
        from reels.devotional import animate_scene
        want = [i for i in key_scenes(len(clips), n_anim) if i in drawn_now and not (cache / f"anim{i:02d}.mp4").exists()]
        for i in want:
            try:
                clips[i] = animate_scene(scenes / f"{i:02d}.jpg", script["lines"][i].get("scene", ""), work / f"anim{i:02d}.mp4", cfg)
                shutil.copy(clips[i], scenes / f"anim{i:02d}.mp4")
                print(f"Animated line {i + 1}")
            except Exception as e:
                print(f"WARNING: could not animate line {i + 1} ({str(e)[:300]}); keeping the painting")
                if "quota" in str(e).lower() or "exceeded" in str(e).lower():
                    break
    real = [c for c in clips if c]
    if len(real) < max(3, len(clips) // 2):
        raise RuntimeError(f"Only {len(real)} visuals for {len(clips)} lines; not posting.")
    if photographers:
        script["photo_credit"] = "Photos: " + ", ".join(photographers) + " on Unsplash"
    print(f"Painted {drawn} of {len(clips)} scenes")
    return [c or real[i % len(real)] for i, c in enumerate(clips)], drawn


def make(cfg: dict, demo: bool = False, sample: bool = False, script_file: Path | None = None,
         series: bool = False, market: bool = False, devotional: bool = False,
         facts: bool = False) -> Path:
    from reels.render import render_reel
    from reels.voice import synthesize_all

    if series:  # story parts may run longer than the other Reels
        current_series(cfg)
        cfg = series_cfg(cfg)
        cfg = {**cfg, "max_seconds": cfg.get("series_max_seconds", cfg.get("max_seconds", 85)),
               "_period": bool(cfg.get("story_period_photos", True))}
    if facts:  # 5 PM "did you know" Reel: short, shocking first line, made to be sent to friends
        cfg = {**cfg, "target_seconds": cfg.get("facts_target_seconds", 28),
               "max_seconds": cfg.get("facts_max_seconds", 40),
               **{k: cfg[f"facts_{k}"] for k in ("gemini_tts_voice", "gemini_tts_styles") if cfg.get(f"facts_{k}")}}
    if market:  # shorter market Reel (Vishnu picked the viral plan, 14 Dec)
        cfg = {**cfg, "max_seconds": cfg.get("market_max_seconds", cfg.get("max_seconds", 85))}
    if demo:
        script, cfg = DEMO_SCRIPT, {**cfg, "voice_provider": "espeak"}
    elif sample:
        script = json.loads(json.dumps(DEMO_SCRIPT))
    elif series:
        script = series_script(cfg)
    elif market:
        from reels.script_gen import generate_market_script
        print("Looking up today's market numbers...")
        # live blogs need ~45 min of trading to have sector and mover numbers: look them up at 10 AM IST, not before
        ist = datetime.now(ZoneInfo("Asia/Kolkata"))
        ready = ist.replace(hour=int(cfg.get("market_lookup_hour", 10)), minute=0, second=0, microsecond=0)
        if ready - timedelta(minutes=30) < ist < ready:
            import time
            print(f"Waiting until {ready:%H:%M} IST for live market numbers...")
            time.sleep((ready - ist).total_seconds())
        script = generate_market_script(cfg, f"{datetime.now():%A %d %B %Y}")
    elif devotional:
        from reels.devotional import generate_devotional_script
        script = generate_devotional_script(cfg)
        print(f"Devotional topic: {script['devotional']['topic']}")
    elif script_file:
        script = json.loads(script_file.read_text(encoding="utf-8"))
        script.pop("photo_credit", None)  # re-rendering keeps an existing call to action (cta_added)
    elif facts:  # lesser-known, checked against YouTube and Google Search
        from reels.facts import generate_facts_script, ready_script
        script = ready_script() if cfg.get("facts_use_ready", True) else None
        if not script:  # short and crisp, soft joins, an ending that closes (Vishnu, 1 Jan)
            cfg = {**cfg, **(cfg.get("facts_live") or {})}
            script = {**generate_facts_script(cfg), "cta_line": cfg.get("facts_cta_line"), "cta_screen": cfg.get("facts_cta_screen")}
    else:
        from reels.script_gen import generate_script
        pillar = state.next_pillar(cfg["pillars"])
        print(f"Writing script ({pillar})...")
        script = generate_script(cfg, pillar, state.recent_titles())

    if not demo:
        script = add_cta(script, cfg)
    folder = ROOT / "output" / f"{datetime.now():%Y%m%d-%H%M}-{slugify(script['title'])}"
    work = folder / "work"
    work.mkdir(parents=True, exist_ok=True)
    (folder / "script.json").write_text(json.dumps(script, indent=2), encoding="utf-8")
    print(f"Title: {script['title']}")

    lines = [l["text"] for l in script["lines"]]
    print("Recording voiceover...")
    voices = synthesize_all(lines, work, cfg)
    # Instagram's API refuses Reels over ~45 s: if the voiceover runs long, ask for a tighter script.
    from reels.render import duration
    limit = cfg.get("max_seconds", 44) * cfg.get("max_speedup", 1.25) * 0.95
    for attempt in range(3):
        total = sum(duration(v) + 0.18 for v in voices) + 0.6
        if total <= limit:
            break
        if attempt == 2:
            break  # render will speed up or refuse
        from reels.script_gen import shorten_script
        print(f"Voiceover is {total:.0f} s; shortening the script...")
        script = shorten_script(cfg, script, max(0.4, limit * 0.85 / total))
        lines = [l["text"] for l in script["lines"]]
        (folder / "script.json").write_text(json.dumps(script, indent=2), encoding="utf-8")
        vcfg = dict(cfg)
        if script.get("series") and cfg.get("story_tts_style"):
            vcfg["gemini_tts_style"] = cfg["story_tts_style"]
        voices = synthesize_all(lines, work, vcfg)

    print("Fetching footage...")
    clips, drawn = [], 0
    flow = _flow_clips(cfg, script)
    if flow:
        print(f"Using {len(flow)} ready-made story clips from {flow[0].parent}")
        clips = flow
    elif demo:
        clips = [demo_clip(i, work / f"clip{i:02d}.mp4") for i in range(len(lines))]
    elif script.get("devotional") or script.get("ready"):
        clips, drawn = devotional_visuals(cfg, script, work)
    else:
        from reels.footage import fetch_clip
        used: set[str] = set()
        credits, photographers = [], []
        real: list[Path] = []  # clips that are actual photos
        scenes, failed, cached = None, set(), None
        from reels.config import env as _env
        drawn_ok = cfg.get("story_visuals", "drawn") == "drawn" or (
            cfg.get("story_visuals") == "auto" and _env("CLOUDFLARE_API_TOKEN", required=False))
        if script.get("series") and cfg.get("story_illustrations") and not drawn_ok:
            print("Story visuals: sharp photos + presenter (drawn scenes wait for the Cloudflare key)")
        if script.get("series") and cfg.get("story_illustrations") and drawn_ok:
            from reels.illustrate import cached_images, scene_prompts
            cached = cached_images(state.series() or {"next_part": 0}, len(script["lines"]))
            if cached:
                print("Using the pre-drawn scenes")
                scenes = [""] * len(script["lines"])
            else:
                try:
                    scenes = scene_prompts(cfg, script, (state.series() or {}).get("plan"))
                except Exception as e:
                    print(f"WARNING: no scene descriptions ({e}); using photos.")
        loop_end = bool(script.get("fact") and script.get("cta_added"))  # a fact ends on its first picture, not on a stock photo of app logos
        for i, l in enumerate(script["lines"]):
            if loop_end and i == len(script["lines"]) - 1:
                clips.append(clips[0])
                continue
            if scenes and len(failed) < len(cfg.get("story_image_providers", ["gemini", "pollinations"])):
                from reels.illustrate import illustrate
                try:
                    clip = illustrate(scenes[i], work / f"clip{i:02d}.mp4", cfg, failed, cached[i] if cached else None)
                    clips.append(clip); real.append(clip); drawn += 1
                    continue
                except Exception as e:
                    print(f"WARNING: no illustration for line {i + 1} ({e}); using a photo.")
            try:
                clip, credit, name = fetch_clip(l["footage_query"], used, cfg, work / f"clip{i:02d}.mp4")
            except Exception as e:  # e.g. Unsplash hourly limit: this line reuses another photo
                print(f"WARNING: no new visual for line {i + 1} ({e}); will reuse another photo.")
                clips.append(None)
                continue
            clips.append(clip)
            real.append(clip)
            credits.append(credit)
            if name and name not in photographers:
                photographers.append(name)
        # Unsplash allows 50 calls an hour shared by every build; reuse photos rather than miss a slot
        if len(real) < 3:
            raise RuntimeError(f"Only {len(real)} photos for {len(script['lines'])} lines; not posting a reel "
                               "with this few visuals (the next scheduled try will).")
        clips = [c or real[i % len(real)] for i, c in enumerate(clips)]
        if scenes:
            print(f"Illustrated {drawn} of {len(clips)} lines")
        (folder / "footage_credits.txt").write_text("\n".join(credits) + "\n", encoding="utf-8")
        if photographers:  # Unsplash attribution in the post itself
            script["photo_credit"] = "Photos: " + ", ".join(photographers) + " on Unsplash"

    (folder / "script.json").write_text(json.dumps(script, indent=2), encoding="utf-8")
    cards = None
    if script.get("market"):
        from reels.cards import render_card
        cards = [render_card(l.get("card", "none"), script["market"], work / f"card{i:02d}.png", int(cfg["width"] * 0.86))
                 for i, l in enumerate(script["lines"])]
    print("Rendering...")
    rcfg = dict(cfg)
    if script.get("cta_screen"):
        rcfg["cta_screen"] = script["cta_screen"]
    if script.get("cta_screen_sub"):
        rcfg["cta_screen_sub"] = script["cta_screen_sub"]
    if cfg.get("cover_thumb_offset_ms") is not None:  # cover / thumbnail title
        se = script.get("series")
        title = (se["title"] if se else None) or script.get("cover_title") or (
            cfg.get("market_cover_title") if script.get("market") else None) or script.get("hook", "")
        rcfg["cover_title"] = re.sub(r"\s+", " ", title).strip()
        if se:
            rcfg["cover_part"] = cfg.get("cover_part", "పార్ట్ {part}").format(**se)
        elif market or script.get("market"):  # market thumbnail: the posting date instead of a part label
            now = datetime.now(ZoneInfo("Asia/Kolkata"))
            months = cfg.get("cover_months") or ["జనవరి", "ఫిబ్రవరి", "మార్చి", "ఏప్రిల్", "మే", "జూన్", "జూలై",
                                                 "ఆగస్టు", "సెప్టెంబర్", "అక్టోబర్", "నవంబర్", "డిసెంబర్"]
            rcfg["cover_part"] = f"{now.day} {months[now.month - 1]} {now.year}"
        elif script.get("devotional"):  # e.g. "సోమవారం • శుద్ధ పంచమి"
            pc = script["devotional"]["panchangam"]
            rcfg["cover_part"] = f"{pc['weekday']} • {pc['paksha']} {pc['tithi']}"
        else:
            rcfg.pop("cover_part", None)
    if script.get("series"):
        rcfg["cover_seconds"] = cfg.get("story_cover_seconds", cfg.get("cover_seconds", 1.4))
        rcfg["punch_in_after_seconds"] = 0
    if facts and cfg.get("facts_music_volume"):
        rcfg["music_style"] = "suspense"
        rcfg["music_volume"] = cfg["facts_music_volume"]
    if script.get("series") and cfg.get("series_badge"):
        rcfg["badge"] = cfg["series_badge"].format(**script["series"])
    if flow:  # animated clips (Google Flow): the scene is the star, no presenter, captions low
        rcfg["presenter"] = False
        rcfg["particles"] = False
        rcfg["fit_clips"] = True
        rcfg["caption_y"] = cfg.get("story_caption_y", 0.72)
        rcfg["caption_words_per_chunk"] = cfg.get("story_caption_words", 5)
    if script.get("devotional") or script.get("ready"):  # painted deity scenes, floating diya lights, soft flute + tanpura
        rcfg.update(presenter=False, particles=True, fit_clips=True, caption_y=cfg.get("story_caption_y", 0.72),
                    caption_words_per_chunk=cfg.get("devotional_caption_words", 4))
        from reels.music_gen import make_track
        rcfg["music_track"] = str(make_track(work / "devotional_music.wav", seconds=120, seed=11))
        rcfg["music_volume"] = cfg.get("devotional_music_volume", 0.22)
    if script.get("series") and cfg.get("story_illustrations") and drawn:
        rcfg["presenter"] = False  # the drawn scene is the star; captions go under it
        rcfg["caption_y"] = cfg.get("story_caption_y", 0.72)
        # calm storyteller pace with dramatic pauses: show half a sentence at a time so the words on screen
        # always match what's being said (2-word chunks drifted against the pauses)
        rcfg["caption_words_per_chunk"] = cfg.get("story_caption_words", 5)
        rcfg["particles"] = cfg.get("story_particles", True)
    if script.get("series") and cfg.get("story_ambience", True):
        rcfg["ambience"] = True  # quiet wind / crickets / fire bed + door creak and footsteps (reels/sfx.py)
        rcfg["ambience_volume"] = cfg.get("story_ambience_volume", 0.3)
    if script.get("series") and cfg.get("story_music"):
        from reels.music_gen import make_track
        rcfg["music_track"] = str(make_track(work / "story_music.wav", seconds=120))
        rcfg["music_volume"] = cfg.get("story_music_volume", 0.18)
    if script.get("series") and (cfg.get("full_story") or {}).get("enabled", True):
        rcfg["clean_out"] = str(folder / "clean.mp4")  # caption-free copy for the full-story YouTube video
    video = render_reel(lines, voices, clips, rcfg, work, folder / "reel.mp4", cta_last=bool(script.get("cta_added")),
                        highlights=[l.get("highlight", "") for l in script["lines"]], cards=cards)
    (folder / "caption.txt").write_text(build_caption(script, cfg), encoding="utf-8")
    if script.get("youtube_title"):
        yt_title = script["youtube_title"].strip()
        if script.get("series"):  # the part number keeps the parts findable and in order
            yt_title = f"{yt_title[:78].rstrip()} | Part {script['series']['part']}"
        (folder / "youtube_title.txt").write_text(yt_title, encoding="utf-8")
    shutil.rmtree(work, ignore_errors=True)
    print(f"Done: {video}")
    return folder


# IST posting slots: hour -> what to make. GitHub runs each slot up to 3 times
# (on time, +30 min, +60 min) because scheduled runs are sometimes late or dropped;
# the first run that succeeds posts and the later ones skip.
SLOTS = {8: "devotional", 10: "retro", 11: "mixed", 12: "weekly", 14: "family", 17: "facts", 19: "facts", 20: "series", 22: "mixed"}
EARLY, LATE = timedelta(minutes=20), timedelta(minutes=100)


def current_slot(now: datetime, enabled: list[int] | None = None) -> tuple[str, str] | None:
    # windows can overlap (10 and 11 AM): pick the nearest slot hour. With `enabled`, only those hours count, so a
    # switched-off slot (8 PM) never takes the late tries of the one before it (7 PM).
    best = None
    for hour, kind in SLOTS.items():
        if enabled is not None and hour not in enabled:
            continue
        at = now.replace(hour=hour, minute=0, second=0, microsecond=0)
        if at - EARLY <= now <= at + LATE and (best is None or abs(now - at) < abs(now - best[0])):
            best = (at, kind)
    return (f"{best[0]:%Y-%m-%d %H:00}", best[1]) if best else None


def slot_trial(cfg: dict, slot: str, kind: str) -> str:
    """What this slot makes during a trial (`slot_trials` in config.yaml), otherwise its usual kind."""
    for t in cfg.get("slot_trials") or []:
        if int(slot[11:13]) == t["hour"] and str(t["from"]) <= slot[:10] <= str(t["to"]):
            if kind == "series" and state.series():
                return kind  # the running story posts its last parts first
            # an empty queue must not leave the slot empty
            return t["kind"] if next_family_reel(cfg, t["kind"]) else t.get("backup", kind)
    return kind


def scheduled(cfg: dict) -> None:
    if state.pending_full_stories(int((cfg.get("full_story") or {}).get("max_attempts", 4))):  # a full-story video that failed earlier gets another try
        full_story(cfg)
    now = datetime.now(ZoneInfo("Asia/Kolkata"))
    enabled = cfg.get("enabled_slots")  # e.g. [8, 20]: only the market and story Reels
    sunday = (cfg.get("sunday_slots") or []) if now.weekday() == 6 else []  # extra slots on Sundays only
    slot = (current_slot(now, [*enabled, *sunday]) if enabled is not None else None) or current_slot(now)
    if not slot:
        print(f"{now:%H:%M} IST is not in a posting slot; nothing to do.")
        return
    key, kind = slot
    if (kind == "weekly" or enabled is not None) and int(key[11:13]) not in [*(enabled or []), *sunday]:
        print(f"Slot {key} IST is switched off (enabled_slots: {enabled}); nothing to do.")
        return
    paused = cfg.get("paused_until")  # IST, e.g. "2026-12-14 07:30"
    if (paused and now < datetime.fromisoformat(str(paused)).replace(tzinfo=ZoneInfo("Asia/Kolkata"))
            and key not in (cfg.get("unpause_slots") or [])):
        print(f"Posting is paused until {paused} IST; skipping slot {key}.")
        return
    if kind == "market" and cfg.get("market_weekdays_only", True) and now.weekday() >= 5:
        print("The market is closed on weekends; no market Reel today.")
        return
    if kind == "weekly":  # stats of the week (kept private); once a week, and it never stops the posting
        from reels.review import send as send_review
        send_review(cfg, now)
    if state.slot_done(key):
        print(f"Slot {key} IST already posted; skipping.")
        return
    yt_only_facts = kind == "facts" and cfg.get("facts_youtube_only")  # not on Instagram, so not part of its plan
    if cfg.get("daily_plan") and not yt_only_facts:  # only what the plan names is posted, never a queue's "next one" or a special
        run_plan(cfg, key, kind)
        return
    if kind == "facts":
        from reels.private_reel import fetch as private_reel
        own = private_reel(key)
        if own:  # Vishnu filmed this one himself
            print(f"Posting slot {key} IST (filmed by Vishnu)")
            caption = (own / "caption.txt").read_text(encoding="utf-8")
            post_youtube_only(cfg, own, caption.strip().splitlines()[0], caption, key, also_facebook=bool(cfg.get("facts_on_facebook")))
            return
    special = special_reel(key)
    if special:
        post_family(cfg, slot=key, kind="special", folder=special)
        return
    kind = slot_trial(cfg, key, kind)
    print(f"Posting slot {key} IST ({kind})")
    if int(key[11:13]) in (cfg.get("facts_live_slots") or []):  # 7 PM: always a live fact, the temple question is for 5 PM
        cfg = {**cfg, "facts_use_ready": False}
    if kind == "weekly":
        from reels.weekly import make as make_weekly
        post_family(cfg, slot=key, kind=kind, folder=make_weekly(cfg))
        return
    if kind in ("family", "retro"):
        post_family(cfg, slot=key, kind=kind)
        return
    post(cfg, make(cfg, series=kind == "series", market=kind == "market", devotional=kind == "devotional",
                   facts=kind == "facts"), slot=key)


def run_plan(cfg: dict, slot: str, kind: str) -> None:
    """Posts what `daily_plan` in config.yaml names for this slot: "series" (the running story) or a ready Reel's folder."""
    item = cfg["daily_plan"].get(slot)
    if not item:
        print(f"Nothing planned for {slot} IST (daily_plan); nothing to do.")
        return
    if item == "series":
        if kind != "series" or not state.series():
            print(f"WARNING: no running story for {slot} IST; nothing posted.")
            return
        post(cfg, make(cfg, series=True, market=False, devotional=False, facts=False), slot=slot)
        return
    folder = ROOT / item
    if not ((folder / "reel.mp4").exists() and (folder / "caption.txt").exists()):
        raise SystemExit(f"daily_plan: {item} has no reel.mp4 + caption.txt")
    if str((folder / "reel.mp4").relative_to(ROOT)) in {p.get("video") for p in state.load().get("posts", [])}:
        print(f"WARNING: {item} was already posted; nothing posted for {slot} IST.")
        return
    post_family(cfg, slot=slot, kind=item.split("_")[0], folder=folder)


def special_reel(slot: str) -> Path | None:
    """A one-off Reel for this exact slot: special_queue/YYYY-MM-DD-HH/reel.mp4 + caption.txt (see its README)."""
    d = ROOT / "special_queue" / f"{slot[:10]}-{slot[11:13]}"
    return d if (d / "reel.mp4").exists() and (d / "caption.txt").exists() else None


def next_family_reel(cfg: dict, kind: str = "family") -> Path | None:
    """2 PM family Reels (and 10 AM retro 90s Reels, in retro_queue/) are made ahead in Google Flow (needs Vishnu's PC) and committed to
    family_queue/<NNN-name>/reel.mp4 + caption.txt. The oldest one not posted yet goes next."""
    base = ROOT / cfg.get(f"{kind}_queue_dir", f"{kind}_queue")
    posted = {p.get("video") for p in state.load().get("posts", [])}
    for d in sorted(base.glob("*/")) if base.is_dir() else []:
        rel = str((d / "reel.mp4").relative_to(ROOT))
        if (d / "reel.mp4").exists() and (d / "caption.txt").exists() and rel not in posted:
            return d
    return None


def post_family(cfg: dict, slot: str | None = None, kind: str = "family", folder: Path | None = None) -> str | None:
    from reels.instagram import InstagramPublisher
    d = folder or next_family_reel(cfg, kind)
    if not d:
        print(f"WARNING: no ready {kind} Reel in the queue (made in Google Flow on Vishnu's PC); nothing posted.")
        return None
    caption = (d / "caption.txt").read_text(encoding="utf-8")
    print(f"Posting {kind} Reel {d.name}")
    media_id = InstagramPublisher(cfg).publish_reel(d / "reel.mp4", caption)
    state.record(f"{kind.capitalize()}: {d.name}", str((d / "reel.mp4").relative_to(ROOT)), media_id, slot)
    print(f"Published Reel, media id {media_id}")
    if not cfg.get("family_on_youtube", True):
        cfg = {**cfg, "crosspost": {**(cfg.get("crosspost") or {}), "youtube": False}}
    share_elsewhere(cfg, d / "reel.mp4", caption)
    return media_id


def post_youtube_only(cfg: dict, folder: Path, title: str, caption: str, slot: str | None, also_facebook: bool = False) -> str:
    """Market Reels and facts skip Instagram. No YouTube upload = an error, so the slot stays open for the next try.
    Facebook (facts) comes after YouTube is saved, so a retry can never post twice there."""
    from reels.crosspost import crosspost
    only_yt = {**cfg, "crosspost": {**(cfg.get("crosspost") or {}), "youtube": True, "facebook": False}}
    done = crosspost(only_yt, folder / "reel.mp4", caption)
    if not done.get("youtube_id"):
        raise RuntimeError("The YouTube upload failed, so this Reel is not posted anywhere yet.")
    state.record(title, str(folder.relative_to(ROOT)), None, slot)
    state.update_last(done)
    if also_facebook:
        # not share_elsewhere: its first comment asks family questions, wrong under a fact. crosspost never raises.
        only_fb = {**cfg, "crosspost": {**(cfg.get("crosspost") or {}), "youtube": False}}
        state.update_last(crosspost(only_fb, folder / "reel.mp4", caption))
    return done["youtube_id"]


def post(cfg: dict, folder: Path, slot: str | None = None) -> str:
    from reels.instagram import InstagramPublisher
    script = json.loads((folder / "script.json").read_text(encoding="utf-8"))
    caption = (folder / "caption.txt").read_text(encoding="utf-8")
    if script.get("market") and cfg.get("market_youtube_only"):
        return post_youtube_only(cfg, folder, script["title"], caption, slot)
    if script.get("fact") and cfg.get("facts_youtube_only"):
        from reels.facts import mark_used as fact_used
        video_id = post_youtube_only(cfg, folder, script["title"], caption, slot, also_facebook=bool(cfg.get("facts_on_facebook")))
        fact_used(script["fact"])
        return video_id
    print("Uploading to Instagram...")
    media_id = InstagramPublisher(cfg).publish_reel(folder / "reel.mp4", caption)
    state.record(script["title"], str(folder.relative_to(ROOT)), media_id, slot)
    story_done = False
    if script.get("series"):
        timing = folder / "timing.json"
        cta = json.loads(timing.read_text(encoding="utf-8")).get("cta_seconds") if timing.exists() else None
        if (folder / "clean.mp4").exists():  # kept in the repo until the full-story video is uploaded
            try:
                from reels.fullstory import save_clean
                save_clean(state.series(), script["series"]["part"], folder / "clean.mp4", cta)
            except Exception as e:  # noqa: BLE001 - the post is out; never stop the part counter moving on
                print(f"WARNING: could not keep the caption-free copy: {e}")
        story_done = state.advance_series({"media_id": media_id, "video": str(folder.relative_to(ROOT)),
                                           "cta_seconds": cta})
    if script.get("devotional"):
        from reels.devotional import mark_used
        mark_used(script["devotional"]["topic"])
    if script.get("fact"):
        from reels.facts import mark_used as fact_used
        fact_used(script["fact"])
    print(f"Published Reel, media id {media_id}")
    share_elsewhere(cfg, folder / "reel.mp4", caption)
    if story_done:  # last part is out: all parts joined into one full video on YouTube
        full_story(cfg)
    return media_id


def story_clean(cfg: dict) -> None:
    """Re-renders already-posted parts of the running series WITHOUT captions (from the saved script and
    story_clips) for the full-story video. Only parts that have no caption-free copy yet. Posts nothing."""
    from reels.fullstory import clean_path, save_clean
    cur = state.series()
    if not cur:
        raise SystemExit("No story series running")
    for part in range(1, cur["next_part"]):
        if clean_path(cur, part).exists():
            print(f"Part {part}: caption-free copy already saved")
            continue
        print(f"Part {part}: re-rendering without captions")
        folder = make({**cfg, "_series_part": part}, series=True)
        timing = folder / "timing.json"
        cta = json.loads(timing.read_text(encoding="utf-8")).get("cta_seconds") if timing.exists() else None
        save_clean(cur, part, folder / "clean.mp4", cta)


def full_story(cfg: dict) -> None:
    try:
        from reels.fullstory import publish_pending
        publish_pending(cfg)
    except Exception as e:  # noqa: BLE001
        print(f"WARNING: full-story video failed: {e}")


def share_elsewhere(cfg: dict, video: Path, caption: str) -> None:
    """Same Reel to YouTube Shorts + Facebook Page. Runs after Instagram; never raises."""
    try:
        from reels.crosspost import crosspost
        extra = crosspost(cfg, video, caption)
        if extra:
            state.update_last(extra)
    except Exception as e:  # noqa: BLE001
        print(f"WARNING: cross-posting failed: {e}")
    try:
        from reels import first_comment
        first_comment.add(cfg, state.load()["posts"][-1])
    except Exception as e:  # noqa: BLE001
        print(f"WARNING: first comment failed: {e}")


VOICE_SAMPLE = ["ఈ ఊరి తలుపులకు తాళం ఎందుకు లేదు?", "రాత్రి అయినా... తలుపులు తెరిచే ఉంటాయి.",
                "మరి దొంగలు రారా? వచ్చారు, కానీ ఖాళీ చేతులతో వెళ్ళిపోయారు!", "ఇది మీ ఊళ్ళో సాధ్యమేనా?"]


def voice_samples(cfg: dict) -> None:
    """Records one short made-up Telugu line-up in a few free Gemini voices, the way the 5 PM facts Reel
    speaks it, into output/voices/ (workflow kind "voices"). To change that Reel's voice: facts_gemini_tts_voice."""
    from reels.voice import cleanup, synthesize_all
    out = ROOT / "output" / "voices"
    own = ROOT / "voice_script.txt"  # one line per Reel line: only the facts voice reads it
    lines = own.read_text(encoding="utf-8").split("\n") if own.exists() else []
    lines = [x.strip() for x in lines if x.strip()] or VOICE_SAMPLE
    for name in (cfg.get("facts_gemini_tts_voice", "Puck"),) if own.exists() else ("Puck", "Fenrir", "Sadachbia"):
        work = out / name
        work.mkdir(parents=True, exist_ok=True)
        try:
            clips = synthesize_all(lines, work, {**cfg, "gemini_tts_voice": name, "gemini_tts_retakes": 1 if own.exists() else 0,
                                                        "gemini_tts_styles": cfg.get("facts_gemini_tts_styles"),
                                                        "fallback_voice_provider": ""})
            joined = work / "joined.wav"
            args = [a for c in clips for a in ("-i", str(c))]
            subprocess.run(["ffmpeg", "-y", "-v", "error", *args, "-filter_complex",
                            f"concat=n={len(clips)}:v=0:a=1", str(joined)], check=True)
            clean = cleanup(joined, work / "clean.wav")
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(clean), "-b:a", "160k", str(out / f"{name}.mp3")], check=True)
            print(f"Recorded {name}")
        except Exception as e:
            print(f"WARNING: {name} failed: {e}")
        shutil.rmtree(work, ignore_errors=True)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("make"); m.add_argument("--demo", action="store_true")
    m.add_argument("--sample", action="store_true"); m.add_argument("--voice")
    m.add_argument("--script", type=Path); m.add_argument("--series", action="store_true")
    m.add_argument("--market", action="store_true"); m.add_argument("--devotional", action="store_true")
    m.add_argument("--facts", action="store_true")
    m.add_argument("--facts-live", action="store_true", help="the 7 PM fact: ignores facts_ready/")
    ps = sub.add_parser("post"); ps.add_argument("folder", type=Path)
    r = sub.add_parser("run"); r.add_argument("--series", action="store_true"); r.add_argument("--market", action="store_true")
    r.add_argument("--devotional", action="store_true")
    r.add_argument("--facts", action="store_true")
    r.add_argument("--facts-live", action="store_true")
    dp = sub.add_parser("devotional-prep"); dp.add_argument("--date"); dp.add_argument("--topic")
    sub.add_parser("check"); sub.add_parser("cross-check"); sub.add_parser("scheduled"); sub.add_parser("voices"); sub.add_parser("story"); sub.add_parser("story-images")
    sub.add_parser("story-clean")
    fs = sub.add_parser("full-story"); fs.add_argument("--dry-run", action="store_true")
    ys = sub.add_parser("youtube-story"); ys.add_argument("--dry-run", action="store_true")
    sub.add_parser("weekly"); sub.add_parser("review")
    pf = sub.add_parser("post-file"); pf.add_argument("video", type=Path); pf.add_argument("caption", type=Path)
    pf.add_argument("--title", default="Ready-made reel")
    args = p.parse_args()
    cfg = load_config()
    if getattr(args, "facts_live", False):
        args.facts, cfg["facts_use_ready"] = True, False

    if args.cmd == "make":
        if args.voice:
            cfg["voice_provider"] = args.voice
        make(cfg, demo=args.demo, sample=args.sample, script_file=args.script, series=args.series, market=args.market,
             devotional=args.devotional, facts=args.facts)
    elif args.cmd == "post":
        post(cfg, args.folder.resolve())
    elif args.cmd == "run":
        # A manual run inside a slot's window counts as that slot, so a late scheduled run won't post twice.
        slot = current_slot(datetime.now(ZoneInfo("Asia/Kolkata")))
        want = "series" if args.series else "market" if args.market else "devotional" if args.devotional else "facts" if args.facts else "mixed"
        key = slot[0] if slot and slot[1] == want else None
        if key and state.slot_done(key):
            print(f"Slot {key} IST already posted; skipping.")
        else:
            post(cfg, make(cfg, series=args.series, market=args.market, devotional=args.devotional, facts=args.facts),
                 slot=key)
    elif args.cmd == "post-file":  # post an already-built reel (e.g. an approved preview)
        from reels.instagram import InstagramPublisher
        caption = args.caption.read_text(encoding="utf-8")
        media_id = InstagramPublisher(cfg).publish_reel(args.video.resolve(), caption)
        state.record(args.title, str(args.video), media_id)
        print(f"Published Reel, media id {media_id}")
        share_elsewhere(cfg, args.video.resolve(), caption)
    elif args.cmd == "voices":
        voice_samples(cfg)
    elif args.cmd == "story":
        story_text(cfg)
    elif args.cmd == "story-images":  # draw the next part's scenes ahead of time
        from reels.illustrate import draw_part
        script = add_cta(series_script(cfg), cfg)
        print(f"Scenes saved in {draw_part(cfg, script, state.series())}")
    elif args.cmd == "devotional-prep":  # evening: write tomorrow's devotional Reel + Gemini video prompts
        from datetime import date as _date
        from reels.devotional import prepare
        day = _date.fromisoformat(args.date or cfg.get("devotional_prep_date") or "") if (args.date or cfg.get("devotional_prep_date")) else (datetime.now(ZoneInfo("Asia/Kolkata")) + timedelta(days=1)).date()
        print(f"Prepared: {prepare(cfg, day, args.topic or cfg.get('devotional_topic') or None)}")
    elif args.cmd == "story-clean":  # caption-free copies of parts posted before they were kept
        story_clean(cfg)
    elif args.cmd == "full-story":  # join a story's parts; --dry-run = preview what's posted so far, no upload
        if args.dry_run:
            from reels.fullstory import preview
            print(f"Full story preview: {preview(cfg)}")
        else:
            full_story(cfg)
    elif args.cmd == "youtube-story":  # full-length story made only for YouTube (youtube_queue/)
        from reels.youtube_story import make as make_youtube_story
        make_youtube_story(cfg, args.dry_run)
    elif args.cmd == "weekly":  # build the best-of-the-week Reel to look at; only the Sunday slot posts it
        from reels.weekly import make as make_weekly
        make_weekly(cfg)
    elif args.cmd == "review":  # test copy of the weekly stats review, saved as a private draft release
        from reels.review import send as send_review
        send_review(cfg, preview=True)
    elif args.cmd == "scheduled":
        scheduled(cfg)
    elif args.cmd == "cross-check":  # is YouTube / Facebook ready? (posts nothing)
        from reels.crosspost import check
        check(cfg)
    elif args.cmd == "check":
        from reels.instagram import InstagramPublisher
        ig = InstagramPublisher(cfg)
        print(json.dumps({"account": ig.whoami(), "quota": ig.quota()}, indent=2))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
