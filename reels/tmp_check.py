"""TEMPORARY (never merge): public status of the channel's videos longer than 60 seconds."""
import json, requests
from .config import ROOT
from .youtube import access_token
def go() -> None:
    O = ROOT / "output" / "story"; O.mkdir(parents=True, exist_ok=True); H = {"Authorization": "Bearer " + access_token()}
    def yt(path, **p): return requests.get("https://www.googleapis.com/youtube/v3/" + path, params=p, headers=H, timeout=30)
    up = yt("channels", part="contentDetails", mine="true").json()["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]; ids, tok = [], None
    while True:
        d = yt("playlistItems", part="contentDetails", maxResults=50, playlistId=up, **({"pageToken": tok} if tok else {})).json()
        ids += [i["contentDetails"]["videoId"] for i in d.get("items", [])]; tok = d.get("nextPageToken")
        if not tok: break
    out = []
    for k in range(0, len(ids), 50):
        r = yt("videos", part="snippet,status,contentDetails,fileDetails", id=",".join(ids[k:k + 50]))
        if not r.ok: print("no fileDetails", r.status_code); r = yt("videos", part="snippet,status,contentDetails,player", id=",".join(ids[k:k + 50]), maxHeight=720)
        for v in r.json()["items"]:
            dur = v["contentDetails"]["duration"]
            if "M" not in dur and "H" not in dur: continue
            s = requests.get("https://www.youtube.com/shorts/" + v["id"], allow_redirects=False, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
            f = (v.get("fileDetails", {}).get("videoStreams") or [{}])[0]
            out.append({"id": v["id"], "title": v["snippet"]["title"], "published": v["snippet"]["publishedAt"], "duration": dur, "status": v["status"], "size": [f.get("widthPixels"), f.get("heightPixels")], "embed": [v.get("player", {}).get("embedWidth"), v.get("player", {}).get("embedHeight")],
                        "region": v["contentDetails"].get("regionRestriction"), "rating": v["contentDetails"].get("contentRating"), "shorts_page": [s.status_code, s.headers.get("location", "")[:80]]})
    (O / "check.json").write_text(json.dumps({"uploads": len(ids), "videos": out}, ensure_ascii=False, indent=1), encoding="utf-8"); print("checked", len(ids), len(out))
