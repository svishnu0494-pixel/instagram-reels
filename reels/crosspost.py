"""After a Reel is on Instagram, posts the same video to YouTube Shorts and the Facebook Page.

Each platform is optional and independent: missing secrets mean "skip", and any error is
printed and swallowed, so Instagram posting is never affected.
"""
import re
from pathlib import Path

from . import facebook, youtube
from .render import duration


def _adapt(caption: str, rules: dict) -> str:
    for old, new in (rules or {}).items():
        caption = caption.replace(old, new)
    return caption


def _tags(caption: str) -> list[str]:
    return re.findall(r"#(\w+)", caption)


def crosspost(cfg: dict, video: Path, caption: str) -> dict:
    cp = cfg.get("crosspost", {}) or {}
    results: dict = {}
    if cp.get("youtube", True):
        if not youtube.configured():
            print("YouTube: skipped (YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN not set)")
        else:
            try:
                text = _adapt(caption, cp.get("youtube_replace"))
                results["youtube_id"] = youtube.upload_short(video, text, cfg, _tags(text))
                print(f"YouTube: uploaded https://youtube.com/shorts/{results['youtube_id']}")
            except Exception as e:  # noqa: BLE001 - never break the Instagram post
                print(f"WARNING: YouTube upload failed: {e}")
    if cp.get("facebook", True):
        try:
            fb = facebook.FacebookPublisher(cfg)
            text = _adapt(caption, cp.get("facebook_replace"))
            results["facebook_id"] = fb.publish(video, text, duration(video))
            print(f"Facebook: posted video {results['facebook_id']}")
        except SystemExit as e:  # a missing secret
            print(f"Facebook: skipped ({e})")
        except Exception as e:  # noqa: BLE001
            print(f"WARNING: Facebook post failed: {e}")
    return results


def check(cfg: dict) -> None:
    """Prints whether each platform is ready, without posting anything or showing secrets."""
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
