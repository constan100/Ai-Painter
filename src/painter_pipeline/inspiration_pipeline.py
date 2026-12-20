from __future__ import annotations

import json
import traceback
from collections import Counter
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
from .inspiration import (
    choose_generated_candidate,
    create_inspiration_brief,
)
from .llm import LocalLLM
from .multi_pipeline import _error_dict, _filter_log, _paint_source, _source_paths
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


def _make_gallery_cards(ready: list[dict[str, Any]]) -> list[dict[str, Any]]:
    cards: list[dict[str, Any]] = []
    for state in ready:
        brief = state["brief"]
        cards.append(
            {
                "slug": state["provider_id"],
                "provider_id": state["provider_id"],
                "provider": state["display_name"],
                "title": brief["title"],
                "candidate_id": state["generated_selection"]["chosen_id"],
                "source_url": f"Generated from a new brief · inspired by {len(state.get('inspiration_references', []))} reference ideas",
                "license_text": "AI-generated original reference · source licenses not used",
                "work_dir": state["source_dir"],
                "reference_path": state["painting_reference_path"],
            }
        )
    return cards


def _inspiration_drawings(source_states: list[dict[str, Any]]) -> list[dict[str, Any]]:
    drawings: list[dict[str, Any]] = []
    for state in source_states:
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
                "source": state["provider_id"],
                "provider": state["display_name"],
                "title": brief.get("title"),
                "reference_urls": state.get("brief_record", {}).get("reference_urls", []),
                "generated_reference": state.get("painting_reference_path"),
                "seed": chosen.get("seed"),
                "image_prompt": brief.get("image_prompt"),
                "rationale": selection.get("reason"),
                "originality_check": chosen.get("similarity"),
                "final_png": str(final_export.get("path") or artifacts["final_png"]),
                "relative_final_png": f"sources/{state['provider_id']}/final.png",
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
    requested_concurrency = int(
        settings.multi_paint_concurrency if concurrency is None else concurrency
    )
    if requested_concurrency < 1:
        raise ValueError("parallel paint count must be at least 1")
    if settings.multi_candidates_per_source < 1 or settings.provider_scan_limit < 1:
        raise ValueError("candidate-per-source and provider scan limits must be at least 1")
    if settings.imagegen_candidates < 1:
        raise ValueError("PAINTER_IMAGEGEN_CANDIDATES must be at least 1")
    if settings.imagegen_steps < 1:
        raise ValueError("PAINTER_IMAGEGEN_STEPS must be at least 1")
    source_order = parse_source_ids(source_ids if source_ids is not None else settings.multi_sources)
    run_dir = new_run_dir(settings, theme)
    logger = RunLogger(run_dir, echo=echo)
    result: dict[str, Any] = {
        "schema": "painter_inspiration_result_v1",
        "status": "running",
        "flow": "unlicensed_inspiration_generation",
        "license_gate": bool(settings.license_gate),
        "run_id": run_dir.name,
        "theme": theme,
        "interactive": interactive,
        "paint_max_side_requested": requested_max_side,
        "parallel_paint_requested": requested_concurrency,
        "started_at": utc_now(),
        "selection_mode_requested": settings.selection_mode,
        "sources_requested": source_order,
        "imagegen_requested": {
            "backend": settings.imagegen_backend,
            "model": settings.imagegen_model,
            "device": settings.imagegen_device,
            "candidates_per_source": settings.imagegen_candidates,
            "steps": settings.imagegen_steps,
            "guidance": settings.imagegen_guidance,
            "max_side": settings.imagegen_max_side,
            "similarity_threshold": settings.imagegen_similarity_threshold,
        },
    }
    logger.event(
        "run_started",
        f"run_id={run_dir.name} flow=inspiration_generator theme={theme!r} sources={','.join(source_order)} "
        f"selector_language_model={settings.vlm_model} imagegen={settings.imagegen_model} "
        f"license_gate={settings.license_gate}",
        run_id=run_dir.name,
        theme=theme,
        settings=settings.to_public_dict(),
        cli_argv=argv or [],
        sources=source_order,
    )
    viewer: GalleryPaintingView | None = None
    source_states: list[dict[str, Any]] = []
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
            chosen_idea: dict[str, Any] | None = None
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
            seen_identities: dict[str, str] = {}
            for source_index, provider_id in enumerate(source_order, start=1):
                display_name = DISPLAY_NAMES[provider_id]
                source_dir = run_dir / "sources" / provider_id
                source_dir.mkdir(parents=True, exist_ok=False)
                child_logger = RunLogger(source_dir, echo=False)
                state: dict[str, Any] = {
                    "schema": "painter_inspiration_source_v1",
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
                    thumbnails = [
                        {
                            "candidate_id": candidate.id,
                            "title": candidate.title,
                            "path": str(path),
                        }
                        for candidate, path in prepared
                    ]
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
                    logger.event(
                        "inspiration_references_ready",
                        f"provider={provider_id} references={len(shortlist)} thumbnails={len(thumbnails)}",
                        provider=provider_id,
                        references=len(shortlist),
                        thumbnails=len(thumbnails),
                    )
                    brief_record = create_inspiration_brief(
                        settings,
                        llm,
                        display_title or theme,
                        display_name,
                        shortlist,
                        prepared,
                        source_dir,
                        child_logger,
                    )
                    state["brief_record"] = brief_record
                    state["brief"] = brief_record["brief"]
                    state["status"] = "brief_ready"
                    logger.event(
                        "inspiration_brief_created",
                        f"provider={provider_id} title={brief_record['brief']['title']!r} aspect={brief_record['brief']['aspect']}",
                        provider=provider_id,
                        title=brief_record["brief"]["title"],
                        aspect=brief_record["brief"]["aspect"],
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
            brief_ready = [state for state in source_states if state.get("status") == "brief_ready"]
            if not brief_ready:
                raise PipelineError(
                    "No source produced an inspiration brief. See source logs under "
                    f"{run_dir / 'sources'}"
                )

            jobs: list[dict[str, Any]] = []
            for state in brief_ready:
                brief = state["brief"]
                width, height = setup_generation_size(brief.get("aspect"), settings.imagegen_max_side)
                jobs_for_source: list[dict[str, Any]] = []
                for candidate_index in range(1, settings.imagegen_candidates + 1):
                    job_id = f"{state['provider_id']}-{candidate_index}"
                    seed = deterministic_seed(run_dir.name, state["provider_id"], candidate_index)
                    output_path = Path(state["source_dir"]) / "generated" / f"candidate_{candidate_index}.png"
                    jobs_for_source.append(
                        {
                            "job_id": job_id,
                            "seed": seed,
                            "output": str(output_path),
                            "width": width,
                            "height": height,
                        }
                    )
                    jobs.append(
                        {
                            "job_id": job_id,
                            "prompt": brief["image_prompt"],
                            "negative_prompt": brief.get("negative_prompt", ""),
                            "seed": seed,
                            "width": width,
                            "height": height,
                            "steps": settings.imagegen_steps,
                            "guidance": settings.imagegen_guidance,
                            "output": str(output_path),
                            "source": state["provider_id"],
                            "candidate_index": candidate_index,
                        }
                    )
                state["generation_jobs"] = jobs_for_source
            logger.event(
                "imagegen_batch_requested",
                f"sources={len(brief_ready)} jobs={len(jobs)} model={settings.imagegen_model} "
                f"candidates_per_source={settings.imagegen_candidates} max_side={settings.imagegen_max_side}",
                sources=[state["provider_id"] for state in brief_ready],
                jobs=len(jobs),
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
                    if generation_errors:
                        child_logger.event(
                            "imagegen_partial_failure",
                            f"provider={state['provider_id']} failed_jobs={len(generation_errors)}",
                            provider=state["provider_id"],
                            errors=generation_errors,
                        )
                    acceptable = [
                        entry
                        for entry in candidate_entries
                        if not entry["similarity"].get("near_copy")
                    ]
                    state["near_copies"] = [
                        {"id": entry["id"], "similarity": entry["similarity"]}
                        for entry in candidate_entries
                        if entry["similarity"].get("near_copy")
                    ]
                    logger.event(
                        "imagegen_originality_checked",
                        f"provider={state['provider_id']} candidates={len(candidate_entries)} "
                        f"accepted={len(acceptable)} near_copies={len(state['near_copies'])} "
                        f"threshold={settings.imagegen_similarity_threshold}",
                        provider=state["provider_id"],
                        candidates=len(candidate_entries),
                        accepted=len(acceptable),
                        near_copies=len(state["near_copies"]),
                    )
                    if not acceptable:
                        raise PipelineError(
                            "all generated candidates were rejected as near-copies of reference thumbnails "
                            "or generation failed"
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
                        "schema": "painter_inspiration_reference_v1",
                        "created_at": utc_now(),
                        "run_id": run_dir.name,
                        "subject": display_title or theme,
                        "provider": state["provider_id"],
                        "display_name": state["display_name"],
                        "origin": "ai_generated_from_text_brief",
                        "source_pixels_used_by_generator": False,
                        "source_pixels_used_by_painter": False,
                        "generated_file": str(chosen_generated["path"]),
                        "seed": chosen_generated["seed"],
                        "image_prompt": state["brief"]["image_prompt"],
                        "brief": state["brief"],
                        "generated_selection": generated_selection,
                        "originality_check": chosen_generated["similarity"],
                        "inspiration_references": state.get("inspiration_references", []),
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
                        "source_url": f"AI-generated from text; inspired by {len(state.get('inspiration_references', []))} references",
                        "rationale": generated_selection.get("reason", ""),
                        "scores": generated_selection.get("scores", {}),
                        "seed": chosen_generated["seed"],
                        "image_prompt": state["brief"]["image_prompt"],
                    }
                    state["status"] = "ready"
                    logger.event(
                        "generated_reference_ready",
                        f"provider={state['provider_id']} title={state['brief']['title']!r} "
                        f"seed={chosen_generated['seed']} similarity={chosen_generated['similarity'].get('hamming_distance')}/64 "
                        f"reference={reference_path}",
                        provider=state["provider_id"],
                        title=state["brief"]["title"],
                        seed=chosen_generated["seed"],
                        reference_path=str(reference_path),
                        similarity=chosen_generated["similarity"],
                    )
                except Exception as exc:
                    state["status"] = "failed"
                    state["error"] = _error_dict(exc)
                    child_logger.event(
                        "source_failed",
                        f"provider={state['provider_id']} {type(exc).__name__}: {exc}",
                        provider=state["provider_id"],
                        error=str(exc),
                        traceback=traceback.format_exc(),
                    )
                    logger.event(
                        "generated_reference_failed",
                        f"provider={state['provider_id']} {type(exc).__name__}: {exc}",
                        provider=state["provider_id"],
                        error_type=type(exc).__name__,
                        error=str(exc),
                    )
                    write_json(source_dir / "result.json", state)
            ready = [state for state in source_states if state.get("status") == "ready"]
            if not ready:
                raise PipelineError("No generated reference passed originality and quality checks")
            result["sources"] = source_states
            cards = _make_gallery_cards(ready)
            viewer = GalleryPaintingView(
                run_dir,
                display_title or theme,
                cards,
                logger,
                open_browser=settings.open_viewer if open_viewer is None else open_viewer,
                refresh_s=settings.viewer_refresh_s,
                linger_s=settings.viewer_linger_s,
            )
            viewer.start()
            worker_count = min(requested_concurrency, len(ready))
            logger.event(
                "parallel_paint_started",
                f"sources={','.join(state['provider_id'] for state in ready)} workers={worker_count} max_side={requested_max_side}",
                sources=[state["provider_id"] for state in ready],
                workers=worker_count,
                max_side=requested_max_side,
            )
            with ThreadPoolExecutor(max_workers=worker_count, thread_name_prefix="painter-source") as pool:
                futures = {
                    pool.submit(
                        _paint_source,
                        state,
                        settings,
                        logger,
                        viewer,
                        requested_max_side,
                    ): state["provider_id"]
                    for state in ready
                }
                for future in as_completed(futures):
                    provider_id = futures[future]
                    try:
                        future.result()
                    except Exception as exc:
                        logger.event(
                            "paint_worker_exception",
                            f"provider={provider_id} {type(exc).__name__}: {exc}",
                            provider=provider_id,
                            error=str(exc),
                        )
            result["sources"] = source_states
            drawings = _inspiration_drawings(source_states)
            failed = [state["provider_id"] for state in source_states if state.get("status") == "failed"]
            skipped = [state["provider_id"] for state in source_states if state.get("status") == "skipped"]
            result["paintings"] = drawings
            result["summary"] = {
                "requested_sources": len(source_order),
                "selected_sources": len(ready),
                "completed_paintings": len(drawings),
                "failed_sources": failed,
                "skipped_sources": skipped,
                "parallel_workers": worker_count,
                "max_side": requested_max_side,
                "generated_candidates": len(jobs),
                "imagegen_device": imagegen_payload.get("device"),
                "imagegen_model": imagegen_payload.get("model"),
            }
            result["artifacts"] = {
                "run_dir": str(run_dir),
                "run_log": str(run_dir / "run.log"),
                "events_jsonl": str(run_dir / "events.jsonl"),
                "result_json": str(run_dir / "result.json"),
                "live_html": str(run_dir / "live.html"),
                "sources_dir": str(run_dir / "sources"),
                "imagegen_jobs": str(run_dir / "imagegen_jobs.json"),
                "imagegen_results": str(run_dir / "imagegen_results.json"),
                "imagegen_log": str(run_dir / "imagegen_worker.log"),
                "source_results": {
                    state["provider_id"]: str(Path(state["source_dir"]) / "result.json")
                    for state in source_states
                },
            }
            result["live_view"] = {
                "mode": "gallery_sse_partial_update",
                "poll_s": settings.viewer_refresh_s,
                "max_side": requested_max_side,
                "parallel_workers": worker_count,
                "preview_fps": settings.preview_fps,
                "preview_max_side": settings.preview_max_side,
                "reference": "AI-generated image from a text-only brief",
            }
            if drawings:
                result["status"] = "partial" if failed else "completed"
            else:
                result["status"] = "failed"
                result["error"] = {"type": "PaintBatchError", "message": "Every ready painting failed"}
            result["completed_at"] = utc_now()
            write_json(run_dir / "result.json", result)
            if viewer is not None:
                try:
                    viewer.finish(result=result, error=None if drawings else "Every painting failed")
                except Exception as exc:
                    logger.event("gallery_viewer_warning", f"could not finalize the gallery: {exc}", error=str(exc))
                viewer = None
            logger.event(
                "run_completed",
                f"status={result['status']} selected={len(ready)} completed={len(drawings)} "
                f"failed={','.join(failed) or 'none'} gallery={run_dir / 'live.html'}",
                run_id=run_dir.name,
                status=result["status"],
                completed=len(drawings),
                failed=failed,
                gallery=str(run_dir / "live.html"),
            )
            if not drawings:
                raise PipelineError("Every ready painting failed; see source paint logs")
            return result
    except Exception as exc:
        if result["status"] == "running":
            result["status"] = "failed"
        if "error" not in result:
            result["error"] = _error_dict(exc)
        result["completed_at"] = utc_now()
        if source_states:
            result["sources"] = source_states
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

