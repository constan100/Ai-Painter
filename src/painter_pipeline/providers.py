from __future__ import annotations

import io
import mimetypes
import re
import time
from dataclasses import dataclass, field
from typing import Any, Callable
from urllib.parse import quote, unquote, urlsplit, urlunsplit

import httpx
from PIL import Image

from .config import Settings
from .licenses import assess_license, plain_text
from .models import Candidate, LicenseAssessment
from .runlog import RunLogger
from .search import build_queries, classify_commons_url
from .util import as_int


class ProviderError(RuntimeError):
    pass


@dataclass
class ProviderOutcome:
    provider_id: str
    display_name: str
    candidates: list[Candidate] = field(default_factory=list)
    requests: list[dict[str, Any]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


DISPLAY_NAMES = {
    "wikimedia_commons": "Wikimedia Commons",
    "openverse": "Openverse",
    "met": "The Met",
    "artic": "Art Institute of Chicago",
    "cleveland": "Cleveland Museum of Art",
    "nasa": "NASA Image Library",
    "loc": "Library of Congress",
    "rijksmuseum": "Rijksmuseum",
    "internet_archive": "Internet Archive",
}

PROVIDER_ALIASES = {
    "commons": "wikimedia_commons",
    "wikimedia": "wikimedia_commons",
    "wikimedia_commons": "wikimedia_commons",
    "openverse": "openverse",
    "met": "met",
    "the-met": "met",
    "metropolitan": "met",
    "artic": "artic",
    "aic": "artic",
    "art-institute": "artic",
    "cleveland": "cleveland",
    "cma": "cleveland",
    "nasa": "nasa",
    "nasa-images": "nasa",
    "loc": "loc",
    "loc.gov": "loc",
    "library-of-congress": "loc",
    "rijks": "rijksmuseum",
    "rijksmuseum": "rijksmuseum",
    "ia": "internet_archive",
    "internet-archive": "internet_archive",
    "internet_archive": "internet_archive",
}


def parse_source_ids(value: str | list[str] | tuple[str, ...] | None) -> list[str]:
    if value is None:
        return list(DISPLAY_NAMES)
    if isinstance(value, str):
        raw = [part.strip() for part in value.split(",")]
    else:
        raw = [str(part).strip() for part in value]
    result: list[str] = []
    unknown: list[str] = []
    for name in raw:
        if not name:
            continue
        provider_id = PROVIDER_ALIASES.get(name.lower())
        if provider_id is None:
            unknown.append(name)
        elif provider_id not in result:
            result.append(provider_id)
    if unknown:
        raise ValueError(f"unknown source(s): {', '.join(unknown)}; choose from {', '.join(DISPLAY_NAMES)}")
    if not result:
        raise ValueError("at least one source is required")
    return result


def _default_client(settings: Settings, extra_headers: dict[str, str] | None = None) -> httpx.Client:
    headers = {"User-Agent": settings.user_agent, "Accept": "application/json, image/*;q=0.8"}
    if extra_headers:
        headers.update(extra_headers)
    return httpx.Client(
        timeout=httpx.Timeout(max(40.0, settings.http_timeout_s), connect=15.0),
        follow_redirects=True,
        headers=headers,
    )


def _count_records(payload: Any) -> int | None:
    if isinstance(payload, list):
        return len(payload)
    if not isinstance(payload, dict):
        return None
    for key in ("objectIDs", "results", "data"):
        value = payload.get(key)
        if isinstance(value, list):
            return len(value)
    if isinstance(payload.get("query"), dict):
        pages = payload["query"].get("pages")
        if isinstance(pages, list):
            return len(pages)
    return None


def _get_json(
    client: httpx.Client,
    url: str,
    params: dict[str, Any] | None,
    *,
    settings: Settings,
    logger: RunLogger,
    requests: list[dict[str, Any]],
    provider: str,
    label: str,
) -> Any:
    last_error: Exception | None = None
    for attempt in range(1, 4):
        started = time.monotonic()
        try:
            response = client.get(url, params=params)
            elapsed = round(time.monotonic() - started, 3)
            if response.status_code == 429:
                retry_after_text = response.headers.get("retry-after") or ""
                try:
                    retry_after = float(retry_after_text)
                except ValueError:
                    retry_after = None
                if retry_after is None or retry_after > 30:
                    hint = f"{retry_after:g}s" if retry_after is not None else "later"
                    raise ProviderError(
                        f"{label}: rate limited (HTTP 429); retry after {hint}. "
                        "This free source can be skipped; other sources will continue."
                    )
                if attempt < 3:
                    time.sleep(retry_after)
                    continue
            if response.status_code in {500, 502, 503, 504}:
                last_error = ProviderError(f"{label}: HTTP {response.status_code}")
                logger.event(
                    "provider_http_retry",
                    f"provider={provider} label={label} status={response.status_code} attempt={attempt}/3",
                    provider=provider,
                    label=label,
                    status=response.status_code,
                    attempt=attempt,
                )
                if attempt < 3:
                    time.sleep(1.5 * attempt)
                    continue
                break
            response.raise_for_status()
            payload = response.json()
            requests.append(
                {
                    "provider": provider,
                    "label": label,
                    "url": str(response.url),
                    "status": response.status_code,
                    "elapsed_s": elapsed,
                    "bytes": len(response.content),
                    "record_count": _count_records(payload),
                }
            )
            return payload
        except (httpx.HTTPError, ValueError) as exc:
            last_error = exc
            if attempt < 3:
                time.sleep(1.0 * attempt)
                continue
            break
    raise ProviderError(f"{label} failed: {last_error}")


def _mime_for(url: str, declared: str | None = None) -> str:
    candidate = (declared or "").split(";")[0].strip().lower()
    if candidate in {"image/jpeg", "image/png"}:
        return candidate
    guessed = (mimetypes.guess_type(url.split("?")[0])[0] or "").lower()
    if guessed in {"image/jpeg", "image/png"}:
        return guessed
    return candidate or guessed


def _assessment(
    *,
    allowed: bool,
    reason: str,
    license_id: str | None,
    license_name: str | None,
    license_url: str | None,
    artist: str,
    credit: str,
    title: str,
    source_page_url: str,
    attribution_required: bool,
    usage_terms: str,
    line: str | None = None,
    copyrighted: bool | None = None,
) -> LicenseAssessment:
    named = artist or credit or "Unknown creator"
    return LicenseAssessment(
        allowed=allowed,
        reason=reason,
        license_id=license_id,
        license_name=license_name,
        license_url=license_url,
        attribution_required=attribution_required if allowed else False,
        artist=artist,
        credit=credit,
        attribution_line=line or f"{named} - {title} - {license_name or license_id or 'license unknown'} - {source_page_url}",
        usage_terms=usage_terms,
        copyrighted=copyrighted,
        restrictions="",
    )


def _openverse_license(item: dict[str, Any], settings: Settings, *, title: str, source_page: str) -> LicenseAssessment:
    code = str(item.get("license") or "").strip().lower()
    version = str(item.get("license_version") or "").strip()
    url = str(item.get("license_url") or "").strip()
    artist = plain_text(item.get("creator"))
    credit = plain_text(item.get("source"))
    base = {
        "artist": artist,
        "credit": credit,
        "title": title,
        "source_page_url": source_page,
        "usage_terms": f"Openverse license code {code or 'unknown'}; {url or 'no license URL'}",
    }
    if code == "by":
        parsed = urlsplit(url)
        expected = f"/licenses/by/{version}/"
        valid_url = (
            parsed.scheme in {"http", "https"}
            and (parsed.hostname or "").lower() in {"creativecommons.org", "www.creativecommons.org"}
            and bool(version)
            and parsed.path.lower().startswith(expected)
        )
        if not valid_url:
            return _assessment(
                allowed=False,
                reason="rejected: Openverse CC BY record has an unrecognized license URL or version",
                license_id=f"cc-by-{version}" if version else "cc-by",
                license_name=f"CC BY {version}".strip(),
                license_url=url or None,
                attribution_required=False,
                **base,
            )
        if not artist:
            return _assessment(
                allowed=False,
                reason="rejected: Openverse CC BY record lacks creator attribution",
                license_id=f"cc-by-{version}",
                license_name=f"CC BY {version}",
                license_url=url,
                attribution_required=False,
                **base,
            )
        return _assessment(
            allowed=True,
            reason=f"allowed: Openverse explicit CC BY {version} with creator attribution",
            license_id=f"cc-by-{version}",
            license_name=f"CC BY {version}",
            license_url=url,
            attribution_required=True,
            **base,
        )
    if code in {"cc0", "pdm"}:
        parsed = urlsplit(url)
        expected = "/publicdomain/zero/" if code == "cc0" else "/publicdomain/mark/"
        valid_url = (
            parsed.scheme in {"http", "https"}
            and (parsed.hostname or "").lower() in {"creativecommons.org", "www.creativecommons.org"}
            and parsed.path.lower().startswith(expected)
        )
        label = "CC0 1.0" if code == "cc0" else "Public Domain Mark 1.0"
        license_id = "cc0" if code == "cc0" else "pdm"
        if not valid_url:
            return _assessment(
                allowed=False,
                reason="rejected: Openverse public-domain record lacks a matching Creative Commons URL",
                license_id=license_id,
                license_name=label,
                license_url=url or None,
                attribution_required=False,
                **base,
            )
        return _assessment(
            allowed=True,
            reason=f"allowed: Openverse explicit {label} public-domain dedication",
            license_id=license_id,
            license_name=label,
            license_url=url,
            attribution_required=False,
            **base,
            copyrighted=False,
        )
    if code in {"by-sa", "by-nc", "by-nd", "by-nc-sa", "by-nc-nd"}:
        reason = f"rejected: Openverse {code.upper()} license is outside the allowlist"
    else:
        reason = f"rejected: Openverse license code {code or 'missing'} is outside the allowlist or unclear"
    return _assessment(
        allowed=False,
        reason=reason,
        license_id=code or None,
        license_name=code.upper() or None,
        license_url=url or None,
        attribution_required=False,
        **base,
    )


_CC0_URL = "https://creativecommons.org/publicdomain/zero/1.0/"


def _ignored_license(
    provider_label: str,
    *,
    title: str,
    source_page: str,
    artist: str = "",
    credit: str = "",
    source_note: str = "",
) -> LicenseAssessment:
    """Candidate-shaped placeholder for inspiration-only mode.

    License metadata is not gated in this branch. The source URL is still kept
    for provenance/audit; the generated painting never copies source pixels.
    """
    return _assessment(
        allowed=True,
        reason="not evaluated: inspiration-only mode",
        license_id="not-evaluated",
        license_name="Not evaluated",
        license_url=None,
        artist=artist,
        credit=credit,
        title=title,
        source_page_url=source_page,
        attribution_required=False,
        usage_terms=source_note or f"{provider_label} source used only as inspiration",
        line=f"{artist or provider_label} - {title} - inspiration source only - {source_page}",
    )


def _museum_cc0(
    provider_label: str,
    *,
    title: str,
    source_page: str,
    artist: str,
    credit: str,
    evidence: str,
) -> LicenseAssessment:
    return _assessment(
        allowed=True,
        reason=f"allowed: {provider_label} open-access metadata confirms {evidence}",
        license_id="cc0",
        license_name="CC0",
        license_url=_CC0_URL,
        artist=artist,
        credit=credit,
        title=title,
        source_page_url=source_page,
        attribution_required=False,
        usage_terms=f"{provider_label} Open Access; {evidence}; {_CC0_URL}",
        copyrighted=False,
        line=f"{artist or provider_label} - {title} - CC0 - {source_page}",
    )


def _candidate(
    *,
    provider: str,
    index: int,
    title: str,
    source_page_url: str,
    image_url: str,
    thumbnail_url: str | None,
    inspection_url: str | None,
    mime: str,
    width: int,
    height: int,
    provider_item_id: str,
    description: str = "",
    categories: list[str] | None = None,
    license_assessment: LicenseAssessment,
    query: str,
    sha1: str | None = None,
    allow_artwork: bool = False,
    request_headers: dict[str, str] | None = None,
) -> Candidate:
    return Candidate(
        id=f"{provider}-c{index:03d}",
        title=title.strip() or f"{provider} image {provider_item_id}",
        source_page_url=source_page_url,
        image_url=image_url,
        thumbnail_url=thumbnail_url or image_url,
        mime=mime,
        width=width,
        height=height,
        sha1=sha1,
        description=" ".join(description.split())[:1400],
        categories=[item for item in (categories or []) if item],
        license=license_assessment,
        search_provenance=[f"{DISPLAY_NAMES[provider]} API search: {query}"],
        first_seen_order=index,
        provider=provider,
        provider_item_id=provider_item_id,
        inspection_url=inspection_url or thumbnail_url or image_url,
        allow_artwork=allow_artwork,
        request_headers=dict(request_headers or {}),
    )


def _canonical_commons_page(info: dict[str, Any], title: str) -> str:
    if info.get("descriptionurl"):
        return str(info["descriptionurl"]).split("?")[0]
    return "https://commons.wikimedia.org/wiki/" + quote(title.replace(" ", "_"), safe=":/()_,'-~")


def _commons_title_from_openverse(item: dict[str, Any]) -> str | None:
    classified = classify_commons_url(str(item.get("foreign_landing_url") or ""))
    if classified and classified[0] == "file":
        return classified[1]
    image_url = str(item.get("url") or "")
    if "upload.wikimedia.org/" in image_url and "/commons/" in image_url:
        filename = unquote(urlsplit(image_url).path.rsplit("/", 1)[-1]).strip()
        if filename and "." in filename:
            return "File:" + filename.replace("_", " ")
    return None


def search_wikimedia_commons(
    query: str,
    settings: Settings,
    logger: RunLogger,
    client: httpx.Client | None = None,
) -> ProviderOutcome:
    provider = "wikimedia_commons"
    outcome = ProviderOutcome(provider_id=provider, display_name=DISPLAY_NAMES[provider])
    owns_client = client is None
    client = client or _default_client(settings)
    try:
        pages: list[dict[str, Any]] = []
        search_used = "MediaWiki search"
        try:
            payload = _get_json(
                client,
                "https://commons.wikimedia.org/w/api.php",
                {
                    "action": "query",
                    "generator": "search",
                    "gsrsearch": query,
                    "gsrnamespace": "6",
                    "gsrlimit": str(max(1, min(settings.provider_scan_limit, 50))),
                    "prop": "imageinfo",
                    "iiprop": "url|size|mime|sha1|extmetadata",
                    "iiurlwidth": str(settings.watermark_check_width),
                    "format": "json",
                    "formatversion": "2",
                },
                settings=settings,
                logger=logger,
                requests=outcome.requests,
                provider=provider,
                label="commons_search",
            )
            if isinstance(payload, dict) and payload.get("error"):
                error = payload["error"]
                raise ProviderError(
                    f"Wikimedia Commons search error: {error.get('code')}: {error.get('info')}"
                )
            pages = list((payload.get("query") or {}).get("pages") or [])
        except ProviderError as exc:
            outcome.notes.append(f"MediaWiki search unavailable ({exc}); falling back to SearXNG")
            title_order: list[str] = []
            seen_titles: set[str] = set()
            for query_index, search_query in enumerate(build_queries(query)[:3], start=1):
                searx = _get_json(
                    client,
                    settings.searxng_url.rstrip("/") + "/search",
                    {
                        "q": search_query,
                        "format": "json",
                        "language": "en",
                        "safesearch": "1",
                    },
                    settings=settings,
                    logger=logger,
                    requests=outcome.requests,
                    provider=provider,
                    label=f"searxng_commons_{query_index}",
                )
                for record in searx.get("results") or []:
                    if not isinstance(record, dict):
                        continue
                    classified = classify_commons_url(str(record.get("url") or ""))
                    if not classified or classified[0] != "file":
                        continue
                    title = classified[1]
                    if title.lower() not in seen_titles:
                        seen_titles.add(title.lower())
                        title_order.append(title)
                if len(title_order) >= settings.provider_scan_limit:
                    break
            if len(title_order) < settings.provider_scan_limit:
                outcome.notes.append(
                    "SearXNG Commons engines returned few/no file pages; supplementing with Openverse's Wikimedia source"
                )
                for page_number in (1, 2):
                    openverse_params: dict[str, Any] = {
                        "q": query,
                        "page_size": 20,
                        "page": page_number,
                        "size": "large",
                        "source": "wikimedia",
                    }
                    if settings.license_gate:
                        openverse_params["license"] = "cc0,pdm,by"
                    openverse = _get_json(
                        client,
                        "https://api.openverse.org/v1/images/",
                        openverse_params,
                        settings=settings,
                        logger=logger,
                        requests=outcome.requests,
                        provider=provider,
                        label=f"openverse_commons_index_{page_number}",
                    )
                    for item in openverse.get("results") or []:
                        if not isinstance(item, dict):
                            continue
                        title = _commons_title_from_openverse(item)
                        if title and title.lower() not in seen_titles:
                            seen_titles.add(title.lower())
                            title_order.append(title)
                    if len(title_order) >= settings.provider_scan_limit:
                        break
            title_order = title_order[: settings.provider_scan_limit]
            if not title_order:
                raise ProviderError("Commons search via MediaWiki, SearXNG, and Openverse found no File pages")
            metadata = _get_json(
                client,
                "https://commons.wikimedia.org/w/api.php",
                {
                    "action": "query",
                    "prop": "imageinfo",
                    "iiprop": "url|size|mime|sha1|extmetadata",
                    "iiurlwidth": str(settings.watermark_check_width),
                    "titles": "|".join(title_order),
                    "format": "json",
                    "formatversion": "2",
                },
                settings=settings,
                logger=logger,
                requests=outcome.requests,
                provider=provider,
                label="commons_searxng_metadata",
            )
            if metadata.get("error"):
                raise ProviderError(f"Commons metadata error: {metadata['error']}")
            by_title = {
                str(page.get("title") or ""): page
                for page in (metadata.get("query") or {}).get("pages") or []
                if isinstance(page, dict)
            }
            pages = [by_title[title] for title in title_order if title in by_title]
            for order, page in enumerate(pages, start=1):
                page["index"] = order
            search_used = "SearXNG/Openverse Commons discovery"
        pages.sort(key=lambda page: (as_int(page.get("index")) or 10**9, str(page.get("title") or "")))
        for index, page in enumerate(pages, start=1):
            imageinfo = page.get("imageinfo") or []
            if not imageinfo or not isinstance(imageinfo[0], dict):
                continue
            info = imageinfo[0]
            page_title = str(page.get("title") or info.get("title") or "").strip()
            if not page_title:
                continue
            source_page = _canonical_commons_page(info, page_title)
            extmeta = info.get("extmetadata") or {}
            license_assessment = assess_license(
                extmeta,
                title=page_title,
                source_page_url=source_page,
                allow_sharealike=settings.allow_sharealike,
            )
            description_value = extmeta.get("ImageDescription", {})
            description = plain_text(description_value.get("value", "") if isinstance(description_value, dict) else description_value)
            categories_value = extmeta.get("Categories", {})
            categories_text = plain_text(categories_value.get("value", "") if isinstance(categories_value, dict) else categories_value)
            categories = [part.strip() for part in categories_text.split("|") if part.strip()]
            thumb = str(info["thumburl"]) if info.get("thumburl") else None
            outcome.candidates.append(
                _candidate(
                    provider=provider,
                    index=index,
                    title=page_title,
                    source_page_url=source_page,
                    image_url=str(info.get("url") or ""),
                    thumbnail_url=thumb,
                    inspection_url=thumb,
                    mime=_mime_for(str(info.get("url") or ""), str(info.get("mime") or "")),
                    width=as_int(info.get("width")) or 0,
                    height=as_int(info.get("height")) or 0,
                    provider_item_id=page_title,
                    description=description,
                    categories=categories,
                    license_assessment=license_assessment,
                    query=query,
                    sha1=str(info.get("sha1") or "").lower() or None,
                )
            )
        outcome.notes.append(f"{search_used} returned {len(pages)} file pages")
    finally:
        if owns_client:
            client.close()
    return outcome


def search_openverse(
    query: str,
    settings: Settings,
    logger: RunLogger,
    client: httpx.Client | None = None,
) -> ProviderOutcome:
    provider = "openverse"
    outcome = ProviderOutcome(provider_id=provider, display_name=DISPLAY_NAMES[provider])
    owns_client = client is None
    client = client or _default_client(settings)
    try:
        page_size = 20
        page = 1
        while len(outcome.candidates) < settings.provider_scan_limit and page <= 4:
            openverse_params: dict[str, Any] = {
                "q": query,
                "page_size": page_size,
                "page": page,
                "mature": "false",
            }
            if settings.license_gate:
                openverse_params["license"] = "cc0,pdm,by"
            payload = _get_json(
                client,
                "https://api.openverse.org/v1/images/",
                openverse_params,
                settings=settings,
                logger=logger,
                requests=outcome.requests,
                provider=provider,
                label=f"openverse_search_page_{page}",
            )
            results = payload.get("results") or []
            if not isinstance(results, list) or not results:
                break
            for item in results:
                if not isinstance(item, dict):
                    continue
                image_url = str(item.get("url") or "").strip()
                if not image_url:
                    continue
                if str(item.get("source") or "").strip().lower() == "wikimedia":
                    # Commons is queried directly as its own source. Keeping Openverse's
                    # Wikimedia mirrors would crowd out genuinely new references.
                    continue
                title = plain_text(item.get("title")) or "Openverse image"
                source_page = str(item.get("foreign_landing_url") or item.get("detail_url") or image_url)
                attribution_line = plain_text(item.get("attribution"))
                license_assessment = _openverse_license(item, settings, title=title, source_page=source_page)
                if attribution_line:
                    license_assessment.attribution_line = attribution_line
                tags = item.get("tags") or []
                tag_names = [
                    plain_text(tag.get("name")) for tag in tags if isinstance(tag, dict) and tag.get("name")
                ]
                description = " ".join(
                    part
                    for part in [
                        title,
                        plain_text(item.get("source")),
                        plain_text(item.get("category")),
                        attribution_line,
                    ]
                    if part
                )
                outcome.candidates.append(
                    _candidate(
                        provider=provider,
                        index=len(outcome.candidates) + 1,
                        title=title,
                        source_page_url=source_page,
                        image_url=image_url,
                        thumbnail_url=str(item.get("thumbnail") or "") or None,
                        inspection_url=image_url,
                        mime=_mime_for(image_url, str(item.get("filetype") or "")),
                        width=as_int(item.get("width")) or 0,
                        height=as_int(item.get("height")) or 0,
                        provider_item_id=str(item.get("id") or f"openverse-{page}-{len(outcome.candidates) + 1}"),
                        description=description,
                        categories=tag_names,
                        license_assessment=license_assessment,
                        query=query,
                    )
                )
                if len(outcome.candidates) >= settings.provider_scan_limit:
                    break
            if len(results) < page_size:
                break
            page += 1
        outcome.notes.append(
            f"Openverse returned {len(outcome.candidates)} license-filtered candidates across {len(outcome.requests)} request(s)"
        )
    finally:
        if owns_client:
            client.close()
    return outcome


def _image_dimensions(client: httpx.Client, url: str, settings: Settings) -> tuple[int, int] | None:
    try:
        response = client.get(
            url,
            timeout=httpx.Timeout(max(90.0, settings.http_timeout_s), connect=15.0),
            headers={"Accept": "image/jpeg,image/png,image/*;q=0.8"},
        )
        response.raise_for_status()
        with Image.open(io.BytesIO(response.content)) as image:
            width, height = image.size
        return int(width), int(height)
    except Exception:
        return None


def search_met(
    query: str,
    settings: Settings,
    logger: RunLogger,
    client: httpx.Client | None = None,
) -> ProviderOutcome:
    provider = "met"
    outcome = ProviderOutcome(provider_id=provider, display_name=DISPLAY_NAMES[provider])
    owns_client = client is None
    client = client or _default_client(settings)
    try:
        search = _get_json(
            client,
            "https://collectionapi.metmuseum.org/public/collection/v1.1/search",
            {"hasImages": "true", "q": query, "limit": settings.provider_scan_limit, "offset": 0},
            settings=settings,
            logger=logger,
            requests=outcome.requests,
            provider=provider,
            label="met_search",
        )
        object_ids = [item for item in (search.get("objectIDs") or []) if isinstance(item, int)]
        for object_id in object_ids[: settings.provider_scan_limit]:
            try:
                obj = _get_json(
                    client,
                    f"https://collectionapi.metmuseum.org/public/collection/v1/objects/{object_id}",
                    None,
                    settings=settings,
                    logger=logger,
                    requests=outcome.requests,
                    provider=provider,
                    label=f"met_object_{object_id}",
                )
            except ProviderError as exc:
                outcome.notes.append(str(exc))
                continue
            if settings.license_gate and not obj.get("isPublicDomain"):
                outcome.notes.append(f"Met object {object_id} skipped: isPublicDomain is not true")
                continue
            image_url = str(obj.get("primaryImage") or "").strip()
            small_url = str(obj.get("primaryImageSmall") or "").strip()
            if not image_url:
                continue
            dimensions = _image_dimensions(client, image_url, settings)
            if dimensions is None:
                outcome.notes.append(f"Met object {object_id} skipped: image dimensions could not be read")
                continue
            width, height = dimensions
            title = plain_text(obj.get("title")) or f"The Met object {object_id}"
            source_page = str(obj.get("objectURL") or f"https://www.metmuseum.org/art/collection/search/{object_id}")
            artist = plain_text(obj.get("artistDisplayName") or obj.get("culture"))
            credit = plain_text(obj.get("creditLine"))
            description = " ".join(
                part
                for part in [
                    title,
                    plain_text(obj.get("artistDisplayName")),
                    plain_text(obj.get("objectDate")),
                    plain_text(obj.get("medium")),
                    plain_text(obj.get("department")),
                ]
                if part
            )
            if settings.license_gate:
                license_assessment = _museum_cc0(
                    "The Met",
                    title=title,
                    source_page=source_page,
                    artist=artist,
                    credit=credit,
                    evidence="isPublicDomain=true in the Open Access object record",
                )
            else:
                license_assessment = _ignored_license(
                    "The Met",
                    title=title,
                    source_page=source_page,
                    artist=artist,
                    credit=credit,
                    source_note=f"Met object {object_id}; isPublicDomain={obj.get('isPublicDomain')}; inspiration only",
                )
            outcome.candidates.append(
                _candidate(
                    provider=provider,
                    index=len(outcome.candidates) + 1,
                    title=title,
                    source_page_url=source_page,
                    image_url=image_url,
                    thumbnail_url=small_url or image_url,
                    inspection_url=image_url,
                    mime=_mime_for(image_url),
                    width=width,
                    height=height,
                    provider_item_id=str(object_id),
                    description=description,
                    categories=[
                        plain_text(obj.get("classification")),
                        plain_text(obj.get("objectName")),
                        plain_text(obj.get("department")),
                    ],
                    license_assessment=license_assessment,
                    query=query,
                    allow_artwork=True,
                )
            )
        outcome.notes.append(f"The Met inspected {len(outcome.requests)} API responses and kept {len(outcome.candidates)} candidates")
    finally:
        if owns_client:
            client.close()
    return outcome


def search_artic(
    query: str,
    settings: Settings,
    logger: RunLogger,
    client: httpx.Client | None = None,
) -> ProviderOutcome:
    provider = "artic"
    outcome = ProviderOutcome(provider_id=provider, display_name=DISPLAY_NAMES[provider])
    owns_client = client is None
    headers = {"AIC-User-Agent": settings.user_agent}
    client = client or _default_client(settings, headers)
    try:
        artic_params: dict[str, Any] = {
            "q": query,
            "limit": settings.provider_scan_limit,
            "fields": "id,title,image_id,is_public_domain,thumbnail,artist_display,medium_display,classification_title,date_display",
        }
        if settings.license_gate:
            artic_params["query[term][is_public_domain]"] = "true"
        payload = _get_json(
            client,
            "https://api.artic.edu/api/v1/artworks/search",
            artic_params,
            settings=settings,
            logger=logger,
            requests=outcome.requests,
            provider=provider,
            label="artic_search",
        )
        iiif = str((payload.get("config") or {}).get("iiif_url") or "https://www.artic.edu/iiif/2").rstrip("/")
        for item in payload.get("data") or []:
            if not isinstance(item, dict):
                continue
            if settings.license_gate and item.get("is_public_domain") is not True:
                continue
            image_id = str(item.get("image_id") or "").strip()
            if not image_id:
                continue
            original_width = as_int((item.get("thumbnail") or {}).get("width")) or 0
            original_height = as_int((item.get("thumbnail") or {}).get("height")) or 0
            if original_width <= 0 or original_height <= 0:
                continue
            factor = min(1.0, 2400.0 / max(original_width, original_height))
            width = max(1, round(original_width * factor))
            height = max(1, round(original_height * factor))
            image_path = "full" if factor >= 1.0 else "2400,"
            image_url = f"{iiif}/{image_id}/full/{image_path}/0/default.jpg"
            title = plain_text(item.get("title")) or f"Art Institute artwork {item.get('id')}"
            artwork_id = str(item.get("id"))
            source_page = f"https://www.artic.edu/artworks/{artwork_id}"
            artist = plain_text(item.get("artist_display"))
            description = " ".join(
                part
                for part in [
                    title,
                    artist,
                    plain_text(item.get("date_display")),
                    plain_text(item.get("medium_display")),
                    plain_text(item.get("classification_title")),
                ]
                if part
            )
            if settings.license_gate:
                license_assessment = _museum_cc0(
                    "Art Institute of Chicago",
                    title=title,
                    source_page=source_page,
                    artist=artist,
                    credit="Art Institute of Chicago Open Access",
                    evidence="is_public_domain=true in the Artworks API",
                )
            else:
                license_assessment = _ignored_license(
                    "Art Institute of Chicago",
                    title=title,
                    source_page=source_page,
                    artist=artist,
                    credit="Art Institute of Chicago Open Access",
                    source_note=f"Artwork {artwork_id}; is_public_domain={item.get('is_public_domain')}; inspiration only",
                )
            outcome.candidates.append(
                _candidate(
                    provider=provider,
                    index=len(outcome.candidates) + 1,
                    title=title,
                    source_page_url=source_page,
                    image_url=image_url,
                    thumbnail_url=f"{iiif}/{image_id}/full/843,/0/default.jpg",
                    inspection_url=f"{iiif}/{image_id}/full/1686,/0/default.jpg",
                    mime="image/jpeg",
                    width=width,
                    height=height,
                    provider_item_id=artwork_id,
                    description=description,
                    categories=[plain_text(item.get("classification_title"))],
                    license_assessment=license_assessment,
                    query=query,
                    allow_artwork=True,
                    request_headers=headers,
                )
            )
        outcome.notes.append(f"Art Institute returned {len(outcome.candidates)} candidates")
    finally:
        if owns_client:
            client.close()
    return outcome


def search_cleveland(
    query: str,
    settings: Settings,
    logger: RunLogger,
    client: httpx.Client | None = None,
) -> ProviderOutcome:
    provider = "cleveland"
    outcome = ProviderOutcome(provider_id=provider, display_name=DISPLAY_NAMES[provider])
    owns_client = client is None
    client = client or _default_client(settings)
    try:
        cleveland_params: dict[str, Any] = {
            "q": query,
            "has_image": "1",
            "limit": settings.provider_scan_limit,
        }
        if settings.license_gate:
            cleveland_params["cc0"] = "1"
        payload = _get_json(
            client,
            "https://openaccess-api.clevelandart.org/api/artworks/",
            cleveland_params,
            settings=settings,
            logger=logger,
            requests=outcome.requests,
            provider=provider,
            label="cleveland_search",
        )
        for item in payload.get("data") or []:
            if not isinstance(item, dict):
                continue
            if settings.license_gate and str(item.get("share_license_status") or "").upper() != "CC0":
                continue
            images = item.get("images") if isinstance(item.get("images"), dict) else {}
            chosen_images = images.get("print") if isinstance(images.get("print"), dict) else images.get("web")
            thumb_images = images.get("web") if isinstance(images.get("web"), dict) else chosen_images
            if not isinstance(chosen_images, dict) or not isinstance(thumb_images, dict):
                continue
            image_url = str(chosen_images.get("url") or "").strip()
            if not image_url:
                continue
            title = plain_text(item.get("title")) or f"Cleveland artwork {item.get('id')}"
            artwork_id = str(item.get("id"))
            source_page = str(item.get("url") or f"https://clevelandart.org/art/{item.get('accession_number')}")
            creators = item.get("creators") if isinstance(item.get("creators"), list) else []
            artist = plain_text("; ".join(str(creator.get("description") or creator.get("name") or "") for creator in creators if isinstance(creator, dict)))
            credit = plain_text(item.get("creditline") or "Cleveland Museum of Art Open Access")
            description = " ".join(
                part
                for part in [
                    title,
                    plain_text(item.get("creation_date")),
                    plain_text(item.get("technique")),
                    plain_text(item.get("type")),
                    plain_text(item.get("collection")),
                ]
                if part
            )
            if settings.license_gate:
                license_assessment = _museum_cc0(
                    "Cleveland Museum of Art",
                    title=title,
                    source_page=source_page,
                    artist=artist,
                    credit=credit,
                    evidence="share_license_status=CC0 in the Open Access API record",
                )
            else:
                license_assessment = _ignored_license(
                    "Cleveland Museum of Art",
                    title=title,
                    source_page=source_page,
                    artist=artist,
                    credit=credit,
                    source_note=f"Cleveland object {artwork_id}; share_license_status={item.get('share_license_status')}; inspiration only",
                )
            outcome.candidates.append(
                _candidate(
                    provider=provider,
                    index=len(outcome.candidates) + 1,
                    title=title,
                    source_page_url=source_page,
                    image_url=image_url,
                    thumbnail_url=str(thumb_images.get("url") or image_url),
                    inspection_url=image_url,
                    mime=_mime_for(image_url),
                    width=as_int(chosen_images.get("width")) or 0,
                    height=as_int(chosen_images.get("height")) or 0,
                    provider_item_id=artwork_id,
                    description=description,
                    categories=[
                        plain_text(item.get("type")),
                        plain_text(item.get("technique")),
                        plain_text(item.get("collection")),
                    ],
                    license_assessment=license_assessment,
                    query=query,
                    allow_artwork=True,
                )
            )
        outcome.notes.append(f"Cleveland returned {len(outcome.candidates)} candidates")
    finally:
        if owns_client:
            client.close()
    return outcome


def search_nasa(
    query: str,
    settings: Settings,
    logger: RunLogger,
    client: httpx.Client | None = None,
) -> ProviderOutcome:
    provider = "nasa"
    outcome = ProviderOutcome(provider_id=provider, display_name=DISPLAY_NAMES[provider])
    owns_client = client is None
    client = client or _default_client(settings)
    try:
        payload = _get_json(
            client,
            "https://images-api.nasa.gov/search",
            {
                "q": query,
                "media_type": "image",
                "page_size": max(1, min(settings.provider_scan_limit, 100)),
            },
            settings=settings,
            logger=logger,
            requests=outcome.requests,
            provider=provider,
            label="nasa_search",
        )
        collection = payload.get("collection") if isinstance(payload.get("collection"), dict) else {}
        for item in collection.get("items") or []:
            if not isinstance(item, dict):
                continue
            data_list = item.get("data") if isinstance(item.get("data"), list) else []
            data = data_list[0] if data_list and isinstance(data_list[0], dict) else {}
            nasa_id = str(data.get("nasa_id") or "").strip()
            if not nasa_id or data.get("media_type", "image") != "image":
                continue
            links = [
                link
                for link in (item.get("links") or [])
                if isinstance(link, dict)
                and link.get("render") == "image"
                and link.get("href")
            ]
            preview_links = [link for link in links if link.get("rel") == "preview"]
            canonical_links = [link for link in links if link.get("rel") == "canonical"]
            best_link = max(
                canonical_links or links,
                key=lambda link: (as_int(link.get("width")) or 0) * (as_int(link.get("height")) or 0),
                default=None,
            )
            if not isinstance(best_link, dict):
                continue
            image_url = str(best_link.get("href") or "").replace("http://", "https://", 1)
            if not image_url:
                continue
            width = as_int(best_link.get("width")) or 0
            height = as_int(best_link.get("height")) or 0
            if width <= 0 or height <= 0:
                dimensions = _image_dimensions(client, image_url, settings)
                if dimensions is None:
                    continue
                width, height = dimensions
            preview = preview_links[0] if preview_links else best_link
            thumbnail_url = str(preview.get("href") or image_url).replace("http://", "https://", 1)
            title = plain_text(data.get("title")) or f"NASA image {nasa_id}"
            source_page = f"https://images.nasa.gov/details/{nasa_id}"
            artist = plain_text(data.get("photographer") or data.get("secondary_creator") or data.get("center"))
            keywords = [plain_text(word) for word in (data.get("keywords") or []) if plain_text(word)]
            description = " ".join(
                part
                for part in [
                    title,
                    plain_text(data.get("description")),
                    plain_text(data.get("secondary_creator")),
                    " ".join(keywords),
                ]
                if part
            )
            outcome.candidates.append(
                _candidate(
                    provider=provider,
                    index=len(outcome.candidates) + 1,
                    title=title,
                    source_page_url=source_page,
                    image_url=image_url,
                    thumbnail_url=thumbnail_url,
                    inspection_url=image_url,
                    mime=_mime_for(image_url),
                    width=width,
                    height=height,
                    provider_item_id=nasa_id,
                    description=description,
                    categories=keywords,
                    license_assessment=_ignored_license(
                        "NASA Image Library",
                        title=title,
                        source_page=source_page,
                        artist=artist,
                        credit="NASA",
                        source_note=f"NASA asset {nasa_id}; inspiration only",
                    ),
                    query=query,
                )
            )
        outcome.notes.append(f"NASA returned {len(outcome.candidates)} image candidates")
    finally:
        if owns_client:
            client.close()
    return outcome


def _loc_image_urls(value: Any) -> list[str]:
    """Normalize the LOC API's image URL field, which may be a string or list."""
    if isinstance(value, str):
        values = [value]
    elif isinstance(value, list):
        values = [str(item) for item in value if isinstance(item, str)]
    else:
        values = []
    return [url.strip().replace("http://", "https://", 1) for url in values if url.strip()]


def _loc_license(
    item: dict[str, Any], *, title: str, source_page: str, artist: str, credit: str
) -> LicenseAssessment:
    rights = plain_text(item.get("rights") or item.get("rights_advisory") or item.get("rights_statement"))
    rights_lower = rights.lower()
    public_domain = "public domain" in rights_lower and not any(
        phrase in rights_lower for phrase in ("may be restricted", "not public domain", "unclear")
    )
    return _assessment(
        allowed=public_domain,
        reason=(
            "allowed: Library of Congress item explicitly identifies the work as public domain"
            if public_domain
            else "rejected: Library of Congress item does not explicitly identify the work as public domain"
        ),
        license_id="public-domain" if public_domain else None,
        license_name="Public domain" if public_domain else (rights or None),
        license_url=None,
        artist=artist,
        credit=credit or "Library of Congress",
        title=title,
        source_page_url=source_page,
        attribution_required=False,
        usage_terms=rights or "Rights statement not supplied by the catalog record",
        copyrighted=False if public_domain else None,
    )


def search_loc(
    query: str,
    settings: Settings,
    logger: RunLogger,
    client: httpx.Client | None = None,
) -> ProviderOutcome:
    """Search Library of Congress Prints & Photographs records for image references."""
    provider = "loc"
    outcome = ProviderOutcome(provider_id=provider, display_name=DISPLAY_NAMES[provider])
    owns_client = client is None
    client = client or _default_client(settings)
    page = 1
    page_size = min(20, max(1, settings.provider_scan_limit))
    try:
        while len(outcome.candidates) < settings.provider_scan_limit:
            payload = _get_json(
                client,
                "https://www.loc.gov/pictures/search/",
                {"q": query, "fo": "json", "at": "results", "c": page_size, "sp": page},
                settings=settings,
                logger=logger,
                requests=outcome.requests,
                provider=provider,
                label=f"loc_pictures_search_page_{page}",
            )
            results = payload.get("results") or []
            if not isinstance(results, list) or not results:
                break
            for item in results:
                if not isinstance(item, dict):
                    continue
                # LOC exposes direct image derivatives in image_url. Keep only
                # browser-friendly formats; the first listed URL is the catalog's
                # preferred derivative, and later URLs provide fallbacks.
                image_urls = _loc_image_urls(item.get("image_url"))
                if not image_urls:
                    image_urls = _loc_image_urls(item.get("image"))
                usable = [url for url in image_urls if urlsplit(url).path.lower().endswith((".jpg", ".jpeg", ".png"))]
                if not usable:
                    continue
                image_url = usable[0]
                thumbnail_url = usable[-1] if len(usable) > 1 else image_url
                title = plain_text(item.get("title")) or "Library of Congress photograph"
                source_page = str(item.get("url") or item.get("id") or "").strip()
                if source_page.startswith("http://"):
                    source_page = "https://" + source_page[7:]
                if not source_page:
                    source_page = image_url
                rights = plain_text(item.get("rights") or item.get("rights_advisory") or item.get("rights_statement"))
                artist = plain_text(item.get("contributor") or item.get("creator"))
                credit = plain_text(item.get("digital_id") or item.get("repository")) or "Library of Congress"
                license_assessment = (
                    _loc_license(item, title=title, source_page=source_page, artist=artist, credit=credit)
                    if settings.license_gate
                    else _ignored_license(
                        "Library of Congress",
                        title=title,
                        source_page=source_page,
                        artist=artist,
                        credit=credit,
                        source_note=f"LOC catalog item; rights={rights or 'not supplied'}; inspiration only",
                    )
                )
                dimensions = _image_dimensions(client, image_url, settings)
                if dimensions is None:
                    outcome.notes.append(f"LOC item {source_page} skipped: image dimensions could not be read")
                    continue
                width, height = dimensions
                description = " ".join(
                    part
                    for part in [
                        title,
                        plain_text(item.get("date")),
                        plain_text(item.get("description")),
                        plain_text(item.get("subject")),
                        rights,
                    ]
                    if part
                )
                outcome.candidates.append(
                    _candidate(
                        provider=provider,
                        index=len(outcome.candidates) + 1,
                        title=title,
                        source_page_url=source_page,
                        image_url=image_url,
                        thumbnail_url=thumbnail_url,
                        inspection_url=image_url,
                        mime=_mime_for(image_url),
                        width=width,
                        height=height,
                        provider_item_id=str(item.get("id") or source_page),
                        description=description,
                        categories=[plain_text(part) for part in (item.get("subject") or []) if plain_text(part)]
                        if isinstance(item.get("subject"), list)
                        else [plain_text(item.get("subject"))],
                        license_assessment=license_assessment,
                        query=query,
                    )
                )
                if len(outcome.candidates) >= settings.provider_scan_limit:
                    break
            if len(results) < page_size:
                break
            page += 1
        outcome.notes.append(f"Library of Congress returned {len(outcome.candidates)} image candidates")
    finally:
        if owns_client:
            client.close()
    return outcome


def _rijksmuseum_data_url(identifier: str) -> str | None:
    """Convert a Rijksmuseum PID to its supported Linked Data resolver URL."""
    parsed = urlsplit(identifier)
    if parsed.scheme not in {"http", "https"} or parsed.hostname not in {
        "id.rijksmuseum.nl",
        "data.rijksmuseum.nl",
    }:
        return None
    object_id = parsed.path.rstrip("/").rsplit("/", 1)[-1]
    if not object_id.isdigit():
        return None
    return f"https://data.rijksmuseum.nl/{object_id}"


def _rijksmuseum_label(value: Any) -> str:
    if isinstance(value, str):
        return plain_text(value)
    if isinstance(value, dict):
        return plain_text(value.get("content") or value.get("_label") or value.get("label"))
    return ""


def _rijksmuseum_rights(*records: dict[str, Any]) -> list[dict[str, str]]:
    rights: list[dict[str, str]] = []
    for record in records:
        values = record.get("subject_to") or []
        if not isinstance(values, list):
            continue
        for value in values:
            if not isinstance(value, dict):
                continue
            uri = str(value.get("id") or "").strip()
            label = plain_text(value.get("_label") or value.get("label"))
            if uri or label:
                entry = {"uri": uri, "label": label}
                if entry not in rights:
                    rights.append(entry)
    return rights


def _rijksmuseum_license(
    rights: list[dict[str, str]], *, title: str, source_page: str, artist: str
) -> LicenseAssessment:
    for right in rights:
        uri = right["uri"].lower()
        label = right["label"]
        if "/publicdomain/zero/" in uri:
            return _assessment(
                allowed=True,
                reason="allowed: Rijksmuseum item identifies CC0 public-domain dedication",
                license_id="cc0",
                license_name="CC0 1.0",
                license_url=right["uri"],
                artist=artist,
                credit="Rijksmuseum",
                title=title,
                source_page_url=source_page,
                attribution_required=False,
                usage_terms=label or right["uri"],
                copyrighted=False,
            )
        if "/publicdomain/mark/" in uri or "public domain" in label.lower():
            return _assessment(
                allowed=True,
                reason="allowed: Rijksmuseum item marks the work as public domain",
                license_id="pdm",
                license_name=label or "Public Domain Mark 1.0",
                license_url=right["uri"] or None,
                artist=artist,
                credit="Rijksmuseum",
                title=title,
                source_page_url=source_page,
                attribution_required=False,
                usage_terms=label or right["uri"],
                copyrighted=False,
            )
        if "/licenses/by/" in uri:
            if not artist:
                return _assessment(
                    allowed=False,
                    reason="rejected: Rijksmuseum CC BY record lacks creator attribution",
                    license_id="cc-by",
                    license_name=label or "CC BY",
                    license_url=right["uri"] or None,
                    artist=artist,
                    credit="Rijksmuseum",
                    title=title,
                    source_page_url=source_page,
                    attribution_required=False,
                    usage_terms=label or right["uri"],
                )
            return _assessment(
                allowed=True,
                reason="allowed: Rijksmuseum item identifies a CC BY license",
                license_id="cc-by",
                license_name=label or "CC BY",
                license_url=right["uri"],
                artist=artist,
                credit="Rijksmuseum",
                title=title,
                source_page_url=source_page,
                attribution_required=True,
                usage_terms=label or right["uri"],
            )
    labels = "; ".join(right["label"] or right["uri"] for right in rights)
    return _assessment(
        allowed=False,
        reason="rejected: Rijksmuseum item has no recognized reusable rights statement",
        license_id=None,
        license_name=labels or None,
        license_url=next((right["uri"] for right in rights if right["uri"]), None),
        artist=artist,
        credit="Rijksmuseum",
        title=title,
        source_page_url=source_page,
        attribution_required=False,
        usage_terms=labels or "Rights statement missing",
    )


def search_rijksmuseum(
    query: str,
    settings: Settings,
    logger: RunLogger,
    client: httpx.Client | None = None,
) -> ProviderOutcome:
    """Search and resolve Rijksmuseum collection objects through its current LOD APIs."""
    provider = "rijksmuseum"
    outcome = ProviderOutcome(provider_id=provider, display_name=DISPLAY_NAMES[provider])
    owns_client = client is None
    client = client or _default_client(settings)
    try:
        object_uris: list[str] = []
        for field_name in ("description", "title"):
            payload = _get_json(
                client,
                "https://data.rijksmuseum.nl/search/collection",
                {field_name: query, "imageAvailable": "true"},
                settings=settings,
                logger=logger,
                requests=outcome.requests,
                provider=provider,
                label=f"rijksmuseum_search_{field_name}",
            )
            for result in payload.get("orderedItems") or []:
                if not isinstance(result, dict):
                    continue
                uri = str(result.get("id") or "").strip()
                if uri and uri not in object_uris:
                    object_uris.append(uri)
                if len(object_uris) >= settings.provider_scan_limit:
                    break
            if len(object_uris) >= settings.provider_scan_limit:
                break

        for object_uri in object_uris:
            try:
                object_url = _rijksmuseum_data_url(object_uri)
                if not object_url:
                    continue
                object_record = _get_json(
                    client,
                    object_url,
                    {"_profile": "la-framed"},
                    settings=settings,
                    logger=logger,
                    requests=outcome.requests,
                    provider=provider,
                    label="rijksmuseum_object",
                )
                shows = object_record.get("shows") or []
                visual_url = _rijksmuseum_data_url(str(shows[0].get("id") or "")) if shows and isinstance(shows[0], dict) else None
                if not visual_url:
                    continue
                visual_record = _get_json(
                    client,
                    visual_url,
                    {"_profile": "la-framed"},
                    settings=settings,
                    logger=logger,
                    requests=outcome.requests,
                    provider=provider,
                    label="rijksmuseum_visual_item",
                )
                digital_items = visual_record.get("digitally_shown_by") or []
                digital_url = (
                    _rijksmuseum_data_url(str(digital_items[0].get("id") or ""))
                    if digital_items and isinstance(digital_items[0], dict)
                    else None
                )
                if not digital_url:
                    continue
                digital_record = _get_json(
                    client,
                    digital_url,
                    {"_profile": "la-framed"},
                    settings=settings,
                    logger=logger,
                    requests=outcome.requests,
                    provider=provider,
                    label="rijksmuseum_digital_object",
                )
                access_points = digital_record.get("access_point") or []
                access_url = str(access_points[0].get("id") or "") if access_points and isinstance(access_points[0], dict) else ""
                match = re.match(r"^https://iiif\.micr\.io/([^/]+)/", access_url)
                if not match:
                    continue
                image_service = f"https://iiif.micr.io/{match.group(1)}"
                image_url = f"{image_service}/full/max/0/default.jpg"
                thumbnail_url = f"{image_service}/full/843,/0/default.jpg"
                info = _get_json(
                    client,
                    f"{image_service}/info.json",
                    None,
                    settings=settings,
                    logger=logger,
                    requests=outcome.requests,
                    provider=provider,
                    label="rijksmuseum_iiif_info",
                )
                width, height = as_int(info.get("width")) or 0, as_int(info.get("height")) or 0
                if width <= 0 or height <= 0:
                    continue
                identifiers = object_record.get("identified_by") or []
                title = next(
                    (_rijksmuseum_label(value) for value in identifiers if isinstance(value, dict) and value.get("type") == "Name" and _rijksmuseum_label(value)),
                    "Rijksmuseum collection object",
                )
                creation = object_record.get("created_by") if isinstance(object_record.get("created_by"), dict) else {}
                makers = creation.get("carried_out_by") or []
                artist = "; ".join(
                    label for label in (_rijksmuseum_label(value) for value in makers if isinstance(value, dict)) if label
                ) or plain_text(creation.get("_label"))
                rights = _rijksmuseum_rights(object_record, visual_record, digital_record)
                rights_text = "; ".join(right["label"] or right["uri"] for right in rights)
                source_page = f"https://id.rijksmuseum.nl/{object_url.rsplit('/', 1)[-1]}"
                license_assessment = (
                    _rijksmuseum_license(rights, title=title, source_page=source_page, artist=artist)
                    if settings.license_gate
                    else _ignored_license(
                        "Rijksmuseum",
                        title=title,
                        source_page=source_page,
                        artist=artist,
                        credit="Rijksmuseum",
                        source_note=f"Rijksmuseum object; rights={rights_text or 'not supplied'}; inspiration only",
                    )
                )
                outcome.candidates.append(
                    _candidate(
                        provider=provider,
                        index=len(outcome.candidates) + 1,
                        title=title,
                        source_page_url=source_page,
                        image_url=image_url,
                        thumbnail_url=thumbnail_url,
                        inspection_url=thumbnail_url,
                        mime="image/jpeg",
                        width=width,
                        height=height,
                        provider_item_id=object_url.rsplit("/", 1)[-1],
                        description=" ".join(part for part in [title, artist, rights_text] if part),
                        categories=[],
                        license_assessment=license_assessment,
                        query=query,
                        allow_artwork=True,
                    )
                )
            except (ProviderError, KeyError, TypeError, ValueError, IndexError) as exc:
                outcome.notes.append(f"Rijksmuseum item skipped: {exc}")
        outcome.notes.append(f"Rijksmuseum returned {len(outcome.candidates)} image candidates")
    finally:
        if owns_client:
            client.close()
    return outcome


def _internet_archive_license(
    metadata: dict[str, Any], *, title: str, source_page: str, artist: str
) -> LicenseAssessment:
    license_url = plain_text(metadata.get("licenseurl") or metadata.get("license_url"))
    rights = plain_text(metadata.get("rights") or metadata.get("license"))
    parsed = urlsplit(license_url)
    host = (parsed.hostname or "").lower()
    path = parsed.path.lower()
    if host in {"creativecommons.org", "www.creativecommons.org"} and path.startswith("/publicdomain/zero/"):
        return _assessment(
            allowed=True,
            reason="allowed: Internet Archive item identifies a Creative Commons CC0 dedication",
            license_id="cc0",
            license_name="CC0 1.0",
            license_url=license_url,
            artist=artist,
            credit="Internet Archive",
            title=title,
            source_page_url=source_page,
            attribution_required=False,
            usage_terms=rights or license_url,
            copyrighted=False,
        )
    if host in {"creativecommons.org", "www.creativecommons.org"} and path.startswith("/publicdomain/mark/"):
        return _assessment(
            allowed=True,
            reason="allowed: Internet Archive item carries the Public Domain Mark",
            license_id="pdm",
            license_name="Public Domain Mark 1.0",
            license_url=license_url,
            artist=artist,
            credit="Internet Archive",
            title=title,
            source_page_url=source_page,
            attribution_required=False,
            usage_terms=rights or license_url,
            copyrighted=False,
        )
    if host in {"creativecommons.org", "www.creativecommons.org"} and re.match(r"^/licenses/by/(2\.0|3\.0|4\.0)/", path):
        if artist:
            version = re.match(r"^/licenses/by/(2\.0|3\.0|4\.0)/", path).group(1)
            return _assessment(
                allowed=True,
                reason=f"allowed: Internet Archive item identifies CC BY {version} and includes creator attribution",
                license_id=f"cc-by-{version}",
                license_name=f"CC BY {version}",
                license_url=license_url,
                artist=artist,
                credit="Internet Archive",
                title=title,
                source_page_url=source_page,
                attribution_required=True,
                usage_terms=rights or license_url,
            )
        return _assessment(
            allowed=False,
            reason="rejected: Internet Archive CC BY record lacks creator attribution",
            license_id="cc-by",
            license_name="CC BY",
            license_url=license_url,
            artist=artist,
            credit="Internet Archive",
            title=title,
            source_page_url=source_page,
            attribution_required=False,
            usage_terms=rights or license_url,
        )
    explicit_pd = "public domain" in rights.lower() and not any(
        phrase in rights.lower() for phrase in ("not public domain", "may be restricted", "unclear")
    )
    return _assessment(
        allowed=explicit_pd,
        reason=(
            "allowed: Internet Archive item explicitly states public domain"
            if explicit_pd
            else "rejected: Internet Archive item has no recognized reusable license statement"
        ),
        license_id="public-domain" if explicit_pd else None,
        license_name="Public domain" if explicit_pd else (rights or None),
        license_url=license_url or None,
        artist=artist,
        credit="Internet Archive",
        title=title,
        source_page_url=source_page,
        attribution_required=False,
        usage_terms=rights or "Rights statement missing",
        copyrighted=False if explicit_pd else None,
    )


def _internet_archive_creator(value: Any) -> str:
    if isinstance(value, list):
        return "; ".join(plain_text(item) for item in value if plain_text(item))
    return plain_text(value)


def search_internet_archive(
    query: str,
    settings: Settings,
    logger: RunLogger,
    client: httpx.Client | None = None,
) -> ProviderOutcome:
    """Search IA image items and retain a suitable still-image file per item."""
    provider = "internet_archive"
    outcome = ProviderOutcome(provider_id=provider, display_name=DISPLAY_NAMES[provider])
    owns_client = client is None
    ia_user_agent = f"{settings.user_agent} AI-model/{settings.vlm_model}"
    client = client or _default_client(settings, {"User-Agent": ia_user_agent})
    escaped_query = query.replace("\\", "\\\\").replace('"', '\\"')
    search_query = f'mediatype:image AND (title:"{escaped_query}" OR description:"{escaped_query}" OR subject:"{escaped_query}")'
    try:
        payload = _get_json(
            client,
            "https://archive.org/advancedsearch.php",
            {
                "q": search_query,
                "fl[]": ["identifier", "title", "creator", "description", "subject", "licenseurl", "rights", "mediatype"],
                "rows": min(max(1, settings.provider_scan_limit), 100),
                "page": 1,
                "output": "json",
            },
            settings=settings,
            logger=logger,
            requests=outcome.requests,
            provider=provider,
            label="internet_archive_search",
        )
        response = payload.get("response") if isinstance(payload.get("response"), dict) else {}
        documents = response.get("docs") if isinstance(response.get("docs"), list) else []
        for item_index, item in enumerate(documents):
            if not isinstance(item, dict):
                continue
            identifier = plain_text(item.get("identifier"))
            if not identifier or item.get("mediatype") != "image":
                continue
            if item_index:
                time.sleep(0.3)
            try:
                item_record = _get_json(
                    client,
                    f"https://archive.org/metadata/{quote(identifier, safe='')}",
                    None,
                    settings=settings,
                    logger=logger,
                    requests=outcome.requests,
                    provider=provider,
                    label="internet_archive_item_metadata",
                )
                metadata = item_record.get("metadata") if isinstance(item_record.get("metadata"), dict) else item
                files = item_record.get("files") if isinstance(item_record.get("files"), list) else []
                image_files = []
                for file_record in files:
                    if not isinstance(file_record, dict):
                        continue
                    name = str(file_record.get("name") or "")
                    lower_name = name.lower()
                    if not lower_name.endswith((".jpg", ".jpeg", ".png")):
                        continue
                    if any(token in lower_name for token in ("_thumb", "_small", "_preview", "__ia_thumb")):
                        continue
                    image_files.append(file_record)
                if not image_files:
                    continue
                chosen_file = max(image_files, key=lambda record: as_int(record.get("size")) or 0)
                filename = str(chosen_file.get("name") or "")
                image_url = f"https://archive.org/download/{quote(identifier, safe='')}/{quote(filename, safe='/') }"
                thumbnail_url = f"https://archive.org/services/img/{quote(identifier, safe='')}"
                width = as_int(chosen_file.get("width")) or 0
                height = as_int(chosen_file.get("height")) or 0
                if width <= 0 or height <= 0:
                    dimensions = _image_dimensions(client, image_url, settings)
                    if dimensions is None:
                        outcome.notes.append(f"Internet Archive item {identifier} skipped: image dimensions could not be read")
                        continue
                    width, height = dimensions
                title = plain_text(metadata.get("title") or item.get("title")) or identifier
                artist = _internet_archive_creator(metadata.get("creator") or item.get("creator"))
                source_page = f"https://archive.org/details/{quote(identifier, safe='')}"
                license_assessment = (
                    _internet_archive_license(metadata, title=title, source_page=source_page, artist=artist)
                    if settings.license_gate
                    else _ignored_license(
                        "Internet Archive",
                        title=title,
                        source_page=source_page,
                        artist=artist,
                        credit="Internet Archive",
                        source_note=(
                            f"Internet Archive item {identifier}; rights="
                            f"{plain_text(metadata.get('rights') or metadata.get('licenseurl')) or 'not supplied'}; inspiration only"
                        ),
                    )
                )
                subjects = metadata.get("subject") or item.get("subject") or []
                categories = [plain_text(value) for value in subjects if plain_text(value)] if isinstance(subjects, list) else [plain_text(subjects)]
                description = " ".join(
                    part
                    for part in [title, artist, plain_text(metadata.get("description") or item.get("description")), *categories]
                    if part
                )
                outcome.candidates.append(
                    _candidate(
                        provider=provider,
                        index=len(outcome.candidates) + 1,
                        title=title,
                        source_page_url=source_page,
                        image_url=image_url,
                        thumbnail_url=thumbnail_url,
                        inspection_url=image_url,
                        mime=_mime_for(image_url),
                        width=width,
                        height=height,
                        provider_item_id=identifier,
                        description=description,
                        categories=categories,
                        license_assessment=license_assessment,
                        query=query,
                        request_headers={"User-Agent": ia_user_agent},
                    )
                )
            except (ProviderError, KeyError, TypeError, ValueError, IndexError) as exc:
                outcome.notes.append(f"Internet Archive item skipped: {exc}")
        outcome.notes.append(f"Internet Archive returned {len(outcome.candidates)} image candidates")
    finally:
        if owns_client:
            client.close()
    return outcome


SEARCHERS: dict[str, Callable[..., ProviderOutcome]] = {
    "wikimedia_commons": search_wikimedia_commons,
    "openverse": search_openverse,
    "met": search_met,
    "artic": search_artic,
    "cleveland": search_cleveland,
    "nasa": search_nasa,
    "loc": search_loc,
    "rijksmuseum": search_rijksmuseum,
    "internet_archive": search_internet_archive,
}


def search_provider(
    provider_id: str,
    query: str,
    settings: Settings,
    logger: RunLogger,
    client: httpx.Client | None = None,
) -> ProviderOutcome:
    provider_id = PROVIDER_ALIASES.get(provider_id.lower(), provider_id)
    searcher = SEARCHERS.get(provider_id)
    if searcher is None:
        raise ProviderError(f"unknown source {provider_id!r}")
    return searcher(query, settings, logger, client)


def normalize_identity_url(url: str | None) -> str:
    if not url:
        return ""
    parsed = urlsplit(str(url).strip())
    if not parsed.scheme or not parsed.netloc:
        return str(url).strip().lower()
    host = parsed.netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    path = parsed.path.rstrip("/") or "/"
    return urlunsplit(("", host, path, "", ""))


def candidate_identity_keys(candidate: Candidate) -> set[str]:
    keys: set[str] = set()
    for value in (candidate.source_page_url, candidate.image_url):
        normalized = normalize_identity_url(value)
        if normalized:
            keys.add("url:" + normalized)
    if candidate.sha1:
        keys.add("sha1:" + candidate.sha1.lower())
    return keys
