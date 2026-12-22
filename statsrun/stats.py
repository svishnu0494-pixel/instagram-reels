"""Read-only: collects views/likes of every post on Instagram, Facebook and YouTube."""
import json, os, time
import requests
G = "https://graph.facebook.com/v23.0"
E = os.environ
out = {}

def get(url, tok=None, hdr=None, **p):
    if tok: p["access_token"] = tok
    for _ in range(3):
        try:
            r = requests.get(url, params=p, headers=hdr, timeout=60)
            d = r.json()
            if r.status_code < 500: break
        except Exception as e: d = {"error": {"message": type(e).__name__}}
        time.sleep(3)
    if "error" in d:
        e = d["error"]
        return {"error": {k: e.get(k) for k in ("message", "code")} if isinstance(e, dict) else str(e)}
    return d

def pages(url, tok, **p):
    items, after = [], None
    while True:
        d = get(url, tok, **p, **({"after": after} if after else {}))
        if "error" in d: return items, d["error"]
        items += d.get("data", [])
        after = d.get("paging", {}).get("cursors", {}).get("after")
        if not after or not d.get("paging", {}).get("next"): return items, None

def ins(d):
    if "error" in d: return d
    return {m["name"]: (m.get("values") or [{}])[0].get("value", m.get("total_value")) for m in d.get("data", [])}

t, u = E["IG_ACCESS_TOKEN"], E["IG_USER_ID"]
ig = {"account": get(f"{G}/{u}", t, fields="username,followers_count,follows_count,media_count,biography,website")}
ig["media"], ig["err"] = pages(f"{G}/{u}/media", t, limit=50, fields="id,caption,timestamp,permalink,media_type,media_product_type,like_count,comments_count")
for m in ig["media"]:
    base = "views,reach,likes,comments,shares,saved,total_interactions"
    m["ins"] = ins(get(f"{G}/{m['id']}/insights", t, metric=base + ",ig_reels_avg_watch_time,ig_reels_video_view_total_time"))
    if "error" in m["ins"]: m["ins2"] = ins(get(f"{G}/{m['id']}/insights", t, metric=base))
    m["skip"] = ins(get(f"{G}/{m['id']}/insights", t, metric="reels_skip_rate"))
now = int(time.time())
ig["acct"] = {}
for b in ("follow_type", "media_product_type"):
    ig["acct"][b] = [get(f"{G}/{u}/insights", t, metric=x, metric_type="total_value", breakdown=b, period="day", since=now-11*86400, until=now) for x in ("views", "reach")]
ig["acct"]["profile"] = get(f"{G}/{u}/insights", t, metric="profile_views,website_clicks,accounts_engaged,follows_and_unfollows", metric_type="total_value", period="day", since=now-11*86400, until=now)
ig["acct"]["followers"] = get(f"{G}/{u}/insights", t, metric="follower_count", period="day", since=now-11*86400, until=now)
for b in ("country", "city", "age"):
    ig["acct"]["engaged_"+b] = get(f"{G}/{u}/insights", t, metric="engaged_audience_demographics", metric_type="total_value", period="lifetime", timeframe="this_month", breakdown=b)
out["ig"] = ig

t, p = E.get("FB_PAGE_TOKEN"), E.get("FB_PAGE_ID")
fb = {"page": get(f"{G}/{p}", t, fields="name,followers_count,fan_count")}
F = "id,description,created_time,length,permalink_url,published,views,likes.summary(true).limit(0),comments.summary(true).limit(0)"
fb["videos"], fb["err"] = pages(f"{G}/{p}/videos", t, limit=50, type="uploaded", fields=F)
fb["reels"], fb["err2"] = pages(f"{G}/{p}/video_reels", t, limit=50, fields=F)
for v in fb["videos"] or fb["reels"]:
    v["ins"] = ins(get(f"{G}/{v['id']}/video_insights", t))
out["fb"] = fb

r = requests.post("https://oauth2.googleapis.com/token", timeout=30, data={"client_id": E["YT_CLIENT_ID"], "client_secret": E["YT_CLIENT_SECRET"], "refresh_token": E["YT_REFRESH_TOKEN"], "grant_type": "refresh_token"}).json()
yt = {"auth": r.get("error", "ok")}
if "access_token" in r:
    h, Y = {"Authorization": "Bearer " + r["access_token"]}, "https://www.googleapis.com/youtube/v3"
    yt["channel"] = get(Y + "/channels", hdr=h, part="snippet,statistics,contentDetails,status", mine="true")
    pl = yt["channel"]["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    ids, tok = [], None
    while True:
        d = get(Y + "/playlistItems", hdr=h, part="contentDetails", playlistId=pl, maxResults=50, **({"pageToken": tok} if tok else {}))
        if "error" in d: yt["err"] = d; break
        ids += [i["contentDetails"]["videoId"] for i in d["items"]]
        tok = d.get("nextPageToken")
        if not tok: break
    yt["videos"] = []
    for i in range(0, len(ids), 50):
        yt["videos"] += get(Y + "/videos", hdr=h, part="snippet,statistics,status,contentDetails", id=",".join(ids[i:i+50])).get("items", [])
out["yt"] = yt
json.dump(out, open("/tmp/stats.json", "w"), ensure_ascii=False)
