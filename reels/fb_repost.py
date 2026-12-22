"""Posts the older Reels waiting in fb_reposts/ to the Facebook Page only, one per evening.

Auto-posted Reels from before 22 Dec 2026 5 PM came from an unpublished Meta app, so only the app's own
people can see them. These are re-cut versions of the best ones (stronger opening, send-to-someone ending).

    python -m reels.fb_repost            posts the next one if it is evening and none went out today
    python -m reels.fb_repost --dry-run  shows what would be posted
    python -m reels.fb_repost --now      ignores the time window (still at most one a day)

state/fb_reposts.json remembers what was posted. An empty queue means nothing to do.
"""
import argparse
import json
from datetime import datetime, timedelta, timezone

from .config import ROOT, load_config
from .facebook import FacebookPublisher
from .render import duration

QUEUE = ROOT / "fb_reposts"
STATE_FILE = ROOT / "state" / "fb_reposts.json"
IST = timezone(timedelta(hours=5, minutes=30))
WINDOW = (21, 24)  # 9 PM to midnight IST: after the 8 PM story Reel, however late GitHub starts the run


def load_state() -> dict:
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {"posted": {}}


def next_folder(state: dict):
    for d in sorted(p for p in QUEUE.glob("*") if p.is_dir()):
        if d.name not in state["posted"] and (d / "reel.mp4").exists() and (d / "caption.txt").exists():
            return d
    return None


def why_not(state: dict, now: datetime, any_time: bool) -> str | None:
    if any(p["at"][:10] == now.date().isoformat() for p in state["posted"].values()):
        return "one was already posted today"
    if not any_time and not WINDOW[0] <= now.hour < WINDOW[1]:
        return f"it is {now:%H:%M} IST, outside {WINDOW[0]}:00-{WINDOW[1]}:00"
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--now", action="store_true")
    args = ap.parse_args()
    state, now = load_state(), datetime.now(IST)
    folder = next_folder(state)
    if not folder:
        print("Nothing left to repost.")
        return
    reel, caption = folder / "reel.mp4", (folder / "caption.txt").read_text(encoding="utf-8").strip()
    print(f"Next: {folder.name} ({duration(reel):.1f} s)\n{caption}\n")
    reason = why_not(state, now, args.now)
    if reason or args.dry_run:
        print(f"Not posting: {reason or 'dry run'}.")
        return
    video_id = FacebookPublisher(load_config()).publish(reel, caption, duration(reel))
    state["posted"][folder.name] = {"facebook_id": video_id, "at": now.isoformat(timespec="seconds")}
    STATE_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Facebook: posted https://www.facebook.com/reel/{video_id}")


if __name__ == "__main__":
    main()
