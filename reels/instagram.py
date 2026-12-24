"""Publishes a Reel through the official Instagram Graph API (content publishing).

Uses the resumable upload flow, so the video does not need to be hosted on a public URL.
Requirements: an Instagram Business or Creator account linked to a Facebook Page, and a
token with instagram_basic + instagram_content_publish (+ pages_show_list, pages_read_engagement).
"""
import time
from pathlib import Path

import requests

from .config import env


class InstagramPublisher:
    def __init__(self, cfg: dict):
        self.version = cfg.get("graph_api_version", "v27.0")
        self.host = env("IG_GRAPH_HOST", required=False) or "https://graph.facebook.com"
        self.user_id = env("IG_USER_ID")
        self.token = env("IG_ACCESS_TOKEN")
        self.share_to_feed = cfg.get("share_to_feed", True)
        self.cfg = cfg
        self.thumb_offset = cfg.get("cover_thumb_offset_ms")  # cover frame (where the title card is shown)
        self.cover_url = None

    def _url(self, path: str) -> str:
        return f"{self.host}/{self.version}/{path}"

    @staticmethod
    def _check(r: requests.Response) -> dict:
        try:
            data = r.json()
        except ValueError:
            r.raise_for_status()
            raise
        if r.status_code >= 400 or "error" in data:
            raise RuntimeError(f"Instagram API error {r.status_code}: {data.get('error', data)}")
        return data

    def quota(self) -> dict:
        r = requests.get(self._url(f"{self.user_id}/content_publishing_limit"),
                         params={"fields": "quota_usage,config", "access_token": self.token}, timeout=30)
        return self._check(r)

    def whoami(self) -> dict:
        r = requests.get(self._url(self.user_id),
                         params={"fields": "id,username,name,media_count", "access_token": self.token},
                         timeout=30)
        return self._check(r)

    def publish_reel(self, video: Path, caption: str, timeout_s: int = 900, attempts: int = 3) -> str:
        """Uploads and publishes; on an upload/processing failure starts over with a fresh container
        (Instagram's upload service sometimes fails a request that works a minute later)."""
        from .links import limit_hashtags, with_links
        caption = limit_hashtags(caption, self.cfg.get("hashtag_count"))
        caption = with_links(caption, self.cfg, "instagram")  # YouTube / Facebook names
        self.cover_url = _cover_url(video)
        for attempt in range(1, attempts + 1):
            try:
                return self._publish_once(video, caption, timeout_s)
            except (RuntimeError, requests.RequestException) as e:
                if "media_publish" in str(e):
                    raise
                self.cover_url = None  # in case the cover was the problem: try again with a frame of the video
                if attempt == attempts:
                    # 18 Dec: rupload kept refusing a fine video (ProcessingFailedError x7) while letting
                    # Instagram fetch the same file from a public URL worked first time.
                    url = _public_url(video)
                    if not url:
                        raise
                    print(f"Upload failed {attempts}x; asking Instagram to fetch {url} instead")
                    return self._publish_from_url(url, caption, timeout_s)
                print(f"Upload attempt {attempt} failed ({e}); retrying in {30 * attempt}s with a new upload...")
                time.sleep(30 * attempt)
        raise AssertionError("unreachable")

    def _cover(self) -> dict:
        if self.cover_url:
            return {"cover_url": self.cover_url}
        return {"thumb_offset": str(self.thumb_offset)} if self.thumb_offset is not None else {}

    def _publish_from_url(self, url: str, caption: str, timeout_s: int) -> str:
        r = requests.post(self._url(f"{self.user_id}/media"), timeout=60, data={
            "media_type": "REELS",
            "video_url": url,
            "caption": caption,
            "share_to_feed": "true" if self.share_to_feed else "false",
            "access_token": self.token,
            **self._cover(),
        })
        return self._wait_and_publish(self._check(r)["id"], timeout_s)

    def _publish_once(self, video: Path, caption: str, timeout_s: int) -> str:
        # 1) create a resumable Reel container
        r = requests.post(self._url(f"{self.user_id}/media"), timeout=60, data={
            "media_type": "REELS",
            "upload_type": "resumable",
            "caption": caption,
            "share_to_feed": "true" if self.share_to_feed else "false",
            "access_token": self.token,
            **self._cover(),
        })
        container = self._check(r)
        container_id = container["id"]
        upload_uri = container.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{self.version}/{container_id}"

        # 2) upload the file bytes
        data = video.read_bytes()
        print(f"Uploading {len(data) / 1e6:.1f} MB")
        r = requests.post(upload_uri, data=data, timeout=600, headers={
            "Authorization": f"OAuth {self.token}",
            "offset": "0",
            "file_size": str(len(data)),
            "Content-Type": "application/octet-stream",
        })
        print(f"Upload response {r.status_code}: {r.text[:300]}")
        self._check(r)

        return self._wait_and_publish(container_id, timeout_s)

    def _wait_and_publish(self, container_id: str, timeout_s: int) -> str:
        # 3) wait for Instagram to process the video
        deadline = time.time() + timeout_s
        while True:
            r = requests.get(self._url(container_id), timeout=30,
                             params={"fields": "status_code,status", "access_token": self.token})
            status = self._check(r)
            code = status.get("status_code")
            if code == "FINISHED":
                break
            if code in {"ERROR", "EXPIRED"}:
                raise RuntimeError(f"Instagram could not process the video: {status}")
            if time.time() > deadline:
                raise TimeoutError(f"Video still processing after {timeout_s}s: {status}")
            time.sleep(10)

        # 4) publish
        r = requests.post(self._url(f"{self.user_id}/media_publish"), timeout=60,
                          data={"creation_id": container_id, "access_token": self.token})
        try:
            return self._check(r)["id"]
        except RuntimeError as e:  # never retry a publish call: it might have gone through
            raise RuntimeError(f"media_publish failed: {e}") from e


