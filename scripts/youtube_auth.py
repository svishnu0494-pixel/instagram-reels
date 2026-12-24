"""One-time YouTube sign-in for the auto-poster. Run on your PC (PowerShell):

    .\\.venv\\Scripts\\python.exe scripts\\youtube_auth.py "C:\\path\\to\\client_secret_XXXX.json"

It opens your browser, you pick the Google account that owns the YouTube channel and click
Allow, and it saves YT_CLIENT_ID, YT_CLIENT_SECRET and YT_REFRESH_TOKEN straight into the
GitHub repo's secrets with the `gh` command. Nothing secret is printed on screen.
If `gh` isn't installed, the three values are written to .env (git-ignored) instead.
"""
import http.server
import json
import secrets
import shutil
import subprocess
import sys
import threading
import urllib.parse
import webbrowser
from pathlib import Path

import requests

REPO = "svishnu0494-pixel/instagram-reels"
SCOPE = "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly https://www.googleapis.com/auth/youtube.force-ssl"  # force-ssl: edit titles of posted videos


def main() -> None:
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    info = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    info = info.get("installed") or info.get("web") or info
    client_id, client_secret = info["client_id"], info["client_secret"]

    result: dict = {}
    state = secrets.token_urlsafe(16)

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if q.get("state", [""])[0] == state:
                result.update({k: v[0] for k, v in q.items()})
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            ok = "code" in result
            self.wfile.write(("<h2>Done. You can close this tab.</h2>" if ok
                              else "<h2>Sign-in did not finish. Run the script again.</h2>").encode())

        def log_message(self, *a):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    redirect = f"http://127.0.0.1:{server.server_port}"
    url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
        "client_id": client_id, "redirect_uri": redirect, "response_type": "code", "scope": SCOPE,
        "access_type": "offline", "prompt": "consent", "state": state})
    print("Opening your browser. Choose the Google account that owns your YouTube channel, then Allow.")
    print("(If Google says the app isn't verified: click Advanced, then Go to ... (unsafe). It is your own app.)")
    t = threading.Thread(target=server.handle_request)
    t.start()
    webbrowser.open(url)
    t.join(timeout=600)
    server.server_close()
    if "code" not in result:
        sys.exit(f"No sign-in received ({result.get('error', 'timed out')}).")

    tok = requests.post("https://oauth2.googleapis.com/token", timeout=30, data={
        "code": result["code"], "client_id": client_id, "client_secret": client_secret,
        "redirect_uri": redirect, "grant_type": "authorization_code"}).json()
    if "refresh_token" not in tok:
        sys.exit(f"Google did not return a refresh token: {tok.get('error')} {tok.get('error_description', '')}")

    ch = requests.get("https://www.googleapis.com/youtube/v3/channels", timeout=30,
                      params={"part": "snippet", "mine": "true"},
                      headers={"Authorization": f"Bearer {tok['access_token']}"}).json()
    items = ch.get("items") or []
    if not items:
        print("WARNING: this Google account has no YouTube channel yet. Create one at youtube.com first, "
              "then run this again.")
    else:
        print(f"Signed in to YouTube channel: {items[0]['snippet']['title']}")

    values = {"YT_CLIENT_ID": client_id, "YT_CLIENT_SECRET": client_secret, "YT_REFRESH_TOKEN": tok["refresh_token"]}
    gh = shutil.which("gh")
    if gh:
        for name, value in values.items():
            subprocess.run([gh, "secret", "set", name, "--repo", REPO], input=value.encode(), check=True)
            print(f"Saved GitHub secret {name}")
        print("All set. The next Reel will also go to YouTube.")
    else:
        env = Path(__file__).resolve().parent.parent / ".env"
        with env.open("a", encoding="utf-8") as f:
            for name, value in values.items():
                f.write(f"\n{name}={value}")
        print(f"`gh` isn't installed, so the values were added to {env}.")
        print("Install GitHub CLI from https://cli.github.com, run `gh auth login`, then run this script again.")


if __name__ == "__main__":
    main()
