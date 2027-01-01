"""Sunday stats review: last week's numbers per Reel, what worked and what to change. Plain rules, no AI.

This repo and its logs are public, so the numbers go into a DRAFT release, which only people with write access
to the repo can open. A GitHub issue (GitHub emails it) says that the review is ready, without any numbers.
"""
import json
import os
from collections import defaultdict
from datetime import datetime, timedelta
from statistics import mean, median

import requests

from . import state, youtube
from .config import ROOT
from .crosspost import alert
from .facebook import FacebookPublisher
from .instagram import InstagramPublisher
from .weekly import IST, week

STATE_FILE = ROOT / "state" / "weekly_review.json"  # follower totals of earlier weeks (public numbers)
IG_METRICS = ["views", "reach", "saved", "shares", "likes", "comments", "reels_skip_rate", "ig_reels_avg_watch_time"]
SLOT_KINDS = {6: "Facts", 8: "Devotional", 10: "Retro 90s", 14: "Family", 17: "Facts", 19: "Facts", 20: "Story"}
OUTLIER = 5  # a Reel with this many times the normal (median) views of the week
HOOKS = ["curiosity (\"You are probably doing this wrong...\")", "the opposite of what people think (\"Stop doing this if...\")",
         "relatable (\"If you grew up in the 90s...\")", "a result (\"How he did this without...\")",
         "a number (\"3 things nobody told you about...\")"]  # one opening style to test each week
PLATFORMS = {"ig": "Instagram", "yt": "YouTube", "fb": "Facebook"}


def _get(url: str, params: dict | None = None, headers: dict | None = None) -> dict:
    """Errors never carry the address: it holds the access token and the log is public."""
    try:
        r = requests.get(url, params=params, headers=headers, timeout=30)
        data = r.json()
    except (requests.RequestException, ValueError) as e:
        raise RuntimeError(type(e).__name__) from None
    if r.status_code >= 400 or "error" in data:
        err = data.get("error")
        raise RuntimeError(f"{r.status_code}: {err.get('message') if isinstance(err, dict) else err}")
    return data


def kind(post: dict) -> str:
    head = post["title"].split(":")[0]
    if head == "Weekly":
        return "Best of the week"
    if head == "Special":
        return "One-off"
    if head == "Family":
        return "Family"  # also when a trial posts it in another slot
    if head.startswith("Market"):
        return "Market"  # stopped on 23 Dec 2026
    hour = int(post["slot"][11:13]) if post.get("slot") else None
    return SLOT_KINDS.get(hour) or ("Devotional" if head.startswith("Devotional") else "Other")


def _value(row: dict) -> float:
    return row["values"][0]["value"] if row.get("values") else row["total_value"]["value"]


def instagram(cfg: dict, posts: list[dict]) -> int:
    ig = InstagramPublisher(cfg)
    metrics = list(IG_METRICS)
    for p in posts:
        try:
            _get(ig._url(p["media_id"]), {"fields": "id", "access_token": ig.token})
        except RuntimeError as e:
            print(f"Review: {p['title']} is not on Instagram any more ({str(e)[:3]})")
            p["gone"] = True
            continue
        p["ig"] = {}
        for m in list(metrics):
            try:
                data = _get(ig._url(f"{p['media_id']}/insights"), {"metric": m, "access_token": ig.token})["data"]
                p["ig"][m] = _value(data[0])
                if m == "ig_reels_avg_watch_time":
                    p["ig"][m] /= 1000  # ms to seconds
            except (RuntimeError, LookupError) as e:
                print(f"Review: Instagram gave no {m} for {p['title']} ({e})")
    return _get(ig._url(ig.user_id), {"fields": "followers_count", "access_token": ig.token})["followers_count"]


def youtube_stats(cfg: dict, posts: list[dict]) -> int:
    api, auth = "https://www.googleapis.com/youtube/v3", {"Authorization": f"Bearer {youtube.access_token()}"}
    by_id = {p["youtube_id"]: p for p in posts if p.get("youtube_id")}
    ids = list(by_id)
    for i in range(0, len(ids), 50):
        for v in _get(f"{api}/videos", {"part": "statistics", "id": ",".join(ids[i:i + 50])}, auth).get("items", []):
            s = v["statistics"]
            by_id[v["id"]]["yt"] = {"views": int(s.get("viewCount", 0)), "likes": int(s.get("likeCount", 0)),
                                    "comments": int(s.get("commentCount", 0))}
    return int(_get(f"{api}/channels", {"part": "statistics", "mine": "true"}, auth)["items"][0]["statistics"]["subscriberCount"])


def facebook_stats(cfg: dict, posts: list[dict]) -> int:
    fb = FacebookPublisher(cfg)
    for p in posts:
        if not p.get("facebook_id"):
            continue
        try:
            d = _get(fb._url(p["facebook_id"]), {"fields": "views,likes.summary(true).limit(0),comments.summary(true).limit(0)",
                                                 "access_token": fb.token})
            p["fb"] = {"views": d.get("views", 0)}
            for m in ("likes", "comments"):
                p["fb"][m] = d.get(m, {}).get("summary", {}).get("total_count", 0)
        except RuntimeError as e:
            print(f"Review: Facebook gave nothing for {p['title']} ({e})")
    return _get(fb._url(fb.page_id), {"fields": "followers_count", "access_token": fb.token})["followers_count"]


