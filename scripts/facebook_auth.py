"""One-time Facebook Page sign-in for the auto-poster. Run on your PC (PowerShell):

    .\\.venv\\Scripts\\python.exe scripts\\facebook_auth.py

It asks for a long-lived Facebook user token (typed input is hidden), finds the Page linked to
your Instagram account, and saves FB_PAGE_ID + FB_PAGE_TOKEN as GitHub secrets with `gh`.
A Page token made from a long-lived user token does not expire. Nothing secret is printed.

How to get the user token (2 minutes):
 1. developers.facebook.com/tools/explorer -> pick your app -> "User or Page": Get User Access Token
 2. Add permissions: pages_show_list, pages_read_engagement, pages_manage_posts,
    pages_read_user_content, pages_manage_engagement -> Generate Access Token
 3. Click the (i) next to the token -> "Open in Access Token Tool" -> "Extend Access Token" -> copy it
"""
import getpass
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import requests
from dotenv import load_dotenv

REPO = "svishnu0494-pixel/instagram-reels"
GRAPH = "https://graph.facebook.com/v27.0"
NEED = {"pages_show_list", "pages_read_engagement", "pages_manage_posts",
        "pages_read_user_content", "pages_manage_engagement"}  # the last two: read and answer comments


def get(path: str, **params) -> dict:
    data = requests.get(f"{GRAPH}/{path}", params=params, timeout=30).json()
    if "error" in data:
        sys.exit(f"Facebook said: {data['error'].get('message')}")
    return data


def clipboard() -> str:
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"],
                             capture_output=True, text=True, timeout=20)
        return out.stdout or ""
    except Exception:  # noqa: BLE001
        return ""


def clean(text: str) -> str:
    """Keeps only token characters (drops spaces, line breaks, quotes, 'access_token=')."""
    text = text.strip().strip('"').strip("'")
    if "access_token=" in text:
        text = text.split("access_token=", 1)[1]
    return re.sub(r"[^A-Za-z0-9_-]", "", text)


def read_token() -> str:
    # getpass hides anything pasted here, so the token never shows on screen
    typed = clean(getpass.getpass("Copy the extended token (copy button on the Facebook page), then press Enter here "
                                  "(if you paste it here instead, it stays hidden): "))
    token = typed if typed.startswith("EAA") else clean(clipboard())
    if not token.startswith("EAA") or len(token) < 100:
        sys.exit(f"That doesn't look like a Facebook token ({len(token)} characters; it should start with EAA "
                 "and be ~200 long). Copy it again with the copy button next to the token and retry.")
    print(f"Read a token of {len(token)} characters.")
    return token


def find_gh() -> str:
    """gh on PATH, or the unzipped copy in Downloads\\bin."""
    gh = shutil.which("gh")
    if not gh:
        for c in [Path.home() / "Downloads" / "bin" / "gh.exe", *Path.home().glob("Downloads/gh*/bin/gh.exe")]:
            if c.exists():
                return str(c)
        sys.exit("GitHub CLI isn't installed: install it from https://cli.github.com, run `gh auth login`, then run this again.")
    return gh


def main() -> None:
    load_dotenv()
    token = read_token()
    info = get("oauth/access_token_info", access_token=token)
    if 0 < int(info.get("expires_in") or 0) < 2 * 86400:
        sys.exit("This token is short-lived (expires within 2 days). Extend it first (step 3 in the help) "
                 "so the Page token never expires.")
    perms = {p["permission"] for p in get("me/permissions", access_token=token)["data"] if p["status"] == "granted"}
    if NEED - perms:
        sys.exit(f"The token is missing: {', '.join(sorted(NEED - perms))}. Add them in Graph API Explorer and retry.")
    pages = get("me/accounts", access_token=token, fields="id,name,access_token,instagram_business_account")["data"]
    ig_id = os.environ.get("IG_USER_ID", "")
    page = next((p for p in pages if (p.get("instagram_business_account") or {}).get("id") == ig_id), None)
    if not page:
        if len(pages) != 1:
            for i, p in enumerate(pages, 1):
                print(f"  {i}. {p['name']}")
            page = pages[int(input("Which Page number? ")) - 1]
        else:
            page = pages[0]
    print(f"Using Facebook Page: {page['name']}")
    gh = find_gh()
    for name, value in {"FB_PAGE_ID": page["id"], "FB_PAGE_TOKEN": page["access_token"]}.items():
        subprocess.run([gh, "secret", "set", name, "--repo", REPO], input=value.encode(), check=True)
        print(f"Saved GitHub secret {name}")
    print("All set. The next Reel will also go to your Facebook Page.")


if __name__ == "__main__":
    main()
