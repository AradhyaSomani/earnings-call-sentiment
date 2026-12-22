"""Cached, rate-limited downloads. Failures are logged, not raised."""

import csv
import hashlib
import json
import time
from datetime import UTC, datetime
from pathlib import Path

import requests


class RateLimited(RuntimeError):
    """The site answered 429. Stop and come back later rather than keep asking."""


class UnexpectedBody(requests.RequestException):
    """The site answered 200 with something else, usually an HTML notice."""


class Fetcher:
    def __init__(self, raw_dir: Path, user_agent: str, min_interval: float, timeout: float = 30):
        self.cache = Path(raw_dir) / "http"
        self.failures = Path(raw_dir) / "failures.csv"
        self.min_interval = min_interval
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers["User-Agent"] = user_agent
        self._last = 0.0
        self.refused = False  # the last download failed because of the site, not the address

    def visit(self, url: str) -> None:
        """Load a page only for its cookies, which some sites need before answering API calls."""
        self.session.get(url, timeout=self.timeout).raise_for_status()

    def get(self, url: str, starts_with: bytes = b"") -> bytes | None:
        """Return the body, from cache when present. None means the download failed.

        `starts_with` is what a good body begins with (b"%PDF", b"["). Some sites answer 200
        with an HTML notice, which must be logged as a failure and never cached.
        """
        key = hashlib.sha256(url.encode()).hexdigest()
        body_file, meta_file = self.cache / key, self.cache / f"{key}.json"
        if meta_file.exists():
            return body_file.read_bytes()

        wait = self.min_interval - (time.monotonic() - self._last)
        if wait > 0:
            time.sleep(wait)
        try:
            response = self.session.get(url, timeout=self.timeout)
            response.raise_for_status()
            if not response.content.lstrip().startswith(starts_with):
                raise UnexpectedBody(f"unexpected body: {response.content[:60]!r}")
        except requests.RequestException as error:
            self._log_failure(url, error)
            answered = error.response is not None
            missing = answered and error.response.status_code in (404, 410)
            self.refused = not missing and not isinstance(error, UnexpectedBody)
            if error.response is not None and error.response.status_code == 429:
                raise RateLimited(
                    f"{url.split('/')[2]} is rate-limiting; run again later"
                ) from error
            return None
        finally:
            self._last = time.monotonic()

        self.cache.mkdir(parents=True, exist_ok=True)
        body_file.write_bytes(response.content)
        # Metadata last: its presence marks the body as completely written.
        meta_file.write_text(json.dumps({"url": url, "fetched_at": _now()}))
        return response.content

    def _log_failure(self, url: str, error: Exception) -> None:
        self.failures.parent.mkdir(parents=True, exist_ok=True)
        new = not self.failures.exists()
        with self.failures.open("a", newline="") as f:
            writer = csv.writer(f)
            if new:
                writer.writerow(["failed_at", "url", "error"])
            writer.writerow([_now(), url, str(error)])


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")
