"""Cartoon storybook illustrations for story Reels (Tenali / Paramanandayya tales).

One Gemini text call turns the script into an English scene description per line (same character
looks every time); each scene is drawn by a free image model (Gemini image, then Pollinations),
and animated with the usual slow pan/zoom."""
import random
import urllib.parse
from pathlib import Path

import requests

STYLE = ("Cute 3D animated-movie style render, big expressive eyes, emotive faces, soft rounded shapes, "
         "cinematic moody lighting with warm glow, glowing diyas and floating light particles where it fits, rich "
         "saturated colours, highly detailed background (lavish golden Vijayanagara palace court with chandeliers, "
         "carved pillars and red banners; or a lush South Indian village with mango and palm trees, river, tiled-roof "
         "houses, temple courtyard; moonlit night with full moon and stars; golden sunset), full-frame vertical 9:16 "
         "portrait composition, characters in the upper two thirds, no text, no letters, no watermark, no captions.")

SCENES_SCHEMA = {
    "type": "object",
    "properties": {
        "characters": {"type": "string", "description": "Fixed visual description of each recurring character (age, build, face, clothes, colours), in English"},
        "scenes": {"type": "array", "items": {"type": "string"},
                   "description": "One English illustration description per spoken line, same order and count"},
    },
    "required": ["characters", "scenes"],
}


def scene_prompts(cfg: dict, script: dict, plan: dict | None) -> list[str]:
    from .gemini import ask_json
    lines = [l["text"] for l in script["lines"]]
    numbered = "\n".join(f"{i + 1}. {t}" for i, t in enumerate(lines))
    who = (plan or {}).get("characters", "")
    prompt = (f"Story: {(plan or {}).get('title_en') or script.get('title', '')}\nCharacters: {who}\n\n"
              f"These are the {len(lines)} spoken lines of a Telugu story Reel:\n{numbered}\n\n"
              f"Give exactly {len(lines)} scene descriptions, one per line, for a cartoon illustrator: who is in the "
              "frame, what they are doing, their expression, the place and time of day. Keep each character's look "
              "identical in every scene (e.g. Tenali Rama: young cheerful man with shaved head and a small tuft, big "
              "expressive eyes, white namam with red tilak, gold earring, rudraksha beads, saffron shawl, white dhoti; "
              "King Krishnadevaraya: moustached, golden crown, rich red-and-gold robes, ornate golden throne; courtiers "
              "in coloured turbans; Paramanandayya: old guru "
              "with long white beard and topknot, orange robes, rudraksha beads, wooden staff; his disciples: cute bald "
              "chubby boys with a small tuft, red-and-white namam, white dhotis with gold border, rudraksha beads). For a line that is a question to viewers or a call to follow, "
              "draw the story's hero smiling at the viewer. No text in images.")
    out = ask_json(cfg.get("gemini_model", "gemini-3.8-flash"),
                   "You are an art director for a children's illustrated storybook of Indian folk tales.",
                   prompt, SCENES_SCHEMA)
    scenes = (out.get("scenes") or [])[:len(lines)]
    scenes += [scenes[-1] if scenes else "the hero smiling at the viewer"] * (len(lines) - len(scenes))
    chars = out.get("characters", "")
    return [f"{s}. Characters: {chars}. {STYLE}" for s in scenes]


def _gemini(prompt: str, cfg: dict) -> bytes:
    from .gemini import image
    return image(cfg.get("story_image_model", "gemini-2.5-flash-image"), prompt, "9:16")


_last_pollinations = [0.0]


def _pollinations(prompt: str, cfg: dict) -> bytes:
    """Free anonymous tier: one image at a time, at least 45 s apart, max 768x768 area; small logo in a corner."""
    import time
    url = ("https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt[:1500]) +
           f"?width=576&height=1024&seed={random.randint(1, 10**6)}")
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


PROVIDERS = {"gemini": _gemini, "pollinations": _pollinations}


def illustrate(prompt: str, out: Path, cfg: dict, failed: set[str]) -> Path:
    """Draws one scene and animates it into a clip. `failed` remembers providers that refused this run."""
    errors = []
    for name in cfg.get("story_image_providers", ["gemini", "pollinations"]):
        if name in failed:
            continue
        try:
            data = PROVIDERS[name](prompt, cfg)
            if len(data) < 10_000:
                raise RuntimeError("image too small")
            img = out.with_suffix(".png")
            img.write_bytes(data)
            return push_in_clip(img, out, cfg, crop_logo=name == "pollinations")
        except Exception as e:
            errors.append(f"{name}: {str(e)[:150]}")
            fails = cfg.setdefault("_image_fails", {})
            fails[name] = fails.get(name, 0) + 1
            if (name == "gemini" and ("429" in str(e) or "quota" in str(e).lower())) or fails[name] >= 3:
                failed.add(name)  # out of free quota (or down): stop asking it this run
    raise RuntimeError("; ".join(errors) or "no image provider left")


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
