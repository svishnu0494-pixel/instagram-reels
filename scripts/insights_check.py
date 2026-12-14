"""Read-only: prints recent Instagram media with Reel insights (no tokens printed)."""
import json, os, requests
V = "v27.0"; H = "https://graph.facebook.com"
tok, uid = os.environ["IG_ACCESS_TOKEN"], os.environ["IG_USER_ID"]
def get(path, **p):
    p["access_token"] = tok
    return requests.get(f"{H}/{V}/{path}", params=p, timeout=30).json()
print("ACCOUNT", get(uid, fields="username,followers_count,media_count"))
media = get(f"{uid}/media", fields="id,caption,media_type,media_product_type,timestamp,permalink,like_count,comments_count", limit=15)
for m in media.get("data", []):
    cap = (m.get("caption") or "")[:50].replace("\n", " ")
    print("\nMEDIA", m["id"], m["timestamp"], m.get("media_product_type"), m.get("permalink"), "likes", m.get("like_count"), "comments", m.get("comments_count"), "|", cap)
    for metrics in ["views,reach,likes,comments,shares,saved,total_interactions", "ig_reels_avg_watch_time,ig_reels_video_view_total_time", "plays", "ig_reels_aggregated_all_plays_count,clips_replays_count"]:
        r = get(f"{m['id']}/insights", metric=metrics)
        if "error" in r:
            print("  ", metrics, "-> error:", r["error"].get("message", "")[:120])
        else:
            print("  ", {d["name"]: d["values"][0]["value"] for d in r.get("data", [])})
print("\nERR" if "error" in media else "", media.get("error", ""))
