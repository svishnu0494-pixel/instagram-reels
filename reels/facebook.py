"""Posts a Reel to the Facebook Page (Page Reels API).

The Page token comes from FB_PAGE_TOKEN if set, otherwise it is looked up with the Instagram
token (IG_ACCESS_TOKEN): the Page linked to the Instagram account (IG_USER_ID) is used.
Either way the token needs pages_show_list, pages_read_engagement and pages_manage_posts.

Facebook Reels must be 3-90 s. Longer videos are posted to the Page as a normal video instead.
"""
import time
from pathlib import Path

import requests

from .config import env


class FacebookPublisher:
    def __init__(self, cfg: dict):
        self.version = cfg.get("graph_api_version", "v27.0")
        self.host = "https://graph.facebook.com"
        self.page_id = env("FB_PAGE_ID", required=False)
        self.token = env("FB_PAGE_TOKEN", required=False)
        if not (self.page_id and self.token):
            self.page_id, self.token, self.name = self._find_page()

    def _url(self, path: str) -> str:
        return f"{self.host}/{self.version}/{path}"

    @staticmethod
    def _check(r: requests.Response) -> dict:
        try:
            data = r.json()
        except ValueError:
            raise RuntimeError(f"Facebook API error {r.status_code}: {r.text[:300]}")
        if r.status_code >= 400 or (isinstance(data, dict) and "error" in data):
            err = data.get("error", data)
            msg = err.get("message", err) if isinstance(err, dict) else err
            raise RuntimeError(f"Facebook API error {r.status_code}: {msg}")
        return data

    def _find_page(self) -> tuple[str, str, str]:
        user_token = env("IG_ACCESS_TOKEN")
        ig_id = env("IG_USER_ID", required=False)
        r = requests.get(self._url("me/accounts"), timeout=30, params={
            "fields": "id,name,access_token,tasks,instagram_business_account",
            "access_token": user_token, "limit": 100})
        pages = self._check(r).get("data", [])
        if not pages:
            raise RuntimeError("The Instagram token can't see any Facebook Page "
                               "(it needs pages_show_list, and a Page linked to the Instagram account).")
        page = next((p for p in pages if (p.get("instagram_business_account") or {}).get("id") == ig_id), pages[0])
        if "access_token" not in page:
            raise RuntimeError(f"No Page token for '{page.get('name')}'.")
        return page["id"], page["access_token"], page.get("name", "")

    def permissions(self) -> list[str]:
        """Permissions granted to the Instagram (user) token, for the cross-check report."""
        r = requests.get(self._url("me/permissions"), timeout=30,
                         params={"access_token": env("IG_ACCESS_TOKEN")})
        return [p["permission"] for p in self._check(r).get("data", []) if p.get("status") == "granted"]

    def publish(self, video: Path, caption: str, seconds: float) -> str:
        if seconds > 90:
            return self._publish_video(video, caption)
        return self._publish_reel(video, caption)

    def _publish_reel(self, video: Path, caption: str, timeout_s: int = 600) -> str:
        r = requests.post(self._url(f"{self.page_id}/video_reels"), timeout=60,
                          data={"upload_phase": "start", "access_token": self.token})
        video_id = self._check(r)["video_id"]
        data = video.read_bytes()
        r = requests.post(f"https://rupload.facebook.com/video-upload/{self.version}/{video_id}", data=data,
                          timeout=600, headers={"Authorization": f"OAuth {self.token}", "offset": "0",
                                                "file_size": str(len(data)),
                                                "Content-Type": "application/octet-stream"})
        self._check(r)
        r = requests.post(self._url(f"{self.page_id}/video_reels"), timeout=60, data={
            "upload_phase": "finish", "video_id": video_id, "video_state": "PUBLISHED",
            "description": caption, "access_token": self.token})
        self._check(r)
        # wait until Facebook reports it published (or failed)
        deadline = time.time() + timeout_s
        while time.time() < deadline:
            r = requests.get(self._url(video_id), timeout=30,
                             params={"fields": "status", "access_token": self.token})
            try:
                st = self._check(r).get("status", {})
            except RuntimeError as e:  # the Page token may not be allowed to read the video back
                print(f"Facebook: published; status check not allowed ({str(e)[:120]})")
                break
            if st.get("video_status") in ("upload_failed", "expired", "error") or \
                    (st.get("publishing_phase") or {}).get("status") == "error":
                raise RuntimeError(f"Facebook could not process the Reel: {st}")
            if (st.get("publishing_phase") or {}).get("publish_status") == "published" or \
                    st.get("video_status") == "ready":
                break
            time.sleep(10)
        return video_id

    def _publish_video(self, video: Path, caption: str, title: str = "", thumb: Path | None = None) -> str:
        data = {"description": caption, "access_token": self.token}
        if title:
            data["title"] = title
        with open(video, "rb") as f:
            files = {"source": (video.name, f, "video/mp4")}
            if thumb and thumb.exists():
                files["thumb"] = (thumb.name, thumb.read_bytes(), "image/jpeg")
            r = requests.post(f"https://graph-video.facebook.com/{self.version}/{self.page_id}/videos",
                              timeout=900, data=data, files=files)
        return self._check(r)["id"]

    def publish_long(self, video: Path, title: str, caption: str, thumb: Path | None = None) -> str:
        """A full-length landscape video on the Page (not a Reel)."""
        return self._publish_video(video, caption, title, thumb)
