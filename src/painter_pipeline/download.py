from __future__ import annotations

import io
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx
from PIL import Image, ImageOps

from .config import Settings
from .models import Candidate
from .runlog import RunLogger
from .selection import SelectionOutcome
from .util import sha1_file, sha256_file, utc_now, write_json


class DownloadError(RuntimeError):
    pass


@dataclass
class DownloadOutcome:
    reference_path: Path
    sidecar_path: Path
    source_path: Path
    metadata: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "reference_path": str(self.reference_path),
            "sidecar_path": str(self.sidecar_path),
            "source_path": str(self.source_path),
            "metadata": self.metadata,
        }


def _alternate_commons_url(candidate: Candidate) -> str | None:
    if not candidate.title.lower().startswith("file:"):
        return None
    filename = candidate.title[5:].strip().replace(" ", "_")
    return "https://commons.wikimedia.org/wiki/Special:Redirect/file/" + quote(filename, safe="()_,'-~")


def _fetch_original(
    url: str,
    settings: Settings,
    expected_mime: str,
    logger: RunLogger | None = None,
    extra_headers: dict[str, str] | None = None,
) -> tuple[bytes, str]:
    headers = {
        "User-Agent": settings.user_agent,
        "Accept": "image/jpeg,image/png,image/*;q=0.8",
    }
    if extra_headers:
        headers.update(extra_headers)
    last_error: Exception | None = None
    retry_statuses = {429, 500, 502, 503, 504}
    with httpx.Client(timeout=httpx.Timeout(120.0, connect=15.0), follow_redirects=True, headers=headers) as client:
        for attempt in range(4):
            delay: float | None = None
            try:
                with client.stream("GET", url) as response:
                    if response.status_code in retry_statuses:
                        retry_after = response.headers.get("retry-after")
                        try:
                            delay = float(retry_after) if retry_after else None
                        except ValueError:
                            delay = None
                        delay = min(30.0, delay if delay is not None else 2.0 * (attempt + 1))
                        last_error = DownloadError(f"HTTP {response.status_code} downloading image")
                        if logger is not None:
                            logger.event(
                                "download_http_retry",
                                f"url={url} status={response.status_code} attempt={attempt + 1}/4 delay_s={delay:g}",
                                url=url,
                                status=response.status_code,
                                attempt=attempt + 1,
                                delay_s=delay,
                            )
                        if attempt == 3:
                            break
                        time.sleep(delay)
                        continue
                    response.raise_for_status()
                    content_type = response.headers.get("content-type", "").split(";")[0].strip().lower()
                    declared = response.headers.get("content-length")
                    if declared and int(declared) > settings.download_max_bytes:
                        raise DownloadError(f"image exceeds {settings.download_max_bytes} bytes per Content-Length")
                    chunks: list[bytes] = []
                    total = 0
                    for chunk in response.iter_bytes():
                        total += len(chunk)
                        if total > settings.download_max_bytes:
                            raise DownloadError(f"image exceeds {settings.download_max_bytes} bytes")
                        chunks.append(chunk)
                    content = b"".join(chunks)
                    if content_type and content_type not in {expected_mime, "application/octet-stream"}:
                        raise DownloadError(
                            f"unexpected Content-Type {content_type!r}; expected {expected_mime!r}"
                        )
                    if not content:
                        raise DownloadError("image download was empty")
                    return content, content_type
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code not in retry_statuses:
                    raise DownloadError(
                        f"HTTP {exc.response.status_code} downloading image; "
                        f"response excerpt: {exc.response.text[:200]!r}"
                    ) from exc
                last_error = exc
            except (httpx.HTTPError, ValueError) as exc:
                last_error = exc
            if attempt < 3 and delay is None:
                time.sleep(1.5 * (attempt + 1))
        raise DownloadError(f"could not download selected image: {last_error}")


def _prepare_reference(content: bytes, source_path: Path, reference_path: Path) -> dict[str, Any]:
    try:
        with Image.open(io.BytesIO(content)) as source:
            source.load()
            source_format = source.format
            source_size = source.size
            source_mode = source.mode
            orientation = source.getexif().get(274)
            image = ImageOps.exif_transpose(source)
            if image.mode in {"RGBA", "LA"} or (image.mode == "P" and "transparency" in image.info):
                rgba = image.convert("RGBA")
                background = Image.new("RGB", rgba.size, (255, 255, 255))
                background.paste(rgba, mask=rgba.getchannel("A"))
                prepared = background
                alpha_note = "composited transparency over white"
            else:
                prepared = image.convert("RGB")
                alpha_note = "converted to RGB"
            prepared.save(reference_path, format="PNG")
            width, height = prepared.size
    except Exception as exc:
        raise DownloadError(f"downloaded bytes are not a usable raster image: {exc}") from exc
    return {
        "source_format": source_format,
        "source_mode": source_mode,
        "source_size": list(source_size),
        "exif_orientation": orientation,
        "operations": [
            "verified and fully decoded original with Pillow",
            f"EXIF transpose (orientation {orientation})" if orientation not in (None, 1) else "no EXIF rotation needed",
            alpha_note,
            "saved lossless RGB PNG for Hydrogen Brush",
        ],
        "width": width,
        "height": height,
    }


