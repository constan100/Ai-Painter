from __future__ import annotations

import hashlib
import json
import shutil
import traceback
from collections import Counter, defaultdict, deque
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from PIL import Image

from .config import load_settings
from .filtering import filter_candidates
from .gallery_viewer import GalleryPaintingView
from .ideas import format_ideas_for_console, generate_ideas, prompt_for_idea
from .image_generation import (
    compare_generated_to_references,
    deterministic_seed,
    generate_with_lease,
    setup_generation_size,
)
from .inspiration import choose_generated_candidate, create_inspiration_brief
from .llm import LocalLLM
from .multi_pipeline import _error_dict, _filter_log, _paint_source, _source_paths
from .output_tools import (
    build_contact_sheet,
    build_output_bundle,
    write_inspiration_board_html,
)
from .pipeline import PipelineError, PipelineFailure, _git_state, new_run_dir
from .providers import (
    DISPLAY_NAMES,
    ProviderOutcome,
    candidate_identity_keys,
    parse_source_ids,
    search_provider,
)
from .runlog import RunLogger
from .selection import fetch_vlm_thumbnails
from .util import utc_now, write_json


DEFAULT_STYLE = "expressive painterly oil study"


def _write_inspiration_candidates(
    source_dir: Path,
    theme: str,
    outcome: ProviderOutcome,
    approved: list[Any],
    rejected: list[Any],
    shortlist: list[Any],
) -> None:
    write_json(
        source_dir / "candidates.json",
        {
            "schema": "painter_inspiration_candidates_v1",
            "created_at": utc_now(),
            "theme": theme,
            "provider": outcome.provider_id,
            "display_name": outcome.display_name,
            "policy": (
                "Inspiration only: source licenses are recorded only when available and are not gated. "
                "Technical suitability filters still apply. Source pixels are never sent to the painter."
            ),
            "shortlist_ids": [c.id for c in shortlist],
            "approved_ids": [c.id for c in approved],
            "rejected_ids": [c.id for c in rejected],
            "candidates": [c.to_dict() for c in sorted(outcome.candidates, key=lambda c: c.first_seen_order)],
        },
    )


def _make_gallery_cards(ready: list[dict[str, Any]], style: str) -> list[dict[str, Any]]:
    cards: list[dict[str, Any]] = []
    for state in ready:
        brief = state["brief"]
        chosen = state["chosen_generated"]
        providers = sorted({str(item.get("provider")) for item in state.get("inspiration_references", []) if item.get("provider")})
        cards.append(
            {
                "slug": state["concept_id"],
                "provider_id": state["concept_id"],
                "provider": state["display_name"],
                "title": brief["title"],
                "candidate_id": chosen["id"],
                "source_url": f"Inspired by {len(state.get('inspiration_items', []))} board ideas · {', '.join(providers) or 'shared board'}",
                "license_text": f"Style: {style} · AI-generated original reference",
                "work_dir": state["source_dir"],
                "reference_path": state["painting_reference_path"],
                "style": style,
                "seed": chosen.get("seed"),
                "prompt": brief.get("image_prompt", ""),
                "inspiration_items": [
                    {
                        "title": item.get("title", ""),
                        "source_url": item.get("source_url", ""),
                        "image_path": item.get("image_path", ""),
                    }
                    for item in state.get("inspiration_items", [])
                ],
            }
        )
    return cards


def _inspiration_drawings(states: list[dict[str, Any]], style: str) -> list[dict[str, Any]]:
    drawings: list[dict[str, Any]] = []
    for state in states:
        if state.get("status") != "completed":
            continue
        final_export = state.get("final_export") or {}
        paint = state.get("paint") or {}
        artifacts = state.get("artifacts") or _source_paths(Path(state["source_dir"]))
        chosen = state.get("chosen_generated") or {}
        brief = state.get("brief") or {}
        selection = state.get("generated_selection") or {}
        drawings.append(
            {
                "source": state["concept_id"],
                "provider": state["display_name"],
                "concept_id": state["concept_id"],
                "title": brief.get("title"),
                "style": style,
                "reference_board_ids": state.get("reference_board_ids", []),
                "reference_urls": state.get("brief_record", {}).get("reference_urls", []),
                "generated_reference": state.get("painting_reference_path"),
                "seed": chosen.get("seed"),
                "image_prompt": brief.get("image_prompt"),
                "rationale": selection.get("reason"),
                "originality_check": chosen.get("similarity"),
                "final_png": str(final_export.get("path") or artifacts["final_png"]),
                "relative_final_png": f"concepts/{state['concept_id']}/final.png",
                "painted_ora": artifacts["painted_ora"],
                "result_json": artifacts["result_json"],
                "elapsed_s": state.get("elapsed_s"),
                "paint_duration_s": paint.get("duration_s"),
                "width": final_export.get("width") or (paint.get("outputs") or {}).get("oil_png", {}).get("width"),
                "height": final_export.get("height") or (paint.get("outputs") or {}).get("oil_png", {}).get("height"),
                "sha256": final_export.get("sha256"),
            }
        )
    return drawings


def _finalize_generated_only(state: dict[str, Any]) -> dict[str, Any]:
    """Use the VLM-selected generated reference as the final image."""
    source_dir = Path(str(state["source_dir"]))
    artifacts = state.get("artifacts") or _source_paths(source_dir)
    reference_value = state.get("painting_reference_path") or artifacts.get("reference_png")
    reference = Path(str(reference_value))
    if not reference.is_file():
        raise FileNotFoundError(f"Generated reference is missing for {state.get('concept_id')}: {reference}")
    final_path = source_dir / "final.png"
    shutil.copyfile(reference, final_path)
    with Image.open(final_path) as final_image:
        width, height = final_image.size
    state["status"] = "completed"
    state["elapsed_s"] = 0.0
    state["paint"] = {
        "mode": "generated_image_only",
        "skipped_oil_painting": True,
        "duration_s": 0.0,
    }
    state["final_export"] = {
        "path": str(final_path),
        "width": width,
        "height": height,
        "sha256": hashlib.sha256(final_path.read_bytes()).hexdigest(),
    }
    artifacts["final_png"] = str(final_path)
    state["artifacts"] = artifacts
    write_json(source_dir / "result.json", state)
    return state


