from __future__ import annotations

import time
from typing import Any

import httpx

from .config import Settings


class CommonsApiError(RuntimeError):
    pass


class CommonsClient:
    """Official Wikimedia Commons metadata API (license and source verification)."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.api_url = "https://commons.wikimedia.org/w/api.php"
        self._client = httpx.Client(
            timeout=httpx.Timeout(settings.http_timeout_s),
            follow_redirects=True,
            headers={"User-Agent": settings.user_agent, "Accept": "application/json"},
        )

    def __enter__(self) -> "CommonsClient":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    def close(self) -> None:
        self._client.close()

    def _get(self, params: dict[str, Any]) -> dict[str, Any]:
        query = {"format": "json", "formatversion": "2", **params}
        last_error: Exception | None = None
        for attempt in range(3):
            try:
                response = self._client.get(self.api_url, params=query)
                if response.status_code in {429, 500, 502, 503, 504}:
                    last_error = CommonsApiError(f"Wikimedia API HTTP {response.status_code}")
                    time.sleep(1.5 * (attempt + 1))
                    continue
                response.raise_for_status()
                data = response.json()
                if not isinstance(data, dict):
                    raise CommonsApiError("Wikimedia API returned non-object JSON")
                return data
            except (httpx.HTTPError, ValueError) as exc:
                last_error = exc
                if attempt < 2:
                    time.sleep(1.0 * (attempt + 1))
        raise CommonsApiError(f"Wikimedia API request failed: {last_error}")

    def fetch_imageinfo(self, titles: list[str], *, thumb_width: int = 448) -> dict[str, dict[str, Any] | None]:
        """Return imageinfo keyed by each requested title; None marks a missing file."""
        results: dict[str, dict[str, Any] | None] = {}
        for offset in range(0, len(titles), 40):
            chunk = titles[offset : offset + 40]
            data = self._get(
                {
                    "action": "query",
                    "prop": "imageinfo",
                    "iiprop": "url|size|mime|sha1|extmetadata",
                    "iiurlwidth": str(thumb_width),
                    "titles": "|".join(chunk),
                }
            )
            query = data.get("query", {})
            normalized = query.get("normalized", []) or []
            normalized_map = {item.get("from"): item.get("to") for item in normalized if isinstance(item, dict)}
            pages = query.get("pages", []) or []
            by_title = {page.get("title"): page for page in pages if isinstance(page, dict)}
            for requested in chunk:
                target = normalized_map.get(requested, requested)
                page = by_title.get(target)
                if not page or page.get("missing") or not page.get("imageinfo"):
                    results[requested] = None
                    continue
                info = dict(page["imageinfo"][0])
                info["_page_title"] = page.get("title", target)
                results[requested] = info
        return results

    def category_members(self, category_title: str, *, limit: int = 6) -> list[str]:
        title = category_title.strip()
        if not title.lower().startswith("category:"):
            title = "Category:" + title
        data = self._get(
            {
                "action": "query",
                "list": "categorymembers",
                "cmtitle": title,
                "cmnamespace": "6",
                "cmlimit": str(max(1, min(limit, 50))),
            }
        )
        members = data.get("query", {}).get("categorymembers", []) or []
        return [str(item["title"]) for item in members if isinstance(item, dict) and item.get("title")]

