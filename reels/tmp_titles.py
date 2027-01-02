"""TEMPORARY (never merge): adds English and Hindi titles to one video."""
import requests
from .youtube import access_token
ID = "0I74WHGtPec"
TR = {"en": {"title": "The Boy Who Knew Ayyappa's Secret | Ayyappa Swamy Story (Voice in English)", "description": "Everyone runs from the tigers. One boy stands still. He already knows who the prince on the tiger is, but he promised to tell no one. Why?\n\nThe guru's son who was blind and could not speak, the healing as guru dakshina, the tiger's milk and the return on a tiger come from the traditional Ayyappa story. The boy's name, his feelings and his secret wait are imagined by us. Pictures are AI animation; the voice and the song were made with AI from our own words."},
      "hi": {"title": "अय्यप्पा का राज़ जानने वाला लड़का | Ayyappa Swamy Story in Hindi", "description": "सब बाघों से भाग रहे हैं। एक लड़का वहीं खड़ा है। बाघ पर बैठा राजकुमार कौन है, उसे पहले से पता है, पर उसने किसी से न कहने का वादा किया है। क्यों?\n\nगुरु के बेटे का ठीक होना, गुरु दक्षिणा, बाघिन का दूध और बाघ पर लौटना अय्यप्पा की पारंपरिक कथा से हैं। लड़के का नाम, उसकी भावनाएँ और उसका इंतज़ार हमारी कल्पना है। चित्र AI से बने हैं; आवाज़ और गीत हमारे लिखे शब्दों से AI ने बनाए हैं।"}}
def go(cfg):
    u = "https://www.googleapis.com/youtube/v3/videos"; h = {"Authorization": f"Bearer {access_token()}"}
    v = requests.get(u, headers=h, params={"part": "snippet,localizations", "id": ID}, timeout=30).json()["items"][0]; s = v["snippet"]
    sn = {k: s[k] for k in ("title", "description", "tags", "categoryId", "defaultAudioLanguage") if k in s}; sn["defaultLanguage"] = s.get("defaultLanguage") or "te"
    r = requests.put(u, headers=h, params={"part": "snippet,localizations"}, timeout=30, json={"id": ID, "snippet": sn, "localizations": {**v.get("localizations", {}), **TR}})
    if not r.ok: raise SystemExit(f"FAILED titles {r.status_code} {r.text[:200]}")
    j = r.json(); print("TITLES", sorted(j["localizations"]), "same title:", j["snippet"]["title"] == s["title"], "same tags:", j["snippet"].get("tags") == s.get("tags"))
