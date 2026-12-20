from __future__ import annotations

import json
import os
import subprocess
import traceback
from collections import Counter
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import Any

from .config import Settings, load_settings
from .download import download_selected
from .exporting import finalize_png_export
from .filtering import filter_candidates
from .ideas import format_ideas_for_console, generate_ideas, prompt_for_idea
from .llm import LocalLLM
from .mcp_client import StdioMcpClient, mcp_result_text
from .painting import paint_with_hydrogen
from .runlog import RunLogger
from .search import discover_candidates, search_mcp_environment
from .selection import choose_candidate
from .util import slugify, utc_now, write_json
from .viewer import LivePaintingView
from .watermark import verify_candidate_watermark
from .wikimedia import CommonsClient


class PipelineError(RuntimeError):
    pass


class PipelineFailure(PipelineError):
    def __init__(self, message: str, *, run_dir: Path) -> None:
        super().__init__(message)
        self.run_dir = run_dir


def new_run_dir(settings: Settings, theme: str | None) -> Path:
    settings.runs_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().astimezone().strftime("%Y%m%d-%H%M%S")
    base = f"{stamp}-{slugify(theme or 'photo-ideas')}"
    candidate = settings.runs_dir / base
    suffix = 2
    while candidate.exists():
        candidate = settings.runs_dir / f"{base}-{suffix}"
        suffix += 1
    candidate.mkdir(parents=True)
    return candidate


def _git_state(repo: Path) -> dict[str, Any]:
    state: dict[str, Any] = {"path": str(repo)}
    try:
        head = subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        state["commit"] = head.stdout.strip() if head.returncode == 0 else None
        status = subprocess.run(
            ["git", "-C", str(repo), "status", "--porcelain"],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
        )
        state["working_tree_clean"] = status.returncode == 0 and not status.stdout.strip()
        state["status_porcelain"] = status.stdout.strip() or None
    except Exception as exc:
        state["error"] = str(exc)
    return state


def _relative(path: Path, run_dir: Path) -> str:
    try:
        return str(path.resolve().relative_to(run_dir.resolve())).replace("\\", "/")
    except ValueError:
        return str(path)


