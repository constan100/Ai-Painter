from __future__ import annotations

import base64
import io
from importlib import resources
from pathlib import Path
from typing import Any

import httpx
from PIL import Image

from .config import Settings
from .llm import LLMError, LocalLLM, extract_json_object
from .models import Candidate
from .runlog import RunLogger
from .util import parse_bool, sha256_file, utc_now, write_json
from .wikimedia import CommonsClient


class WatermarkCheckError(RuntimeError):
    pass


def _check_prompt() -> str:
    return resources.files("painter_pipeline.prompts").joinpath("watermark_check.txt").read_text(encoding="utf-8").strip()


def validate_watermark_payload(payload: dict[str, Any]) -> tuple[bool, str]:
    verdict = parse_bool(payload.get("watermark_present"))
    if verdict is None:
        raise WatermarkCheckError("watermark_present must be a JSON boolean")
    evidence = " ".join(str(payload.get("evidence", "")).split())
    if not evidence:
        raise WatermarkCheckError("watermark check response lacks evidence")
    return verdict, evidence


def _inspection_image(
    settings: Settings,
    commons: CommonsClient,
    candidate: Candidate,
    destination: Path,
    logger: RunLogger,
) -> tuple[Path, str | None]:
    urls: list[str | None] = [candidate.inspection_url]
    if candidate.provider == "wikimedia_commons":
        try:
            info = commons.fetch_imageinfo([candidate.title], thumb_width=settings.watermark_check_width).get(candidate.title)
            if info and info.get("thumburl"):
                urls.append(str(info["thumburl"]))
        except Exception as exc:
            logger.event("watermark_preview_warning", f"high-resolution Commons thumbnail failed: {exc}", candidate_id=candidate.id)
    urls.extend([candidate.image_url, candidate.thumbnail_url])
    seen: set[str] = set()
    used_url: str | None = None
    data: bytes | None = None
    with httpx.Client(
        timeout=httpx.Timeout(settings.http_timeout_s, connect=15.0),
        follow_redirects=True,
        headers={"User-Agent": settings.user_agent, "Accept": "image/jpeg,image/png"},
    ) as client:
        for url in urls:
            if not url or url in seen:
                continue
            seen.add(url)
            try:
                response = client.get(url, headers=candidate.request_headers or None)
                if response.status_code == 200 and response.content:
                    data = response.content
                    used_url = url
                    break
                logger.event(
                    "watermark_preview_warning",
                    f"inspection image HTTP {response.status_code} from {url}",
                    candidate_id=candidate.id,
                )
            except httpx.HTTPError as exc:
                logger.event("watermark_preview_warning", f"inspection image request failed: {exc}", candidate_id=candidate.id)
    if data is None:
        raise WatermarkCheckError(f"could not fetch an inspection image for {candidate.id}")
    try:
        with Image.open(io.BytesIO(data)) as source:
            source.load()
            image = source.convert("RGB")
            image.thumbnail((settings.watermark_check_width, settings.watermark_check_width), Image.Resampling.LANCZOS)
            destination.parent.mkdir(parents=True, exist_ok=True)
            image.save(destination, format="JPEG", quality=90, optimize=False)
    except Exception as exc:
        raise WatermarkCheckError(f"could not prepare inspection image: {exc}") from exc
    return destination, used_url


def verify_candidate_watermark(
    settings: Settings,
    llm: LocalLLM,
    commons: CommonsClient,
    candidate: Candidate,
    run_dir: Path,
    logger: RunLogger,
) -> dict[str, Any]:
    if settings.watermark_check_attempts < 1:
        raise WatermarkCheckError("watermark check attempts must be at least 1")
    check_dir = run_dir / "watermark_checks"
    preview_path, preview_url = _inspection_image(
        settings,
        commons,
        candidate,
        check_dir / f"{candidate.id}_inspection.jpg",
        logger,
    )
    logger.event(
        "watermark_check_started",
        f"id={candidate.id} model={settings.vlm_model} width={settings.watermark_check_width} inspection={preview_path.name}",
        candidate_id=candidate.id,
        title=candidate.title,
        model=settings.vlm_model,
        inspection_path=str(preview_path),
        inspection_source_url=preview_url,
    )
    prompt = _check_prompt()
    data_url = "data:image/jpeg;base64," + base64.b64encode(preview_path.read_bytes()).decode("ascii")
    last_error: Exception | None = None
    for attempt in range(1, settings.watermark_check_attempts + 1):
        max_tokens = min(2048, 1024 * (2 ** (attempt - 1)))
        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            }
        ]
        try:
            result = llm.chat(
                messages,
                model=settings.vlm_model,
                max_tokens=max_tokens,
                temperature=0.0,
                timeout=settings.llm_timeout_s,
            )
        except LLMError as exc:
            last_error = exc
            logger.event("watermark_check_request_failed", f"id={candidate.id} attempt={attempt}: {exc}", candidate_id=candidate.id)
            break
        write_json(run_dir / f"watermark_check_{candidate.id}_attempt{attempt}.json", result.raw)
        logger.event(
            "watermark_check_response",
            f"id={candidate.id} attempt={attempt} elapsed_s={result.elapsed_s} finish_reason={result.finish_reason} "
            f"content_chars={len(result.content)} reasoning_chars={len(result.reasoning)}",
            candidate_id=candidate.id,
            attempt=attempt,
            elapsed_s=result.elapsed_s,
            finish_reason=result.finish_reason,
            usage=result.usage,
        )
        try:
            if not result.content.strip():
                if result.finish_reason == "length":
                    raise WatermarkCheckError("model exhausted max_tokens before producing its verdict")
                raise WatermarkCheckError("model returned no verdict content")
            payload = extract_json_object(result.content)
            repair_notes = payload.pop("_json_repair_notes", None)
            verdict, evidence = validate_watermark_payload(payload)
            record = {
                "schema": "painter_watermark_check_v1",
                "created_at": utc_now(),
                "candidate_id": candidate.id,
                "title": candidate.title,
                "model": settings.vlm_model,
                "attempts": attempt,
                "inspection_width": settings.watermark_check_width,
                "inspection_path": str(preview_path),
                "inspection_source_url": preview_url,
                "inspection_sha256": sha256_file(preview_path),
                "watermark_present": verdict,
                "evidence": evidence,
                "json_repair_notes": repair_notes or [],
            }
            write_json(run_dir / f"watermark_check_{candidate.id}.json", record)
            logger.event(
                "watermark_check_result",
                f"id={candidate.id} watermark_present={verdict} evidence={evidence!r} attempts={attempt}",
                candidate_id=candidate.id,
                watermark_present=verdict,
                evidence=evidence,
                attempts=attempt,
                inspection_path=str(preview_path),
            )
            return record
        except (WatermarkCheckError, LLMError) as exc:
            last_error = exc
            logger.event("watermark_check_attempt_rejected", f"id={candidate.id} attempt={attempt}: {exc}", candidate_id=candidate.id)
    raise WatermarkCheckError(f"watermark check failed for {candidate.id}: {last_error}")
