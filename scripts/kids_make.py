"""TEMPORARY (never merge): draws the kids story pictures that are still missing, plus their depth maps."""
import base64, io, os, shutil, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
import requests
from reels.config import ROOT, env
from scripts.kids_story import LINES
O = ROOT / "output" / "story"; K = ROOT / "tmp_kids"
LIMIT = int((K / "limit.txt").read_text())
ST = ("High-end 3D animated family movie still, big expressive glossy eyes, soft fur detail, vivid saturated colours, "
      "warm golden sunlight, volumetric light, cinematic depth, Indian jungle river. No text, no watermark. ")
WHO = {"{M}": ("ref-monkey", "the same small cute brown baby monkey with cream face, tuft of hair on head and little red scarf"),
       "{C}": ("ref-croc", "the same chubby friendly green crocodile with yellow belly and round snout"),
       "{W}": ("ref-wife", "the same chubby light-green lady crocodile with long eyelashes, pink hibiscus flower on her head and pink bead necklace")}


def draw(name, prompt, w=1344, h=768, refs=None, seed=21):
    from PIL import Image
    use = []
    for k, (r, desc) in WHO.items():
        if k in prompt:
            prompt = prompt.replace(k, f"{desc} from reference image {len(use)}", 1).replace(k, "it"); use.append(r)
    f = {"prompt": (None, ST + prompt), "width": (None, str(w)), "height": (None, str(h)), "seed": (None, str(seed))}
    for i, r in enumerate(refs or use):
        im = Image.open(K / f"{r}.jpg").convert("RGB"); im.thumbnail((512, 512)); b = io.BytesIO(); im.save(b, "PNG")
        f[f"input_image_{i}"] = (f"r{i}.png", b.getvalue(), "image/png")
    url = f"https://api.cloudflare.com/client/v4/accounts/{env('CLOUDFLARE_ACCOUNT_ID')}/ai/run/@cf/black-forest-labs/flux-2-klein-4b"
    for k in range(3):
        r = requests.post(url, headers={"Authorization": "Bearer " + env("CLOUDFLARE_API_TOKEN")}, files=f, timeout=180)
        if r.ok:
            Image.open(io.BytesIO(base64.b64decode(r.json()["result"]["image"]))).convert("RGB").save(O / f"{name}.jpg", quality=93)
            return
        print("DRAW", name, r.status_code, r.text[:160]); time.sleep(4)


GROUPS_ = [(6, 14), (15, 22), (23, 31), (32, 41), (42, 49)]  # one free Gemini voice request each (10 a day for everything)


def voice(cfg):
    from reels.gemini import _post, _text
    from reels.voice import _gemini_take
    c = {**cfg, "gemini_tts_voice": "Leda", "gemini_tts_style": "cute, playful, very expressive Telugu storyteller for small children, acting out each character"}
    for g in (K / "groups.txt").read_text().split():
        a, b = GROUPS[int(g)]
        d = O.parent / f"take{g}"; d.mkdir(parents=True, exist_ok=True)
        try:
            out, _ = _gemini_take([l[1] for l in LINES[a - 1:b]], d, c)
        except Exception as e:
            print("VOICE FAILED", g, str(e)[:200]); continue
        for n, w in enumerate(out, a):
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(w), "-b:a", "160k", str(O / f"v{n:02d}.mp3")], check=True)
        full = O / f"take{g}.mp3"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(d / "gemini_all.wav"), "-b:a", "64k", str(full)], check=True)
        for m in (cfg.get("gemini_model"), cfg.get("gemini_backup_model")):
            try:
                print("HEARD", g, " ".join(_text(_post(m, {"contents": [{"parts": [
                    {"text": "Transcribe this Telugu audio exactly as spoken, in Telugu script. Output only the words."},
                    {"inlineData": {"mimeType": "audio/mp3", "data": base64.b64encode(full.read_bytes()).decode()}}]}]})).split()))
                break
            except Exception as e:
                print("HEARD FAILED", g, str(e)[:150])


def go(cfg):
    O.mkdir(parents=True, exist_ok=True)
    from scripts.kids_voice import voice as edge_voices
    edge_voices(O, cfg)
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pillow"], check=True)
    O.mkdir(parents=True, exist_ok=True)
    if not (K / "ref-wife.jpg").exists():
        draw("ref-wife", "Full body character portrait of one chubby light-green lady crocodile with yellow belly, long eyelashes, a pink hibiscus flower on her head and a pink bead necklace, same art style as the reference, standing on all fours, plain light background", 768, 768, ["ref-croc"], 8)
        shutil.copy(O / "ref-wife.jpg", K)
    have = set((K / "have.txt").read_text().split())
    todo = [(f"{n:02d}{'ab'[i]}", p) for n, l in enumerate(LINES, 1) for i, p in enumerate(l[2]) if f"{n:02d}{'ab'[i]}" not in have][:LIMIT]
    seed = int((K / "seed.txt").read_text())
    with ThreadPoolExecutor(5) as e:
        list(e.map(lambda t: draw(t[0], t[1], seed=seed), todo))
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "torch", "--index-url", "https://download.pytorch.org/whl/cpu"], check=True)
    subprocess.run([sys.executable, "-m", "pip", "install", "-q", "transformers"], check=True)
    from PIL import Image
    from transformers import pipeline
    d = pipeline("depth-estimation", model="depth-anything/Depth-Anything-V2-Small-hf")
    for p in sorted(O.glob("[0-9]*.jpg")):
        d(Image.open(p))["depth"].save(O / f"{p.stem}-depth.png")
    print("DREW", len(list(O.glob("*-depth.png"))), "of", len(todo))
