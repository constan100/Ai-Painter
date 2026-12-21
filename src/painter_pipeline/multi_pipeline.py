from __future__ import annotations

import json
import time
import traceback
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from .config import Settings, load_settings
from .download import download_selected
from .exporting import finalize_png_export
from .filtering import filter_candidates
from .gallery_viewer import GalleryPaintingView
from .ideas import format_ideas_for_console, generate_ideas, prompt_for_idea
from .llm import LocalLLM
from .painting import paint_with_hydrogen
from .pipeline import PipelineError, PipelineFailure, _fetch_selected_page, _git_state, new_run_dir
from .providers import (
    DISPLAY_NAMES,
    ProviderOutcome,
    candidate_identity_keys,
    parse_source_ids,
    search_provider,
)
from .runlog import RunLogger
from .selection import choose_candidate
from .util import utc_now, write_json
from .watermark import verify_candidate_watermark
from .wikimedia import CommonsClient


def _error_dict(exc: BaseException) -> dict[str, str]:
    return {"type": type(exc).__name__, "message": str(exc), "traceback": traceback.format_exc()}


def _filter_log(logger: RunLogger, candidates: list[Any]) -> None:
    for candidate in sorted(candidates, key=lambda c: c.first_seen_order):
        logger.event(
            "candidate_filtered",
            f"id={candidate.id} provider={candidate.provider} decision={'accept' if candidate.approved else 'reject'} "
            f"score={candidate.heuristic_score:.3f} size={candidate.width}x{candidate.height} mime={candidate.mime} "
            f"license={candidate.license.license_id or 'unknown'} "
            f"reasons={'; '.join(candidate.filter_reasons) or 'none'} title={candidate.title!r}",
            candidate_id=candidate.id,
            provider=candidate.provider,
            title=candidate.title,
            approved=candidate.approved,
            filter_reasons=candidate.filter_reasons,
            heuristic_score=candidate.heuristic_score,
            license=candidate.license.to_dict(),
        )


def _write_candidates(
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
            "schema": "painter_candidates_assessed_v2",
            "created_at": utc_now(),
            "theme": theme,
            "provider": outcome.provider_id,
            "display_name": outcome.display_name,
            "policy": "Open license with source metadata; explicit watermark check after selection",
            "shortlist_ids": [c.id for c in shortlist],
            "approved_ids": [c.id for c in approved],
            "rejected_ids": [c.id for c in rejected],
            "candidates": [c.to_dict() for c in sorted(outcome.candidates, key=lambda c: c.first_seen_order)],
        },
    )


def _make_cards(source_states: list[dict[str, Any]]) -> list[dict[str, Any]]:
    cards: list[dict[str, Any]] = []
    for state in source_states:
        if state.get("status") != "ready":
            continue
        candidate = state["candidate_summary"]
        cards.append(
            {
                "slug": state["provider_id"],
                "provider_id": state["provider_id"],
                "provider": state["display_name"],
                "title": candidate["title"],
                "candidate_id": candidate["candidate_id"],
                "source_url": candidate["source_url"],
                "license_text": f"{candidate['license'].get('license_name') or 'license unknown'} · {candidate['license'].get('artist') or 'Unknown creator'}",
                "work_dir": state["source_dir"],
                "reference_path": state["download"]["reference_path"],
            }
        )
    return cards


def _source_paths(source_dir: Path) -> dict[str, str]:
    return {
        "source_dir": str(source_dir),
        "run_log": str(source_dir / "run.log"),
        "events_jsonl": str(source_dir / "events.jsonl"),
        "provider_search": str(source_dir / "provider_search.json"),
        "candidates": str(source_dir / "candidates.json"),
        "selection": str(source_dir / "selection.json"),
        "reference_png": str(source_dir / "download" / "reference.png"),
        "painted_png": str(source_dir / "hydrogen" / "oil.png"),
        "painted_ora": str(source_dir / "hydrogen" / "oil.ora"),
        "final_png": str(source_dir / "final.png"),
        "result_json": str(source_dir / "result.json"),
        "live_jpg": str(source_dir / "live.jpg"),
    }


