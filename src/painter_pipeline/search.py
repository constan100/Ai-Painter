from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote, unquote, urlparse

from .config import Settings
from .licenses import assess_license, plain_text
from .mcp_client import StdioMcpClient, mcp_result_text
from .models import Candidate
from .runlog import RunLogger
from .util import as_int, utc_now, write_json
from .wikimedia import CommonsClient


class SearchError(RuntimeError):
    pass


_FIELD_RE = re.compile(
    r"^(Title|Description|URL|Relevance Score|Engines|Category):\s?(.*)$",
    re.IGNORECASE,
)


def parse_search_text(text: str) -> list[dict[str, Any]]:
    """Parse mcp-searxng's plain text search-result format."""
    records: list[dict[str, Any]] = []
    current: dict[str, Any] = {}
    last_key: str | None = None

    def flush() -> None:
        nonlocal current, last_key
        if current.get("url"):
            records.append(current)
        current = {}
        last_key = None

    for line in text.splitlines():
        match = _FIELD_RE.match(line)
        if match:
            key = match.group(1).lower().replace(" ", "_")
            value = match.group(2).strip()
            if key == "title" and current.get("url"):
                flush()
            if key == "title" and current:
                flush()
            current[key] = value
            last_key = key
        elif line.strip() and last_key and current:
            current[last_key] = (str(current.get(last_key, "")) + " " + line.strip()).strip()
    flush()
    for record in records:
        score = record.get("relevance_score")
        if score is not None:
            try:
                record["relevance_score"] = float(score)
            except (TypeError, ValueError):
                pass
    return records


def records_from_mcp_result(result: dict[str, Any]) -> tuple[list[dict[str, Any]], str]:
    """Prefer structuredContent when present, otherwise parse the returned text."""
    raw_text = mcp_result_text(result)
    structured = result.get("structuredContent")
    records: list[dict[str, Any]] = []
    if isinstance(structured, dict):
        possible = structured.get("results")
        if isinstance(possible, list):
            for item in possible:
                if isinstance(item, dict) and item.get("url"):
                    normalized = dict(item)
                    if "content" in normalized and "description" not in normalized:
                        normalized["description"] = normalized["content"]
                    if "score" in normalized and "relevance_score" not in normalized:
                        normalized["relevance_score"] = normalized["score"]
                    records.append(normalized)
    if not records and raw_text:
        records = parse_search_text(raw_text)
    return records, raw_text


def build_queries(theme: str) -> list[str]:
    stopwords = {"a", "an", "the", "of", "on", "in", "at", "with", "and", "for", "to", "from", "by", "near", "under"}
    words = re.findall(r"[\w'-]+", theme, flags=re.UNICODE)
    keywords = [word for word in words if word.lower() not in stopwords]
    clean = " ".join(keywords[:9] if keywords else words) or " ".join(theme.split())
    first_word = keywords[0] if keywords else (words[0] if words else "")
    rest = " ".join(keywords[1:9]) if len(keywords) > 1 else ""
    return [
        f'site:commons.wikimedia.org "File:" {clean} photograph',
        f"intitle:{first_word} {rest} site:commons.wikimedia.org".strip(),
        f'site:commons.wikimedia.org "File:" {clean}',
    ]


def classify_commons_url(url: str) -> tuple[str, str] | None:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if host not in {"commons.wikimedia.org", "commons.m.wikimedia.org"}:
        return None
    path = unquote(parsed.path)
    target: str | None = None
    if path.startswith("/wiki/"):
        target = path[len("/wiki/") :]
    elif path == "/w/index.php":
        target = parse_qs(parsed.query).get("title", [""])[0]
    if not target:
        return None
    target = target.replace("_", " ").strip()
    low = target.lower()
    if low.startswith("file:"):
        return "file", "File:" + target[5:].strip()
    if low.startswith("category:"):
        return "category", "Category:" + target[9:].strip()
    return None


def search_mcp_environment(settings: Settings) -> dict[str, str]:
    import os

    env = os.environ.copy()
    env["SEARXNG_URL"] = settings.searxng_url
    env.setdefault("npm_config_cache", str(settings.workspace / ".cache" / "npm"))
    env.setdefault("npm_config_update_notifier", "false")
    return env


def _canonical_source_page(info: dict[str, Any], title: str) -> str:
    if info.get("descriptionurl"):
        return str(info["descriptionurl"]).split("?")[0]
    return "https://commons.wikimedia.org/wiki/" + quote(title.replace(" ", "_"), safe=":/()_,'-~")