def _cover_url(video: Path) -> str | None:
    """Queue Reels have a cover.jpg next to them, committed in this public repo. Instagram needs a public link to it."""
    import os
    import subprocess
    cover, root = video.with_name("cover.jpg").resolve(), Path(__file__).resolve().parent.parent
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not (os.environ.get("GITHUB_ACTIONS") and repo and cover.exists() and cover.is_relative_to(root)):
        return None
    try:
        rel = cover.relative_to(root).as_posix()
        sha = subprocess.run(["git", "-C", str(root), "log", "-1", "--format=%H", "--", rel],
                             check=True, capture_output=True, text=True).stdout.strip()
        url = f"https://raw.githubusercontent.com/{repo}/{sha}/{rel}"
        return url if sha and requests.head(url, timeout=20).ok else None
    except Exception as e:  # noqa: BLE001 - a cover is nice to have; the post matters more
        print(f"WARNING: no cover link, using a frame of the video: {e}")
        return None


def _public_url(video: Path) -> str | None:
    """On GitHub Actions only: pushes the video to the `ig-upload` branch (the repo is public) and
    returns its raw.githubusercontent.com address, pinned to the commit so no stale cache is served."""
    import os
    import subprocess
    import tempfile
    repo = os.environ.get("GITHUB_REPOSITORY")
    if not os.environ.get("GITHUB_ACTIONS") or not repo:
        return None
    try:
        root = Path(__file__).resolve().parent.parent
        # reuse the token actions/checkout saved in the repo's git config
        header = subprocess.run(["git", "-C", str(root), "config", "--get",
                                 "http.https://github.com/.extraheader"],
                                capture_output=True, text=True).stdout.strip()
        with tempfile.TemporaryDirectory() as tmp:
            def git(*args):
                return subprocess.run(["git", *(["-c", f"http.https://github.com/.extraheader={header}"]
                                                 if header else []), *args],
                                      cwd=tmp, check=True, capture_output=True, text=True).stdout.strip()
            (Path(tmp) / "reel.mp4").write_bytes(video.read_bytes())
            git("init", "-q")
            git("checkout", "-q", "-b", "ig-upload")
            git("add", "reel.mp4")
            git("-c", "user.name=reel-bot", "-c", "user.email=reel-bot@users.noreply.github.com",
                "commit", "-qm", "Reel for Instagram to fetch")
            git("push", "-q", "-f", f"https://github.com/{repo}", "ig-upload")
            sha = git("rev-parse", "HEAD")
        return f"https://raw.githubusercontent.com/{repo}/{sha}/reel.mp4"
    except Exception as e:  # noqa: BLE001
        print(f"WARNING: could not put the video online for the URL upload: {e}")
        return None
