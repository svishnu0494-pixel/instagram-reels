"""Cartoon storybook illustrations for story Reels (Tenali / Paramanandayya tales).

One Gemini text call turns the script into an English scene description per line (same character
looks every time); each scene is drawn by a free image model (Gemini image, then Pollinations),
and animated with the usual slow pan/zoom."""
import random
import urllib.parse
from pathlib import Path

import requests

STYLE = ("Bright, cute 3D animated-movie style render, big expressive eyes, soft rounded shapes, warm sunny "
         "golden light, rich saturated colours, highly detailed lush South Indian village (mango and palm trees, "
         "river, tiled-roof houses, temple) or royal Vijayanagara court as the scene needs, cinematic wide 16:9 "
         "frame, no text, no letters, no watermark, no captions.")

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
              "identical in every scene (e.g. Tenali Rama: slim cheerful Telugu man, thin curled moustache, red-and-white "
              "namam on forehead, saffron turban, white dhoti with gold border, red shawl; Paramanandayya: old guru "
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
    return image(cfg.get("story_image_model", "gemini-2.5-flash-image"), prompt, "16:9")


def _pollinations(prompt: str, cfg: dict) -> bytes:
    url = ("https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt[:900]) +
           f"?width=1280&height=720&nologo=true&seed={random.randint(1, 10**6)}")
    r = requests.get(url, timeout=180)
    r.raise_for_status()
    if not r.headers.get("content-type", "").startswith("image/"):
        raise RuntimeError(f"Pollinations returned {r.headers.get('content-type')}")
    return r.content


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
            return scene_clip(img, out, cfg)
        except Exception as e:
            errors.append(f"{name}: {str(e)[:150]}")
            failed.add(name)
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