def _paint_source(
    source_state: dict[str, Any],
    settings: Settings,
    logger: RunLogger,
    viewer: GalleryPaintingView,
    max_side: int,
) -> dict[str, Any]:
    slug = source_state["provider_id"]
    source_dir = Path(source_state["source_dir"])
    child_logger = RunLogger(source_dir, echo=False)
    reference_path = Path(
        source_state.get("painting_reference_path")
        or source_state["download"]["reference_path"]
    )
    started = time.monotonic()
    viewer.set_worker_status(slug, "painting", elapsed_s=0.0)
    logger.event(
        "paint_job_started",
        f"source={slug} title={source_state.get('candidate_summary', {}).get('title')!r} reference={reference_path} max_side={max_side}",
        provider=slug,
        reference_path=str(reference_path),
        max_side=max_side,
    )
    try:
        paint = paint_with_hydrogen(settings, source_dir, reference_path, child_logger, max_side=max_side)
        final_export = finalize_png_export(source_dir, paint, child_logger)
        elapsed = round(time.monotonic() - started, 3)
        source_state["paint"] = paint
        source_state["final_export"] = final_export
        source_state["status"] = "completed"
        source_state["elapsed_s"] = elapsed
        source_state["artifacts"] = _source_paths(source_dir)
        source_state.pop("error", None)
        viewer.set_worker_status(slug, "completed", elapsed_s=elapsed)
        child_logger.event(
            "source_completed",
            f"provider={slug} final_png={final_export.get('relative_path')} elapsed_s={elapsed}",
            provider=slug,
            final_png=final_export.get("path"),
            elapsed_s=elapsed,
        )
        logger.event(
            "paint_job_completed",
            f"source={slug} final_png={final_export.get('path')} wall_elapsed_s={elapsed}",
            provider=slug,
            final_png=final_export.get("path"),
            final_sha256=final_export.get("sha256"),
            elapsed_s=elapsed,
        )
    except Exception as exc:
        elapsed = round(time.monotonic() - started, 3)
        source_state["status"] = "failed"
        source_state["elapsed_s"] = elapsed
        source_state["error"] = _error_dict(exc)
        viewer.set_worker_status(slug, "failed", error=f"{type(exc).__name__}: {exc}", elapsed_s=elapsed)
        child_logger.event(
            "source_failed",
            f"provider={slug} {type(exc).__name__}: {exc}",
            provider=slug,
            error=str(exc),
            traceback=traceback.format_exc(),
        )
        logger.event(
            "paint_job_failed",
            f"source={slug} {type(exc).__name__}: {exc}; see {source_dir / 'run.log'}",
            provider=slug,
            error_type=type(exc).__name__,
            error=str(exc),
            elapsed_s=elapsed,
        )
    write_json(source_dir / "result.json", source_state)
    return source_state


