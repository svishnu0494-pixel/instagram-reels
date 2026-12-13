"""Cartoon storybook illustrations for story Reels (Tenali / Paramanandayya tales).

One Gemini text call turns the script into an English scene description per line (same character
looks every time); each scene is drawn by a free image model (Gemini image, then Pollinations),
and animated with the usual slow pan/zoom."""
import random
import urllib.parse
from pathlib import Path

import requests

STYLE = ("Pixar-style 3D animated movie still, cute cartoon characters with big expressive eyes and soft "
         "rounded features, 16th-century South India, traditional clothes only, cinematic warm lighting, rich "
         "colours, detailed background, vertical portrait frame, no text")

# Fixed character sheet: the same words go into every picture so each character keeps one look.
LOOKS = {
    "Tenali Rama": "Tenali Rama, a slim cheerful young Telugu man with a clean-shaven head and a small tuft of hair at the back, "
                   "big expressive eyes, white namam with a red dot on his forehead, small gold earrings, rudraksha beads, "
                   "saffron shawl over one shoulder, white dhoti",
    "Sharada": "Sharada, Tenali Rama's young wife, long black braid with jasmine flowers, red bindi, green saree with gold border, gold bangles",
    "King Krishnadevaraya": "King Krishnadevaraya, a broad-shouldered middle-aged king with a thick black curled moustache, tall "
                            "jewelled golden crown, rich red-and-gold silk robes, pearl necklaces",
    "courtier": "a plump courtier with a big moustache, coloured turban and white angavastram",
    "thieves": "two skinny comic thieves with stubble, black head-scarves, brown vests and dark dhotis, sneaky grins",
    "guards": "royal guards with silver helmets, red sashes and spears",
    "Paramanandayya": "Paramanandayya, an old kind guru with a long white beard and white topknot, saffron robes, rudraksha beads, wooden staff",
    "disciples": "Paramanandayya's disciples, cute chubby bald boys with a small tuft, red-and-white namam, white dhotis with gold border, rudraksha beads",
}

SCENES_SCHEMA = {
    "type": "object",
    "properties": {
        "scenes": {"type": "array", "description": "One entry per spoken line, same order and count", "items": {
            "type": "object",
            "properties": {
                "characters": {"type": "array", "items": {"type": "string", "enum": list(LOOKS)},
                               "description": "Who is visible (1-3), from the fixed cast"},
                "action": {"type": "string", "description": "What they are doing and feeling in this story moment, in English, under 25 words"},
                "setting": {"type": "string", "description": "The place and time of day with rich detail, in English, under 20 words"},
                "shot": {"type": "string", "enum": ["wide shot", "medium shot", "close-up"]},
            },
            "required": ["characters", "action", "setting", "shot"],
        }},
    },
    "required": ["scenes"],
}


def scene_prompts(cfg: dict, script: dict, plan: dict | None) -> list[str]:
    from .gemini import ask_json
    lines = [l["text"] for l in script["lines"]]
    numbered = "\n".join(f"{i + 1}. {t}" for i, t in enumerate(lines))
    prompt = (f"Story: {(plan or {}).get('title_en') or script.get('title', '')}\n"
              f"Characters in the plan: {(plan or {}).get('characters', '')}\n\n"
              f"These are the {len(lines)} spoken lines of a Telugu story Reel:\n{numbered}\n\n"
              f"For each line give the picture that shows that exact story moment: who is in it (from the fixed cast), "
              "what they are doing (an action, not a portrait), and a rich setting (golden palace court with chandeliers, "
              "carved pillars and red banners; moonlit backyard garden with a stone well and banana plants; village street; "
              "temple courtyard with diyas). Mostly wide or medium shots with 2-3 characters interacting. For a line that "
              "is a question to viewers or a call to follow, show Tenali Rama (or the story's hero) smiling at the viewer.")
    out = ask_json(cfg.get("gemini_model", "gemini-3.8-flash"),
                   "You are the storyboard artist for a 3D animated series of Indian folk tales.", prompt, SCENES_SCHEMA)
    items = (out.get("scenes") or [])[:len(lines)]
    items += [items[-1] if items else {"characters": ["Tenali Rama"], "action": "smiling at the viewer",
                                       "setting": "golden palace court", "shot": "medium shot"}] * (len(lines) - len(items))
    prompts = []
    for it in items:
        cast = "; ".join(LOOKS[c] for c in it.get("characters", []) if c in LOOKS)
        prompts.append(f"{STYLE}. {it.get('shot', 'medium shot')}: {it.get('action', '')}. Setting: {it.get('setting', '')}. "
                       f"Characters: {cast}."[:1500])
    return prompts


