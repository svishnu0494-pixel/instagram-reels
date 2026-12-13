"""Cartoon storybook illustrations for story Reels (Tenali / Paramanandayya tales).

One Gemini text call turns the script into an English scene description per line (same character
looks every time); each scene is drawn by a free image model (Gemini image, then Pollinations),
and animated with the usual slow pan/zoom."""
import random
import urllib.parse
from pathlib import Path

import requests

STYLE = ("Colourful hand-drawn 2D Indian storybook cartoon illustration, warm soft lighting, expressive "
         "friendly faces, 16th-century Vijayanagara setting, vertical 9:16 composition, the main subject in the "
         "upper two thirds, no text, no letters, no watermark, no captions.")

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
              "identical in every scene (e.g. Tenali Rama: slim young Telugu man, thin moustache, saffron turban, "
              "white dhoti, red-bordered shawl, tilak). For a line that is a question to viewers or a call to follow, "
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
    return image(cfg.get("story_image_model", "gemini-2.5-flash-image"), prompt)


def _pollinations(prompt: str, cfg: dict) -> bytes:
    url = ("https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt[:900]) +
           f"?width=720&height=1280&nologo=true&seed={random.randint(1, 10**6)}")
    r = requests.get(url, timeout=180)
    r.raise_for_status()
    if not r.headers.get("content-type", "").startswith("image/"):
        raise RuntimeError(f"Pollinations returned {r.headers.get('content-type')}")
    return r.content


PROVIDERS = {"gemini": _gemini, "pollinations": _pollinations}


def illustrate(prompt: str, out: Path, cfg: dict, failed: set[str]) -> Path:
    """Draws one scene and animates it into a clip. `failed` remembers providers that refused this run."""
    from .footage import _photo_to_clip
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
            return _photo_to_clip(img, out, cfg)
        except Exception as e:
            errors.append(f"{name}: {str(e)[:150]}")
            failed.add(name)
    raise RuntimeError("; ".join(errors) or "no image provider left")
