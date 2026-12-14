""""Follow us on the other platforms" lines added to every caption, so each platform points to the others.

Instagram captions don't make links clickable, so Instagram gets names/handles; YouTube and
Facebook get full URLs. Channel and Page links are looked up once per run (config values win).
"""
import re

import requests

_cache: dict = {}


def _youtube(cfg: dict) -> dict:
    sl = cfg.get("social_links", {}) or {}
    if sl.get("youtube_url"):
        return {"name": sl.get("youtube_name") or sl["youtube_url"], "url": sl["youtube_url"]}
    from . import youtube
    if not youtube.configured():
        return {}
    token = youtube.access_token()
    r = requests.get("https://www.googleapis.com/youtube/v3/channels", timeout=30,
                     params={"part": "snippet", "mine": "true"}, headers={"Authorization": f"Bearer {token}"})
    item = (r.json().get("items") or [{}])[0]
    if not item.get("id"):
        return {}
    handle = item["snippet"].get("customUrl") or ""
    url = f"https://youtube.com/{handle}" if handle else f"https://youtube.com/channel/{item['id']}"
    return {"name": handle or item["snippet"]["title"], "url": url}


def _facebook(cfg: dict) -> dict:
    sl = cfg.get("social_links", {}) or {}
    if sl.get("facebook_url"):
        return {"name": sl.get("facebook_name") or sl["facebook_url"], "url": sl["facebook_url"]}
    from .facebook import FacebookPublisher
    fb = FacebookPublisher(cfg)
    r = requests.get(fb._url(fb.page_id), timeout=30, params={"fields": "name,link", "access_token": fb.token})
    data = r.json()
    if "error" in data:
        return {}
    return {"name": data.get("name", ""), "url": data.get("link") or f"https://www.facebook.com/{fb.page_id}"}


def profiles(cfg: dict) -> dict:
    if "profiles" in _cache:
        return _cache["profiles"]
    sl = cfg.get("social_links", {}) or {}
    ig = sl.get("instagram", "vishnus_talks")
    out = {"instagram": {"name": f"@{ig}", "url": f"https://instagram.com/{ig}"}}
    for key, fn in (("youtube", _youtube), ("facebook", _facebook)):
        try:
            p = fn(cfg)
            if p:
                out[key] = p
        except (Exception, SystemExit) as e:  # noqa: BLE001 - a missing link just drops that line
            print(f"Links: no {key} link ({e})")
    _cache["profiles"] = out
    return out


def footer(cfg: dict, platform: str) -> str:
    sl = cfg.get("social_links", {}) or {}
    labels = {"instagram": "📸 Instagram", "youtube": "📺 YouTube", "facebook": "📘 Facebook"}
    lines = []
    for key, p in profiles(cfg).items():
        if key == platform:
            continue
        # Instagram doesn't make links clickable: show names there, URLs elsewhere
        lines.append(f"{labels[key]}: {p['name'] if platform == 'instagram' else p['url']}")
    if not lines:
        return ""
    return sl.get("header", "🔔 మమ్మల్ని ఇక్కడ కూడా ఫాలో అవ్వండి:") + "\n" + "\n".join(lines)


def with_links(caption: str, cfg: dict, platform: str) -> str:
    """Puts the footer before the closing hashtag line (or at the end). Never raises."""
    sl = cfg.get("social_links", {}) or {}
    if not sl.get("enabled", True):
        return caption
    try:
        foot = footer(cfg, platform)
    except Exception as e:  # noqa: BLE001
        print(f"Links: skipped ({e})")
        return caption
    if not foot or foot in caption:
        return caption
    m = re.search(r"\n\n((?:#\w+\s*)+)\s*$", caption)
    if m:
        return f"{caption[:m.start()]}\n\n{foot}\n\n{m.group(1).strip()}"
    return f"{caption.rstrip()}\n\n{foot}"