def collect(cfg: dict, now: datetime) -> tuple[list[dict], dict]:
    start, end = week(now)
    posts = [dict(p) for p in state.load()["posts"]
             if p.get("media_id") and start <= datetime.fromisoformat(p["at"]) < end]
    followers = {}
    for key, fn in (("ig", instagram), ("yt", youtube_stats), ("fb", facebook_stats)):
        try:
            followers[key] = fn(cfg, posts)
        except (Exception, SystemExit) as e:  # noqa: BLE001 - one platform missing must not lose the others
            print(f"Review: {PLATFORMS[key]} incomplete ({e if isinstance(e, RuntimeError) else type(e).__name__})")
    return [p for p in posts if not p.get("gone")], followers


def _views(p: dict, key: str) -> int | None:
    return (p.get(key) or {}).get("views")


def name(p: dict) -> str:
    title = p["title"].split(": ", 1)[-1] if p["title"].split(":")[0] in ("Family", "Retro", "Special", "Weekly") else p["title"]
    return title.replace("|", "/")[:60]


def _kind_means(posts: list[dict], key: str, metric: str) -> list[tuple[str, float]]:
    groups = defaultdict(list)
    for p in posts:
        if (p.get(key) or {}).get(metric) is not None:
            groups[kind(p)].append(p[key][metric])
    return sorted(((k, mean(v)) for k, v in groups.items() if len(v) >= 2), key=lambda x: -x[1])  # one Reel proves nothing


def strength(p: dict) -> tuple:
    """Sends first, then saves, then watch time, then reach: these say more than views and likes."""
    ig = p.get("ig") or {}
    return tuple(ig.get(m) or 0 for m in ("shares", "saved", "ig_reels_avg_watch_time", "reach"))


def outliers(posts: list[dict]) -> list[tuple[dict, str, float]]:
    """(Reel, platform, times the normal views) for Reels far above that platform's median of the week."""
    out = []
    for key in PLATFORMS:
        views = [v for p in posts if (v := _views(p, key)) is not None]
        normal = median(views) if len(views) >= 5 else 0
        if normal >= 5:  # below that, "5 times normal" means nothing
            out += [(p, key, _views(p, key) / normal) for p in posts if (_views(p, key) or 0) >= OUTLIER * normal]
    return sorted(out, key=lambda x: -x[2])


def advice(posts: list[dict]) -> tuple[list[str], list[str]]:
    worked, change = [], []
    kept = [p for p in posts if p.get("ig")]
    if kept:
        sends, saves = (sum(p["ig"].get(m) or 0 for p in kept) for m in ("shares", "saved"))
        best = max(kept, key=strength)
        if sends + saves:
            worked.append(f"Strongest signal on Instagram: **{name(best)}** ({kind(best)}): {best['ig'].get('shares', 0)} sends, "
                          f"{best['ig'].get('saved', 0)} saves.")
        if sends + saves < len(kept):
            change.append(f"Only {sends} sends and {saves} saves on {len(kept)} Reels. End each Reel with who to send it to. "
                          "With numbers this small, one Reel's lead can be luck.")
    watch = _kind_means(posts, "ig", "ig_reels_avg_watch_time")
    if len(watch) > 1:
        worked.append(f"Watched longest on Instagram: **{watch[0][0]}**, {watch[0][1]:.0f} seconds on average "
                      f"({watch[-1][0]}: {watch[-1][1]:.0f}).")
    skips = _kind_means(posts, "ig", "reels_skip_rate")
    if len(skips) > 1:
        worked.append(f"Best opening: **{skips[-1][0]}**, {skips[-1][1]:.0f}% of viewers skip at the start.")
        if skips[0][1] >= 50:
            change.append(f"Weakest opening: **{skips[0][0]}**, {skips[0][1]:.0f}% skip at the start. "
                          "Make the first picture, the first words on screen and the first spoken line all strong.")
    for key, label in PLATFORMS.items():
        means = _kind_means(posts, key, "views")
        if len(means) > 1:
            worked.append(f"{label} views: **{means[0][0]}** leads with about {means[0][1]:,.0f} per Reel, "
                          f"**{means[-1][0]}** is last with {means[-1][1]:,.0f}.")
    return worked, change


