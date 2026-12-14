"""One-off sample: a 'mini rescue' Reel made only with free tools (never merge)."""
import os, subprocess, sys, traceback, base64
from pathlib import Path
import requests

OUT = Path("previews/mini-rescue"); OUT.mkdir(parents=True, exist_ok=True)
LOOK = ("photo, hyper-realistic macro photograph of a miniature diorama, tilt-shift, shallow depth of field, "
        "tiny 2 cm tall figurine people with detailed faces, soft cinematic light, vertical 9:16, no text")
SHOTS = [
 ("Close-up: a tiny clay toy house half underwater in a big rain puddle on a kitchen table, "
  "five tiny figurine villagers stranded on its roof, rain drops splashing, floodwater all around",
  "rain falls, water ripples and rises around the tiny house, the tiny people wave their arms for help, slow push-in"),
 ("A giant real human hand slowly lowers a shiny steel spoon like a bridge onto the rooftop of a tiny flooded "
  "toy village house; tiny figurine villagers in a flooded miniature street, rain",
  "the giant hand gently lowers the spoon to the rooftop, tiny people step carefully onto the spoon, water ripples"),
 ("A giant real human hand holds a steel spoon carrying five tiny happy figurine villagers above a dry "
  "folded towel on a kitchen table, they cheer and wave, warm light",
  "the hand gently sets the spoon down on the towel, the tiny people jump off and cheer happily, slow camera push-in"),
]
log = open(OUT / "log.txt", "a")
def say(*a):
    print(*a); print(*a, file=log); log.flush()

def img_cloudflare(p):
    acct, tok = os.environ.get("CLOUDFLARE_ACCOUNT_ID"), os.environ.get("CLOUDFLARE_API_TOKEN")
    if not acct or not tok: raise RuntimeError("no cloudflare secret")
    r = requests.post(f"https://api.cloudflare.com/client/v4/accounts/{acct}/ai/run/@cf/black-forest-labs/flux-1-schnell",
        headers={"Authorization": f"Bearer {tok}"}, json={"prompt": p, "steps": 8}, timeout=180)
    if not r.ok: raise RuntimeError(f"{r.status_code} {r.text[:400]}")
    return base64.b64decode(r.json()["result"]["image"])

def img_hf(p):
    from gradio_client import Client
    c = Client("black-forest-labs/FLUX.1-schnell", token=os.environ.get("HF_TOKEN") or None)
    res = c.predict(p, 7, False, 576, 1024, 4, api_name="/infer")
    path = res[0] if isinstance(res, (list, tuple)) else res
    if isinstance(path, dict): path = path.get("path")
    return Path(path).read_bytes()

def img_pollinations(p):
    import urllib.parse
    r = requests.get("https://image.pollinations.ai/prompt/" + urllib.parse.quote(p) + "?width=576&height=1024&seed=11&nologo=true", timeout=240)
    r.raise_for_status(); return r.content

def video_wan(img, prompt, out):
    from gradio_client import Client, handle_file
    c = Client("zerogpu-aoti/wan2-2-fp8da-aoti-faster", token=os.environ.get("HF_TOKEN") or None)
    res = c.predict(handle_file(str(img)), prompt + ". Photorealistic miniature diorama, macro lens, smooth natural motion.",
        6, "cartoon, static, frozen, blurry, distorted, extra limbs, text, watermark", 3.5, 1, 1, 42, True,
        api_name="/generate_video")
    v = res[0] if isinstance(res, (list, tuple)) else res
    if isinstance(v, dict): v = v.get("video") or v.get("path")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(v), "-an", "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p", str(out)], check=True)

import time
STAGE = os.environ.get("STAGE", "images")
for i, (scene, motion) in enumerate(SHOTS):
    img = OUT / f"shot{i}.jpg"
    if STAGE == "video":
        if img.exists() and not (OUT / f"shot{i}.mp4").exists():
            try:
                video_wan(img, f"{scene}. {motion}", OUT / f"shot{i}.mp4"); say(f"shot{i} video: wan OK")
            except Exception as e:
                say(f"shot{i} video failed: {str(e)[:400]}")
        continue
    for attempt in range(4):
      if img.exists() and attempt == 0 and str(i) not in os.environ.get("REDRAW", ""): break
      time.sleep(50 if attempt else 1)
      for name, fn in [("cloudflare", img_cloudflare), ("pollinations", img_pollinations)]:
        try:
            data = fn(f"{scene}. {LOOK}")
            if len(data) < 10000: raise RuntimeError("too small")
            img.write_bytes(data); say(f"shot{i} image: {name}"); break
        except Exception as e:
            say(f"shot{i} image {name} failed: {str(e)[:150]}")
      else:
        continue
      break
log.close()
# animate 1797246669
