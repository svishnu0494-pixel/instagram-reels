"""Posts one top-level comment (for example a correction) on our own Instagram Reel and its Facebook copy.

Run:  NOTICE_TEXT="..." python -m reels.notice --ig <media_id> [--fb <facebook_video_id>]
Neither API can pin a comment; pin it by hand in the app if wanted.
"""
from __future__ import annotations

import argparse
import os
import sys

import requests

from .comments import Graph
from .config import load_config
from .facebook import FacebookPublisher


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ig", default="")
    ap.add_argument("--fb", default="")
    a = ap.parse_args()
    text = (os.environ.get("NOTICE_TEXT") or "").strip()
    if not text:
        print("NOTICE_TEXT is empty; nothing to post.")
        return 1
    cfg = load_config()
    failed = 0
    if a.ig:
        try:
            cid = Graph(cfg).post(f"{a.ig.strip()}/comments", message=text)["id"]
            print(f"Instagram: comment {cid} posted on {a.ig}")
        except Exception as e:
            failed += 1
            print(f"Instagram: FAILED ({e})")
    if a.fb:
        try:
            fb = FacebookPublisher(cfg)
            r = requests.post(fb._url(f"{a.fb.strip()}/comments"), timeout=30,
                              data={"message": text, "access_token": fb.token})
            print(f"Facebook: comment {fb._check(r).get('id')} posted on {a.fb}")
        except Exception as e:
            failed += 1
            print(f"Facebook: FAILED ({e})")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
