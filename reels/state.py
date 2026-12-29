"""Remembers what was already posted so topics never repeat."""
import json
from datetime import datetime, timezone

from .config import ROOT

STATE_FILE = ROOT / "state" / "history.json"


def load() -> dict:
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {"posts": []}


def recent_titles(limit: int = 60) -> list[str]:
    return [p["title"] for p in load()["posts"][-limit:]]


def next_pillar(pillars: list[str]) -> str:
    return pillars[len(load()["posts"]) % len(pillars)]


def _save(data: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def series() -> dict | None:
    """The story currently being posted: {"plan": {...}, "next_part": n}, or None."""
    return load().get("series")


def start_series(plan: dict, target_seconds: int | None = None) -> None:
    data = load()
    data["series"] = {"plan": plan, "next_part": 1}
    if target_seconds:  # this series' part length; older series keep the config default
        data["series"]["target_seconds"] = target_seconds
    _save(data)


def start_queued_series() -> bool:
    """Starts the hand-written story waiting in "next_series" (plan + scripts, clips made ahead), if any."""
    data = load()
    q = data.get("next_series")
    if data.get("series") or not q:
        return False
    data["series"] = {"plan": q["plan"], "next_part": 1, "scripts": q.get("scripts") or {}}
    if q.get("target_seconds"):
        data["series"]["target_seconds"] = q["target_seconds"]
    data["next_series"] = None
    _save(data)
    return True


def save_series_scripts(scripts: dict) -> None:
    data = load()
    if data.get("series"):
        data["series"]["scripts"] = scripts
        _save(data)


def advance_series(posted: dict | None = None) -> bool:
    """Moves to the next part. posted = this part's {media_id, video, cta_seconds} (kept for the
    full-story video). Returns True when that was the last part."""
    data = load()
    s = data.get("series")
    if not s:
        return False
    if posted:
        s.setdefault("posted", {})[str(s["next_part"])] = posted
    s["next_part"] += 1
    done = s["next_part"] > len(s["plan"]["parts"])
    if done:
        data.setdefault("finished_series", []).append(s["plan"]["title"])
        # queued for the full-story YouTube video (reels/fullstory.py)
        data.setdefault("full_stories", []).append({**s, "status": "pending", "attempts": 0})
        data["series"] = None
    _save(data)
    return done


def pending_full_stories(max_attempts: int = 4) -> list[dict]:
    return [f for f in load().get("full_stories", [])
            if f.get("status") == "pending" and f.get("attempts", 0) < max_attempts]


def update_full_story(title: str, fields: dict) -> None:
    data = load()
    for f in data.get("full_stories", []):
        if f["plan"]["title"] == title:
            f.update(fields)
    _save(data)


def finished_series() -> list[str]:
    return load().get("finished_series", [])


def slot_done(slot: str) -> bool:
    return any(p.get("slot") == slot for p in load()["posts"])


def record(title: str, video: str, media_id: str | None, slot: str | None = None) -> None:
    data = load()
    entry = {
        "title": title,
        "video": video,
        "media_id": media_id,
        "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    if slot:
        entry["slot"] = slot
    data["posts"].append(entry)
    _save(data)


def update_last(fields: dict) -> None:
    """Adds e.g. youtube_id / facebook_id to the most recent post."""
    data = load()
    if data["posts"]:
        data["posts"][-1].update(fields)
        _save(data)


def youtube_stories() -> dict:
    """YouTube-only stories already uploaded: {queue folder name: {youtube_id, posted_at}}."""
    return load().get("youtube_stories") or {}


def note_youtube_story(name: str, fields: dict) -> None:
    data = load()
    data["youtube_stories"][name].update(fields)
    _save(data)


def record_youtube_story(name: str, youtube_id: str) -> None:
    data = load()
    data.setdefault("youtube_stories", {})[name] = {
        "youtube_id": youtube_id, "posted_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    _save(data)
