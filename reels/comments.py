"""Replies to new comments on recent Reels with short, friendly Telugu replies (Gemini free tier).

Instagram here; Facebook and YouTube go through the same steps with the classes in comment_sites.py.

Run:  python -m reels.comments            (posts replies)
      python -m reels.comments --dry-run  (only prints what it would reply)
      python -m reels.comments --check    (shows the token's permissions and one Reel's comments)

Safety rules:
  * only top-level comments on our own Reels from the last few days, never our own comments;
  * never replies twice: a comment we already answered (by this bot or by hand) is skipped, and
    every handled comment id is remembered in state/comments.json;
  * Gemini decides reply/skip; spam, links, negative or abusive comments, and questions that need
    Vishnu (collabs, money, personal, stock tips) are skipped and listed in the log for him;
  * at most `comment_max_replies_per_run` replies per run, with a short pause between them.
"""
import argparse
import json
import random
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

from . import gemini
from .config import ROOT, env, load_config

STATE_FILE = ROOT / "state" / "comments.json"

SYSTEM = """You manage comments for @vishnus_talks, a Telugu Instagram page (faceless Reels: Telugu devotional
stories, stock market updates, Chinni family fun and 90s nostalgia, "did you know" facts, and a nightly
Tenali Ramakrishna story series in parts). For each comment decide "reply" or "skip".

Reply (action "reply") to: praise, thanks, emojis, "nice", "super", "jai sri ram", "om namah shivaya",
friendly remarks, simple questions you can answer safely (e.g. "next part eppudu?" -> say it is coming soon
and to follow the page, NEVER promise a day or time), people tagging friends,
nostalgic or sad comments about old days, family or grandparents.
ALWAYS reply when a viewer says the old days or bonds were better, or that today's generation has changed or doesn't
respect parents or elders. That is the most common comment on our family Reels: it agrees with the Reel, and it is NOT
judgmental, negative or an argument. Reply about the warmth of those days and keeping the bonds alive; don't repeat the blame.

Skip (action "skip") when the comment is: spam, promotion, links, "check my page", follow-for-follow,
bots, crypto/earning offers; rude or negative towards the page, the Reel or a person, abusive, hateful, sexual, political or religious arguments;
complaints or corrections about mistakes; questions needing the page owner (collaboration, paid promotion,
business, money, personal details, requests for the video/music source); any question asking which
stock/share to buy or sell, targets, or tips (never give financial advice); anything you are unsure about.

Reply style:
  * Telugu script only (no English words, except names), warm and natural, like a friendly creator. 1 short sentence (max ~15 words) + 0-2 emojis.
  * Match the comment and the Reel: devotional -> bhakti tone (e.g. "ఓం నమః శివాయ 🙏"), story -> invite
    them to the next part, family/nostalgia -> playful, market -> polite thanks (no opinions on stocks).
  * Correct Telugu spelling: read every reply again letter by letter before returning it (తీపి not తిపి, మర్చిపోలేం not
    మచిపోలేం). Use simple everyday words you are sure how to spell.
  * Every reply must be different; never reuse the same sentence across comments; don't start every reply
    with "ధన్యవాదాలు". Use the commenter's name only rarely. No hashtags, no links, no @mentions.
  * Don't ask them to "follow" in every reply; at most a few replies may invite them to follow or share.
"""

SCHEMA = {
    "type": "object",
    "properties": {
        "items": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "id": {"type": "string"},
                    "action": {"type": "string", "enum": ["reply", "skip"]},
                    "reason": {"type": "string"},
                    "reply": {"type": "string"},
                },
                "required": ["id", "action", "reason"],
            },
        }
    },
    "required": ["items"],
}

LINK = re.compile(r"(https?://|www\.|\.com\b|\.in\b|t\.me/|wa\.me/|bit\.ly)", re.I)


# ---------------------------------------------------------------- state

def load_state() -> dict:
    if STATE_FILE.exists():
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    return {"handled": {}}


def save_state(state: dict, keep_days: int = 30) -> None:
    cutoff = (datetime.now(timezone.utc) - timedelta(days=keep_days)).isoformat()
    for k in [k for k, v in state["handled"].items() if v.get("at", "") < cutoff]:
        del state["handled"][k]  # in place: callers keep a reference to this dict
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, indent=1, ensure_ascii=False), encoding="utf-8")


