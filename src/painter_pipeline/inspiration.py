from __future__ import annotations

import base64
import io
import json
from importlib import resources
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps

from .config import Settings
from .llm import LLMError, LocalLLM, extract_json_object
from .models import Candidate
from .runlog import RunLogger
from .selection import write_prompt_record
from .styles import medium_hint
from .util import sha256_file, utc_now, write_json


class InspirationError(RuntimeError):
    pass


class BriefValidationError(InspirationError):
    pass


def _read_prompt(name: str) -> str:
    return resources.files("painter_pipeline.prompts").joinpath(name).read_text(encoding="utf-8")


def _data_url(path: Path, mime: str = "image/jpeg") -> str:
    return f"data:{mime};base64," + base64.b64encode(path.read_bytes()).decode("ascii")


def _as_string_list(value: Any, field: str, *, min_items: int, max_items: int) -> list[str]:
    if isinstance(value, str):
        items = [part.strip() for part in value.replace("\n", ",").split(",") if part.strip()]
    elif isinstance(value, list):
        items = [" ".join(str(item).split()) for item in value if str(item).strip()]
    else:
        raise BriefValidationError(f"{field} must be a list of strings")
    if not min_items <= len(items) <= max_items:
        raise BriefValidationError(f"{field} must have {min_items}..{max_items} items")
    return items


