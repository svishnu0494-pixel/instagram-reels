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


def save_series_scripts(scripts: dict) -> None:
    data = load()
    if data.get("series"):
        data["series"]["scripts"] = scripts
        _save(data)


def advance_series() -> None:
    data = load()
    s = data.get("series")
    if not s:
        return
    s["next_part"] += 1
    if s["next_part"] > len(s["plan"]["parts"]):
        data.setdefault("finished_series", []).append(s["plan"]["title"])
        data["series"] = None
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
