"""Replaces the Instagram token (GitHub secret IG_ACCESS_TOKEN) with a new one. Run on your PC (PowerShell):

    .\\.venv\\Scripts\\python.exe scripts\\instagram_token.py

It reads a long-lived Facebook user token (from the clipboard, or pasted hidden), checks it has every
permission the auto-poster and comment replies need and that it reaches your Instagram account, then
saves it as the GitHub secret IG_ACCESS_TOKEN with `gh`. Nothing secret is printed.

How to get the token (3 minutes):
 1. developers.facebook.com/tools/explorer -> pick your app -> "User or Page": Get User Access Token
 2. Permissions: instagram_basic, instagram_content_publish, instagram_manage_comments,
    instagram_manage_insights, pages_show_list, pages_read_engagement, pages_manage_posts,
    business_management -> Generate Access Token (allow everything in the pop-up)
 3. Click the (i) next to the token -> "Open in Access Token Tool" -> "Extend Access Token" -> copy it
"""
import os
import subprocess
import sys
from pathlib import Path

from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parent))
from facebook_auth import REPO, find_gh, get, read_token  # noqa: E402

NEED = {"instagram_basic", "instagram_content_publish", "instagram_manage_comments",
        "pages_show_list", "pages_read_engagement", "business_management"}
NICE = {"instagram_manage_insights", "pages_manage_posts"}


def main() -> None:
    load_dotenv()
    token = read_token()
    info = get("oauth/access_token_info", access_token=token)
    if 0 < int(info.get("expires_in") or 0) < 2 * 86400:
        sys.exit("This token is short-lived (expires within 2 days). Do step 3 (Extend Access Token) and retry.")
    perms = {p["permission"] for p in get("me/permissions", access_token=token)["data"] if p["status"] == "granted"}
    if NEED - perms:
        sys.exit(f"The token is missing: {', '.join(sorted(NEED - perms))}. Tick them in Graph API Explorer, "
                 "generate and extend again, then retry. Nothing was changed.")
    if NICE - perms:
        print(f"(Optional permissions not added: {', '.join(sorted(NICE - perms))}; that's OK.)")
    ig_id = os.environ.get("IG_USER_ID", "").strip()
    if not ig_id:
        pages = get("me/accounts", access_token=token, fields="instagram_business_account")["data"]
        ig_id = next((p["instagram_business_account"]["id"] for p in pages if p.get("instagram_business_account")), "")
    if not ig_id:
        sys.exit("Couldn't find your Instagram account through this token. Nothing was changed.")
    user = get(ig_id, access_token=token, fields="username")
    print(f"Token works for Instagram @{user['username']}.")
    days = int(info.get("expires_in") or 0) // 86400
    subprocess.run([find_gh(), "secret", "set", "IG_ACCESS_TOKEN", "--repo", REPO], input=token.encode(), check=True)
    print("Saved GitHub secret IG_ACCESS_TOKEN." + (f" It lasts about {days} days." if days else ""))
    print("All set. Comment replies start on the next run (within 30 minutes).")


if __name__ == "__main__":
    main()