def discover_candidates(
    settings: Settings,
    mcp: StdioMcpClient,
    commons: CommonsClient,
    run_dir: Path,
    logger: RunLogger,
    theme: str,
) -> tuple[list[Candidate], list[dict[str, Any]]]:
    """Search with the configured SearXNG MCP, then verify Commons metadata."""
    queries = build_queries(theme)
    files: dict[str, dict[str, Any]] = {}
    categories: dict[str, dict[str, Any]] = {}
    responses: list[dict[str, Any]] = []
    next_order = 0

    def add_file(title: str, provenance: str) -> None:
        nonlocal next_order
        key = title.strip().lower()
        if not key:
            return
        if key not in files:
            files[key] = {"title": title.strip(), "provenance": [], "order": next_order}
            next_order += 1
        if provenance not in files[key]["provenance"]:
            files[key]["provenance"].append(provenance)

    for query_index, query in enumerate(queries, start=1):
        logger.event("search_request", f"query={query!r}", tool="searxng_web_search", query=query)
        try:
            result = mcp.call_tool(
                "searxng_web_search",
                {
                    "query": query,
                    "pageno": 1,
                    "num_results": settings.results_per_query,
                    "language": "en",
                    "safesearch": "1",
                },
                timeout=settings.search_timeout_s,
            )
        except Exception as exc:
            logger.event("search_query_failed", f"query={query!r} error={exc}", query=query, error=str(exc))
            responses.append({"query": query, "tool": "searxng_web_search", "error": str(exc)})
            continue
        records, raw_text = records_from_mcp_result(result)
        responses.append(
            {
                "query": query,
                "tool": "searxng_web_search",
                "arguments": {"pageno": 1, "num_results": settings.results_per_query, "language": "en", "safesearch": "1"},
                "record_count": len(records),
                "records": records,
                "raw_text": raw_text,
                "structured_content_present": result.get("structuredContent") is not None,
            }
        )
        file_hits = 0
        category_hits = 0
        for rank, record in enumerate(records, start=1):
            url = str(record.get("url", ""))
            classified = classify_commons_url(url)
            if not classified:
                continue
            kind, title = classified
            if kind == "file":
                add_file(title, f"MCP search {query_index} rank {rank}: {query}")
                file_hits += 1
            else:
                key = title.lower()
                if key not in categories:
                    categories[key] = {"title": title, "provenance": [], "order": next_order}
                    next_order += 1
                categories[key]["provenance"].append(f"MCP search {query_index} rank {rank}: {query}")
                category_hits += 1
        logger.event(
            "search_results",
            f"query={query!r} results={len(records)} commons_files={file_hits} commons_categories={category_hits}",
            query=query,
            result_count=len(records),
            file_hits=file_hits,
            category_hits=category_hits,
        )
        enough_files = min(8, settings.max_candidates)
        if len(files) >= enough_files:
            logger.event("search_enough_results", f"{len(files)} Commons file pages already found; skipping remaining queries")
            break

    for category in list(categories.values())[: settings.max_categories]:
        try:
            members = commons.category_members(category["title"], limit=settings.category_files_per_category)
        except Exception as exc:
            logger.event("category_expansion_failed", f"{category['title']}: {exc}", error=str(exc))
            continue
        logger.event("category_expanded", f"{category['title']} -> {len(members)} file pages", files=members)
        for title in members:
            add_file(title, f"Commons category expansion of {category['title']} (found via MCP search)")

    if not files:
        raise SearchError("MCP search found no Wikimedia Commons File: pages for this theme")

    ordered = sorted(files.values(), key=lambda item: item["order"])[: settings.max_candidates]
    if len(files) > len(ordered):
        logger.event("candidate_limit", f"using first {len(ordered)} of {len(files)} discovered file pages")

    requested_titles = [item["title"] for item in ordered]
    logger.event("metadata_request", f"fetching Commons imageinfo for {len(requested_titles)} file pages")
    info_by_title = commons.fetch_imageinfo(requested_titles, thumb_width=settings.thumbnail_width)

    candidates: list[Candidate] = []
    for index, item in enumerate(ordered, start=1):
        title = item["title"]
        info = info_by_title.get(title)
        if not info:
            logger.event("metadata_missing", f"{title!r} was not found through the Commons API")
            continue
        extmeta = info.get("extmetadata", {}) or {}
        page_title = str(info.get("_page_title") or title)
        source_page = _canonical_source_page(info, page_title)
        license_assessment = assess_license(
            extmeta,
            title=page_title,
            source_page_url=source_page,
            allow_sharealike=settings.allow_sharealike,
        )
        description = plain_text(extmeta.get("ImageDescription", {}).get("value", "")) if isinstance(extmeta.get("ImageDescription"), dict) else ""
        categories_text = plain_text(extmeta.get("Categories", {}).get("value", "")) if isinstance(extmeta.get("Categories"), dict) else ""
        candidate_categories = [part.strip() for part in categories_text.split("|") if part.strip()]
        candidate = Candidate(
            id=f"c{index:03d}",
            title=page_title,
            source_page_url=source_page,
            image_url=str(info.get("url", "")),
            thumbnail_url=str(info["thumburl"]) if info.get("thumburl") else None,
            mime=str(info.get("mime", "")),
            width=as_int(info.get("width")) or 0,
            height=as_int(info.get("height")) or 0,
            sha1=str(info.get("sha1", "")).lower() or None,
            description=description,
            categories=candidate_categories,
            license=license_assessment,
            search_provenance=list(item["provenance"]),
            first_seen_order=int(item["order"]),
        )
        candidates.append(candidate)
        logger.event(
            "license_check",
            f"id={candidate.id} status={'allowed' if license_assessment.allowed else 'rejected'} "
            f"license={license_assessment.license_name or 'unknown'!r} reason={license_assessment.reason!r} title={page_title!r}",
            candidate_id=candidate.id,
            title=page_title,
            source_page_url=source_page,
            allowed=license_assessment.allowed,
            license=license_assessment.to_dict(),
        )

    attempted_queries = [str(item.get("query")) for item in responses if item.get("query")]
    write_json(
        run_dir / "search_results.json",
        {
            "schema": "painter_search_results_v1",
            "created_at": utc_now(),
            "theme": theme,
            "queries_planned": queries,
            "queries_attempted": attempted_queries,
            "responses": responses,
        },
    )
    write_json(run_dir / "candidates_raw.json", {"schema": "painter_candidates_raw_v1", "created_at": utc_now(), "candidates": [c.to_dict() for c in candidates]})
    logger.event(
        "search_complete",
        f"{len(attempted_queries)} MCP queries attempted -> {len(candidates)} Commons candidates with metadata",
        candidate_count=len(candidates),
        queries_attempted=attempted_queries,
        queries_planned=queries,
    )
    return candidates, responses
