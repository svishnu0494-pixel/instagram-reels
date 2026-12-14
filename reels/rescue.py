"""Daily "mini rescue" Reel (Vishnu, 14 Dec): a realistic miniature diorama where tiny figurine people get into
trouble and a giant real human hand rescues them with an everyday object. No voice: rain / fire / wind sounds,
whooshes and a short Telugu line per shot, like the viral mini rescue pages.

Free tools only: Gemini (free tier) writes the scenario, Cloudflare Workers AI FLUX draws the stills
(Pollinations if Cloudflare fails), and the free Wan 2.2 Hugging Face ZeroGPU Space animates them
(about 3 shots a day on a free account). A shot that can't be animated gets a slow push-in instead."""
import json
import random
import subprocess
from datetime import datetime
from html import escape
from pathlib import Path

from . import state
from .config import ROOT

LOOK = ("photo, hyper-realistic macro photograph of a miniature diorama, tilt-shift, shallow depth of field, "
        "tiny 2 cm tall figurine people with detailed faces, soft cinematic light, vertical 9:16, no text")
VIDEO_STYLE = "Photorealistic miniature diorama, macro lens, smooth natural motion."
NEGATIVE = "cartoon, static, frozen, blurry, distorted, extra limbs, extra fingers, text, watermark"
SOUNDS = ["rain", "fire", "wind", "day"]
FONT = "Noto Sans Telugu, Noto Sans, DejaVu Sans, sans-serif"

SYSTEM = ("You plan viral 'mini rescue' Instagram Reels: hyper-realistic miniature dioramas on a kitchen table or "
          "desk where tiny 2 cm figurine people (Indian villagers, kids, workers, animals) get into a dramatic but "
          "harmless problem (flood, fire, snow, broken bridge, stuck on a ledge, lost puppy...) and a GIANT real "
          "human hand saves them with an everyday object (spoon, hairdryer, leaf, pencil, tea cup, matchbox...). "
          "Every shot must be easy to understand in 2 seconds with no words. Keep it wholesome: nobody is hurt.")

