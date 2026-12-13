"""Finds licence-safe visuals for each line.

Providers:
  unsplash - photos (Unsplash API), turned into vertical clips with a slow pan/zoom.
             Follows the Unsplash API guidelines: every used photo triggers its
             download_location endpoint, and the photographer is credited with
             UTM-tagged links (footage_credits.txt and the post caption).
  pixabay  - stock video (free, commercial use allowed).
  pexels   - stock video (optional).
Clips of any shape work: the renderer crops them to 9:16, and portrait clips are preferred."""
import random
import subprocess
from pathlib import Path
from urllib.parse import quote

import requests

from .config import env

CLIP_SECONDS = 10

FALLBACK_QUERY = "abstract background"

# Folk tales are set centuries ago: story photos come from these old-world scenes,
# never modern streets, phones or cars.
PERIOD_POOL = ["hampi ruins", "ancient indian temple", "old stone palace india", "indian village hut",
               "temple pillars carving", "old fort india", "oil lamp diya", "ancient stone well",
               "banyan tree village", "temple courtyard", "stone chariot hampi", "old wooden door india",
               "bullock cart village", "ancient ruins night", "temple corridor", "brass vessels"]
MODERN = ("phone", "smartphone", "city", "street", "car", "office", "laptop", "computer", "social",
          "money", "police", "modern", "building", "traffic", "neon")


def _period_queries(query: str) -> list[str]:
    q = " ".join(w for w in query.lower().split() if not any(m in w for m in MODERN))
    out = [f"{q} ancient india", f"{q} ancient"] if q else []
    return out + random.sample(PERIOD_POOL, 4)


def _queries(query: str) -> list[str]:
    words = query.split()
    out = [query]
    if len(words) > 2:
        out.append(" ".join(words[:2]))
    if len(words) > 1:
        out.append(words[0])
    out.append(FALLBACK_QUERY)
    return out


# ---------------- Pixabay ----------------
def _pixabay_search(q: str) -> list[tuple[str, str, str, bool]]:
    r = requests.get("https://pixabay.com/api/videos/", timeout=30, params={
        "key": env("PIXABAY_API_KEY"), "q": q[:100], "video_type": "film",
        "safesearch": "true", "per_page": 30, "order": "popular",
    })
    r.raise_for_status()
    results = []
    for hit in r.json().get("hits", []):
        if hit.get("duration", 0) < 3:
            continue
        files = [f for f in (hit["videos"].get(k) or {} for k in ("large", "medium"))
                 if f.get("url") and f.get("height", 0) >= 720]
        if not files:
            continue
        f = files[0]
        results.append((f"pixabay:{hit['id']}", f["url"], hit.get("pageURL", ""), f["height"] > f["width"]))
    return results


# ---------------- Pexels (optional) ----------------
def _pexels_search(q: str) -> list[tuple[str, str, str, bool]]:
    r = requests.get("https://api.pexels.com/videos/search", timeout=30,
                     headers={"Authorization": env("PEXELS_API_KEY")},
                     params={"query": q, "orientation": "portrait", "per_page": 20})
    r.raise_for_status()
    results = []
    for v in r.json().get("videos", []):
        files = [f for f in v.get("video_files", [])
                 if f.get("height") and f.get("width") and f["height"] > f["width"] and f["height"] >= 1280]
        if files and v.get("duration", 0) >= 3:
            f = min(files, key=lambda f: abs(f["height"] - 1920))
            results.append((f"pexels:{v['id']}", f["link"], v.get("url", ""), True))
    return results


# ---------------- Unsplash (photos -> pan/zoom clips) ----------------
UNSPLASH_API = "https://api.unsplash.com"


def _unsplash_headers() -> dict:
    return {"Authorization": f"Client-ID {env('UNSPLASH_ACCESS_KEY')}", "Accept-Version": "v1"}


def _utm(url: str) -> str:
    app = quote(env("UNSPLASH_APP_NAME", required=False) or "reels_pipeline")
    return f"{url}{'&' if '?' in url else '?'}utm_source={app}&utm_medium=referral"


