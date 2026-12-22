"""One-off: uploads the 4 Reels YouTube missed on 21-22 Dec 2026 (its sign-in had expired). Never merge."""
import glob, sys
from pathlib import Path
import requests
sys.path.insert(0, ".")
from reels import youtube
from reels.config import load_config
from reels.crosspost import crosspost
cfg = load_config()
cfg["crosspost"] = {**cfg["crosspost"], "youtube": True, "facebook": False}
h = {"Authorization": "Bearer " + youtube.access_token()}
Y = "https://www.googleapis.com/youtube/v3/"
pl = requests.get(Y + "channels", headers=h, params={"part": "contentDetails", "mine": "true"}, timeout=30).json()["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
have = {i["snippet"]["title"] for i in requests.get(Y + "playlistItems", headers=h, params={"part": "snippet", "playlistId": pl, "maxResults": 50}, timeout=30).json()["items"]}
folders = ["family_queue/008-nanna-90s-kite"]
for r in ("50713171441", "50788678975", "50952451919"):
    found = [str(Path(p).parent) for p in glob.glob(f"dl/{r}/**/reel.mp4", recursive=True)]
    assert len(found) == 1, (r, found)
    folders += found
bad = 0
for f in folders:
    cap = Path(f, "caption.txt").read_text(encoding="utf-8")
    title = youtube.make_title(cap)
    if title in have:
        print("ALREADY THERE", f); continue
    done = crosspost(cfg, Path(f, "reel.mp4"), cap)
    print("RESULT", f, done)
    bad += not done.get("youtube_id")
sys.exit(bad)
