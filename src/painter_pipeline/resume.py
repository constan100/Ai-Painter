from __future__ import annotations

import json
import shutil
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any

from .config import load_settings
from .gallery_viewer import GalleryPaintingView
from .inspiration_pipeline import (
    _finalize_generated_only,
    _inspiration_drawings,
    _make_gallery_cards,
)
from .multi_pipeline import _error_dict, _paint_source
from .output_tools import build_contact_sheet, build_output_bundle
from .painting import paint_with_hydrogen
from .pipeline import PipelineError, PipelineFailure
from .runlog import RunLogger
from .util import utc_now, write_json


def resume_inspiration_run(
    run_dir: Path,
    *,
    workspace: Path | None = None,
    echo: bool = True,
) -> dict[str, Any]:
    """Continue an interrupted inspiration run from saved generated references."""
    run_dir = Path(run_dir).resolve()
    result_path = run_dir / "result.json"
    if not result_path.is_file():
        raise PipelineFailure("Run has no saved checkpoint to resume", run_dir=run_dir)
    try:
        result = json.loads(result_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise PipelineFailure(f"Could not read run checkpoint: {exc}", run_dir=run_dir) from exc
    if result.get("schema") != "painter_inspiration_result_v2":
        raise PipelineFailure("Only shared-board inspiration runs can be resumed", run_dir=run_dir)
    if result.get("status") in {"completed", "partial"}:
        raise PipelineFailure("This run is already finalized", run_dir=run_dir)
    concepts = result.get("concepts")
    if not isinstance(concepts, list) or not concepts:
        raise PipelineFailure("This run has no saved concept checkpoint yet", run_dir=run_dir)

    settings = load_settings(workspace=workspace)
    logger = RunLogger(run_dir, echo=echo)
    style = str(result.get("style") or settings.style)
    oil_painting = bool(result.get("oil_painting", settings.oil_painting))
    max_side = int(result.get("paint_max_side_requested") or settings.paint_max_side)
    concurrency = max(1, int(result.get("parallel_paint_requested") or settings.multi_paint_concurrency))
    run_id = str(result.get("run_id") or run_dir.name)
    result["status"] = "running"
    result.pop("error", None)
    result["resume_started_at"] = utc_now()
    result["pipeline_stage"] = "resuming_saved_references"
    logger.event("run_resume_started", f"run_id={run_id} reusing saved generated references", run_id=run_id)

    completed: list[dict[str, Any]] = []
    pending: list[dict[str, Any]] = []
    for state in concepts:
        if not isinstance(state, dict):
            continue
        concept_dir = Path(str(state.get("source_dir") or run_dir / "concepts" / str(state.get("concept_id"))))
        final_path = concept_dir / "final.png"
        reference_path = concept_dir / "download" / "reference.png"
        if final_path.is_file():
            state["status"] = "completed"
            completed.append(state)
        elif reference_path.is_file():
            if oil_painting and (concept_dir / "hydrogen").exists():
                interrupted_dir = concept_dir / f"hydrogen-interrupted-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
                suffix = 2
                while interrupted_dir.exists():
                    interrupted_dir = concept_dir / f"hydrogen-interrupted-{datetime.now().strftime('%Y%m%d-%H%M%S')}-{suffix}"
                    suffix += 1
                shutil.move(str(concept_dir / "hydrogen"), str(interrupted_dir))
            state["source_dir"] = str(concept_dir)
            state["painting_reference_path"] = str(reference_path)
            state.setdefault("artifacts", {})["final_png"] = str(final_path)
            state["download"] = {"reference_path": str(reference_path)}
            state.setdefault("candidate_summary", {})["title"] = (state.get("brief") or {}).get("title", state.get("concept_id"))
            state["status"] = "ready"
            pending.append(state)
        else:
            state["status"] = "resume_skipped"
            state["resume_note"] = "No saved generated reference; this concept needs a new generation run."

    if not pending and not completed:
        result["status"] = "failed"
        result["pipeline_stage"] = "resume_unavailable"
        result["error"] = {"type": "ResumeError", "message": "No saved generated references or completed concepts were found."}
        result["completed_at"] = utc_now()
        write_json(result_path, result)
        raise PipelineFailure(result["error"]["message"], run_dir=run_dir)

    viewer: GalleryPaintingView | None = None
    if oil_painting and pending:
        viewer = GalleryPaintingView(
            run_dir,
            str(result.get("subject") or result.get("theme") or "Painter run"),
            _make_gallery_cards(pending, style),
            logger,
            open_browser=False,
            refresh_s=settings.viewer_refresh_s,
            linger_s=settings.viewer_linger_s,
            studio_url=f"http://{settings.studio_host}:{settings.studio_port}/",
        )
        viewer.start()

    try:
        if oil_painting and pending:
            with ThreadPoolExecutor(max_workers=min(concurrency, len(pending)), thread_name_prefix="painter-resume") as pool:
                futures = {
                    pool.submit(_paint_source, state, settings, logger, viewer, max_side): state
                    for state in pending
                }
                for future in as_completed(futures):
                    state = futures[future]
                    try:
                        future.result()
                    except Exception as exc:
                        state["status"] = "failed"
                        state["error"] = _error_dict(exc)
        else:
            for state in pending:
                try:
                    _finalize_generated_only(state, max_side)
                except Exception as exc:
                    state["status"] = "failed"
                    state["error"] = _error_dict(exc)

        all_states = [state for state in concepts if isinstance(state, dict)]
        drawings = _inspiration_drawings(all_states, style)
        contact_sheet = build_contact_sheet(
            drawings,
            run_dir / "contact-sheet.jpg",
            subject=str(result.get("subject") or result.get("theme") or "Painter run"),
            style=style,
            oil_painting=oil_painting,
        )
        result["concepts"] = all_states
        result["paintings"] = drawings
        result["pipeline_stage"] = "finalized"
        result["summary"] = {
            **(result.get("summary") or {}),
            "completed_paintings": len(drawings),
            "completed_images": len(drawings),
            "oil_painting": oil_painting,
            "failed_concepts": [s.get("concept_id") for s in all_states if s.get("status") == "failed"],
            "resumed": True,
        }
        result.setdefault("artifacts", {}).update(
            {
                "run_dir": str(run_dir),
                "run_log": str(run_dir / "run.log"),
                "events_jsonl": str(run_dir / "events.jsonl"),
                "result_json": str(result_path),
                "contact_sheet": str(contact_sheet) if contact_sheet else None,
                "output_zip": str(run_dir / "paintings.zip"),
            }
        )
        result["status"] = "completed" if drawings and all(s.get("status") != "failed" for s in all_states) else "partial" if drawings else "failed"
        result["completed_at"] = utc_now()
        write_json(result_path, result)
        if drawings:
            bundle = build_output_bundle(run_dir, result, run_dir / "paintings.zip", contact_sheet=contact_sheet)
            result["artifacts"]["output_zip"] = str(bundle)
            write_json(result_path, result)
        if viewer is not None:
            viewer.finish(result=result, error=None if drawings else "Every resumed painting failed")
            viewer = None
        logger.event("run_resume_completed", f"run_id={run_id} status={result['status']} completed={len(drawings)}", run_id=run_id, status=result["status"])
        if not drawings:
            raise PipelineError("No saved concept could be finalized")
        return result
    except Exception as exc:
        result["status"] = "failed"
        result["error"] = _error_dict(exc)
        result["completed_at"] = utc_now()
        write_json(result_path, result)
        if viewer is not None:
            try:
                viewer.finish(error=f"{type(exc).__name__}: {exc}")
            except Exception:
                pass
        if isinstance(exc, PipelineFailure):
            raise
        raise PipelineFailure(str(exc), run_dir=run_dir) from exc