def validate_brief(payload: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise BriefValidationError("brief must be a JSON object")
    brief: dict[str, Any] = {}
    maximums = {
        "title": 120,
        "subject": 260,
        "setting": 260,
        "composition": 420,
        "viewpoint": 200,
        "lighting": 260,
        "mood": 180,
    }
    for field, maximum in maximums.items():
        text = " ".join(str(payload.get(field, "")).split())
        if not text:
            raise BriefValidationError(f"missing brief field {field}")
        brief[field] = text[:maximum]
    aspect = str(payload.get("aspect", "")).strip().lower()
    if aspect not in {"landscape", "portrait", "square"}:
        raise BriefValidationError("aspect must be landscape, portrait, or square")
    brief["aspect"] = aspect
    brief["palette"] = _as_string_list(payload.get("palette"), "palette", min_items=2, max_items=6)
    brief["key_details"] = _as_string_list(payload.get("key_details"), "key_details", min_items=2, max_items=6)
    brief["avoid"] = _as_string_list(payload.get("avoid"), "avoid", min_items=1, max_items=5)
    image_prompt = " ".join(str(payload.get("image_prompt", "")).split())
    word_count = len(image_prompt.split())
    if not 30 <= word_count <= 110:
        raise BriefValidationError("image_prompt must contain roughly 30-110 words")
    if len(image_prompt) > 1800:
        raise BriefValidationError("image_prompt is too long")
    negative = " ".join(str(payload.get("negative_prompt", "")).split())
    if not negative:
        raise BriefValidationError("negative_prompt is required")
    brief["image_prompt"] = image_prompt
    brief["negative_prompt"] = negative[:800]
    brief["_word_count"] = word_count
    return brief


def _candidate_reference(candidate: Candidate) -> dict[str, Any]:
    return {
        "id": candidate.id,
        "title": candidate.title,
        "description": candidate.description[:900],
        "categories": candidate.categories[:18],
        "provider": candidate.provider,
        "source_page_url": candidate.source_page_url,
    }


def create_inspiration_brief(
    settings: Settings,
    llm: LocalLLM,
    subject: str,
    source_label: str,
    references: list[Candidate],
    prepared_images: list[tuple[Candidate, Path]],
    run_dir: Path,
    logger: RunLogger,
    *,
    style: str = "photorealistic cinematic",
    aspect: str = "auto",
    variation_note: str = "",
) -> dict[str, Any]:
    """Ask the VLM for a new scene brief using several references only as inspiration."""
    system = _read_prompt("inspiration_brief_system.txt").strip()
    template = _read_prompt("inspiration_brief_user.txt")
    reference_json = json.dumps(
        [_candidate_reference(candidate) for candidate in references],
        ensure_ascii=False,
        indent=2,
    )
    image_note = (
        "Reference thumbnails follow in candidate-ID order. They are unlicensed-inspiration inputs only; "
        "no reference image will be supplied to the text-to-image model or to the painter."
        if prepared_images
        else "No thumbnails were available; use only the supplied metadata."
    )
    user = (
        template.replace("<<SUBJECT>>", subject)
        .replace("<<STYLE>>", style)
        .replace("<<MEDIUM>>", medium_hint(style) or "none given; infer the natural medium and texture from the style name")
        .replace("<<ASPECT>>", "art director chooses" if aspect == "auto" else aspect)
        .replace("<<VARIATION>>", variation_note or "independent variation")
        .replace("<<SOURCE>>", source_label)
        .replace("<<REFERENCES_JSON>>", reference_json)
        .replace("<<IMAGE_NOTE>>", image_note)
        .strip()
    )
    if not references:
        system += (
            "\n\nNo reference images are supplied for this request, so ignore every instruction about references "
            "and invent the scene yourself from the subject, style and medium."
        )
        # Inspiration search is switched off: the brief comes from the subject, style and aspect alone.
        user = user.split("Source collection:")[0].rstrip() + (
            "\n\nThere are no reference images or metadata for this request. Invent a fresh, complete scene from "
            "the subject and style alone. The painting engine will only receive your text brief and the image "
            "generated from that text. Return only the JSON object."
        )
    attached = []
    for candidate, path in prepared_images:
        try:
            prepared_path = path.resolve().relative_to(run_dir.resolve()).as_posix()
        except ValueError:
            prepared_path = str(path.resolve())
        attached.append(
            {
                "candidate_id": candidate.id,
                "prepared_path": prepared_path,
                "source_url": candidate.thumbnail_url or candidate.source_page_url,
                "sha256": sha256_file(path),
            }
        )
    base_content: list[dict[str, Any]] = [{"type": "text", "text": user}]
    for candidate, path in prepared_images:
        base_content.append({"type": "text", "text": f"Reference {candidate.id} thumbnail:"})
        base_content.append({"type": "image_url", "image_url": {"url": _data_url(path)}})
    base_content.append({"type": "text", "text": "Return only the JSON object now."})
    write_prompt_record(
        run_dir / "inspiration_prompt.txt",
        system=system,
        user=user,
        attached_images=attached,
    )
    logger.event(
        "inspiration_brief_started",
        f"source={source_label} references={len(references)} thumbnails={len(prepared_images)} "
        f"style={style!r} aspect={aspect} model={settings.vlm_model}",
        source=source_label,
        references=len(references),
        thumbnails=len(prepared_images),
        model=settings.vlm_model,
    )
    feedback: str | None = None
    last_error: Exception | None = None
    for attempt in range(1, settings.selection_attempts + 1):
        user_content = list(base_content)
        if feedback:
            user_content.append({"type": "text", "text": feedback})
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user_content},
        ]
        max_tokens = min(8192, settings.selection_max_tokens * (2 ** (attempt - 1)))
        logger.event(
            "inspiration_llm_request",
            f"attempt={attempt} max_tokens={max_tokens} model={settings.vlm_model}",
            attempt=attempt,
            max_tokens=max_tokens,
        )
        try:
            result = llm.chat(
                messages,
                model=settings.vlm_model,
                max_tokens=max_tokens,
                temperature=settings.idea_temperature,
                timeout=settings.llm_timeout_s,
            )
        except LLMError as exc:
            last_error = exc
            logger.event("inspiration_llm_error", f"attempt={attempt}: {exc}", attempt=attempt)
            feedback = "The local model request failed. Return the required JSON on the next attempt."
            continue
        write_json(run_dir / f"inspiration_response_attempt{attempt}.json", result.raw)
        logger.event(
            "inspiration_llm_response",
            f"attempt={attempt} elapsed_s={result.elapsed_s} finish_reason={result.finish_reason} "
            f"content_chars={len(result.content)} reasoning_chars={len(result.reasoning)}",
            attempt=attempt,
            elapsed_s=result.elapsed_s,
            finish_reason=result.finish_reason,
            usage=result.usage,
        )
        try:
            if not result.content.strip():
                raise BriefValidationError("model returned no final JSON content (possibly exhausted reasoning tokens)")
            payload = extract_json_object(result.content)
            repair_notes = payload.pop("_json_repair_notes", None)
            brief = validate_brief(payload)
            brief["style"] = style.strip() or "photorealistic cinematic"
            if aspect in {"landscape", "portrait", "square"}:
                brief["aspect"] = aspect
            record = {
                "schema": "painter_inspiration_brief_v1",
                "created_at": utc_now(),
                "model": settings.vlm_model,
                "attempts": attempt,
                "subject": subject,
                "provider": source_label,
                "style": brief["style"],
                "variation": variation_note,
                "reference_ids": [candidate.id for candidate in references],
                "reference_urls": [candidate.source_page_url for candidate in references],
                "reference_thumbnails": [item["prepared_path"] for item in attached],
                "prompt_path": "inspiration_prompt.txt",
                "brief": brief,
                "json_repair_notes": repair_notes or [],
            }
            write_json(run_dir / "brief.json", record)
            logger.event(
                "inspiration_brief_ready",
                f"title={brief['title']!r} style={brief['style']!r} aspect={brief['aspect']} "
                f"prompt_words={brief.get('_word_count')} attempts={attempt}",
                title=brief["title"],
                aspect=brief["aspect"],
                attempts=attempt,
                prompt_words=brief.get("_word_count"),
            )
            return record
        except (BriefValidationError, LLMError, ValueError) as exc:
            last_error = exc
            logger.event(
                "inspiration_brief_attempt_rejected",
                f"attempt={attempt}: {exc}",
                attempt=attempt,
                error=str(exc),
            )
            feedback = (
                f"Your previous reply could not be used: {exc}. "
                "Return exactly one JSON object matching the schema. "
                "image_prompt must be 50-70 words and describe an original scene."
            )
    raise InspirationError(f"could not create inspiration brief: {last_error}")