SCHEMA = {
    "type": "object",
    "properties": {
        "title": {"type": "string", "description": "short English title, e.g. 'Spoon bridge flood rescue'"},
        "sound": {"type": "string", "enum": SOUNDS},
        "shots": {
            "type": "array", "minItems": 3, "maxItems": 3,
            "items": {
                "type": "object",
                "properties": {
                    "image": {"type": "string", "description": "English image prompt: subject and action first, "
                              "then setting; name the giant real human hand and the everyday object when they appear"},
                    "motion": {"type": "string", "description": "English: what moves in the 3.5 s clip, one simple action"},
                    "text": {"type": "string", "description": "on-screen line in simple Telugu script, max 5 words"},
                },
                "required": ["image", "motion", "text"],
            },
        },
        "caption": {"type": "string", "description": "Instagram caption in Telugu, 1-2 lines with 1-2 emojis, "
                    "ending with a question that invites comments"},
        "hashtags": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["title", "sound", "shots", "caption", "hashtags"],
}


def plan(cfg: dict) -> dict:
    from .gemini import ask_json
    done = [p["title"] for p in state.load()["posts"] if str(p.get("title", "")).startswith("Mini rescue")][-30:]
    prompt = ("Plan today's mini rescue Reel in 3 shots: 1) the problem (tiny people in trouble), 2) the giant "
              "hand arrives with the object and starts the rescue, 3) the tiny people are safe and cheering. "
              "Pick a fresh situation and object. Already used (don't repeat): " + json.dumps(done, ensure_ascii=False))
    models = [cfg.get("gemini_model", "gemini-3.8-flash")] + cfg.get("rescue_fallback_models", ["gemini-3.5-flash-lite"])
    for model in dict.fromkeys(models):
        try:
            out = ask_json(model, SYSTEM, prompt, SCHEMA)
            if len(out.get("shots", [])) >= 3:
                out["shots"] = out["shots"][:3]
                return out
        except Exception as e:  # noqa: BLE001  (free tier: timeouts, 429s, retired models)
            print(f"WARNING: Gemini {model} could not plan the mini rescue ({str(e)[:200]})")
    fresh = [b for b in BACKUP if f"Mini rescue: {b['title']}" not in done] or BACKUP
    print("Using a built-in mini rescue plan")
    return json.loads(json.dumps(random.choice(fresh)))


def _backup(title, sound, problem, hand, safe, texts, caption, tags):
    return {"title": title, "sound": sound, "caption": caption, "hashtags": tags,
            "shots": [{"image": problem[0], "motion": problem[1], "text": texts[0]},
                      {"image": hand[0], "motion": hand[1], "text": texts[1]},
                      {"image": safe[0], "motion": safe[1], "text": texts[2]}]}


# Used only when Gemini can't answer, so a slot is never missed.
BACKUP = [
    _backup("Spoon bridge flood rescue", "rain",
            ("Close-up: a tiny clay toy house half underwater in a big rain puddle on a kitchen table, five tiny "
             "figurine villagers stranded on its roof, rain drops splashing", "rain falls, water rises, the tiny people wave for help"),
            ("A giant real human hand lowers a shiny steel spoon like a bridge onto the roof of the tiny flooded house, rain",
             "the giant hand gently lowers the spoon, tiny people step onto it"),
            ("A giant real human hand holds a steel spoon carrying five tiny happy figurine villagers above a dry folded towel",
             "the hand sets the spoon down on the towel, the tiny people jump off and cheer"),
            ["చిన్న ఊరు నీట మునిగింది!", "చెంచా వంతెన వచ్చింది", "అందరూ సురక్షితం!"],
            "చెంచాతో చిన్న ఊరిని కాపాడాం 🥄💧 మీరైతే ఏ వస్తువు వాడేవారు?", ["minirescue", "miniatureworld", "asmr"]),
    _backup("Hairdryer snow rescue", "wind",
            ("Tiny figurine villagers and a tiny bullock cart stuck in deep snow drifts in a miniature village on a wooden desk",
             "snow falls, the tiny people shiver and try to push the cart"),
            ("A giant real human hand points a pink hairdryer at the snowy miniature village, warm air blowing",
             "the hairdryer blows warm air, the snow melts away, steam rises"),
            ("Tiny figurine villagers cheering next to their bullock cart on a dry green miniature road, sunshine",
             "the tiny people jump and wave happily, the cart starts moving"),
            ["మంచులో చిక్కుకున్నారు!", "హెయిర్ డ్రైయర్ సాయం", "మళ్ళీ ప్రయాణం మొదలు!"],
            "హెయిర్ డ్రైయర్‌తో మంచు మాయం ❄️🔥 తర్వాతి రెస్క్యూ ఏంటి? కామెంట్ చేయండి!", ["minirescue", "tinyworld", "asmr"]),
    _backup("Leaf boat river rescue", "rain",
            ("Three tiny figurine kids stranded on a small rock in a fast miniature river running across a kitchen counter",
             "water rushes past the rock, the tiny kids hold each other"),
            ("A giant real human hand gently places a big green leaf like a boat next to the rock in the tiny river",
             "the hand places the leaf, the tiny kids climb onto the leaf"),
            ("Three tiny happy figurine kids on a green leaf boat reaching a dry miniature riverbank, their tiny parents waiting",
             "the leaf drifts to the bank, the kids run to hug their parents"),
            ["నది మధ్యలో పిల్లలు!", "ఆకు పడవ వచ్చింది", "అమ్మ దగ్గరికి చేరారు!"],
            "ఒక్క ఆకుతో ముగ్గురు పిల్లలు సేఫ్ 🍃🛶 మీకు నచ్చిందా?", ["minirescue", "miniatureworld", "rescue"]),
    _backup("Matchbox fire rescue", "fire",
            ("Tiny figurine villagers running from a small campfire that spread to dry grass in a miniature village on a table",
             "flames flicker, smoke rises, the tiny people run"),
            ("A giant real human hand pours water from a steel tumbler onto the small fire in the miniature village",
             "water pours from the tumbler, the fire hisses out, steam rises"),
            ("Tiny figurine villagers cheering around a wet, safe miniature village, the giant hand giving a thumbs up",
             "the tiny people clap and jump, the hand gives a thumbs up"),
            ["ఊరిలో మంటలు!", "గ్లాసు నీళ్ళు సాయం", "ఊరు కాపాడబడింది!"],
            "ఒక్క గ్లాసు నీటితో ఊరంతా సేఫ్ 🔥💧 తర్వాత ఏ రెస్క్యూ చూడాలి?", ["minirescue", "tinyworld", "satisfying"]),
]


def draw(prompt: str, out: Path, cfg: dict, failed: set) -> None:
    """Draws a still and crops it to a 576x1024 portrait (Cloudflare FLUX returns squares)."""
    from PIL import Image
    from .illustrate import PROVIDERS
    raw = out.with_suffix(".raw.jpg")
    name = None
    for name in cfg.get("rescue_image_providers", ["cloudflare", "pollinations"]):
        if name in failed:
            continue
        try:
            data = PROVIDERS[name](f"{prompt}. {LOOK}", cfg)
            if len(data) < 10_000:
                raise RuntimeError("image too small")
            raw.write_bytes(data)
            print(f"Drew {out.name} with {name}")
            break
        except Exception as e:  # noqa: BLE001
            print(f"WARNING: {name} could not draw {out.name} ({str(e)[:200]})")
            if "429" in str(e) or "quota" in str(e).lower() or "401" in str(e) or "403" in str(e):
                failed.add(name)
    if not raw.exists():
        raise RuntimeError("no free image model could draw the mini rescue shot")
    im = Image.open(raw).convert("RGB")
    if name == "pollinations":  # small logo in the bottom corner
        im = im.crop((0, 0, im.width, int(im.height * 0.94)))
    w, h = im.size
    cw = min(w, int(h * 9 / 16))
    x = (w - cw) // 2
    im.crop((x, 0, x + cw, h)).resize((576, 1024), Image.LANCZOS).save(out, quality=95)
    raw.unlink(missing_ok=True)


def animate(img: Path, prompt: str, out: Path, cfg: dict) -> None:
    from gradio_client import Client, handle_file
    from .config import env
    token = env("HF_TOKEN", required=False)
    client = Client(cfg.get("hf_video_space", "zerogpu-aoti/wan2-2-fp8da-aoti-faster"), token=token or None)
    res = client.predict(handle_file(str(img)), f"{prompt} {VIDEO_STYLE}"[:900], 6, NEGATIVE,
                         float(cfg.get("rescue_shot_seconds", 3.5)), 1, 1, random.randint(1, 10**6), True,
                         api_name="/generate_video")
    video = res[0] if isinstance(res, (list, tuple)) else res
    if isinstance(video, dict):
        video = video.get("video") or video.get("path")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(video), "-an", "-c:v", "libx264", "-crf", "18",
                    "-pix_fmt", "yuv420p", str(out)], check=True)


