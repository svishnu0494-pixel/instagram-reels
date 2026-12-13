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
        for attempt in range(1, attempts + 1):
            try:
                return self._publish_once(video, caption, timeout_s)
            except (RuntimeError, requests.RequestException) as e:
                if attempt == attempts or "media_publish" in str(e):
                    raise
                print(f"Upload attempt {attempt} failed ({e}); retrying in {30 * attempt}s with a new upload...")
                time.sleep(30 * attempt)
        raise AssertionError("unreachable")

    def try_upload_chunked(self, video: Path, caption: str, chunk: int = 4 * 1024 * 1024) -> str:
        r = requests.post(self._url(f"{self.user_id}/media"), timeout=60, data={
            "media_type": "REELS", "upload_type": "resumable", "caption": caption, "access_token": self.token})
        container = self._check(r)
        uri = container.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{self.version}/{container['id']}"
        data = video.read_bytes()
        out = []
        for off in range(0, len(data), chunk):
            r = requests.post(uri, data=data[off:off + chunk], timeout=600, headers={
                "Authorization": f"OAuth {self.token}", "offset": str(off), "file_size": str(len(data))})
            out.append(f"{off}:{r.status_code} {r.text[:120]}")
            if not r.ok:
                break
        return " | ".join(out)

    def try_upload(self, video: Path, caption: str) -> str:
        """Creates a container and uploads the bytes, never publishes. Returns the upload response text."""
        r = requests.post(self._url(f"{self.user_id}/media"), timeout=60, data={
            "media_type": "REELS", "upload_type": "resumable", "caption": caption,
            "share_to_feed": "true" if self.share_to_feed else "false", "access_token": self.token})
        container = self._check(r)
        uri = container.get("uri") or f"https://rupload.facebook.com/ig-api-upload/{self.version}/{container['id']}"
        data = video.read_bytes()
        r = requests.post(uri, data=data, timeout=600, headers={
            "Authorization": f"OAuth {self.token}", "offset": "0", "file_size": str(len(data))})
        return f"container uri={'returned' if container.get('uri') else 'default'} -> {r.status_code} {r.text[:200]}"

    def _publish_once(self, video: Path, caption: str, timeout_s: int) -> str:
        # 1) create a resumable Reel container
        r = requests.post(self._url(f"{self.user_id}/media"), timeout=60, data={
            "media_type": "REELS",
            "upload_type": "resumable",
            "caption": caption,
            "share_to_feed": "true" if self.share_to_feed else "false",
            "access_token": self.token,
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