def download_selected(
    settings: Settings,
    theme: str,
    run_dir: Path,
    candidate: Candidate,
    selection: SelectionOutcome,
    logger: RunLogger,
) -> DownloadOutcome:
    download_dir = run_dir / "download"
    download_dir.mkdir(parents=True, exist_ok=False)
    extension = ".jpg" if candidate.mime == "image/jpeg" else ".png"
    source_path = download_dir / f"source{extension}"
    reference_path = download_dir / "reference.png"
    sidecar_path = download_dir / "reference.json"

    logger.event(
        "download_started",
        f"id={candidate.id} source_url={candidate.source_page_url} image_url={candidate.image_url}",
        candidate_id=candidate.id,
        source_page_url=candidate.source_page_url,
        image_url=candidate.image_url,
    )
    download_url = candidate.image_url
    alternate_url = _alternate_commons_url(candidate)
    try:
        content, content_type = _fetch_original(
            candidate.image_url,
            settings,
            candidate.mime,
            logger,
            candidate.request_headers,
        )
    except DownloadError as primary_error:
        if not alternate_url or alternate_url == candidate.image_url:
            raise
        logger.event(
            "download_url_fallback",
            f"primary URL failed ({primary_error}); trying Commons Special:Redirect/file",
            primary_error=str(primary_error),
            alternate_url=alternate_url,
        )
        content, content_type = _fetch_original(
            alternate_url,
            settings,
            candidate.mime,
            logger,
            candidate.request_headers,
        )
        download_url = alternate_url
    source_path.write_bytes(content)
    source_sha1 = sha1_file(source_path)
    source_sha256 = sha256_file(source_path)
    sha1_match = bool(candidate.sha1) and source_sha1.lower() == candidate.sha1.lower()
    if candidate.sha1 and not sha1_match:
        raise DownloadError(
            f"downloaded file SHA-1 {source_sha1} does not match {candidate.provider} metadata {candidate.sha1}"
        )
    logger.event(
        "downloaded",
        f"path={source_path.name} bytes={len(content)} sha256={source_sha256} sha1_matches_source={sha1_match} content_type={content_type}",
        candidate_id=candidate.id,
        path=str(source_path),
        bytes=len(content),
        content_type=content_type,
        download_url=download_url,
        sha1=source_sha1,
        sha1_matches_source=sha1_match,
        sha256=source_sha256,
    )
    preparation = _prepare_reference(content, source_path, reference_path)
    if size := preparation.get("source_size"):
        if candidate.provider == "wikimedia_commons" and tuple(size) != (candidate.width, candidate.height):
            raise DownloadError(
                f"observed image size {tuple(size)} does not match Commons metadata {(candidate.width, candidate.height)}"
            )
        if candidate.provider != "wikimedia_commons":
            candidate.width, candidate.height = int(size[0]), int(size[1])
    reference_sha256 = sha256_file(reference_path)
    with Image.open(reference_path) as check:
        check.verify()
    logger.event(
        "reference_prepared",
        f"path=reference.png width={preparation['width']} height={preparation['height']} sha256={reference_sha256}",
        path=str(reference_path),
        width=preparation["width"],
        height=preparation["height"],
        sha256=reference_sha256,
    )

    sidecar: dict[str, Any] = {
        "schema": "painter_reference_sidecar_v1",
        "created_at": utc_now(),
        "run_id": run_dir.name,
        "theme": theme,
        "source": {
            "candidate_id": candidate.id,
            "provider": candidate.provider,
            "provider_item_id": candidate.provider_item_id,
            "title": candidate.title,
            "source_page_url": candidate.source_page_url,
            "image_url": candidate.image_url,
            "download_url": download_url,
            "mime": candidate.mime,
            "width": candidate.width,
            "height": candidate.height,
            "source_sha1": candidate.sha1,
            "download_content_type": content_type,
        },
        "license": candidate.license.to_dict(),
        "attribution": {
            "required": candidate.license.attribution_required,
            "artist": candidate.license.artist,
            "credit": candidate.license.credit,
            "line": candidate.license.attribution_line,
        },
        "selection": {
            "mode": selection.mode,
            "model": selection.model,
            "attempts": selection.attempts,
            "reason": selection.reason,
            "scores": selection.scores,
            "prompt_path": selection.prompt_path,
        },
        "files": {
            "source_download": {
                "path": source_path.name,
                "bytes": len(content),
                "sha256": source_sha256,
                "sha1": source_sha1,
                "sha1_matches_source": sha1_match,
            },
            "reference_png": {
                "path": reference_path.name,
                "width": preparation["width"],
                "height": preparation["height"],
                "bytes": reference_path.stat().st_size,
                "sha256": reference_sha256,
            },
        },
        "preparation": preparation,
    }
    write_json(sidecar_path, sidecar)
    logger.event(
        "sidecar_written",
        f"path={sidecar_path} license={candidate.license.license_name!r} rationale_chars={len(selection.reason)}",
        path=str(sidecar_path),
        source_page_url=candidate.source_page_url,
        license=candidate.license.to_dict(),
        rationale=selection.reason,
    )
    return DownloadOutcome(reference_path=reference_path, sidecar_path=sidecar_path, source_path=source_path, metadata=sidecar)