def run_multi_source_pipeline(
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
    """Direct-subject multi-source flow with per-source winners painted in parallel."""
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
    if settings.multi_candidates_per_source < 1:
        raise ValueError("PAINTER_MULTI_CANDIDATES_PER_SOURCE must be at least 1")
    if settings.provider_scan_limit < 1:
        raise ValueError("PAINTER_PROVIDER_SCAN_LIMIT must be at least 1")
    source_order = parse_source_ids(source_ids if source_ids is not None else settings.multi_sources)
    run_dir = new_run_dir(settings, theme)
    logger = RunLogger(run_dir, echo=echo)
    started = utc_now()
    result: dict[str, Any] = {
        "schema": "painter_multi_source_result_v1",
        "status": "running",
        "flow": "direct_multi_source",
        "run_id": run_dir.name,
        "theme": theme,
        "interactive": interactive,
        "paint_max_side_requested": requested_max_side,
        "parallel_paint_requested": requested_concurrency,
        "started_at": started,
        "selection_mode_requested": settings.selection_mode,
        "sources_requested": source_order,
    }
    logger.event(
        "run_started",
        f"run_id={run_dir.name} flow=multi_source theme={theme!r} sources={','.join(source_order)} "
        f"selection_mode={settings.selection_mode} llm={settings.llm_base_url}",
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
        with LocalLLM(settings) as llm, CommonsClient(settings) as commons:
            display_title = theme
            chosen_idea: dict[str, Any] | None = None
            if theme is None:
                requested_count = settings.idea_count if idea_count is None else int(idea_count)
                if requested_count < 1:
                    raise PipelineError("idea count must be at least 1")
                logger.event(
                    "ideas_requested",
                    f"count={requested_count} model={settings.text_model} temperature={settings.idea_temperature}",
                    count=requested_count,
                    model=settings.text_model,
                )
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
                    idea=chosen_idea,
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
                    "schema": "painter_source_result_v1",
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
                outcome: ProviderOutcome | None = None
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
                    approved, rejected = filter_candidates(raw_candidates, settings)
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
                    _write_candidates(source_dir, theme, outcome, approved_unique, rejected, shortlist)
                    reason_counts = Counter(reason for candidate in rejected for reason in candidate.filter_reasons)
                    child_logger.event(
                        "filter_complete",
                        f"provider={provider_id} discovered={len(raw_candidates)} approved={len(approved_unique)} "
                        f"rejected={len(rejected)} shortlist={len(shortlist)} duplicates={len(deduped)} "
                        f"top_rejections={json.dumps(reason_counts.most_common(5), ensure_ascii=False)}",
                        provider=provider_id,
                        discovered=len(raw_candidates),
                        approved=len(approved_unique),
                        rejected=len(rejected),
                        shortlist=[c.id for c in shortlist],
                        rejection_reason_counts=dict(reason_counts),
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
                        duplicates=[c.id for c in deduped],
                    )
                    if not shortlist:
                        state["status"] = "skipped"
                        state["reason"] = "no allowed candidates after filtering/deduplication"
                        child_logger.event("source_skipped", f"{provider_id}: {state['reason']}", provider=provider_id)
                        logger.event("source_skipped", f"provider={provider_id}: {state['reason']}", provider=provider_id)
                        write_json(source_dir / "result.json", state)
                        continue
                    logger.event(
                        "source_shortlist",
                        f"provider={provider_id} candidates={','.join(c.id for c in shortlist)}",
                        provider=provider_id,
                        candidates=[c.id for c in shortlist],
                    )
                    watermark_checks: list[dict[str, Any]] = []
                    state["watermark_checks"] = watermark_checks

                    def _verify_candidate(candidate: Any, *, _dir: Path = source_dir, _logger: RunLogger = child_logger, _list: list[dict[str, Any]] = watermark_checks) -> dict[str, Any]:
                        record = verify_candidate_watermark(
                            settings, llm, commons, candidate, _dir, _logger
                        )
                        _list.append(record)
                        return record

                    selection = choose_candidate(
                        settings,
                        theme,
                        shortlist,
                        llm,
                        source_dir,
                        child_logger,
                        settings.selection_mode,
                        verify_chosen=_verify_candidate if settings.watermark_check else None,
                    )
                    state["selection"] = selection.to_dict()
                    state["selection"]["chosen_index"] = next(
                        index for index, candidate in enumerate(shortlist) if candidate.id == selection.candidate.id
                    )
                    state["candidate_summary"] = {
                        "candidate_id": selection.candidate.id,
                        "title": selection.candidate.title,
                        "source_url": selection.candidate.source_page_url,
                        "license": selection.candidate.license.to_dict(),
                        "rationale": selection.reason,
                        "scores": selection.scores,
                        "provider": selection.candidate.provider,
                        "provider_item_id": selection.candidate.provider_item_id,
                    }
                    state["chosen"] = state["candidate_summary"]
                    logger.event(
                        "source_selected",
                        f"provider={provider_id} candidate={selection.candidate.id} title={selection.candidate.title!r} "
                        f"license={selection.candidate.license.license_name!r} ({selection.candidate.license.license_id}) "
                        f"rationale={selection.reason!r}",
                        provider=provider_id,
                        candidate_id=selection.candidate.id,
                        title=selection.candidate.title,
                        source_url=selection.candidate.source_page_url,
                        license=selection.candidate.license.to_dict(),
                        rationale=selection.reason,
                    )
                    if settings.fetch_source_page:
                        evidence = _fetch_selected_page(
                            settings,
                            None,  # Fetch MCP is primary; the SearXNG web_url_read fallback is not used in multi-source mode.
                            source_dir,
                            child_logger,
                            selection.candidate.source_page_url,
                            selection.candidate.license.license_name,
                            fallback_available=False,
                        )
                        state["fetch_evidence"] = {
                            "ok": bool(evidence.get("ok")),
                            "primary": evidence.get("primary"),
                            "characters": evidence.get("characters"),
                            "path": str(source_dir / "fetch_evidence.json"),
                        }
                    download = download_selected(
                        settings,
                        theme,
                        source_dir,
                        selection.candidate,
                        selection,
                        child_logger,
                    )
                    state["download"] = download.to_dict()
                    state["status"] = "ready"
                    logger.event(
                        "source_ready",
                        f"provider={provider_id} selected={selection.candidate.title!r} license={selection.candidate.license.license_name!r} "
                        f"reference={download.reference_path}",
                        provider=provider_id,
                        candidate_id=selection.candidate.id,
                        reference_path=str(download.reference_path),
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
            ready = [state for state in source_states if state.get("status") == "ready"]
            if not ready:
                raise PipelineError(
                    "No source produced a selected reference. See source run logs under "
                    f"{run_dir / 'sources'}"
                )
            cards = _make_cards(ready)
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
            drawings = []
            for state in source_states:
                if state.get("status") != "completed":
                    continue
                candidate = state.get("candidate_summary") or {}
                final_export = state.get("final_export") or {}
                paint = state.get("paint") or {}
                artifacts = state.get("artifacts") or _source_paths(Path(state["source_dir"]))
                drawings.append(
                    {
                        "source": state["provider_id"],
                        "provider": state["display_name"],
                        "candidate_id": candidate.get("candidate_id"),
                        "title": candidate.get("title"),
                        "source_url": candidate.get("source_url"),
                        "license": candidate.get("license"),
                        "rationale": candidate.get("rationale"),
                        "final_png": str(final_export.get("path") or artifacts["final_png"]),
                        "relative_final_png": f"sources/{state['provider_id']}/final.png",
                        "painted_ora": artifacts["painted_ora"],
                        "result_json": artifacts["result_json"],
                        "elapsed_s": state.get("elapsed_s"),
                        "paint_duration_s": paint.get("duration_s"),
                        "width": (final_export.get("width") or (paint.get("outputs") or {}).get("oil_png", {}).get("width")),
                        "height": (final_export.get("height") or (paint.get("outputs") or {}).get("oil_png", {}).get("height")),
                        "sha256": final_export.get("sha256"),
                    }
                )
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
            }
            result["artifacts"] = {
                "run_dir": str(run_dir),
                "run_log": str(run_dir / "run.log"),
                "events_jsonl": str(run_dir / "events.jsonl"),
                "result_json": str(run_dir / "result.json"),
                "live_html": str(run_dir / "live.html"),
                "sources_dir": str(run_dir / "sources"),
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
        raise PipelineError("multi-source run ended without returning a result")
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