def _fetch_selected_page(
    settings: Settings,
    search_mcp: StdioMcpClient,
    run_dir: Path,
    logger: RunLogger,
    source_page_url: str,
    expected_license_name: str | None,
    *,
    fallback_available: bool,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "schema": "painter_fetch_evidence_v2",
        "created_at": utc_now(),
        "url": source_page_url,
        "ok": False,
        "attempts": [],
    }

    def license_visible(text: str) -> bool:
        return bool(expected_license_name and expected_license_name.lower() in text.lower())

    # Prefer the separate Fetch MCP shown in Bionic: `uvx mcp-server-fetch`.
    fetch_command = list(settings.fetch_mcp_command)
    if fetch_command:
        logger.event(
            "fetch_mcp_launch",
            f"command={subprocess.list2cmdline(fetch_command)!r}",
            command=fetch_command,
        )
        try:
            with StdioMcpClient(
                fetch_command,
                env=os.environ.copy(),
                cwd=settings.workspace,
                default_timeout=settings.fetch_timeout_s,
                client_name="painter-pipeline-fetch",
                client_version="0.1.0",
            ) as fetch_mcp:
                tools = fetch_mcp.list_tools()
                fetch_tool = next(
                    (tool for tool in tools if isinstance(tool, dict) and tool.get("name") == "fetch"),
                    tools[0] if tools and isinstance(tools[0], dict) else None,
                )
                if not fetch_tool or not fetch_tool.get("name"):
                    raise PipelineError(f"Fetch MCP exposed no tools: {tools!r}")
                tool_name = str(fetch_tool["name"])
                result = fetch_mcp.call_tool(
                    tool_name,
                    {"url": source_page_url, "max_length": 16000, "start_index": 0, "raw": False},
                    timeout=settings.fetch_timeout_s,
                )
                text = mcp_result_text(result)
                visible = license_visible(text)
                payload["attempts"].append(
                    {
                        "name": "configured-fetch-mcp",
                        "ok": True,
                        "command": fetch_command,
                        "server_info": fetch_mcp.server_info,
                        "tool": tool_name,
                        "characters": len(text),
                        "expected_license_name_visible": visible,
                    }
                )
                payload.update(
                    {
                        "ok": True,
                        "primary": "configured-fetch-mcp",
                        "tool": tool_name,
                        "command": fetch_command,
                        "server_info": fetch_mcp.server_info,
                        "characters": len(text),
                        "expected_license_name_visible": visible,
                        "raw_text": text,
                    }
                )
                logger.event(
                    "fetch_mcp_evidence",
                    f"server={fetch_mcp.server_info.get('name')} version={fetch_mcp.server_info.get('version')} "
                    f"tool={tool_name} url={source_page_url} chars={len(text)} license_name_visible={visible}",
                    url=source_page_url,
                    server_info=fetch_mcp.server_info,
                    tool=tool_name,
                    characters=len(text),
                    license_name_visible=visible,
                )
        except Exception as exc:
            payload["attempts"].append(
                {"name": "configured-fetch-mcp", "ok": False, "command": fetch_command, "error": str(exc)}
            )
            logger.event(
                "fetch_mcp_warning",
                f"configured Fetch MCP failed: {exc}; trying built-in web_url_read",
                error=str(exc),
            )

    # Fallback: mcp-searxng also exposes web_url_read in the already-running Search MCP.
    if not payload["ok"] and fallback_available:
        try:
            result = search_mcp.call_tool(
                "web_url_read",
                {"url": source_page_url, "maxLength": 16000, "response_format": "json"},
                timeout=settings.search_timeout_s,
            )
            text = mcp_result_text(result)
            visible = license_visible(text)
            payload["attempts"].append(
                {
                    "name": "mcp-searxng/web_url_read",
                    "ok": True,
                    "tool": "web_url_read",
                    "characters": len(text),
                    "expected_license_name_visible": visible,
                }
            )
            payload.update(
                {
                    "ok": True,
                    "primary": "search-mcp-fallback",
                    "tool": "web_url_read",
                    "characters": len(text),
                    "expected_license_name_visible": visible,
                    "raw_text": text,
                }
            )
            logger.event(
                "fetch_mcp_evidence",
                f"fallback=mcp-searxng tool=web_url_read url={source_page_url} chars={len(text)} license_name_visible={visible}",
                url=source_page_url,
                tool="web_url_read",
                characters=len(text),
                license_name_visible=visible,
            )
        except Exception as exc:
            payload["attempts"].append(
                {"name": "mcp-searxng/web_url_read", "ok": False, "tool": "web_url_read", "error": str(exc)}
            )
            payload["error"] = str(exc)
            logger.event(
                "fetch_mcp_warning",
                f"web_url_read fallback failed for selected source page: {exc}",
                url=source_page_url,
                error=str(exc),
            )
    write_json(run_dir / "fetch_evidence.json", payload)
    return payload


