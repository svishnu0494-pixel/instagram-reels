"""Facebook Page and YouTube versions of comments.Graph, so comments.run() can answer there too.

Both give comments in the Instagram shape: {id, text, username, timestamp, replies: {data: [{username}]}}.
Our own name is an id ("page:123"), so a viewer who has the same display name is never taken for us.

Facebook: FB_PAGE_TOKEN needs pages_read_user_content + pages_manage_engagement (scripts/facebook_auth.py).
YouTube:  YT_REFRESH_TOKEN needs the youtube.force-ssl scope (scripts/youtube_auth.py).
Until a token has them, replies on that site are skipped; they start by themselves afterwards.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import requests

from . import youtube
from .comments import Graph, _ts
from .config import env


class FacebookComments(Graph):
    site = "Facebook"
    needs = {"pages_read_user_content", "pages_manage_engagement"}
    fix = "run scripts/facebook_auth.py on the PC"

    def __init__(self, cfg: dict):
        self.base = f"https://graph.facebook.com/{cfg.get('graph_api_version', 'v27.0')}"
        self.token = env("FB_PAGE_TOKEN")
        self.user_id = env("FB_PAGE_ID")

    def missing(self) -> set[str]:
        return self.needs - set(self.get("debug_token", input_token=self.token)["data"].get("scopes", []))

    def username(self) -> str:
        return f"page:{self.user_id}"

    def _name(self, who: dict | None) -> str:
        who = who or {}
        return self.username() if who.get("id") == self.user_id else who.get("name") or "viewer"

    def recent_media(self, days: int, limit: int = 60) -> list[dict]:
        since = int((datetime.now(timezone.utc) - timedelta(days=days)).timestamp())
        data = self.get(f"{self.user_id}/published_posts", limit=limit, since=since,
                        fields="id,message,created_time,permalink_url,comments.limit(0).summary(true)")["data"]
        return [{"id": p["id"], "caption": p.get("message"), "timestamp": p["created_time"],
                 "permalink": p.get("permalink_url"),
                 "comments_count": p.get("comments", {}).get("summary", {}).get("total_count", 0)} for p in data]

    def comments(self, media_id: str) -> list[dict]:
        data = self.get(f"{media_id}/comments", limit=100, order="reverse_chronological",
                        fields="id,message,from,created_time,comments.limit(100){from}")["data"]
        return [{"id": c["id"], "text": c.get("message"), "username": self._name(c.get("from")),
                 "timestamp": c["created_time"],
                 "replies": {"data": [{"username": self._name(r.get("from"))}
                                      for r in c.get("comments", {}).get("data", [])]}} for c in data]

    def reply(self, comment_id: str, message: str) -> str:
        return self.post(f"{comment_id}/comments", message=message)["id"]


class YouTubeComments:
    """One call reads the newest comments of the whole channel, so older videos are covered too."""
    site = "YouTube"
    needs = {"https://www.googleapis.com/auth/youtube.force-ssl"}
    fix = "run scripts/youtube_auth.py on the PC"

    def __init__(self, cfg: dict):
        self.token = youtube.access_token()
        self._channel = None

    def _call(self, method: str, path: str, json: dict | None = None, **params) -> dict:
        r = requests.request(method, f"https://www.googleapis.com/youtube/v3/{path}", timeout=30, params=params,
                             json=json, headers={"Authorization": f"Bearer {self.token}"})
        if not r.ok:
            raise RuntimeError(f"YouTube API {r.status_code}: {r.text[:300]}")
        return r.json()

    def missing(self) -> set[str]:
        r = requests.post("https://oauth2.googleapis.com/tokeninfo", timeout=30, data={"access_token": self.token})
        if not r.ok:
            raise RuntimeError(f"Google token check failed {r.status_code}")
        return self.needs - set(r.json().get("scope", "").split())

    @property
    def channel_id(self) -> str:
        self._channel = self._channel or youtube.channel(self.token)["id"]
        return self._channel

    def username(self) -> str:
        return f"page:{self.channel_id}"

    def _name(self, s: dict) -> str:
        own = (s.get("authorChannelId") or {}).get("value") == self.channel_id
        return self.username() if own else s.get("authorDisplayName", "viewer").lstrip("@")

    def recent_media(self, days: int) -> list[dict]:
        return [{"id": self.channel_id, "comments_count": 1, "timestamp": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}]

    def comments(self, media_id: str) -> list[dict]:
        threads = self._call("GET", "commentThreads", part="snippet,replies", maxResults=100, textFormat="plainText",
                             allThreadsRelatedToChannelId=media_id).get("items", [])
        cutoff = datetime.now(timezone.utc) - timedelta(days=7)
        threads = [t for t in threads if t["snippet"].get("canReply", True) and t["snippet"].get("videoId")
                   and _ts(t["snippet"]["topLevelComment"]["snippet"]["publishedAt"]) >= cutoff]
        ids = sorted({t["snippet"]["videoId"] for t in threads})
        titles = {}
        for i in range(0, len(ids), 50):
            for v in self._call("GET", "videos", part="snippet", id=",".join(ids[i:i + 50])).get("items", []):
                titles[v["id"]] = v["snippet"]["title"]
        out = []
        for t in threads:
            top, vid = t["snippet"]["topLevelComment"], t["snippet"]["videoId"]
            replies = t.get("replies", {}).get("comments", [])
            if t["snippet"].get("totalReplyCount", 0) > len(replies):  # the thread only carries a few of them
                replies = self._call("GET", "comments", part="snippet", parentId=top["id"], maxResults=100).get("items", [])
            out.append({"id": top["id"], "text": top["snippet"].get("textDisplay"), "username": self._name(top["snippet"]),
                        "timestamp": top["snippet"]["publishedAt"], "caption": titles.get(vid, ""),
                        "permalink": f"https://www.youtube.com/watch?v={vid}&lc={top['id']}",
                        "replies": {"data": [{"username": self._name(r["snippet"])} for r in replies]}})
        return out

    def reply(self, comment_id: str, message: str) -> str:
        return self._call("POST", "comments", part="snippet",
                          json={"snippet": {"parentId": comment_id, "textOriginal": message}})["id"]


SITES = {"facebook": FacebookComments, "youtube": YouTubeComments}
