"""After a Reel is on Instagram, posts the same video to YouTube Shorts and the Facebook Page.

Each platform is optional and independent: missing secrets mean "skip", and any error is
printed and swallowed, so Instagram posting is never affected.
"""
import os
import re
import tempfile
from pathlib import Path

import requests

from . import facebook, youtube
from .links import footer, with_links
from .render import duration, run


def _adapt(caption: str, rules: dict) -> str:
    for old, new in (rules or {}).items():
        caption = caption.replace(old, new)
    return caption


def _tags(caption: str) -> list[str]:
    return re.findall(r"#(\w+)", caption)


def alert(title: str, body: str) -> None:
    """Opens a GitHub issue (GitHub emails the repo owner), unless one with this title is already open."""
    token, repo = os.environ.get("GITHUB_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
    if not (token and repo):
        return
    api = f"https://api.github.com/repos/{repo}/issues"
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    try:
        open_issues = requests.get(api, headers=headers, params={"state": "open", "per_page": 100}, timeout=30).json()
        if any(i.get("title") == title for i in open_issues if isinstance(i, dict)):
            return
        owner = repo.split("/")[0]
        requests.post(api, headers=headers, timeout=30, json={"title": title, "body": body, "assignees": [owner]})
        print(f"Opened a GitHub issue: {title}")
    except Exception as e:  # noqa: BLE001
        print(f"Could not open the alert issue: {e}")


def crosspost(cfg: dict, video: Path, caption: str) -> dict:
    cp = cfg.get("crosspost", {}) or {}
    results: dict = {}
    if cp.get("youtube", True):
        if not youtube.configured():
            print("YouTube: skipped (YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN not set)")
        else:
            try:
                text = with_links(_adapt(caption, cp.get("youtube_replace")), cfg, "youtube")
                results["youtube_id"] = youtube.upload_short(video, text, cfg, _tags(text))
                print(f"YouTube: uploaded https://youtube.com/shorts/{results['youtube_id']}")
            except Exception as e:  # noqa: BLE001 - never break the Instagram post
                print(f"WARNING: YouTube upload failed: {e}")
                if "invalid_grant" in str(e):
                    alert("YouTube sign-in expired: Reels are not going to YouTube",
                          "Google stopped accepting the saved YouTube sign-in (this happens every 7 days while the "
                          "Google Cloud app is in Testing mode). Instagram and Facebook still post.\n\n"
                          "Fix (1 minute) on the PC, in PowerShell:\n\n"
                          "    cd D:\\Claude\\Instagram\n"
                          "    .\\.venv\\Scripts\\python.exe scripts\\youtube_auth.py yt.json\n\n"
                          "(`gh` must work in that window.) Close this issue afterwards.")
    if cp.get("facebook", True):
        try:
            fb = facebook.FacebookPublisher(cfg)
            text = with_links(_adapt(caption, cp.get("facebook_replace")), cfg, "facebook")
            results["facebook_id"] = fb.publish(video, text, duration(video))
            print(f"Facebook: posted video {results['facebook_id']}")
        except SystemExit as e:  # a missing secret
            print(f"Facebook: skipped ({e})")
        except Exception as e:  # noqa: BLE001
            print(f"WARNING: Facebook post failed: {e}")
    if results.get("youtube_id"):  # last, so YouTube has had time to process the video
        try:
            _youtube_cover(cfg, video, results["youtube_id"])
        except Exception as e:  # noqa: BLE001 - the Short is up; only its cover is missing
            print(f"WARNING: YouTube cover not set: {e}")
    return results


def long_to_facebook(cfg: dict, video: Path, title: str, caption: str, thumb: Path | None = None) -> str | None:
    """The full YouTube video on the Facebook Page too (Vishnu, 29 Dec). Never raises: the YouTube upload is already out."""
    if not (cfg.get("crosspost") or {}).get("facebook", True):
        return None
    try:
        text = caption.replace("Subscribe చేయండి", "మా Page ని Follow అవ్వండి")
        vid = facebook.FacebookPublisher(cfg).publish_long(video, title, with_links(text, cfg, "facebook"), thumb)
        print(f"Facebook: posted full video {vid}")
        return vid
    except (Exception, SystemExit) as e:  # noqa: BLE001
        print(f"WARNING: Facebook full video failed: {e}")
        alert(f"Full video not on Facebook: {title}", f"It is on YouTube, but the Facebook upload failed.\n\nError: {e}")
        return None


def _youtube_cover(cfg: dict, video: Path, youtube_id: str) -> None:
    """cover.jpg next to the video, else the title-card frame Instagram uses as its cover."""
    with tempfile.TemporaryDirectory() as tmp:
        cover = video.with_name("cover.jpg")
        if not cover.exists():
            cover = Path(tmp) / "cover.jpg"
            run(["ffmpeg", "-y", "-v", "error", "-ss", str((cfg.get("cover_thumb_offset_ms") or 0) / 1000),
                 "-i", str(video), "-frames:v", "1", "-q:v", "3", str(cover)])
        if not youtube.wait_processed(youtube_id):
            print("YouTube: still processing; setting the cover anyway")
        youtube.set_thumbnail(youtube_id, cover)
        print("YouTube: cover set")


def check(cfg: dict) -> None:
    """Prints whether each platform is ready, without posting anything or showing secrets."""
    for platform in ("instagram", "youtube", "facebook"):
        print(f"--- {platform} caption footer ---\n{footer(cfg, platform)}\n")
    if youtube.configured():
        try:
            print(f"YouTube: OK, channel '{youtube.channel()['title']}'")
        except Exception as e:  # noqa: BLE001
            print(f"YouTube: NOT working: {e}")
    else:
        print("YouTube: not set up (secrets YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN missing)")
    try:
        fb = facebook.FacebookPublisher(cfg)
        print(f"Facebook: Page '{getattr(fb, 'name', '') or fb.page_id}' found")
        if facebook.env("FB_PAGE_TOKEN", required=False):
            print("Facebook: using the saved Page token (FB_PAGE_TOKEN)")
            return
        try:
            perms = fb.permissions()
            need = ["pages_show_list", "pages_read_engagement", "pages_manage_posts"]
            missing = [p for p in need if p not in perms]
            print("Facebook: token permissions OK" if not missing else f"Facebook: token is MISSING {missing}")
        except Exception as e:  # noqa: BLE001
            print(f"Facebook: could not read permissions: {e}")
    except SystemExit as e:
        print(f"Facebook: not set up ({e})")
    except Exception as e:  # noqa: BLE001
        print(f"Facebook: NOT working: {e}")