def _prepared_thumbnail(path: Path, destination: Path, max_side: int = 448) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(path) as source:
        source.load()
        image = ImageOps.exif_transpose(source).convert("RGB")
        image.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
        image.save(destination, format="JPEG", quality=88)
    return destination


def choose_generated_candidate(
    settings: Settings,
    llm: LocalLLM,
    brief_record: dict[str, Any],
    candidates: list[dict[str, Any]],
    run_dir: Path,
    logger: RunLogger,
) -> dict[str, Any]:
    """Choose the best generated candidate, or return chosen_id null when all are unusable."""
    if not candidates:
        raise InspirationError("no generated candidates were supplied to the quality check")
    system = _read_prompt("generated_quality_system.txt").strip()
    template = _read_prompt("generated_quality_user.txt")
    brief = brief_record["brief"]
    user = template.replace("<<BRIEF_JSON>>", json.dumps(brief, ensure_ascii=False, indent=2)).strip()
    thumbs_dir = run_dir / "generated" / "thumbs"
    prepared: list[tuple[dict[str, Any], Path]] = []
    for candidate in candidates:
        candidate_id = str(candidate["id"])
        thumb_path = _prepared_thumbnail(Path(candidate["path"]), thumbs_dir / f"{candidate_id}.jpg")
        prepared.append((candidate, thumb_path))
    attached = [
        {
            "candidate_id": str(candidate["id"]),
            "prepared_path": path.relative_to(run_dir).as_posix(),
            "source_url": candidate["path"],
            "sha256": sha256_file(path),
        }
        for candidate, path in prepared
    ]
    base_content: list[dict[str, Any]] = [{"type": "text", "text": user}]
    for candidate, path in prepared:
        base_content.append({"type": "text", "text": f"Generated candidate {candidate['id']}:"})
        base_content.append({"type": "image_url", "image_url": {"url": _data_url(path)}})
    base_content.append({"type": "text", "text": "Return only the JSON object now."})
    write_prompt_record(
        run_dir / "generated_selection_prompt.txt",
        system=system,
        user=user,
        attached_images=attached,
    )
    by_id = {str(candidate["id"]): candidate for candidate in candidates}
    feedback: str | None = None
    last_error: Exception | None = None
    for attempt in range(1, settings.selection_attempts + 1):
        content = list(base_content)
        if feedback:
            content.append({"type": "text", "text": feedback})
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": content},
        ]
        max_tokens = min(8192, settings.selection_max_tokens * (2 ** (attempt - 1)))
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
            feedback = "The local model request failed. Return the required JSON on the next attempt."
            logger.event("generated_selection_llm_error", f"attempt={attempt}: {exc}", attempt=attempt)
            continue
        write_json(run_dir / f"generated_selection_response_attempt{attempt}.json", result.raw)
        logger.event(
            "generated_selection_response",
            f"attempt={attempt} elapsed_s={result.elapsed_s} finish_reason={result.finish_reason} "
            f"content_chars={len(result.content)}",
            attempt=attempt,
            elapsed_s=result.elapsed_s,
            finish_reason=result.finish_reason,
        )
        try:
            if not result.content.strip():
                raise InspirationError("model returned no final JSON content")
            payload = extract_json_object(result.content)
            repair_notes = payload.pop("_json_repair_notes", None)
            chosen_id = payload.get("chosen_id")
            if chosen_id is not None and str(chosen_id) not in by_id:
                raise InspirationError(f"chosen_id {chosen_id!r} is not one of the supplied generated IDs")
            reason = " ".join(str(payload.get("reason", "")).split())
            if chosen_id is not None and len(reason) < 10:
                raise InspirationError("a chosen candidate needs a visual reason")
            scores_raw = payload.get("scores") if isinstance(payload.get("scores"), dict) else {}
            scores: dict[str, int] = {}
            if chosen_id is not None:
                for field in ("clarity", "composition", "contrast", "painting_feasibility"):
                    value = scores_raw.get(field)
                    if isinstance(value, bool) or not isinstance(value, (int, float)) or float(value) != int(value):
                        raise InspirationError(f"scores.{field} must be an integer from 1 to 5")
                    value = int(value)
                    if not 1 <= value <= 5:
                        raise InspirationError(f"scores.{field} is outside 1..5")
                    scores[field] = value
            record = {
                "schema": "painter_generated_selection_v1",
                "created_at": utc_now(),
                "model": settings.vlm_model,
                "attempts": attempt,
                "chosen_id": None if chosen_id is None else str(chosen_id),
                "reason": reason,
                "scores": scores,
                "problems": payload.get("problems") if isinstance(payload.get("problems"), list) else [],
                "candidates": [
                    {"id": str(item["id"]), "path": str(item["path"]), "seed": item.get("seed")}
                    for item in candidates
                ],
                "prompt_path": "generated_selection_prompt.txt",
                "json_repair_notes": repair_notes or [],
            }
            write_json(run_dir / "generated_selection.json", record)
            logger.event(
                "generated_selection_ready",
                f"chosen_id={record['chosen_id']} reason={reason!r} attempts={attempt}",
                chosen_id=record["chosen_id"],
                reason=reason,
                attempts=attempt,
            )
            return record
        except (InspirationError, ValueError, LLMError) as exc:
            last_error = exc
            feedback = (
                f"Your previous reply could not be used: {exc}. Return exactly one JSON object matching the schema. "
                "Use a supplied generated ID or null; scores must be integers 1-5."
            )
            logger.event(
                "generated_selection_attempt_rejected",
                f"attempt={attempt}: {exc}",
                attempt=attempt,
                error=str(exc),
            )
    raise InspirationError(f"generated candidate selection failed: {last_error}")