# ---------------------------------------------------------------- Graph API

class Graph:
    site = "Instagram"

    def __init__(self, cfg: dict):
        self.base = f"{env('IG_GRAPH_HOST', required=False) or 'https://graph.facebook.com'}/{cfg.get('graph_api_version', 'v27.0')}"
        self.token = env("IG_ACCESS_TOKEN")
        self.user_id = env("IG_USER_ID")

    def _call(self, method: str, path: str, **params) -> dict:
        params["access_token"] = self.token
        for attempt in range(3):
            r = requests.request(method, f"{self.base}/{path}", timeout=30,
                                 **({"params": params} if method == "GET" else {"data": params}))
            try:
                data = r.json()
            except ValueError:
                data = {"error": {"message": r.text[:200]}}
            if r.status_code >= 500 and attempt < 2:
                time.sleep(5 * (attempt + 1))
                continue
            if r.status_code >= 400 or "error" in data:
                err = data.get("error", data)
                raise PermissionError(f"{self.site} API {r.status_code}: {err}") if r.status_code in (400, 403) and \
                    err.get("code") in (10, 200, 3) else RuntimeError(f"{self.site} API {r.status_code}: {err}")
            return data
        raise RuntimeError(f"{self.site} API kept failing")

    def get(self, path: str, **params) -> dict:
        return self._call("GET", path, **params)

    def post(self, path: str, **params) -> dict:
        return self._call("POST", path, **params)

    def can_reply(self) -> bool:
        try:
            perms = {p["permission"] for p in self.get("me/permissions")["data"] if p.get("status") == "granted"}
        except Exception:  # e.g. a Page or system-user token: just try
            return True
        return bool(perms & {"instagram_manage_comments", "instagram_business_manage_comments"})

    def username(self) -> str:
        return self.get(self.user_id, fields="username")["username"]

    def recent_media(self, days: int, limit: int = 25) -> list[dict]:
        data = self.get(f"{self.user_id}/media", limit=limit,
                        fields="id,caption,timestamp,permalink,media_product_type,comments_count")["data"]
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        return [m for m in data if _ts(m["timestamp"]) >= cutoff]

    def comments(self, media_id: str) -> list[dict]:
        out, params = [], {"fields": "id,text,username,timestamp,replies{username}", "limit": 50}
        path = f"{media_id}/comments"
        while path and len(out) < 300:
            page = self.get(path, **params)
            out += page.get("data", [])
            nxt = page.get("paging", {}).get("next")
            if not nxt:
                break
            after = page["paging"].get("cursors", {}).get("after")
            if not after:
                break
            params["after"] = after
        return out

    def reply(self, comment_id: str, message: str) -> str:
        return self.post(f"{comment_id}/replies", message=message)["id"]