def still_clip(img: Path, out: Path, seconds: float) -> None:
    """Fallback when the free GPU is used up: slow push-in on the still."""
    frames = int(seconds * 30)
    vf = (f"scale=1152:2048,zoompan=z='1+0.1*on/{frames}':x='(iw-iw/zoom)/2':y='(ih-ih/zoom)/2':"
          f"d={frames}:s=720x1280:fps=30,setsar=1")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-i", str(img), "-vf", vf, "-frames:v", str(frames),
                    "-c:v", "libx264", "-crf", "19", "-pix_fmt", "yuv420p", str(out)], check=True)


def text_png(text: str, out: Path) -> Path:
    """Telugu line with a thick outline, drawn as SVG so the script is shaped properly."""
    t = escape(text)
    size = 60 if len(text) <= 22 else 50
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="720" height="200">'
           f'<text x="360" y="120" font-family="{FONT}" font-size="{size}" font-weight="bold" text-anchor="middle" '
           f'fill="white" stroke="black" stroke-width="10" stroke-linejoin="round" paint-order="stroke">{t}</text></svg>')
    svg_file = out.with_suffix(".svg")
    svg_file.write_text(svg, encoding="utf-8")
    subprocess.run(["rsvg-convert", "-o", str(out), str(svg_file)], check=True)
    return out


def sound_bed(kind: str, seconds: float) -> tuple[list[str], str]:
    """ffmpeg inputs + filter for the background sound (rain = filtered noise; others = sfx/ beds)."""
    sfx = ROOT / "sfx"
    if kind == "rain":
        return (["-f", "lavfi", "-t", f"{seconds:.2f}", "-i", "anoisesrc=color=pink:amplitude=0.5:r=44100"],
                "highpass=f=400,lowpass=f=7000,volume=0.18")
    bed = {"fire": "ambience_fire.wav", "wind": "ambience_night.wav"}.get(kind, "ambience_day.wav")
    return ["-stream_loop", "-1", "-i", str(sfx / bed)], "volume=0.6"