def _gemini(prompt: str, cfg: dict) -> bytes:
    from .gemini import image
    return image(cfg.get("story_image_model", "gemini-2.5-flash-image"), prompt, "9:16")


_last_pollinations = [0.0]


def _pollinations(prompt: str, cfg: dict) -> bytes:
    """Free anonymous tier: one image at a time, at least 45 s apart, max 768x768 area; small logo in a corner."""
    import time
    url = ("https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt[:1500]) +
           f"?width=576&height=1024&seed={cfg.get('_seed', 42)}")
    last = None
    for attempt in range(5):
        wait = 46 - (time.time() - _last_pollinations[0])
        if wait > 0:
            time.sleep(wait)
        try:
            r = requests.get(url, timeout=240)
        except requests.RequestException as e:
            last = e
            _last_pollinations[0] = time.time()
            continue
        _last_pollinations[0] = time.time()
        if r.status_code in (402, 429, 500, 502, 503, 504):
            last = RuntimeError(f"Pollinations {r.status_code}")
            try:
                time.sleep(min(120, float(r.headers.get("Retry-After", 0))))
            except ValueError:
                pass
            continue
        r.raise_for_status()
        if not r.headers.get("content-type", "").startswith("image/"):
            raise RuntimeError(f"Pollinations returned {r.headers.get('content-type')}")
        return r.content
    raise last or RuntimeError("Pollinations failed")


def _cloudflare(prompt: str, cfg: dict) -> bytes:
    """Cloudflare Workers AI (free daily allocation): FLUX.1 schnell, 1024x1024 (cropped to 9:16 later)."""
    import base64
    from .config import env
    acct, token = env("CLOUDFLARE_ACCOUNT_ID", required=False), env("CLOUDFLARE_API_TOKEN", required=False)
    if not acct or not token:
        raise RuntimeError("no Cloudflare key (quota: skip)")
    model = cfg.get("cloudflare_image_model", "@cf/black-forest-labs/flux-1-schnell")
    r = requests.post(f"https://api.cloudflare.com/client/v4/accounts/{acct}/ai/run/{model}", timeout=180,
                      headers={"Authorization": f"Bearer {token}"},
                      json={"prompt": prompt[:2000] + ". Main characters centred in the frame.", "steps": 8,
                            "seed": cfg.get("_seed", 42)})
    if r.status_code == 429:
        raise RuntimeError("Cloudflare 429 quota")
    r.raise_for_status()
    return base64.b64decode(r.json()["result"]["image"])


PROVIDERS = {"cloudflare": _cloudflare, "gemini": _gemini, "pollinations": _pollinations}


def draw(prompt: str, img_out: Path, cfg: dict, failed: set[str]) -> str:
    """Draws one scene into img_out; returns the provider name."""
    errors = []
    for name in cfg.get("story_image_providers", ["gemini", "pollinations"]):
        if name in failed:
            continue
        try:
            data = PROVIDERS[name](prompt, cfg)
            if len(data) < 10_000:
                raise RuntimeError("image too small")
            img_out.write_bytes(data)
            return name
        except Exception as e:
            errors.append(f"{name}: {str(e)[:150]}")
            fails = cfg.setdefault("_image_fails", {})
            fails[name] = fails.get(name, 0) + 1
            if (name != "pollinations" and ("429" in str(e) or "quota" in str(e).lower())) or fails[name] >= 3:
                failed.add(name)  # out of free quota (or down): stop asking it this run
    raise RuntimeError("; ".join(errors) or "no image provider left")


def illustrate(prompt: str, out: Path, cfg: dict, failed: set[str], cached: Path | None = None) -> Path:
    """Animates a pre-drawn scene (cached) or draws a new one."""
    anim = cached.with_name("anim" + cached.stem + ".mp4") if cached else None
    if anim and anim.exists():  # a real animated shot (Wan image-to-video)
        from .animate import animated_clip
        return animated_clip(anim, out, cfg)
    if cached and cached.exists():
        return push_in_clip(cached, out, cfg, crop_logo=cached.suffix == ".jpg")
    img = out.with_suffix(".jpg")
    name = draw(prompt, img, cfg, failed)
    return push_in_clip(img, out, cfg, crop_logo=name == "pollinations")


def cache_dir(series: dict) -> Path:
    import re
    slug = re.sub(r"[^a-z0-9]+", "-", (series.get("plan", {}).get("title_en") or "story").lower()).strip("-")[:40]
    return Path("story_cache") / slug / f"part{series['next_part']}"