def _ts(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%S%z")


# ---------------------------------------------------------------- deciding

def decide(cfg: dict, batch: list[dict], site: str = "Instagram") -> dict[str, dict]:
    """batch items: {id, text, username, reel}. Returns id -> {action, reason, reply}."""
    where = "" if site == "Instagram" else (
        f"These comments are on the same creator's {site} {'channel' if site == 'YouTube' else 'Page'}; "
        f"never mention Instagram{', and say subscribe instead of follow' if site == 'YouTube' else ''}.\n")
    prompt = (where + "Comments to handle (JSON). `reel` is the caption of the Reel the comment is on.\n"
              + json.dumps(batch, ensure_ascii=False, indent=1)
              + "\nReturn one item per comment id, in the same order.")
    models = cfg.get("comment_models") or ["gemini-3.5-flash-lite", cfg.get("gemini_model", "gemini-3.8-flash")]
    last = None
    for model in models:
        try:
            items = gemini.ask_json(model, SYSTEM, prompt, SCHEMA)["items"]
            return {str(i["id"]): i for i in items}
        except Exception as e:  # try the next model
            last = e
            print(f"WARNING: {model} failed: {e}")
    raise RuntimeError(f"No Gemini model could handle the comments: {last}")


def clean_reply(text: str) -> str:
    text = re.sub(r"[#@]\S+", "", text or "")
    text = re.sub(r"\S*(https?://|www\.|t\.me/|wa\.me/|bit\.ly)\S*", "", text)
    return re.sub(r"\s+", " ", text).strip().strip('"')[:200]


# ---------------------------------------------------------------- main

def run_all(dry_run: bool = False) -> None:
    """Instagram first, then the other sites. A problem on one site never stops the others."""
    from .comment_sites import SITES
    cfg, failed = load_config(), None
    try:
        run(dry_run)
    except Exception as e:  # raised again at the end, so the workflow still shows it
        failed = e
    for name, site in SITES.items():
        if not (cfg.get("comment_replies", True) and cfg.get(f"comment_replies_{name}", False)):
            continue
        print(f"\n--- {site.site} ---")
        try:
            g = site(cfg)
            if missing := g.missing():
                print(f"Off until the {site.site} sign-in has: {', '.join(sorted(missing))} ({site.fix}).")
                continue
            run(dry_run, g, cfg.get(f"comment_max_replies_{name}"))
        except Exception as e:
            print(f"WARNING: {site.site} replies failed: {e}")
            failed = failed or e
    if failed:
        raise failed


def run(dry_run: bool = False, g=None, cap: int | None = None) -> None:
    cfg = load_config()
    if not cfg.get("comment_replies", True) and not dry_run:
        print("comment_replies is off in config.yaml; nothing to do.")
        return
    instagram = g is None
    g = g or Graph(cfg)
    if instagram and not dry_run and not g.can_reply():
        print("The Instagram token can't reply to comments yet (instagram_manage_comments missing). "
              "Run scripts/instagram_token.py on the PC to add it. Nothing done.")
        return
    me = g.username().lower()
    state = load_state()
    handled = state["handled"]
    now = datetime.now(timezone.utc)
    max_age = timedelta(hours=cfg.get("comment_max_age_hours", 48))

    todo, already = [], 0
    for m in g.recent_media(cfg.get("comment_media_days", 7)):
        if not m.get("comments_count"):
            continue
        caption = (m.get("caption") or "")[:300]
        for c in g.comments(m["id"]):
            cid = c["id"]
            if cid in handled:
                continue
            who = (c.get("username") or "").lower()
            replied_by_us = any((r.get("username") or "").lower() == me for r in c.get("replies", {}).get("data", []))
            if who == me or replied_by_us:
                handled[cid] = {"at": now.isoformat(), "action": "own" if who == me else "already-replied"}
                already += 1
                continue
            if now - _ts(c["timestamp"]) > max_age:
                continue
            link = c.get("permalink") or m.get("permalink")
            text = (c.get("text") or "").strip()
            if not text or LINK.search(text):
                handled[cid] = {"at": now.isoformat(), "action": "skip", "reason": "empty or link", "text": text[:200],
                                "user": c.get("username"), "permalink": link}
                continue
            todo.append({"id": cid, "text": text[:500], "username": c.get("username"), "reel": c.get("caption") or caption,
                         "_permalink": link, "_ts": c["timestamp"]})

    todo.sort(key=lambda c: c["_ts"])  # oldest first: nobody waits more than one run
    cap = cap or cfg.get("comment_max_replies_per_run", 12)
    print(f"@{me}: {len(todo)} new comment(s) to look at, {already} already answered.")
    if not todo:
        save_state(state)
        return

    decisions = {}
    for i in range(0, len(todo), 20):
        batch = todo[i:i + 20]
        try:
            decisions.update(decide(cfg, [{k: v for k, v in c.items() if not k.startswith("_")} for c in batch], g.site))
        except RuntimeError as e:  # free-tier quota or overload: these comments wait for the next run
            print(f"WARNING: {e}")
            break

    sent, used = 0, set()
    for c in todo:
        d = decisions.get(c["id"])
        if not d:
            continue  # model left it out; look again next run
        reply = clean_reply(d.get("reply", ""))
        if d["action"] == "reply" and (not reply or reply in used):
            d = {**d, "action": "skip", "reason": "empty or repeated reply"}
        if d["action"] == "skip":
            print(f"SKIP  @{c['username']}: {c['text'][:120]!r}  ({d.get('reason')})  {c['_permalink']}")
            handled[c["id"]] = {"at": now.isoformat(), "action": "skip", "reason": d.get("reason"),
                                "text": c["text"][:200], "user": c["username"], "permalink": c["_permalink"]}
            continue
        if sent >= cap:
            print(f"Reply cap ({cap}) reached; the rest wait for the next run.")
            break
        print(f"REPLY @{c['username']}: {c['text'][:120]!r}\n   -> {reply}")
        if dry_run:
            sent += 1
            used.add(reply)
            continue
        try:
            rid = g.reply(c["id"], reply)
        except PermissionError:
            save_state(state)
            raise
        except RuntimeError as e:
            print(f"WARNING: reply failed: {e}")
            continue
        handled[c["id"]] = {"at": now.isoformat(), "action": "replied", "reply": reply, "reply_id": rid}
        used.add(reply)
        sent += 1
        save_state(state)
        time.sleep(random.uniform(*cfg.get("comment_pause_seconds", [6, 15])))

    if not dry_run:
        save_state(state)
    print(f"Done: {sent} {'would be ' if dry_run else ''}replied.")


SAMPLES = [
    ("Super story anna 👌👌", "Tenali Ramakrishna: The Midnight Heist Part 1"),
    ("next part eppudu?", "Tenali Ramakrishna: The Midnight Heist Part 1"),
    ("🙏🙏🙏", "Ayyappa swamy 18 steps devotional"),
    ("which share to buy tomorrow anna", "Market today: Nifty, Sensex"),
    ("Follow me for follow back 🔥 earn 5000 daily DM", "Did you know facts"),
    ("worst video waste of time", "Chinni family fun"),
    ("మా చిన్నప్పుడు కూడా అంతే 😂", "90s nostalgia cassette"),
    ("అవును ఇలాంటి బంధాలు 15 సంవత్సరాల క్రితం ఉండేవి, ఇప్పుడు జెనరేషన్ తల్లి తండ్రులకే గౌరవం ఇవ్వట్లేదు", "అమ్మమ్మ ఇచ్చిన నోటు"),
    ("collab chestara bro?", "Did you know facts"),
]


def selftest() -> None:
    """Runs sample comments through Gemini (nothing is posted)."""
    cfg = load_config()
    batch = [{"id": str(i), "text": t, "username": f"user{i}", "reel": r} for i, (t, r) in enumerate(SAMPLES)]
    decisions = decide(cfg, batch)
    for c in batch:
        d = decisions.get(c["id"], {})
        print(f"{d.get('action', '?').upper():5} {c['text']!r} -> {clean_reply(d.get('reply', '')) or '-'}  ({d.get('reason')})")


def check() -> None:
    cfg = load_config()
    g = Graph(cfg)
    try:
        perms = g.get("me/permissions")["data"]
        print("Token permissions:", ", ".join(p["permission"] for p in perms if p.get("status") == "granted"))
        has = {p["permission"] for p in perms if p.get("status") == "granted"}
        ok = bool(has & {"instagram_manage_comments", "instagram_business_manage_comments"})
        print("Comment permission:", "YES" if ok else "MISSING (add instagram_manage_comments)")
    except Exception as e:
        print(f"Could not list permissions: {e}")
    print("Account:", g.username())
    media = g.recent_media(7)
    print(f"{len(media)} post(s) in the last 7 days")
    for m in media[:3]:
        try:
            cs = g.comments(m["id"])
            print(f"  {m['timestamp']} comments_count={m.get('comments_count')} readable={len(cs)} {m.get('permalink')}")
        except Exception as e:
            print(f"  {m['timestamp']} cannot read comments: {e}")
    from .comment_sites import SITES
    for site in SITES.values():
        try:
            s = site(cfg)
            print(f"{site.site}: missing {', '.join(sorted(s.missing())) or 'nothing, ready to reply'}")
        except Exception as e:
            print(f"{site.site}: check failed: {e}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    try:
        selftest() if a.selftest else check() if a.check else run_all(dry_run=a.dry_run)
    except PermissionError as e:
        print(f"PERMISSION MISSING: {e}\nThe Instagram token needs the instagram_manage_comments permission.")
        sys.exit(2)
