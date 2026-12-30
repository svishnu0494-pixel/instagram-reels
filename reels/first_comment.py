"""Our own first comment under each new Reel, on Instagram, Facebook and YouTube Shorts (Vishnu, 30 Dec: free
promotion only). A question from `first_comment.questions` in config.yaml, a new one each day, then where the full
stories are. No API can pin a comment or set a Short's "related video": those are taps in the apps.
The auto-replies (comments.py) never answer our own comments."""
from datetime import datetime, timezone

import requests

from . import youtube
from .facebook import FacebookPublisher


def text_for(cfg: dict, site: str, day: int) -> str:
    c = cfg.get("first_comment") or {}
    questions = c.get("questions") or []
    if not c.get("enabled") or not questions:
        return ""
    return "\n\n".join(x for x in (questions[day % len(questions)], (c.get("more") or {}).get(site)) if x)


def add(cfg: dict, post: dict, day: int | None = None) -> None:
    """post: the state entry of the Reel (media_id, facebook_id, youtube_id). Never raises: the Reel is already up."""
    day = datetime.now(timezone.utc).toordinal() if day is None else day

    def instagram(i: str, t: str) -> None:
        from .comments import Graph
        Graph(cfg).post(f"{i}/comments", message=t)

    def facebook(i: str, t: str) -> None:
        fb = FacebookPublisher(cfg)
        fb._check(requests.post(fb._url(f"{i}/comments"), timeout=30, data={"message": t, "access_token": fb.token}))

    for site, key, send in (("instagram", "media_id", instagram), ("facebook", "facebook_id", facebook),
                            ("youtube", "youtube_id", youtube.add_comment)):
        text = text_for(cfg, site, day)
        if not text or not post.get(key):
            continue
        try:
            send(str(post[key]), text)
            print(f"First comment: added on {site}")
        except (Exception, SystemExit) as e:  # noqa: BLE001
            print(f"WARNING: first comment on {site} failed: {e}")