def cached_images(series: dict, n: int) -> list[Path] | None:
    d = cache_dir(series)
    imgs = [d / f"{i:02d}.jpg" for i in range(n)]
    return imgs if all(p.exists() for p in imgs) else None


def draw_part(cfg: dict, script: dict, series: dict) -> Path:
    """Draws every scene of the next part ahead of time (main.py story-images), so the 8 PM build is quick
    and posts exactly the previewed pictures."""
    import time
    d = cache_dir(series)
    d.mkdir(parents=True, exist_ok=True)
    prompts = scene_prompts(cfg, script, series.get("plan"))
    (d / "prompts.txt").write_text("\n\n".join(prompts), encoding="utf-8")
    failed: set[str] = set()
    import json
    from .config import env
    log = d / "providers.json"
    made = json.loads(log.read_text()) if log.exists() else {}
    better = bool(env("CLOUDFLARE_API_TOKEN", required=False))
    for i, p in enumerate(prompts):
        img = d / f"{i:02d}.jpg"
        if img.exists() and not (better and made.get(str(i), "pollinations") == "pollinations"):
            continue
        for attempt in range(3):
            try:
                made[str(i)] = draw(p, img, cfg, failed)
                log.write_text(json.dumps(made))
                print(f"Drawing scene {i + 1}/{len(prompts)} ({made[str(i)]})")
                break
            except Exception as e:
                print(f"WARNING: scene {i + 1} attempt {attempt + 1} failed: {e}")
                failed.clear()
                time.sleep(30)
    print(f"Cloudflare key: {'yes' if better else 'no'}, Hugging Face token: {'yes' if env('HF_TOKEN', required=False) else 'no'}")
    try:
        from .animate import animate_part
        print(f"Animated {animate_part(cfg, d, prompts)} key scenes")
    except Exception as e:
        print(f"WARNING: animation step failed ({e})")
    return d


def scene_clip(img: Path, out: Path, cfg: dict) -> Path:
    """Wide scene centred in the vertical frame (slow push-in), over a blurred, darkened copy of itself."""
    import subprocess
    from .footage import CLIP_SECONDS
    w, h, fps = cfg["width"], cfg["height"], cfg["fps"]
    frames = CLIP_SECONDS * fps
    fw, fh = w, int(w * 9 / 16) // 2 * 2
    y = int(h * cfg.get("story_image_y", 0.42) - fh / 2)
    z = f"1+0.08*on/{frames}" if random.random() < 0.7 else f"1.08-0.08*on/{frames}"
    vf = (f"[0:v]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},boxblur=25:2,eq=brightness=-0.18[bg];"
          f"[0:v]scale={fw * 2}:{fh * 2}:force_original_aspect_ratio=increase,crop={fw * 2}:{fh * 2},"
          f"zoompan=z='{z}':x='(iw-iw/zoom)/2':y='(ih-ih/zoom)/2':d={frames}:s={fw}x{fh}:fps={fps}[fg];"
          f"[bg]fps={fps}[bgf];[bgf][fg]overlay=0:{y}:shortest=1,setsar=1[v]")
    subprocess.run(["ffmpeg", "-y", "-loop", "1", "-i", str(img), "-filter_complex", vf, "-map", "[v]",
                    "-frames:v", str(frames), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                    "-pix_fmt", "yuv420p", str(out)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    return out


def push_in_clip(img: Path, out: Path, cfg: dict, crop_logo: bool = False) -> Path:
    """Full-frame scene with a slow cinematic push-in (sometimes a gentle pull-out)."""
    import subprocess
    from .footage import CLIP_SECONDS
    w, h, fps = cfg["width"], cfg["height"], cfg["fps"]
    frames = CLIP_SECONDS * fps
    z = f"1+0.12*on/{frames}" if random.random() < 0.75 else f"1.12-0.12*on/{frames}"
    pre = "crop=iw*0.93:ih*0.93:0:0," if crop_logo else ""  # drop the corner logo
    vf = (f"{pre}scale={w * 2}:{h * 2}:force_original_aspect_ratio=increase,crop={w * 2}:{h * 2},"
          f"zoompan=z='{z}':x='(iw-iw/zoom)/2':y='(ih-ih/zoom)*0.4':d={frames}:s={w}x{h}:fps={fps},setsar=1")
    subprocess.run(["ffmpeg", "-y", "-loop", "1", "-i", str(img), "-vf", vf, "-frames:v", str(frames),
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", str(out)],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    return out
