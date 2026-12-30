import json, requests
from reels.youtube import access_token
API = "https://www.googleapis.com/youtube/v3/videos"
KEEP = ("privacyStatus", "embeddable", "license", "publicStatsViewable", "selfDeclaredMadeForKids", "publishAt")
h = json.load(open("state/history.json"))
ids = [v["youtube_id"] for k, v in h["youtube_stories"].items() if "ayyappa" in k]
ids += [p["youtube_id"] for p in h["posts"] if p.get("youtube_id") and str(p.get("title", "")).startswith("Devotional")]
ids = list(dict.fromkeys(ids))
H = {"Authorization": f"Bearer {access_token()}"}
def read(batch):
    out = {}
    for i in range(0, len(batch), 50):
        r = requests.get(API, params={"part": "status,snippet", "id": ",".join(batch[i:i+50])}, headers=H, timeout=30); r.raise_for_status()
        out.update({x["id"]: x for x in r.json()["items"]})
    return out
keep = lambda x: {k: x["status"][k] for k in KEEP if k in x["status"]}
before = read(ids)
print("PICKED", len(ids), "FOUND", len(before), "MISSING", [i for i in ids if i not in before])
ok = 0
for i, x in before.items():
    if x["status"].get("selfDeclaredMadeForKids") or x["status"].get("madeForKids"):
        print("SKIP kids", i); continue
    r = requests.put(API, params={"part": "status"}, headers=H, timeout=30, json={"id": i, "status": {**keep(x), "containsSyntheticMedia": True}})
    if r.status_code != 200:
        print("STOP", i, r.status_code, r.text[:300]); break
    s = r.json()["status"]
    if {k: s.get(k) for k in keep(x)} != keep(x):
        print("STOP changed", i, keep(x), s); break
    ok += 1; print("OK", i, "label", s.get("containsSyntheticMedia"), s["privacyStatus"], x["snippet"]["title"][:60])
after = read(list(before))
print("DONE", ok, "UNCHANGED", all(keep(after[i]) == keep(before[i]) and after[i]["snippet"]["title"] == before[i]["snippet"]["title"] for i in before))
raise SystemExit(0 if ok else 1)