def run_pipeline(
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
    run_dir = new_run_dir(settings, theme)
    logger = RunLogger(run_dir, echo=echo)
    started = utc_now()
    result: dict[str, Any] = {
        "schema": "painter_loop_result_v1",
        "status": "running",
        "run_id": run_dir.name,
        "theme": theme,
        "interactive": interactive,
        "paint_max_side_requested": requested_max_side,
        "started_at": started,
        "selection_mode_requested": settings.selection_mode,
    }
    logger.event(
        "run_started",
        f"run_id={run_dir.name} flow={'interactive' if interactive else 'theme'} theme={theme!r} selection_mode={settings.selection_mode} "
        f"llm={settings.llm_base_url} text_model={settings.text_model} vlm_model={settings.vlm_model}",
        run_id=run_dir.name,
        theme=theme,
        settings=settings.to_public_dict(),
        cli_argv=argv or [],
    )
    viewer: LivePaintingView | None = None
    try:
        repo_state = _git_state(settings.hydrogen_dir)
        logger.event(
            "hydrogen_repo",
            f"commit={repo_state.get('commit')} working_tree_clean={repo_state.get('working_tree_clean')} path={settings.hydrogen_dir}",
            **repo_state,
        )
        result["hydrogen_repo"] = repo_state

        with CommonsClient(settings) as commons, LocalLLM(settings) as llm:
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
                result["theme"] = theme
                result["idea_selection"] = {
                    "number": chosen_idea["number"],
                    "idea": chosen_idea,
                    "method": selection_method,
                }
                write_json(run_dir / "idea_selection.json", result["idea_selection"])
                logger.event(
                    "idea_selected",
                    f"number={chosen_idea['number']} title={chosen_idea['title']!r} "
                    f"search_query={theme!r} difficulty={chosen_idea['difficulty']} method={selection_method}",
                    number=chosen_idea["number"],
                    title=chosen_idea["title"],
                    search_query=theme,
                    difficulty=chosen_idea["difficulty"],
                    method=selection_method,
                    idea=chosen_idea,
                )
            assert theme is not None
            display_title = chosen_idea["title"] if chosen_idea is not None else theme
            mcp_command = list(settings.search_mcp_command)
            logger.event(
                "mcp_launch",
                f"command={subprocess.list2cmdline(mcp_command)!r} SEARXNG_URL={settings.searxng_url}",
                command=mcp_command,
                searxng_url=settings.searxng_url,
            )
            with StdioMcpClient(
                mcp_command,
                env=search_mcp_environment(settings),
                cwd=settings.workspace,
                default_timeout=settings.search_timeout_s,
                client_version="0.1.0",
            ) as mcp:
                tools = mcp.list_tools()
                tool_names = [str(tool.get("name")) for tool in tools if isinstance(tool, dict)]
                if "searxng_web_search" not in tool_names:
                    raise PipelineError(
                        "Configured MCP server does not expose searxng_web_search; "
                        f"available tools: {tool_names}"
                    )
                result["search"] = {
                    "tool": "searxng_web_search",
                    "server_info": mcp.server_info,
                    "protocol_version": mcp.protocol_version,
                    "command": mcp_command,
                    "searxng_url": settings.searxng_url,
                    "available_tools": tool_names,
                    "fetch_tool": "web_url_read" if "web_url_read" in tool_names else None,
                }
                logger.event(
                    "mcp_connected",
                    f"server={mcp.server_info.get('name')} version={mcp.server_info.get('version')} "
                    f"protocol={mcp.protocol_version} tools={','.join(tool_names)}",
                    server_info=mcp.server_info,
                    protocol_version=mcp.protocol_version,
                    tools=tool_names,
                )

                candidates, _responses = discover_candidates(
                    settings, mcp, commons, run_dir, logger, theme
                )
                approved, rejected = filter_candidates(candidates, settings)
                for candidate in sorted(candidates, key=lambda c: c.first_seen_order):
                    decision = "accept" if candidate.approved else "reject"
                    logger.event(
                        "candidate_filtered",
                        f"id={candidate.id} decision={decision} score={candidate.heuristic_score:.3f} "
                        f"size={candidate.width}x{candidate.height} mime={candidate.mime} "
                        f"license={candidate.license.license_id or 'unknown'} "
                        f"reasons={'; '.join(candidate.filter_reasons) or 'none'} "
                        f"notes={'; '.join(candidate.heuristic_notes) or 'none'} title={candidate.title!r}",
                        candidate_id=candidate.id,
                        title=candidate.title,
                        approved=candidate.approved,
                        filter_reasons=candidate.filter_reasons,
                        heuristic_score=candidate.heuristic_score,
                        heuristic_notes=candidate.heuristic_notes,
                        license=candidate.license.to_dict(),
                    )
                reason_counts = Counter(reason for candidate in rejected for reason in candidate.filter_reasons)
                result["filter"] = {
                    "discovered": len(candidates),
                    "approved": len(approved),
                    "rejected": len(rejected),
                    "rejection_reason_counts": dict(reason_counts),
                }
                write_json(
                    run_dir / "candidates.json",
                    {
                        "schema": "painter_candidates_assessed_v1",
                        "created_at": utc_now(),
                        "theme": theme,
                        "policy": {
                            "allow_sharealike": settings.allow_sharealike,
                            "min_short_edge": settings.min_short_edge,
                            "min_pixels": settings.min_pixels,
                            "min_aspect": settings.min_aspect,
                            "max_aspect": settings.max_aspect,
                            "allowed_mime_types": ["image/jpeg", "image/png"],
                        },
                        "approved_ids": [c.id for c in approved],
                        "rejected_ids": [c.id for c in rejected],
                        "candidates": [c.to_dict() for c in sorted(candidates, key=lambda c: c.first_seen_order)],
                    },
                )
                logger.event(
                    "filter_complete",
                    f"discovered={len(candidates)} approved={len(approved)} rejected={len(rejected)} "
                    f"approved_ids={','.join(c.id for c in approved)} "
                    f"top_rejections={json.dumps(reason_counts.most_common(5), ensure_ascii=False)}",
                    approved=[c.id for c in approved],
                    rejected=[c.id for c in rejected],
                    rejection_reason_counts=dict(reason_counts),
                )
                if not approved:
                    raise PipelineError(
                        "No candidate passed the license and suitability filters; "
                        f"see {run_dir / 'candidates.json'}"
                    )

                watermark_checks: list[dict[str, Any]] = []
                result["watermark_checks"] = watermark_checks

                def _verify_candidate(candidate: Any) -> dict[str, Any]:
                    record = verify_candidate_watermark(
                        settings, llm, commons, candidate, run_dir, logger
                    )
                    watermark_checks.append(record)
                    return record

                selection = choose_candidate(
                    settings,
                    theme,
                    approved,
                    llm,
                    run_dir,
                    logger,
                    settings.selection_mode,
                    verify_chosen=_verify_candidate if settings.watermark_check else None,
                )
                result["selection"] = selection.to_dict()
                result["chosen"] = {
                    "candidate_id": selection.candidate.id,
                    "title": selection.candidate.title,
                    "source_url": selection.candidate.source_page_url,
                    "license": selection.candidate.license.to_dict(),
                    "rationale": selection.reason,
                    "selection_mode": selection.mode,
                    "selection_model": selection.model,
                }
                if settings.fetch_source_page:
                    result["fetch_evidence"] = _fetch_selected_page(
                        settings,
                        mcp,
                        run_dir,
                        logger,
                        selection.candidate.source_page_url,
                        selection.candidate.license.license_name,
                        fallback_available="web_url_read" in tool_names,
                    )

            download = download_selected(
                settings,
                theme,
                run_dir,
                selection.candidate,
                selection,
                logger,
            )
            result["download"] = download.to_dict()
            viewer = LivePaintingView(
                run_dir,
                display_title,
                logger,
                open_browser=settings.open_viewer if open_viewer is None else open_viewer,
                refresh_s=settings.viewer_refresh_s,
                linger_s=settings.viewer_linger_s,
            )
            viewer.start()
            try:
                paint = paint_with_hydrogen(
                    settings,
                    run_dir,
                    download.reference_path,
                    logger,
                    max_side=requested_max_side,
                )
                result["paint"] = paint
                export = finalize_png_export(run_dir, paint, logger)
                result["final_export"] = export
            except Exception as exc:
                viewer.finish(error=f"{type(exc).__name__}: {exc}")
                viewer = None
                raise

        result["artifacts"] = {
            "run_dir": str(run_dir),
            "run_log": str(run_dir / "run.log"),
            "events_jsonl": str(run_dir / "events.jsonl"),
            "search_results": str(run_dir / "search_results.json"),
            "candidates": str(run_dir / "candidates.json"),
            "selection_prompt": str(run_dir / "selection_prompt.txt"),
            "selection": str(run_dir / "selection.json"),
            "sidecar": str(run_dir / "download" / "reference.json"),
            "reference_png": str(run_dir / "download" / "reference.png"),
            "painted_png": str(run_dir / "hydrogen" / "oil.png"),
            "painted_ora": str(run_dir / "hydrogen" / "oil.ora"),
            "final_png": str(run_dir / "final.png"),
            "live_html": str(run_dir / "live.html"),
            "live_png": str(run_dir / "live.png"),
            "live_jpg": str(run_dir / "live.jpg"),
            "result_json": str(run_dir / "result.json"),
        }
        result["live_view"] = {
            "mode": "localhost_sse_partial_update",
            "poll_s": settings.viewer_refresh_s,
            "max_side": requested_max_side,
            "preview_fps": settings.preview_fps,
            "preview_max_side": settings.preview_max_side,
            "preview_capture_every": settings.preview_capture_every,
        }
        for key, filename in (
            ("ideas", "ideas.json"),
            ("idea_selection", "idea_selection.json"),
            ("ideas_prompt", "ideas_prompt.txt"),
        ):
            if (run_dir / filename).is_file():
                result["artifacts"][key] = str(run_dir / filename)
        result["status"] = "completed"
        result["completed_at"] = utc_now()
        write_json(run_dir / "result.json", result)
        if viewer is not None:
            try:
                viewer.finish(result=result)
            except Exception as exc:
                logger.event("live_viewer_warning", f"could not finalize the live page: {exc}", error=str(exc))
            viewer = None
        logger.event(
            "run_completed",
            f"status=completed final_png={result['artifacts']['final_png']} painted_output={result['artifacts']['painted_png']} chosen_url={selection.candidate.source_page_url} "
            f"license={selection.candidate.license.license_name!r} ({selection.candidate.license.license_id}) "
            f"rationale={selection.reason!r}",
            run_id=run_dir.name,
            final_png=result["artifacts"]["final_png"],
            painted_output=result["artifacts"]["painted_png"],
            source_url=selection.candidate.source_page_url,
            license=selection.candidate.license.to_dict(),
            rationale=selection.reason,
        )
        return result
    except Exception as exc:
        result["status"] = "failed"
        result["completed_at"] = utc_now()
        result["error"] = {"type": type(exc).__name__, "message": str(exc), "traceback": traceback.format_exc()}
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
