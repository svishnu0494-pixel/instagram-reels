"""One-off: fetch photos (Unsplash) and draw 2D storybook stills for the 3-style comparison sample. Not in the pipeline."""
import json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import requests
from reels import footage, illustrate

out = Path("sample/assets"); out.mkdir(parents=True, exist_ok=True)
credits = {}
for key, q in [("photo1", "ancient temple night moon"), ("photo1b", "hampi ruins night"),
               ("photo2", "thief shadow night"), ("photo2b", "man hood dark alley"),
               ("photo3", "indian man smiling idea"), ("photo3b", "indian village man turban smile")]:
    try:
        res = footage._unsplash_search(q)[:2]
        for i, p in enumerate(res):
            r = requests.get(p["image"], timeout=60); r.raise_for_status()
            (out / f"{key}_{i}.jpg").write_bytes(r.content)
            footage._unsplash_track_download(p["download_location"])
            credits[f"{key}_{i}"] = f"{p['name']} {p['photo_page']}"
        print("ok", key, len(res))
    except Exception as e:
        print("fail", key, e)
(out / "credits.json").write_text(json.dumps(credits, indent=1))

STYLE = ("hand-painted 2D illustration from a vintage 1970s Indian children's story magazine, gouache and watercolor, "
         "bold ink outlines, rich warm colours, 16th-century Vijayanagara, no text, no letters")
L = illustrate.LOOKS
scenes = {
    "ill1": f"wide shot of a moonlit 16th-century South Indian royal city at midnight, stone temple towers and palace walls, "
            f"oil lamps, deep blue night sky with a big full moon. {STYLE}",
    "ill2": f"medium shot of two comic thieves tiptoeing past a stone well in a moonlit backyard garden with banana plants, "
            f"carrying an empty sack, sneaky grins. {STYLE}. Characters: {L['thieves']}",
    "ill3": f"medium shot of Tenali Rama peeking from behind a doorway at night holding an oil lamp, smiling slyly with a clever "
            f"idea, finger raised. {STYLE}. Characters: {L['Tenali Rama']}",
}
cfg = {"story_image_providers": ["cloudflare", "pollinations"]}
for key, prompt in scenes.items():
    for v in range(2):
        failed = set()
        try:
            cfg["_seed"] = 7 + v
            print(key, v, illustrate.draw(prompt, out / f"{key}_{v}.jpg", cfg, failed))
        except Exception as e:
            print("fail", key, v, e)
