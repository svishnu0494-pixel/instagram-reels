"""Turns a few key story scenes into short animated shots with the open Wan 2.2 image-to-video model,
run on a free Hugging Face ZeroGPU Space (free account: a few minutes of GPU a day, so only 2-3 shots
per part). Best effort: any failure just leaves the still picture in place."""
import subprocess
from pathlib import Path

from .config import env

MOTION = ("The characters come alive: natural body movement, talking with expressive faces, blinking, "
          "small gestures, hair and clothes moving gently, subtle slow camera push-in. 3D animated cartoon.")


def key_scenes(n_lines: int, count: int) -> list[int]:
    """Hook, the middle of the story and its last story beat (not the closing follow line)."""
    last = max(0, n_lines - 2)
    picks = [0, n_lines // 2, last][:count]
    return sorted(set(picks))


def animate_image(img: Path, prompt: str, out: Path, cfg: dict) -> Path:
    from gradio_client import Client, handle_file
    token = env("HF_TOKEN", required=False)
    space = cfg.get("hf_video_space", "zerogpu-aoti/wan2-2-fp8da-aoti-faster")
    try:  # newer gradio_client calls it `token`, older ones `hf_token`
        client = Client(space, token=token or None)
    except TypeError:
        client = Client(space, hf_token=token or None)
    result = client.predict(
        handle_file(str(img)), f"{prompt} {cfg.get('hf_motion', MOTION)}"[:900], 6,
        "static, frozen, blurry, distorted face, extra limbs, text, watermark",
        float(cfg.get("hf_video_seconds", 3.5)), 1, 1, 42, True,
        api_name="/generate_video")
    video = result[0] if isinstance(result, (list, tuple)) else result
    if isinstance(video, dict):
        video = video.get("video") or video.get("path")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(video), "-an", "-c:v", "libx264", "-crf", "18",
                    "-pix_fmt", "yuv420p", str(out)], check=True)
    return out


def animate_part(cfg: dict, d: Path, prompts: list[str]) -> int:
    """Animates the key scenes of a pre-drawn part (story_cache/.../partN). Returns how many worked."""
    if not cfg.get("story_animate", True):
        return 0
    done = 0
    for i in key_scenes(len(prompts), cfg.get("story_animated_shots", 3)):
        img, out = d / f"{i:02d}.jpg", d / f"anim{i:02d}.mp4"
        if out.exists():
            done += 1
            continue
        if not img.exists():
            continue
        try:
            scene = prompts[i].split(". 3D animated", 1)[0]  # the action + setting part
            animate_image(img, scene, out, cfg)
            print(f"Animated scene {i + 1}")
            done += 1
        except Exception as e:
            print(f"WARNING: could not animate scene {i + 1} ({str(e)[:300]}); keeping the picture")
            if "quota" in str(e).lower() or "exceeded" in str(e).lower():
                break  # free GPU time used up for today
    return done


def animated_clip(anim: Path, out: Path, cfg: dict) -> Path:
    """Fills the vertical frame with the animated shot, then holds its last frame (with the usual slow zoom
    added later), so it lasts as long as the line."""
    from .footage import CLIP_SECONDS
    w, h, fps = cfg["width"], cfg["height"], cfg["fps"]
    vf = (f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},fps={fps},setsar=1,"
          f"tpad=stop_mode=clone:stop_duration={CLIP_SECONDS}")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(anim), "-vf", vf, "-t", str(CLIP_SECONDS), "-an",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", str(out)], check=True)
    return out
