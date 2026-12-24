"""TEMPORARY (never merge): pictures, depth maps and voice for the kids YouTube story sample."""
import base64, io, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import requests
from PIL import Image
from reels.config import ROOT, env
O = ROOT / "output" / "story"
ST = ("High-end 3D animated family movie still, big expressive glossy eyes, soft fur detail, vivid saturated colours, "
      "warm golden sunlight, volumetric light, cinematic depth, Indian jungle river. No text, no watermark. ")
MK = "the same small cute brown baby monkey with cream face, tuft of hair on head and little red scarf from reference image 0"
CR = "the same chubby friendly green crocodile with yellow belly and round snout from reference image 1"
S = {
 "01a": f"Wide shot: {MK} rides on the back of {CR}, swimming in the middle of a wide sparkling river; the crocodile turns its head back with a guilty look, the monkey is shocked, hands on cheeks, mouth wide open",
 "01b": f"Extreme close-up on the face of {MK}, terrified, huge wide eyes, mouth open, sitting on green crocodile scales, river behind",
 "02a": "Epic wide establishing shot: a giant jamun fruit tree heavy with purple berries leaning over a sparkling blue river, green hills, birds flying, morning sun rays, no animals close",
 "02b": f"Medium shot: {MK} swings happily by one arm from a branch full of purple jamun berries, laughing, holding a berry",
 "03a": f"Medium-wide shot: {CR} crawls out of the river onto the muddy bank under a big tree, very tired and hungry, droopy eyes, holding its belly, no monkey",
 "03b": f"High angle shot from the branch above: {MK} in the foreground peeks down curiously at {CR} lying on the river bank below looking up",
 "04a": f"Medium shot: {MK} on a tree branch joyfully throws purple jamun berries down toward the camera, berries flying in the air, big smile",
 "04b": f"Low angle shot: {CR} on the river bank with mouth wide open looking up, purple berries falling from above toward its mouth",
 "05a": f"Close-up: {CR} munching with full cheeks, purple juice on its lips, eyes sparkling with delight and stars of joy",
 "05b": f"Wide two-shot: {MK} and {CR} sit side by side on the river bank laughing together as best friends, pile of purple berries between them, sunset",
}
L = ["ఫ్రెండ్, నీ గుండె నాకు కావాలి! అంది మొసలి. నది మధ్యలో, కోతి ఒక్కసారి వణికిపోయింది!",
     "ఒక నది ఒడ్డున, పెద్ద నేరేడు చెట్టు మీద, చింటూ అనే చిలిపి కోతి ఉండేది.",
     "ఒక రోజు, ఆకలితో అలసిపోయిన ఒక మొసలి, ఆ చెట్టు కిందకి వచ్చింది.",
     "ఆకలిగా ఉందా మామా? ఇదిగో, తియ్యటి నేరేడు పండ్లు! అంటూ, కోతి పండ్లు విసిరింది.",
     "పండు నోట్లో పడగానే, మొసలి కళ్లు మెరిశాయి. అబ్బ! ఇంత తియ్యగా ఉందా!"]


def draw(name, prompt, refs, seed, w=1344, h=768):
    f = {"prompt": (None, ST + prompt), "width": (None, str(w)), "height": (None, str(h)), "seed": (None, str(seed))}
    for i, r in enumerate(refs):
        im = Image.open(r).convert("RGB"); im.thumbnail((512, 512)); b = io.BytesIO(); im.save(b, "PNG")
        f[f"input_image_{i}"] = (f"r{i}.png", b.getvalue(), "image/png")
    url = f"https://api.cloudflare.com/client/v4/accounts/{env('CLOUDFLARE_ACCOUNT_ID')}/ai/run/@cf/black-forest-labs/flux-2-klein-4b"
    for k in range(3):
        r = requests.post(url, headers={"Authorization": "Bearer " + env("CLOUDFLARE_API_TOKEN")}, files=f, timeout=180)
        if r.ok:
            p = O / f"{name}.jpg"
            Image.open(io.BytesIO(base64.b64decode(r.json()["result"]["image"]))).convert("RGB").save(p, quality=95)
            return p
        print(name, r.status_code, r.text[:200]); time.sleep(4)


def pictures():
    m = draw("ref-monkey", "Full body character portrait of one small cute brown baby monkey with cream face, tuft of hair on head and a little red scarf, standing, plain light background", [], 7, 768, 768)
    c = draw("ref-croc", "Full body character portrait of one chubby friendly green crocodile with yellow belly and round snout, standing on all fours, plain light background", [], 8, 768, 768)
    with ThreadPoolExecutor(5) as e:
        list(e.map(lambda kv: draw(kv[0], kv[1], [m, c], 21), S.items()))


def voice(cfg):
    from reels.gemini import tts
    for i, t in enumerate(L, 1):
        try:
            pcm = tts(cfg.get("gemini_tts_model", "gemini-3.8-flash-tts"), "Leda", t, "cute, playful, very expressive Telugu storyteller for small children, acting out each character")
            (O / "x.pcm").write_bytes(pcm)
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "s16le", "-ar", "24000", "-ac", "1", "-i", str(O / "x.pcm"), "-b:a", "160k", str(O / f"v{i}.mp3")], check=True)
        except Exception as e:
            print("voice", i, str(e)[:200])
    (O / "x.pcm").unlink(missing_ok=True)


def depth():
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "torch", "--index-url", "https://download.pytorch.org/whl/cpu"], check=True)
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "transformers"], check=True)
    from transformers import pipeline
    d = pipeline("depth-estimation", model="depth-anything/Depth-Anything-V2-Small-hf")
    for p in sorted(O.glob("0*.jpg")):
        d(Image.open(p))["depth"].save(O / f"{p.stem}-depth.png")


def go(cfg):
    O.mkdir(parents=True, exist_ok=True)
    for f in (pictures, lambda: voice(cfg), depth):
        try:
            f()
        except Exception as e:
            print("FAILED", str(e)[:300])