def _plan_concept_bundles(
    source_order: list[str],
    source_buckets: dict[str, dict[str, Any]],
    *,
    requested_concepts: int,
) -> tuple[list[list[dict[str, Any]]], int]:
    queues: dict[str, deque[dict[str, Any]]] = {}
    total_refs = 0
    for provider_id in source_order:
        entries = source_buckets.get(provider_id, {}).get("board_entries", [])
        if entries:
            queues[provider_id] = deque(entries)
            total_refs += len(entries)
    available_sources = [provider_id for provider_id in source_order if queues.get(provider_id)]
    if not available_sources:
        return [], 0
    wanted = requested_concepts or min(4, len(available_sources))
    wanted = max(1, wanted)
    # A concept gets 1-3 references. If the user asks for many concepts from a small
    # board, use fewer references per concept so every concept gets a distinct set.
    refs_per_concept = min(3, max(1, total_refs // wanted))
    wanted = min(wanted, max(1, total_refs // refs_per_concept))
    bundles: list[list[dict[str, Any]]] = []
    for concept_index in range(wanted):
        rotated = available_sources[concept_index % len(available_sources) :] + available_sources[
            : concept_index % len(available_sources)
        ]
        bundle: list[dict[str, Any]] = []
        for provider_id in rotated:
            if len(bundle) >= refs_per_concept:
                break
            if queues[provider_id]:
                bundle.append(queues[provider_id].popleft())
        if len(bundle) < refs_per_concept:
            for provider_id in rotated:
                while queues[provider_id] and len(bundle) < refs_per_concept:
                    bundle.append(queues[provider_id].popleft())
        if bundle:
            bundles.append(bundle)
    return bundles, refs_per_concept


def run_inspiration_pipeline(
    theme: str | None,
    *,
    mode_override: str | None = None,
    workspace: Path | None = None,
    echo: bool = True,
    argv: list[str] | None = None,
    idea_count: int | None = None,
    idea_number: int | None = None,
    open_viewer: bool | None = None,
    paint_max_side: int | None = None,
    concurrency: int | None = None,
    source_ids: str | list[str] | tuple[str, ...] | None = None,
    style: str | None = None,
    aspect: str | None = None,
    concept_count: int | None = None,
    oil_painting: bool | None = None,
) -> dict[str, Any]:
    if theme is not None:
        theme = " ".join(theme.split())
        if not theme:
            raise ValueError("theme must not be empty")
    interactive = theme is None
    settings = load_settings(mode_override=mode_override, workspace=workspace)
    requested_max_side = int(settings.paint_max_side if paint_max_side is None else paint_max_side)
    if requested_max_side < 256:
        raise ValueError("paint resolution must be at least 256 pixels")
    requested_concurrency = int(settings.multi_paint_concurrency if concurrency is None else concurrency)
    if requested_concurrency < 1:
        raise ValueError("parallel paint count must be at least 1")
    if settings.multi_candidates_per_source < 1 or settings.provider_scan_limit < 1:
        raise ValueError("candidate-per-source and provider scan limits must be at least 1")
    if settings.imagegen_candidates < 1:
        raise ValueError("PAINTER_IMAGEGEN_CANDIDATES must be at least 1")
    if settings.imagegen_steps < 1:
        raise ValueError("PAINTER_IMAGEGEN_STEPS must be at least 1")
    if settings.imagegen_hires_steps < 1:
        raise ValueError("PAINTER_IMAGEGEN_HIRES_STEPS must be at least 1")
    if settings.imagegen_hires_max_side < 0:
        raise ValueError("PAINTER_IMAGEGEN_HIRES_MAX_SIDE must be zero or positive")
    if not 0.0 < settings.imagegen_hires_denoise <= 1.0:
        raise ValueError("PAINTER_IMAGEGEN_HIRES_DENOISE must be in (0, 1]")
    style_value = (settings.style if style is None else style).strip()[:200] or DEFAULT_STYLE
    aspect_value = (settings.imagegen_aspect if aspect is None else aspect).strip().lower()
    if aspect_value not in {"auto", "landscape", "portrait", "square"}:
        raise ValueError("aspect must be auto, landscape, portrait, or square")
    requested_concepts = int(settings.concept_count if concept_count is None else concept_count)
    if requested_concepts < 0:
        raise ValueError("concept count must be zero (auto) or a positive number")
    source_order = parse_source_ids(source_ids if source_ids is not None else settings.multi_sources)
    oil_painting_value = bool(settings.oil_painting if oil_painting is None else oil_painting)
    hires_enabled = settings.imagegen_backend == "sd_cpp" and settings.imagegen_hires
    reference_max_side = (
        max(int(settings.imagegen_max_side), min(requested_max_side, int(settings.imagegen_hires_max_side)))
        if hires_enabled
        else int(settings.imagegen_max_side)
    )
    run_dir = new_run_dir(settings, theme)
    logger = RunLogger(run_dir, echo=echo)
    result: dict[str, Any] = {
        "schema": "painter_inspiration_result_v2",
        "status": "running",
        "flow": "shared_board_inspiration_generation",
        "license_gate": bool(settings.license_gate),
        "run_id": run_dir.name,
        "theme": theme,
        "interactive": interactive,
        "style": style_value,
        "imagegen_aspect": aspect_value,
        "concept_count_requested": requested_concepts,
        "oil_painting": oil_painting_value,
        "paint_max_side_requested": requested_max_side,
        "parallel_paint_requested": requested_concurrency,
        "started_at": utc_now(),
        "selection_mode_requested": settings.selection_mode,
        "sources_requested": source_order,
        "imagegen_requested": {
            "backend": settings.imagegen_backend,
            "model": settings.imagegen_model,
            "device": settings.imagegen_device,
            "candidates_per_concept": settings.imagegen_candidates,
            "steps": settings.imagegen_steps,
            "guidance": settings.imagegen_guidance,
            "max_side": settings.imagegen_max_side,
            "reference_max_side": reference_max_side,
            "hires": hires_enabled,
            "hires_max_side": settings.imagegen_hires_max_side,
            "hires_steps": settings.imagegen_hires_steps,
            "hires_denoise": settings.imagegen_hires_denoise,
            "hires_upscaler": settings.imagegen_hires_upscaler,
            "sampling_method": settings.imagegen_sampling_method,
            "refiner_model": settings.imagegen_refiner_model or None,
            "similarity_threshold": settings.imagegen_similarity_threshold,
        },
    }
    logger.event(
        "run_started",
        f"run_id={run_dir.name} flow=shared_board theme={theme!r} sources={','.join(source_order)} "
        f"style={style_value!r} aspect={aspect_value} concepts={requested_concepts or 'auto'} "
        f"selector_language_model={settings.vlm_model} imagegen={settings.imagegen_model} license_gate={settings.license_gate}",
        run_id=run_dir.name,
        theme=theme,
        style=style_value,
        settings=settings.to_public_dict(),
        cli_argv=argv or [],
        sources=source_order,
    )
    viewer: GalleryPaintingView | None = None
    source_states: list[dict[str, Any]] = []
    concept_states: list[dict[str, Any]] = []
    try:
        repo_state = _git_state(settings.hydrogen_dir)
        result["hydrogen_repo"] = repo_state
        logger.event(
            "hydrogen_repo",
            f"commit={repo_state.get('commit')} working_tree_clean={repo_state.get('working_tree_clean')} path={settings.hydrogen_dir}",
            **repo_state,
        )
        with LocalLLM(settings) as llm:
            display_title = theme
            if theme is None:
                requested_count = settings.idea_count if idea_count is None else int(idea_count)
                if requested_count < 1:
                    raise PipelineError("idea count must be at least 1")
                ideas = generate_ideas(settings, llm, run_dir, logger, count=requested_count)
                result["idea_generation"] = {
                    "model": settings.text_model,
                    "temperature": settings.idea_temperature,
                    "requested_count": requested_count,
                    "ideas": ideas,
                    "ideas_file": "ideas.json",
                    "prompt_file": "ideas_prompt.txt",
                }
                print(format_ideas_for_console(ideas), flush=True)
                if idea_number is None:
                    print("\nYou choose the subject. Everything after that is automatic.", flush=True)
                    chosen_idea = prompt_for_idea(ideas)
                    selection_method = "typed"
                else:
                    if not 1 <= idea_number <= len(ideas):
                        raise PipelineError(f"idea number {idea_number} is outside 1..{len(ideas)}")
                    chosen_idea = ideas[idea_number - 1]
                    print(f"\nPreselected idea {chosen_idea['number']}: {chosen_idea['title']}", flush=True)
                    selection_method = "cli_option"
                theme = chosen_idea["search_query"]
                display_title = chosen_idea["title"]
                result["theme"] = theme
                result["subject"] = display_title
                result["idea_selection"] = {
                    "number": chosen_idea["number"],
                    "idea": chosen_idea,
                    "method": selection_method,
                }
                write_json(run_dir / "idea_selection.json", result["idea_selection"])
                logger.event(
                    "idea_selected",
                    f"number={chosen_idea['number']} title={chosen_idea['title']!r} search_query={theme!r} "
                    f"difficulty={chosen_idea['difficulty']} method={selection_method}",
                    number=chosen_idea["number"],
                    title=chosen_idea["title"],
                    search_query=theme,
                    difficulty=chosen_idea["difficulty"],
                    method=selection_method,
                )
            assert theme is not None
            result["subject"] = display_title
            source_buckets: dict[str, dict[str, Any]] = {}
            seen_identities: dict[str, str] = {}
            for source_index, provider_id in enumerate(source_order, start=1):
                display_name = DISPLAY_NAMES[provider_id]
                source_dir = run_dir / "sources" / provider_id
                source_dir.mkdir(parents=True, exist_ok=False)
                child_logger = RunLogger(source_dir, echo=False)
                state: dict[str, Any] = {
                    "schema": "painter_inspiration_source_v2",
                    "provider_id": provider_id,
                    "display_name": display_name,
                    "source_index": source_index,
                    "source_dir": str(source_dir),
                    "theme": theme,
                    "status": "searching",
                    "artifacts": _source_paths(source_dir),
                }
                source_states.append(state)
                result["sources"] = source_states
                logger.event(
                    "source_search_started",
                    f"{source_index}/{len(source_order)} provider={provider_id} label={display_name} query={theme!r}",
                    provider=provider_id,
                    query=theme,
                )
                try:
                    outcome = search_provider(provider_id, theme, settings, child_logger)
                    state["status"] = "filtering"
                    write_json(
                        source_dir / "provider_search.json",
                        {
                            "schema": "painter_provider_search_v1",
                            "created_at": utc_now(),
                            "provider": provider_id,
                            "display_name": display_name,
                            "query": theme,
                            "requests": outcome.requests,
                            "notes": outcome.notes,
                            "raw_candidate_count": len(outcome.candidates),
                        },
                    )
                    raw_candidates = outcome.candidates
                    state["candidate_count"] = len(raw_candidates)
                    approved, rejected = filter_candidates(
                        raw_candidates, settings, enforce_license=settings.license_gate
                    )
                    _filter_log(child_logger, raw_candidates)
                    shortlist: list[Any] = []
                    deduped: list[Any] = []
                    for candidate in approved:
                        keys = candidate_identity_keys(candidate)
                        conflict = next((seen_identities[key] for key in keys if key in seen_identities), None)
                        if conflict is not None:
                            candidate.approved = False
                            candidate.filter_reasons.append(f"duplicate of source {conflict}")
                            deduped.append(candidate)
                            continue
                        shortlist.append(candidate)
                        for key in keys:
                            seen_identities[key] = provider_id
                        if len(shortlist) >= settings.multi_candidates_per_source:
                            break
                    if deduped:
                        rejected = [*rejected, *deduped]
                    approved_unique = [candidate for candidate in approved if candidate.approved]
                    state["approved_count"] = len(approved_unique)
                    state["duplicate_count"] = len(deduped)
                    state["shortlist_ids"] = [c.id for c in shortlist]
                    _write_inspiration_candidates(
                        source_dir, theme, outcome, approved_unique, rejected, shortlist
                    )
                    reason_counts = Counter(
                        reason for candidate in rejected for reason in candidate.filter_reasons
                    )
                    state["filter"] = {
                        "discovered": len(raw_candidates),
                        "approved": len(approved_unique),
                        "rejected": len(rejected),
                        "shortlist": len(shortlist),
                        "duplicates": len(deduped),
                        "rejection_reason_counts": dict(reason_counts),
                    }
                    logger.event(
                        "source_search_complete",
                        f"provider={provider_id} discovered={len(raw_candidates)} approved={len(approved_unique)} "
                        f"rejected={len(rejected)} shortlist={len(shortlist)} duplicates={len(deduped)}",
                        provider=provider_id,
                        discovered=len(raw_candidates),
                        approved=len(approved_unique),
                        rejected=len(rejected),
                        shortlist=[c.id for c in shortlist],
                    )
                    if not shortlist:
                        state["status"] = "skipped"
                        state["reason"] = "no suitable candidates after filtering/deduplication"
                        logger.event("source_skipped", f"provider={provider_id}: {state['reason']}", provider=provider_id)
                        write_json(source_dir / "result.json", state)
                        continue
                    prepared = fetch_vlm_thumbnails(settings, shortlist, source_dir, child_logger)
                    prepared_by_id = {candidate.id: (candidate, path) for candidate, path in prepared}
                    thumbnails = []
                    for candidate in shortlist:
                        if candidate.id not in prepared_by_id:
                            continue
                        thumbnails.append(
                            {
                                "candidate_id": candidate.id,
                                "title": candidate.title,
                                "path": str(prepared_by_id[candidate.id][1]),
                            }
                        )
                    state["inspiration_references"] = [
                        {
                            "candidate_id": c.id,
                            "title": c.title,
                            "source_page_url": c.source_page_url,
                            "provider": c.provider,
                            "provider_item_id": c.provider_item_id,
                            "thumbnail_url": c.thumbnail_url,
                        }
                        for c in shortlist
                    ]
                    state["reference_thumbnails"] = thumbnails
                    state["board_reference_count"] = len(thumbnails)
                    if not thumbnails:
                        state["status"] = "skipped"
                        state["reason"] = "no reference thumbnail could be prepared for the shared board"
                        logger.event("source_skipped", f"provider={provider_id}: {state['reason']}", provider=provider_id)
                        write_json(source_dir / "result.json", state)
                        continue
                    state["status"] = "inspiration_ready"
                    source_buckets[provider_id] = {
                        "shortlist": shortlist,
                        "prepared_by_id": prepared_by_id,
                    }
                    logger.event(
                        "inspiration_references_ready",
                        f"provider={provider_id} references={len(shortlist)} thumbnails={len(thumbnails)}",
                        provider=provider_id,
                        references=len(shortlist),
                        thumbnails=len(thumbnails),
                    )
                except Exception as exc:
                    state["status"] = "failed"
                    state["error"] = _error_dict(exc)
                    logger.event(
                        "source_failed",
                        f"provider={provider_id} {type(exc).__name__}: {exc}; see {source_dir / 'run.log'}",
                        provider=provider_id,
                        error_type=type(exc).__name__,
                        error=str(exc),
                    )
                    child_logger.event(
                        "source_failed",
                        f"provider={provider_id} {type(exc).__name__}: {exc}",
                        provider=provider_id,
                        error=str(exc),
                        traceback=traceback.format_exc(),
                    )
                    write_json(source_dir / "result.json", state)

            # ----- Shared inspiration board -----
            board_entries: list[dict[str, Any]] = []
            for state in source_states:
                bucket = source_buckets.get(state["provider_id"])
                if not bucket:
                    continue
                for thumb in state.get("reference_thumbnails", []):
                    candidate, path = bucket["prepared_by_id"][thumb["candidate_id"]]
                    board_id = f"ref_{len(board_entries) + 1:02d}"
                    try:
                        thumbnail_rel = path.resolve().relative_to(run_dir.resolve()).as_posix()
                    except ValueError:
                        thumbnail_rel = str(path)
                    entry = {
                        "record": {
                            "board_id": board_id,
                            "candidate_id": candidate.id,
                            "provider": state["provider_id"],
                            "provider_label": state["display_name"],
                            "title": candidate.title,
                            "source_page_url": candidate.source_page_url,
                            "thumbnail": thumbnail_rel,
                            "rank_in_source": len(bucket.setdefault("board_entries", [])) + 1,
                        },
                        "candidate": candidate,
                        "path": path,
                    }
                    board_entries.append(entry)
                    bucket["board_entries"].append(entry)
                state["board_entry_ids"] = [
                    entry["record"]["board_id"]
                    for entry in board_entries
                    if entry["record"]["provider"] == state["provider_id"]
                ]
            if not board_entries:
                raise PipelineError(
                    "No inspiration thumbnail reached the shared board. See source logs under "
                    f"{run_dir / 'sources'}"
                )
            bundles, refs_per_concept = _plan_concept_bundles(
                source_order, source_buckets, requested_concepts=requested_concepts
            )
            if not bundles:
                raise PipelineError("The shared inspiration board produced no concept bundles")
            used_by_concept: dict[str, list[str]] = defaultdict(list)
            for index, bundle in enumerate(bundles, start=1):
                for entry in bundle:
                    used_by_concept[entry["record"]["board_id"]].append(f"concept_{index}")
            for state in source_states:
                if state.get("status") == "inspiration_ready":
                    used = any(
                        entry["record"]["board_id"] in used_by_concept
                        for entry in board_entries
                        if entry["record"]["provider"] == state["provider_id"]
                    )
                    state["status"] = "board_used" if used else "board_reserve"
            board: dict[str, Any] = {
                "schema": "painter_inspiration_board_v1",
                "created_at": utc_now(),
                "subject": display_title or theme,
                "theme": theme,
                "style": style_value,
                "requested_aspect": aspect_value,
                "source_order": source_order,
                "reference_count": len(board_entries),
                "concept_count": len(bundles),
                "references_per_concept": refs_per_concept,
                "references": [
                    {**entry["record"], "used_in_concepts": used_by_concept.get(entry["record"]["board_id"], [])}
                    for entry in board_entries
                ],
                "concepts": [],
            }
            logger.event(
                "board_ready",
                f"references={len(board_entries)} sources={len(source_buckets)} concepts={len(bundles)} "
                f"refs_per_concept={refs_per_concept} style={style_value!r}",
                references=len(board_entries),
                concepts=len(bundles),
                refs_per_concept=refs_per_concept,
                style=style_value,
            )

            # ----- VLM briefs, one per cross-source concept -----
            bundles_ready: list[tuple[int, list[dict[str, Any]]]] = []
            for concept_index, bundle in enumerate(bundles, start=1):
                concept_id = f"concept_{concept_index}"
                concept_dir = run_dir / "concepts" / concept_id
                concept_dir.mkdir(parents=True, exist_ok=False)
                child_logger = RunLogger(concept_dir, echo=False)
                provider_labels = sorted({entry["record"]["provider_label"] for entry in bundle})
                state = {
                    "schema": "painter_inspiration_concept_v1",
                    "concept_id": concept_id,
                    "provider_id": concept_id,
                    "display_name": f"Concept {concept_index}",
                    "concept_index": concept_index,
                    "source_dir": str(concept_dir),
                    "status": "briefing",
                    "reference_board_ids": [entry["record"]["board_id"] for entry in bundle],
                    "source_providers": provider_labels,
                    "inspiration_items": [
                        {
                            "board_id": entry["record"]["board_id"],
                            "candidate_id": entry["record"]["candidate_id"],
                            "title": entry["record"]["title"],
                            "source_url": entry["record"]["source_page_url"],
                            "provider": entry["record"]["provider"],
                            "image_path": str(entry["path"]),
                        }
                        for entry in bundle
                    ],
                    "reference_thumbnails": [
                        {
                            "candidate_id": entry["record"]["candidate_id"],
                            "title": entry["record"]["title"],
                            "path": str(entry["path"]),
                        }
                        for entry in bundle
                    ],
                    "artifacts": _source_paths(concept_dir),
                }
                concept_states.append(state)
                result["concepts"] = concept_states
                board_concept = {
                    "concept_id": concept_id,
                    "title": None,
                    "source_providers": provider_labels,
                    "reference_board_ids": state["reference_board_ids"],
                    "status": "briefing",
                }
                board["concepts"].append(board_concept)
                logger.event(
                    "concept_brief_started",
                    f"concept={concept_id} references={len(bundle)} sources={','.join(provider_labels)} style={style_value!r}",
                    concept_id=concept_id,
                    references=[entry["record"]["board_id"] for entry in bundle],
                    sources=provider_labels,
                )
                try:
                    variation_note = (
                        f"Concept {concept_index} of {len(bundles)}. Combine ideas from {', '.join(provider_labels)}. "
                        "Make this variation distinct from the other concepts on the shared board."
                    )
                    brief_record = create_inspiration_brief(
                        settings,
                        llm,
                        display_title or theme,
                        "Shared inspiration board",
                        [entry["candidate"] for entry in bundle],
                        [(entry["candidate"], Path(entry["path"])) for entry in bundle],
                        concept_dir,
                        child_logger,
                        style=style_value,
                        aspect=aspect_value,
                        variation_note=variation_note,
                    )
                    state["brief_record"] = brief_record
                    state["brief"] = brief_record["brief"]
                    state["status"] = "brief_ready"
                    board_concept["title"] = brief_record["brief"]["title"]
                    board_concept["status"] = "briefed"
                    bundles_ready.append((concept_index, bundle))
                    logger.event(
                        "concept_brief_created",
                        f"concept={concept_id} title={brief_record['brief']['title']!r} "
                        f"sources={','.join(provider_labels)} style={style_value!r}",
                        concept_id=concept_id,
                        title=brief_record["brief"]["title"],
                        sources=provider_labels,
                        style=style_value,
                    )
                except Exception as exc:
                    state["status"] = "failed"
                    state["error"] = _error_dict(exc)
                    board_concept["status"] = "failed"
                    logger.event(
                        "concept_brief_failed",
                        f"concept={concept_id} {type(exc).__name__}: {exc}",
                        concept_id=concept_id,
                        error_type=type(exc).__name__,
                        error=str(exc),
                    )
                    child_logger.event(
                        "concept_brief_failed",
                        f"concept={concept_id} {type(exc).__name__}: {exc}",
                        concept_id=concept_id,
                        error=str(exc),
                        traceback=traceback.format_exc(),
                    )
                    write_json(concept_dir / "result.json", state)
            board_path = run_dir / "inspiration_board.json"
            board_html_path = run_dir / "inspiration_board.html"
            write_json(board_path, board)
            try:
                write_inspiration_board_html(run_dir, board, board_html_path)
            except Exception as exc:
                logger.event("board_html_warning", f"could not write the inspiration board page: {exc}", error=str(exc))
            result["inspiration_board"] = {
                "reference_count": len(board_entries),
                "concept_count": len(bundles),
                "references_per_concept": refs_per_concept,
            }
            brief_ready = [state for state in concept_states if state.get("status") == "brief_ready"]
            if not brief_ready:
                raise PipelineError("No concept produced an inspiration brief")

            # ----- Text-only generation jobs -----
            jobs: list[dict[str, Any]] = []
            for state in brief_ready:
                brief = state["brief"]
                width, height = setup_generation_size(brief.get("aspect"), settings.imagegen_max_side)
                jobs_for_concept: list[dict[str, Any]] = []
                prompt_text = (
                    brief["image_prompt"].rstrip()
                    + f"\n\nArtistic style: {style_value}."
                )
                for candidate_index in range(1, settings.imagegen_candidates + 1):
                    job_id = f"{state['concept_id']}-{candidate_index}"
                    seed = deterministic_seed(
                        run_dir.name, state["concept_id"], style_value, aspect_value, candidate_index
                    )
                    output_path = Path(state["source_dir"]) / "generated" / f"candidate_{candidate_index}.png"
                    jobs_for_concept.append(
                        {
                            "job_id": job_id,
                            "seed": seed,
                            "output": str(output_path),
                            "width": width,
                            "height": height,
                            "highres_max_side": reference_max_side,
                        }
                    )
                    jobs.append(
                        {
                            "job_id": job_id,
                            "prompt": prompt_text,
                            "negative_prompt": brief.get("negative_prompt", ""),
                            "seed": seed,
                            "width": width,
                            "height": height,
                            "highres_max_side": reference_max_side,
                            "steps": settings.imagegen_steps,
                            "guidance": settings.imagegen_guidance,
                            "output": str(output_path),
                            "concept_id": state["concept_id"],
                            "candidate_index": candidate_index,
                            "style": style_value,
                        }
                    )
                state["generation_jobs"] = jobs_for_concept
            logger.event(
                "imagegen_batch_requested",
                f"concepts={len(brief_ready)} jobs={len(jobs)} model={settings.imagegen_model} "
                f"candidates_per_concept={settings.imagegen_candidates} style={style_value!r} "
                f"aspect={aspect_value} max_side={settings.imagegen_max_side} reference_target={reference_max_side}",
                concepts=[state["concept_id"] for state in brief_ready],
                jobs=len(jobs),
                style=style_value,
                aspect=aspect_value,
                model=settings.imagegen_model,
            )
            try:
                imagegen_payload = generate_with_lease(settings, jobs, run_dir, logger)
            except Exception as exc:
                for state in brief_ready:
                    state["status"] = "failed"
                    state["error"] = _error_dict(exc)
                    write_json(Path(state["source_dir"]) / "result.json", state)
                raise PipelineError(
                    f"Local image generation failed: {exc}. No source photo was used as a fallback."
                ) from exc
            result["imagegen"] = imagegen_payload
            by_job = {
                str(item.get("job_id")): item
                for item in imagegen_payload.get("jobs", [])
                if isinstance(item, dict)
            }

            # ----- Similarity gate and VLM quality selection -----
            for state in brief_ready:
                source_dir = Path(state["source_dir"])
                child_logger = RunLogger(source_dir, echo=False)
                try:
                    candidate_entries: list[dict[str, Any]] = []
                    generation_errors: list[dict[str, Any]] = []
                    for index, job in enumerate(state["generation_jobs"], start=1):
                        job_result = by_job.get(job["job_id"])
                        output = Path(job["output"])
                        if not job_result or not job_result.get("ok") or not output.is_file():
                            generation_errors.append(
                                {
                                    "job_id": job["job_id"],
                                    "error": (job_result or {}).get("error") or "output file missing",
                                }
                            )
                            continue
                        similarity = compare_generated_to_references(
                            output,
                            state.get("reference_thumbnails", []),
                            threshold=settings.imagegen_similarity_threshold,
                        )
                        candidate_entries.append(
                            {
                                "id": f"generated_{index}",
                                "job_id": job["job_id"],
                                "path": str(output),
                                "seed": job["seed"],
                                "width": job["width"],
                                "height": job["height"],
                                "similarity": similarity,
                            }
                        )
                    state["generated_candidates"] = candidate_entries
                    state["imagegen_errors"] = generation_errors
                    acceptable = [
                        entry for entry in candidate_entries
                        if not entry["similarity"].get("near_copy")
                    ]
                    state["near_copies"] = [
                        {"id": entry["id"], "similarity": entry["similarity"]}
                        for entry in candidate_entries
                        if entry["similarity"].get("near_copy")
                    ]
                    logger.event(
                        "imagegen_originality_checked",
                        f"concept={state['concept_id']} candidates={len(candidate_entries)} accepted={len(acceptable)} "
                        f"near_copies={len(state['near_copies'])} threshold={settings.imagegen_similarity_threshold}",
                        concept_id=state["concept_id"],
                        candidates=len(candidate_entries),
                        accepted=len(acceptable),
                        near_copies=len(state["near_copies"]),
                    )
                    if not acceptable:
                        raise PipelineError(
                            "all generated candidates were rejected as near-copies of reference thumbnails or generation failed"
                        )
                    generated_selection = choose_generated_candidate(
                        settings, llm, state["brief_record"], acceptable, source_dir, child_logger
                    )
                    state["generated_selection"] = generated_selection
                    if generated_selection.get("chosen_id") is None:
                        raise PipelineError(
                            "the VLM rejected every generated candidate: "
                            + str(generated_selection.get("reason") or "no reason supplied")
                        )
                    chosen_generated = next(
                        entry for entry in acceptable if entry["id"] == generated_selection["chosen_id"]
                    )
                    state["chosen_generated"] = chosen_generated
                    reference_dir = source_dir / "download"
                    reference_dir.mkdir(exist_ok=False)
                    reference_path = reference_dir / "reference.png"
                    with Image.open(chosen_generated["path"]) as generated_image:
                        generated_image.convert("RGB").save(reference_path, format="PNG")
                    sidecar = {
                        "schema": "painter_inspiration_reference_v2",
                        "created_at": utc_now(),
                        "run_id": run_dir.name,
                        "subject": display_title or theme,
                        "style": style_value,
                        "concept_id": state["concept_id"],
                        "display_name": state["display_name"],
                        "origin": "ai_generated_from_text_brief",
                        "source_pixels_used_by_generator": False,
                        "source_pixels_used_by_painter": False,
                        "generated_file": str(chosen_generated["path"]),
                        "seed": chosen_generated["seed"],
                        "image_prompt_with_style": next(
                            job["prompt"] for job in jobs if job["job_id"] == chosen_generated["job_id"]
                        ),
                        "image_prompt": state["brief"]["image_prompt"],
                        "brief": state["brief"],
                        "generated_selection": generated_selection,
                        "originality_check": chosen_generated["similarity"],
                        "reference_board_ids": state["reference_board_ids"],
                        "inspiration_references": state["inspiration_items"],
                        "files": {
                            "reference_png": {
                                "path": reference_path.name,
                                "bytes": reference_path.stat().st_size,
                            }
                        },
                    }
                    write_json(reference_dir / "reference.json", sidecar)
                    state["painting_reference_path"] = str(reference_path)
                    state["candidate_summary"] = {
                        "candidate_id": chosen_generated["id"],
                        "title": state["brief"]["title"],
                        "source_url": (
                            f"AI-generated from text; inspired by {len(state.get('inspiration_items', []))} "
                            "shared-board references"
                        ),
                        "rationale": generated_selection.get("reason", ""),
                        "scores": generated_selection.get("scores", {}),
                        "seed": chosen_generated["seed"],
                        "image_prompt": state["brief"]["image_prompt"],
                        "style": style_value,
                    }
                    state["status"] = "ready"
                    logger.event(
                        "generated_reference_ready",
                        f"concept={state['concept_id']} title={state['brief']['title']!r} "
                        f"seed={chosen_generated['seed']} similarity={chosen_generated['similarity'].get('hamming_distance')}/64 "
                        f"style={style_value!r} reference={reference_path}",
                        concept_id=state["concept_id"],
                        title=state["brief"]["title"],
                        seed=chosen_generated["seed"],
                        reference_path=str(reference_path),
                        similarity=chosen_generated["similarity"],
                        style=style_value,
                    )
                except Exception as exc:
                    state["status"] = "failed"
                    state["error"] = _error_dict(exc)
                    child_logger.event(
                        "concept_failed",
                        f"concept={state['concept_id']} {type(exc).__name__}: {exc}",
                        concept_id=state["concept_id"],
                        error=str(exc),
                        traceback=traceback.format_exc(),
                    )
                    logger.event(
                        "generated_reference_failed",
                        f"concept={state['concept_id']} {type(exc).__name__}: {exc}",
                        concept_id=state["concept_id"],
                        error_type=type(exc).__name__,
                        error=str(exc),
                    )
                    write_json(source_dir / "result.json", state)
            for board_concept in board["concepts"]:
                matching = next(
                    (state for state in concept_states if state["concept_id"] == board_concept["concept_id"]),
                    None,
                )
                if matching:
                    board_concept["status"] = matching.get("status")
                    board_concept["title"] = (matching.get("brief") or {}).get("title")
            write_json(board_path, board)
            try:
                write_inspiration_board_html(run_dir, board, board_html_path)
            except Exception as exc:
                logger.event("board_html_warning", f"could not update the inspiration board page: {exc}", error=str(exc))
            ready = [state for state in concept_states if state.get("status") == "ready"]
            if not ready:
                raise PipelineError("No generated reference passed originality and quality checks")
            result["concepts"] = concept_states

            # ----- Optional oil painting, otherwise generated finals -----
            viewer = None
            worker_count = 0
            if oil_painting_value:
                cards = _make_gallery_cards(ready, style_value)
                viewer = GalleryPaintingView(
                    run_dir,
                    display_title or theme,
                    cards,
                    logger,
                    open_browser=settings.open_viewer if open_viewer is None else open_viewer,
                    refresh_s=settings.viewer_refresh_s,
                    linger_s=settings.viewer_linger_s,
                    studio_url=f"http://{settings.studio_host}:{settings.studio_port}/",
                )
                viewer.start()
                worker_count = min(requested_concurrency, len(ready))
                logger.event(
                    "parallel_paint_started",
                    f"concepts={','.join(state['concept_id'] for state in ready)} workers={worker_count} max_side={requested_max_side}",
                    concepts=[state["concept_id"] for state in ready],
                    workers=worker_count,
                    max_side=requested_max_side,
                )
                with ThreadPoolExecutor(max_workers=worker_count, thread_name_prefix="painter-concept") as pool:
                    futures = {
                        pool.submit(
                            _paint_source,
                            state,
                            settings,
                            logger,
                            viewer,
                            requested_max_side,
                        ): state["concept_id"]
                        for state in ready
                    }
                    for future in as_completed(futures):
                        concept_id = futures[future]
                        try:
                            future.result()
                        except Exception as exc:
                            logger.event(
                                "paint_worker_exception",
                                f"concept={concept_id} {type(exc).__name__}: {exc}",
                                concept_id=concept_id,
                                error=str(exc),
                            )
            else:
                logger.event(
                    "oil_painting_skipped",
                    "Oil painting is off; the chosen generated references will be the final images.",
                )
                for state in ready:
                    try:
                        _finalize_generated_only(state)
                    except Exception as exc:
                        state["status"] = "failed"
                        state["error"] = _error_dict(exc)
                        logger.event(
                            "generated_final_failed",
                            f"concept={state['concept_id']} {type(exc).__name__}: {exc}",
                            concept_id=state["concept_id"],
                            error=str(exc),
                        )
                        write_json(Path(state["source_dir"]) / "result.json", state)
            drawings = _inspiration_drawings(concept_states, style_value)
            failed_concepts = [state["concept_id"] for state in concept_states if state.get("status") == "failed"]
            failed_sources = [state["provider_id"] for state in source_states if state.get("status") == "failed"]
            skipped_sources = [state["provider_id"] for state in source_states if state.get("status") == "skipped"]
            contact_sheet = build_contact_sheet(
                drawings,
                run_dir / "contact-sheet.jpg",
                subject=display_title or theme,
                style=style_value,
                oil_painting=oil_painting_value,
            )
            result["sources"] = source_states
            result["concepts"] = concept_states
            result["paintings"] = drawings
            result["summary"] = {
                "requested_sources": len(source_order),
                "inspiration_sources_ready": len(source_buckets),
                "board_references": len(board_entries),
                "concepts_planned": len(bundles),
                "concepts_briefed": len(brief_ready),
                "completed_paintings": len(drawings),
                "completed_images": len(drawings),
                "oil_painting": oil_painting_value,
                "failed_concepts": failed_concepts,
                "failed_sources": failed_sources,
                "skipped_sources": skipped_sources,
                "parallel_workers": worker_count,
                "max_side": requested_max_side,
                "generated_candidates": len(jobs),
                "imagegen_device": imagegen_payload.get("device"),
                "imagegen_model": imagegen_payload.get("model"),
                "style": style_value,
                "aspect_override": aspect_value,
            }
            artifacts: dict[str, Any] = {
                "run_dir": str(run_dir),
                "run_log": str(run_dir / "run.log"),
                "events_jsonl": str(run_dir / "events.jsonl"),
                "result_json": str(run_dir / "result.json"),
                "live_html": str(run_dir / "live.html"),
                "sources_dir": str(run_dir / "sources"),
                "concepts_dir": str(run_dir / "concepts"),
                "imagegen_jobs": str(run_dir / "imagegen_jobs.json"),
                "imagegen_results": str(run_dir / "imagegen_results.json"),
                "imagegen_log": str(run_dir / "imagegen_worker.log"),
                "inspiration_board": str(board_path),
                "inspiration_board_html": str(board_html_path),
                "contact_sheet": str(contact_sheet) if contact_sheet else None,
                "output_zip": str(run_dir / "paintings.zip"),
                "concept_results": {
                    state["concept_id"]: str(Path(state["source_dir"]) / "result.json")
                    for state in concept_states
                },
                "source_results": {
                    state["provider_id"]: str(Path(state["source_dir"]) / "result.json")
                    for state in source_states
                },
            }
            result["artifacts"] = artifacts
            if oil_painting_value:
                result["live_view"] = {
                    "mode": "gallery_sse_partial_update",
                    "poll_s": settings.viewer_refresh_s,
                    "max_side": requested_max_side,
                    "parallel_workers": worker_count,
                    "preview_fps": settings.preview_fps,
                    "preview_max_side": settings.preview_max_side,
                    "reference": "AI-generated image from a text-only brief",
                    "style": style_value,
                }
            else:
                result["live_view"] = {
                    "mode": "generated_images_only",
                    "parallel_workers": 0,
                    "reference": "AI-generated image from a text-only brief",
                    "style": style_value,
                }
            if drawings:
                result["status"] = "partial" if failed_concepts or failed_sources else "completed"
            else:
                result["status"] = "failed"
                result["error"] = {"type": "PaintBatchError", "message": "Every ready painting failed"}
            result["completed_at"] = utc_now()
            write_json(run_dir / "result.json", result)
            if drawings:
                try:
                    bundle_path = build_output_bundle(
                        run_dir, result, run_dir / "paintings.zip", contact_sheet=contact_sheet
                    )
                    result["artifacts"]["output_zip"] = str(bundle_path)
                    write_json(run_dir / "result.json", result)
                except Exception as exc:
                    logger.event("output_bundle_warning", f"could not build paintings.zip: {exc}", error=str(exc))
                    result["artifacts"]["output_zip"] = None
            if viewer is not None:
                try:
                    viewer.finish(result=result, error=None if drawings else "Every painting failed")
                except Exception as exc:
                    logger.event("gallery_viewer_warning", f"could not finalize the gallery: {exc}", error=str(exc))
                viewer = None
            logger.event(
                "run_completed",
                f"status={result['status']} concepts={len(ready)} completed={len(drawings)} "
                f"failed_concepts={','.join(failed_concepts) or 'none'} "
                f"failed_sources={','.join(failed_sources) or 'none'} "
                f"style={style_value!r} gallery={run_dir / 'live.html'}",
                run_id=run_dir.name,
                status=result["status"],
                completed=len(drawings),
                failed_concepts=failed_concepts,
                failed_sources=failed_sources,
                style=style_value,
                gallery=str(run_dir / "live.html"),
            )
            if not drawings:
                raise PipelineError("Every ready painting failed; see concept paint logs")
            return result
    except Exception as exc:
        if result["status"] == "running":
            result["status"] = "failed"
        if "error" not in result:
            result["error"] = _error_dict(exc)
        result["completed_at"] = utc_now()
        if source_states:
            result["sources"] = source_states
        if concept_states:
            result["concepts"] = concept_states
        write_json(run_dir / "result.json", result)
        if viewer is not None:
            try:
                viewer.finish(error=f"{type(exc).__name__}: {exc}")
            except Exception:
                pass
            viewer = None
        logger.event(
            "run_failed",
            f"{type(exc).__name__}: {exc}",
            error_type=type(exc).__name__,
            error=str(exc),
            traceback=traceback.format_exc(),
        )
        raise PipelineFailure(str(exc), run_dir=run_dir) from exc