def _unsplash_search(q: str) -> list[dict]:
    r = requests.get(f"{UNSPLASH_API}/search/photos", headers=_unsplash_headers(), timeout=30, params={
        "query": q[:100], "per_page": 30, "orientation": "portrait", "content_filter": "high",
    })
    r.raise_for_status()
    out = []
    for p in r.json().get("results", []):
        if p.get("width", 0) < 1000:
            continue
        out.append({
            "id": f"unsplash:{p['id']}",
            "image": p["urls"]["raw"] + "&w=2160&fm=jpg&q=85",
            "download_location": p["links"]["download_location"],
            "photo_page": p["links"]["html"],
            "name": p["user"]["name"],
            "profile": p["user"]["links"]["html"],
            "portrait": p["height"] > p["width"],
        })
    return out


def _unsplash_track_download(download_location: str) -> None:
    # Required by the Unsplash API guidelines whenever a photo is used.
    r = requests.get(download_location, headers=_unsplash_headers(), timeout=30)
    r.raise_for_status()


def _photo_to_clip(image: Path, out: Path, cfg: dict) -> Path:
    """Vertical clip from a still photo with a slow, randomly directed pan/zoom (Ken Burns).
    Story photos (cfg _period) get a warm, aged colour grade so they feel centuries old."""
    w, h, fps = cfg["width"], cfg["height"], cfg["fps"]
    frames = CLIP_SECONDS * fps
    # Work at 2x so zoompan's integer rounding doesn't make the motion jitter.
    W, H = w * 2, h * 2
    zoom_in = random.random() < 0.6
    z = f"1+0.15*on/{frames}" if zoom_in else f"1.15-0.15*on/{frames}"
    pan = random.choice(["center", "left", "right", "up", "down"])
    x = {"left": f"(iw-iw/zoom)*(1-on/{frames})", "right": f"(iw-iw/zoom)*on/{frames}"}.get(pan, "(iw-iw/zoom)/2")
    y = {"up": f"(ih-ih/zoom)*(1-on/{frames})", "down": f"(ih-ih/zoom)*on/{frames}"}.get(pan, "(ih-ih/zoom)/2")
    vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
          f"zoompan=z='{z}':x='{x}':y='{y}':d={frames}:s={w}x{h}:fps={fps},setsar=1")
    if cfg.get("_period") and cfg.get("story_vintage_grade", True):
        vf += ",eq=saturation=0.72:contrast=1.04,colorbalance=rs=.10:gs=.03:bs=-.12:rm=.06:bm=-.08,vignette=PI/5"
    subprocess.run(["ffmpeg", "-y", "-loop", "1", "-i", str(image), "-vf", vf, "-frames:v", str(frames),
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", str(out)],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    return out


def _provider(cfg: dict) -> str:
    p = cfg.get("footage_provider", "auto")
    if p == "auto":
        if env("UNSPLASH_ACCESS_KEY", required=False):
            return "unsplash"
        return "pixabay" if env("PIXABAY_API_KEY", required=False) else "pexels"
    return p


def fetch_clip(query: str, used: set[str], cfg: dict, out: Path) -> tuple[Path, str, str | None]:
    """Downloads (and for photos, animates) one visual for a line.
    Returns (clip path, credit line for footage_credits.txt, short caption credit or None)."""
    provider = _provider(cfg)
    if provider == "unsplash":
        for q in (_period_queries(query) if cfg.get("_period") else _queries(query)):
            candidates = [c for c in _unsplash_search(q) if c["id"] not in used]
            if candidates:
                photo = random.choice(([c for c in candidates if c["portrait"]] or candidates)[:8])
                used.add(photo["id"])
                _unsplash_track_download(photo["download_location"])
                img = out.with_suffix(".jpg")
                download(photo["image"], img)
                _photo_to_clip(img, out, cfg)
                credit = (f"Photo by {photo['name']} ({_utm(photo['profile'])}) on Unsplash "
                          f"({_utm('https://unsplash.com/')}) - {_utm(photo['photo_page'])}")
                return out, credit, photo["name"]
        raise RuntimeError(f"No usable Unsplash photo found for '{query}'")

    search = {"pixabay": _pixabay_search, "pexels": _pexels_search}[provider]
    for q in (_period_queries(query) if cfg.get("_period") else _queries(query)):
        candidates = [c for c in search(q) if c[0] not in used]
        if candidates:
            portrait = [c for c in candidates if c[3]]
            pool = (portrait or candidates)[:8]
            cid, url, page, _ = random.choice(pool)
            used.add(cid)
            return download(url, out), page, None
    raise RuntimeError(f"No usable footage found for '{query}'")


def download(url: str, out: Path) -> Path:
    with requests.get(url, stream=True, timeout=120) as r:
        r.raise_for_status()
        with open(out, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    return out
