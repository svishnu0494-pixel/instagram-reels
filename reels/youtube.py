"""Uploads a Reel to YouTube as a Short (YouTube Data API v3, resumable upload).

Needs three secrets, made once by scripts/youtube_auth.py on the PC:
  YT_CLIENT_ID, YT_CLIENT_SECRET  - a Google Cloud "Desktop app" OAuth client (free)
  YT_REFRESH_TOKEN                - the channel owner's consent for the youtube.upload scope

A vertical video up to 3 minutes is shown as a Short automatically; "#Shorts" in the title helps.
Note: until the Google Cloud project passes YouTube's free API audit, YouTube keeps every
API upload private. The upload still works, and the video can be made public in YouTube Studio.
"""
import re
import time
from pathlib import Path

import requests

from .config import env

TOKEN_URL = "https://oauth2.googleapis.com/token"
UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos"


def configured() -> bool:
    return all(env(n, required=False) for n in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"))


def access_token() -> str:
    r = requests.post(TOKEN_URL, timeout=30, data={
        "client_id": env("YT_CLIENT_ID"),
        "client_secret": env("YT_CLIENT_SECRET"),
        "refresh_token": env("YT_REFRESH_TOKEN"),
        "grant_type": "refresh_token",
    })
    data = r.json()
    if "access_token" not in data:
        # never print the request: it holds the secrets
        raise RuntimeError(f"YouTube sign-in failed: {data.get('error')}: {data.get('error_description')}")
    return data["access_token"]


def channel(token: str | None = None) -> dict:
    token = token or access_token()
    r = requests.get("https://www.googleapis.com/youtube/v3/channels", timeout=30,
                     params={"part": "snippet", "mine": "true"},
                     headers={"Authorization": f"Bearer {token}"})
    items = r.json().get("items") or []
    if not items:
        raise RuntimeError(f"No YouTube channel on this Google account ({r.status_code}: {r.text[:200]})")
    return {"id": items[0]["id"], "title": items[0]["snippet"]["title"]}


def make_title(caption: str, limit: int = 100) -> str:
    """First caption line, without hashtags or < > (YouTube refuses those), ending in #Shorts."""
    first = next((ln for ln in caption.splitlines() if ln.strip() and not ln.strip().startswith("#")), "Short")
    first = re.sub(r"[<>]", "", re.sub(r"#\w+", "", first)).strip()
    suffix = " #Shorts"
    room = limit - len(suffix)
    if len(first) > room:  # stop at the last full sentence that fits, else at a whole word
        ends = [m.end() for m in re.finditer(r"[.!?]+(?=\s)", first) if 15 <= m.end() <= room]
        first = first[: ends[-1]] if ends else first[: room - 1].rsplit(" ", 1)[0].rstrip(" ,") + "…"
    return first + suffix


def upload_short(video: Path, caption: str, cfg: dict, tags: list[str] | None = None) -> str:
    """youtube_title.txt next to the video (hook + English search words) wins over the caption's first line.
    A file named made_for_kids next to the video marks a children's cartoon as YouTube requires."""
    own = video.with_name("youtube_title.txt")
    text = own.read_text(encoding="utf-8").strip() if own.exists() else ""
    return upload_video(video, make_title(text or caption), caption, cfg, tags,
                        made_for_kids=video.with_name("made_for_kids").exists(),
                        ai_label=not video.with_name("no_ai_label").exists())


def upload_video(video: Path, title: str, description: str, cfg: dict, tags: list[str] | None = None,
                 short: bool = True, made_for_kids: bool = False, ai_label: bool = True,
                 translations: dict | None = None) -> str:
    """short=False: a long video (e.g. a full story, all parts joined); its own privacy setting if given.
    made_for_kids: YouTube requires this for children's videos (it turns comments and end screens off).
    translations: {"en": {"title", "description"}, ...}: shown to and searchable by viewers in that language."""
    yc = cfg.get("youtube", {}) or {}
    privacy = yc.get("privacy", "public") if short else (cfg.get("full_story", {}) or {}).get("privacy") or yc.get("privacy", "public")
    token = access_token()
    body = {
        "snippet": {
            "title": title[:100],
            "description": description[:4900],
            "tags": (tags or [])[:15],
            "categoryId": "1" if made_for_kids else str(yc.get("category_id", 22)),  # kids cartoons: Film & Animation
            "defaultLanguage": yc.get("language", "te"),
            "defaultAudioLanguage": yc.get("language", "te"),
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": made_for_kids,
            "containsSyntheticMedia": ai_label and not made_for_kids,  # YouTube's AI label: needed for realistic AI clips, not for kids cartoons
        },
    }
    if translations:
        body["localizations"] = translations
    data = video.read_bytes()
    # 1) start a resumable session
    r = requests.post(UPLOAD_URL, timeout=60, json=body,
                      params={"uploadType": "resumable", "part": "snippet,status" + (",localizations" if translations else "")},
                      headers={"Authorization": f"Bearer {token}",
                               "X-Upload-Content-Type": "video/mp4",
                               "X-Upload-Content-Length": str(len(data))})
    if r.status_code >= 400 or "Location" not in r.headers:
        raise RuntimeError(f"YouTube upload start failed {r.status_code}: {r.text[:400]}")
    session = r.headers["Location"]
    # 2) send the bytes (retry the PUT a few times on network/5xx errors)
    for attempt in range(1, 4):
        try:
            r = requests.put(session, data=data, timeout=900,
                             headers={"Authorization": f"Bearer {token}", "Content-Type": "video/mp4"})
            if r.status_code in (200, 201):
                return r.json()["id"]
            if r.status_code < 500:
                raise RuntimeError(f"YouTube upload failed {r.status_code}: {r.text[:400]}")
        except requests.RequestException as e:
            if attempt == 3:
                raise
            print(f"YouTube upload attempt {attempt} failed ({e}); retrying")
        time.sleep(20 * attempt)
    raise RuntimeError(f"YouTube upload failed {r.status_code}: {r.text[:400]}")


def add_to_playlist(video_id: str, playlist_id: str) -> None:
    r = requests.post("https://www.googleapis.com/youtube/v3/playlistItems", timeout=30, params={"part": "snippet"},
                      headers={"Authorization": f"Bearer {access_token()}"},
                      json={"snippet": {"playlistId": playlist_id, "resourceId": {"kind": "youtube#video", "videoId": video_id}}})
    if r.status_code >= 400:
        raise RuntimeError(f"YouTube playlist {r.status_code}: {r.text[:300]}")


def add_comment(video_id: str, text: str) -> None:
    """A first comment from the channel. YouTube has no way to pin it from here; that is one tap in the app."""
    r = requests.post("https://www.googleapis.com/youtube/v3/commentThreads", timeout=30, params={"part": "snippet"},
                      headers={"Authorization": f"Bearer {access_token()}"},
                      json={"snippet": {"videoId": video_id, "topLevelComment": {"snippet": {"textOriginal": text}}}})
    if r.status_code >= 400:
        raise RuntimeError(f"YouTube comment {r.status_code}: {r.text[:300]}")


def wait_processed(video_id: str, timeout_s: int = 180) -> bool:
    """A Short only keeps a custom thumbnail that is set after YouTube has finished processing it."""
    token, deadline = access_token(), time.time() + timeout_s
    while True:
        r = requests.get("https://www.googleapis.com/youtube/v3/videos", timeout=30,
                         params={"part": "processingDetails", "id": video_id},
                         headers={"Authorization": f"Bearer {token}"})
        items = r.json().get("items") or [{}]
        if (items[0].get("processingDetails") or {}).get("processingStatus") == "succeeded":
            return True
        if time.time() > deadline:
            return False
        time.sleep(10)


def not_counted(video_id: str) -> str:
    """Why YouTube would not count this video's watch hours (only public long videos do); empty when they count."""
    r = requests.get("https://www.googleapis.com/youtube/v3/videos", timeout=30,
                     params={"part": "status", "id": video_id}, headers={"Authorization": f"Bearer {access_token()}"})
    r.raise_for_status()
    items = r.json().get("items")
    if not items:
        return "YouTube does not list it"
    privacy = items[0]["status"]["privacyStatus"]
    if privacy != "public":
        return f"it is {privacy}, not public"
    # a Short stays on its /shorts/ page; a long video is sent on to /watch
    page = requests.get(f"https://www.youtube.com/shorts/{video_id}", allow_redirects=False, timeout=30, headers={"User-Agent": "Mozilla/5.0"})
    return "YouTube shows it as a Short" if page.status_code == 200 else ""


def set_thumbnail(video_id: str, image: Path) -> None:
    r = requests.post("https://www.googleapis.com/upload/youtube/v3/thumbnails/set", timeout=120,
                      params={"videoId": video_id, "uploadType": "media"}, data=image.read_bytes(),
                      headers={"Authorization": f"Bearer {access_token()}", "Content-Type": "image/jpeg"})
    if not r.ok:
        raise RuntimeError(f"YouTube thumbnail failed {r.status_code}: {r.text[:300]}")