def next_week(posts: list[dict], now: datetime) -> list[str]:
    """70% more of what is proven, 30% tests. Proven = a kind with two outliers, not one lucky Reel."""
    hits = defaultdict(set)
    for p, key, _ in outliers(posts):
        hits[(kind(p), key)].add(p["media_id"])
    proven = [f"**{k}** ({len(ids)} Reels far above normal on {PLATFORMS[key]})"
              for (k, key), ids in sorted(hits.items(), key=lambda x: -len(x[1])) if len(ids) >= 2]
    if not proven:
        proven = [f"**{m[0][0]}** (most views on {PLATFORMS[key]})" for key in PLATFORMS if (m := _kind_means(posts, key, "views"))]
    out = ["**70%, repeat:** " + (", ".join(proven) or "not enough numbers yet") + ". Same kind of idea and opening, new story."]
    skips = _kind_means(posts, "ig", "reels_skip_rate")
    where = f"in **{skips[0][0]}**, the kind most people skip" if skips else "in one kind of Reel"
    return out + [f"**30%, test:** a new opening style {where}. This week's style: {HOOKS[now.isocalendar().week % len(HOOKS)]}. "
                  "Try it on 3 or more Reels before judging it."]


def report(posts: list[dict], followers: dict, before: dict, now: datetime) -> str:
    start, end = week(now)
    out = [f"# Reels from {start:%d %b} to {end - timedelta(days=1):%d %b}", ""]
    for key, label in PLATFORMS.items():
        views = [v for p in posts if (v := _views(p, key)) is not None]
        line = f"- **{label}:** {sum(views):,} views on {len(views)} Reels" if views else f"- **{label}:** no numbers this week"
        if key in followers:
            line += f", {followers[key]:,} followers"
            if key in before:
                line += f" ({followers[key] - before[key]:+d} since the last review)"
        out.append(line)
    worked, change = advice(posts)
    out += ["", "## What worked", *(f"- {x}" for x in worked or ["Not enough numbers this week."])]
    far = [f"- **{name(p)}** ({kind(p)}): {x:.0f} times the normal views on {PLATFORMS[key]}" for p, key, x in outliers(posts)]
    out += ["", f"## Outliers ({OUTLIER} times normal or more)", *(far[:8] or ["- None this week."])]
    out += ["", "## What to change", *(f"- {x}" for x in change or ["Nothing stands out. Keep going."])]

    out += ["", "## Next week: 70/30", *(f"- {x}" for x in next_week(posts, now))]

    def cell(p: dict, key: str, metric: str, suffix: str = "") -> str:
        v = (p.get(key) or {}).get(metric)
        return "-" if v is None else f"{v:,.0f}{suffix}"
    out += ["", "## Every Reel (sends, then saves, then watch time)", "",
            "| Reel | Kind | Sends | Saves | Watch | Skip | IG reach | IG views | YT views | FB views |",
            "|---|---|--:|--:|--:|--:|--:|--:|--:|--:|"]
    for p in sorted(posts, key=strength, reverse=True):
        out.append(f"| {name(p)} | {kind(p)} | " + " | ".join([
            cell(p, "ig", "shares"), cell(p, "ig", "saved"), cell(p, "ig", "ig_reels_avg_watch_time", " s"),
            cell(p, "ig", "reels_skip_rate", "%"), cell(p, "ig", "reach"), cell(p, "ig", "views"), cell(p, "yt", "views"), cell(p, "fb", "views")]) + " |")
    out += ["", "Newer Reels had less time to collect views. Sends, saves, watch time, skip and reach are Instagram only, and no app "
            "tells us new followers per Reel, so followers are counted per week."]
    return "\n".join(out) + "\n"


def save_private(title: str, body: str) -> str:
    """Draft release = readable only with write access to the repo. Returns its link."""
    r = requests.post(f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}/releases", timeout=30,
                      headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}", "Accept": "application/vnd.github+json"},
                      json={"tag_name": f"review-{datetime.now(IST):%Y-%m-%d}", "name": title, "body": body, "draft": True})
    if r.status_code != 201 or r.json().get("draft") is not True:
        raise RuntimeError(f"could not save the review ({r.status_code})")
    return r.json()["html_url"]


def send(cfg: dict, now: datetime | None = None, preview: bool = False) -> None:
    """Once a week; preview = only the draft, no issue and nothing remembered. Never raises."""
    now = now or datetime.now(IST)
    key = f"{week(now)[0]:%Y-%m-%d}"
    try:
        done = json.loads(STATE_FILE.read_text(encoding="utf-8")) if STATE_FILE.exists() else {}
        if key in done and not preview:
            return
        posts, followers = collect(cfg, now)
        if not posts:
            print("Review: no Reels with numbers this week")
            return
        before: dict = {}
        for k in sorted(done):
            before.update(done[k])
        title = f"Weekly review {week(now)[0]:%d %b} to {week(now)[1] - timedelta(days=1):%d %b}"
        link = save_private(title + (" (test)" if preview else ""), report(posts, followers, before, now))
        print(f"Review saved privately ({len(posts)} Reels)")
        if not preview:
            done[key] = followers
            STATE_FILE.write_text(json.dumps(done, indent=2), encoding="utf-8")
            alert(title, f"Your weekly Reels review is ready. Only you can open it (sign in to GitHub):\n\n{link}\n\n"
                         "You can close this issue after reading.")
    except Exception as e:  # noqa: BLE001 - never stop the posting run
        print(f"WARNING: weekly review failed: {e if isinstance(e, RuntimeError) else type(e).__name__}")
