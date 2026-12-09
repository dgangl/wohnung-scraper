import gzip
import hashlib
import logging
import os
import time
from typing import Optional

import requests

from scraper import config

log = logging.getLogger(__name__)

BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "de-AT,de;q=0.9,en;q=0.6",
}

BOT_WALL_MARKERS = ("Please enable JS and disable any ad blocker", "captcha-delivery.com")


class PageCache:
    """Stores detail pages on disk (gzip) so frequent runs don't re-download them."""

    def __init__(self, directory: str, max_age_seconds: float):
        self._directory = directory
        self._max_age_seconds = max_age_seconds

    def get(self, url: str) -> Optional[str]:
        path = self._path(url)
        if not os.path.exists(path) or time.time() - os.path.getmtime(path) > self._max_age_seconds:
            return None
        with gzip.open(path, "rt", encoding="utf-8") as handle:
            return handle.read()

    def put(self, url: str, html: str) -> None:
        os.makedirs(self._directory, exist_ok=True)
        with gzip.open(self._path(url), "wt", encoding="utf-8") as handle:
            handle.write(html)

    def _path(self, url: str) -> str:
        return os.path.join(self._directory, hashlib.sha1(url.encode("utf-8")).hexdigest() + ".html.gz")


class HttpClient:
    """Polite HTTP client: one session, fixed delay between requests, simple retries."""

    def __init__(self, delay_seconds: float = config.REQUEST_DELAY_SECONDS, page_cache: Optional[PageCache] = None):
        self._session = requests.Session()
        self._session.headers.update(BROWSER_HEADERS)
        self._delay_seconds = delay_seconds
        self._last_request_at = 0.0
        self._page_cache = page_cache

    def get_detail_html(self, url: str) -> Optional[str]:
        """Detail pages change rarely: served from the page cache while it is fresh."""
        cached = self._page_cache.get(url) if self._page_cache else None
        if cached is not None:
            return cached
        html = self.get_html(url)
        if html and self._page_cache:
            self._page_cache.put(url, html)
        return html

    def get_html(self, url: str, retries: int = 2) -> Optional[str]:
        for attempt in range(retries + 1):
            self._wait_for_turn()
            try:
                response = self._session.get(url, timeout=30)
            except requests.RequestException as error:
                log.warning("GET %s failed (%s), attempt %d", url, error, attempt + 1)
                continue
            if response.status_code == 200 and not _is_bot_wall(response.text):
                return response.text
            log.warning("GET %s -> HTTP %s, attempt %d", url, response.status_code, attempt + 1)
            if response.status_code in (403, 404):
                return None
        return None

    def get_json(self, url: str, headers: Optional[dict] = None) -> Optional[dict]:
        self._wait_for_turn()
        try:
            response = self._session.get(url, timeout=30, headers=headers or {})
            if response.status_code == 200:
                return response.json()
            log.warning("GET %s -> HTTP %s", url, response.status_code)
        except (requests.RequestException, ValueError) as error:
            log.warning("GET %s failed (%s)", url, error)
        return None

    def _wait_for_turn(self) -> None:
        elapsed = time.monotonic() - self._last_request_at
        if elapsed < self._delay_seconds:
            time.sleep(self._delay_seconds - elapsed)
        self._last_request_at = time.monotonic()


def _is_bot_wall(html: str) -> bool:
    head = html[:3000]
    return len(html) < 5000 and any(marker in head for marker in BOT_WALL_MARKERS)