def make_rescue(cfg: dict) -> Path:
    stamp = datetime.now().strftime("%Y%m%dT%H%M%S")
    p = plan(cfg)
    print(f"Mini rescue: {p['title']}")
    folder = ROOT / "output" / f"{stamp}-mini-rescue"
    work = folder / "work"
    work.mkdir(parents=True, exist_ok=True)
    secs = float(cfg.get("rescue_shot_seconds", 3.5))
    failed: set = set()
    clips, gpu_ok = [], True
    for i, shot in enumerate(p["shots"]):
        img, clip = work / f"shot{i}.jpg", work / f"shot{i}.mp4"
        draw(shot["image"], img, cfg, failed)
        if gpu_ok:
            try:
                animate(img, f"{shot['image']}. {shot['motion']}", clip, cfg)
                print(f"Animated shot {i + 1}")
            except Exception as e:  # noqa: BLE001
                print(f"WARNING: could not animate shot {i + 1} ({str(e)[:200]}); using a push-in")
                gpu_ok = "quota" not in str(e).lower() and "exceeded" not in str(e).lower()
        if not clip.exists():
            still_clip(img, clip, secs)
        clips.append(clip)

    texts = [text_png(s["text"], work / f"text{i}.png") for i, s in enumerate(p["shots"])]
    n = len(clips)
    total = n * secs
    inputs = []
    for c in clips:
        inputs += ["-i", str(c)]
    for t in texts:
        inputs += ["-loop", "1", "-i", str(t)]
    bed_in, bed_filter = sound_bed(p.get("sound", "day"), total)
    inputs += bed_in
    sfx = ROOT / "sfx"
    for f in ["whoosh_1.wav", "whoosh_2.wav", "pop.wav", "ding.wav"]:
        inputs += ["-i", str(sfx / f)]
    a0 = 2 * n  # first audio input index
    v = "".join(f"[{i}:v]scale=720:1280:force_original_aspect_ratio=increase:flags=lanczos,crop=720:1280,fps=30,setsar=1,trim=0:{secs},setpts=PTS-STARTPTS[c{i}];"
                for i in range(n))
    v += "".join(f"[c{i}]" for i in range(n)) + f"concat=n={n}:v=1[base];"
    last = "base"
    for i in range(n):
        start, end = i * secs + (0.15 if i else 0), (i + 1) * secs - 0.15
        v += f"[{last}][{n + i}:v]overlay=0:150:enable='between(t,{start:.2f},{end:.2f})'[o{i}];"
        last = f"o{i}"
    v += f"[{last}]format=yuv420p[vo];"
    cut1, cut2 = int(secs * 1000) - 100, int(2 * secs * 1000) - 100
    a = (f"[{a0}:a]atrim=0:{total:.2f},{bed_filter},afade=t=out:st={total - 1.2:.2f}:d=1.2[bed];"
         f"[{a0 + 1}:a]adelay={cut1}|{cut1},volume=0.8[w1];[{a0 + 2}:a]adelay={cut2}|{cut2},volume=0.8[w2];"
         f"[{a0 + 3}:a]adelay={cut2 + 500}|{cut2 + 500},volume=0.9[pp];"
         f"[{a0 + 4}:a]adelay={cut2 + 1200}|{cut2 + 1200},volume=0.7[dg];"
         f"[bed][w1][w2][pp][dg]amix=inputs=5:normalize=0,atrim=0:{total:.2f},aformat=channel_layouts=stereo[ao]")
    video = folder / "reel.mp4"
    subprocess.run(["ffmpeg", "-y", "-v", "error", *inputs, "-filter_complex", v + a, "-map", "[vo]", "-map", "[ao]",
                    "-t", f"{total:.2f}", "-c:v", "libx264", "-crf", "19", "-preset", "medium", "-c:a", "aac",
                    "-b:a", "160k", "-movflags", "+faststart", str(video)], check=True)

    script = {"title": f"Mini rescue: {p['title']}", "kind": "rescue", "plan": p,
              "caption": p["caption"], "hashtags": p["hashtags"]}
    (folder / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False), encoding="utf-8")
    tags = list({t.lstrip("#").replace(" ", "").lower(): 1 for t in p["hashtags"] + cfg.get("rescue_hashtags", [])})
    tags = " ".join("#" + t.replace(" ", "") for t in tags[:cfg.get("hashtag_count", 6) + 2])
    cta = cfg.get("cta_caption", "")
    (folder / "caption.txt").write_text(f"{p['caption']}\n\n{cta}\n\n{tags}".replace("\n\n\n\n", "\n\n"),
                                        encoding="utf-8")
    import shutil
    for f in work.glob("shot*.jpg"):  # keep the stills next to the reel for checking
        shutil.copy(f, folder / f.name)
    shutil.rmtree(work, ignore_errors=True)
    print(f"Done: {video}")
    return folder
