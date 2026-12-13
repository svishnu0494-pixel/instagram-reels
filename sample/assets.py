"""One-off: fetch photos (Unsplash) and draw 2D storybook stills for the 3-style comparison sample. Not in the pipeline."""
import json, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import requests
from reels import footage, illustrate

out = Path("sample/assets"); out.mkdir(parents=True, exist_ok=True)
credits = {}
STYLE = ("hand-painted 2D illustration from a vintage 1970s Indian children's story magazine, gouache and watercolor, "
         "bold ink outlines, rich warm colours, 16th-century Vijayanagara, no text, no letters")
L = illustrate.LOOKS
scenes = {
    "ill4": f"wide shot of Hampi at midnight: a tall carved Dravidian temple gopuram tower, stone mandapa pillars and boulders, "
            f"small oil lamps glowing, deep blue night sky with a big full moon, Indian not European. {STYLE}",
    "ill5": f"medium shot of two adult Indian comic thieves with moustaches tiptoeing past a stone well in a moonlit backyard garden with banana plants, "
            f"carrying an empty sack, sneaky grins. {STYLE}. Characters: {L['thieves']}",
    "ill6": f"close-up of Tenali Rama, an Indian man, peeking from behind a doorway at night holding an oil lamp, smiling slyly with a clever "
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
