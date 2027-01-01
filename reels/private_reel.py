"""A ready Reel kept out of this public repo until it posts (Vishnu filming himself).

It waits as the files of a DRAFT release, which only people with write access can open, with the tag
private-reel-YYYY-MM-DD-HH (the IST slot): reel.mp4, caption.txt and, if wanted, youtube_title.txt, cover.jpg,
no_ai_label (real footage, nothing realistic made by AI). It replaces the facts Short of that slot once."""
import os
from pathlib import Path

import requests

from .config import ROOT


def fetch(slot: str) -> Path | None:
    """None = nothing waits for this slot. An error is raised, so a later try can still post the right video."""
    repo, token = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_TOKEN")
    if not (repo and token):
        return None
    head = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    r = requests.get(f"https://api.github.com/repos/{repo}/releases", headers=head, params={"per_page": 100}, timeout=30)
    r.raise_for_status()
    tag = f"private-reel-{slot[:10]}-{slot[11:13]}"
    found = next((x for x in r.json() if x["draft"] and x["tag_name"] == tag), None)
    if not found:
        return None
    folder = ROOT / "output" / tag
    folder.mkdir(parents=True, exist_ok=True)
    for a in found["assets"]:
        f = requests.get(a["url"], headers={**head, "Accept": "application/octet-stream"}, timeout=300)
        f.raise_for_status()
        if len(f.content) != a["size"]:
            raise RuntimeError(f"{tag}: {a['name']} did not download completely")
        (folder / Path(a["name"]).name).write_bytes(f.content)
    if not ((folder / "reel.mp4").exists() and (folder / "caption.txt").exists()):
        raise RuntimeError(f"{tag} needs reel.mp4 and caption.txt")
    return folder
