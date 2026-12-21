from __future__ import annotations

import argparse
import copy
import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import Any

from PIL import Image

from .config import load_settings
from .exporting import finalize_png_export
from .image_generation import (
    compare_generated_to_references,
    deterministic_seed,
    generate_with_lease,
    setup_generation_size,
)
from .inspiration import choose_generated_candidate
from .llm import LocalLLM
from .painting import paint_with_hydrogen
from .runlog import RunLogger
from .util import utc_now, write_json


class RerollError(RuntimeError):
    pass


def _next_variant_number(concept_dir: Path) -> int:
    variants_dir = concept_dir / "variants"
    numbers = []
    if variants_dir.is_dir():
        for path in variants_dir.iterdir():
            if path.is_dir() and path.name.startswith("v") and path.name[1:].isdigit():
                numbers.append(int(path.name[1:]))
    return max(numbers + [1]) + 1


def reroll_concept(
    run_dir: Path,
    concept_id: str,
    *,
    workspace: Path | None = None,
    echo: bool = False,
) -> dict[str, Any]:
    run_dir = Path(run_dir).resolve()
    result_path = run_dir / "result.json"
    if not result_path.is_file():
        raise RerollError(f"run result.json not found: {result_path}")
    result = json.loads(result_path.read_text(encoding="utf-8"))
    concepts = result.get("concepts") or []
    parent = next((item for item in concepts if item.get("concept_id") == concept_id), None)
    if not isinstance(parent, dict):
        raise RerollError(f"concept {concept_id!r} not found in {result_path}")
    if parent.get("status") != "completed" or not parent.get("brief_record"):
        raise RerollError(f"concept {concept_id!r} is not a completed concept with a saved brief")
    if not parent.get("reference_thumbnails"):
        raise RerollError("saved concept has no reference thumbnails for the similarity gate")
    settings = load_settings(workspace=workspace)
    run_root = run_dir
    concept_dir = Path(parent["source_dir"])
    variant_number = _next_variant_number(concept_dir)
    variant_id = f"{concept_id}_v{variant_number}"
    variant_dir = concept_dir / "variants" / f"v{variant_number}"
    variant_dir.mkdir(parents=True, exist_ok=False)
    logger = RunLogger(variant_dir, echo=echo)
    style = str(result.get("style") or (parent.get("brief") or {}).get("style") or "expressive painterly oil study")
    paint_max_side = int(result.get("paint_max_side_requested") or settings.paint_max_side)
    oil_painting = bool(result.get("oil_painting", result.get("paint_enabled", True)))
    hires_enabled = settings.imagegen_backend == "sd_cpp" and settings.imagegen_hires
    reference_max_side = (
        max(int(settings.imagegen_max_side), min(paint_max_side, int(settings.imagegen_hires_max_side)))
        if hires_enabled
        else int(settings.imagegen_max_side)
    )
    brief_record = copy.deepcopy(parent["brief_record"])
    brief_record["reference_thumbnails"] = [
        str((concept_dir / str(item)).resolve()) if not Path(str(item)).is_absolute() else str(item)
        for item in (brief_record.get("reference_thumbnails") or [])
    ]
    for filename in ("inspiration_prompt.txt", "brief.json"):
        source = concept_dir / filename
        if source.is_file():
            (variant_dir / filename).write_bytes(source.read_bytes())
    write_json(variant_dir / "brief.json", brief_record)
    brief = brief_record["brief"]
    state = copy.deepcopy(parent)
    state.update(
        {
            "concept_id": concept_id,
            "provider_id": concept_id,
            "source_dir": str(variant_dir),
            "variant_id": variant_id,
            "variant_of": concept_id,
            "status": "generating",
            "started_at": utc_now(),
            "variants": [],
        }
    )
    state.pop("result_json", None)
    result.setdefault("concepts", [])
    logger.event(
        "reroll_started",
        f"run={run_dir.name} concept={concept_id} variant={variant_id} style={style!r}",
        run_id=run_dir.name,
        concept_id=concept_id,
        variant_id=variant_id,
        style=style,
    )
    payload: list[dict[str, Any]] = []
    variant_summary: dict[str, Any] = {
        "variant_id": variant_id,
        "variant_of": concept_id,
        "title": brief["title"],
        "style": style,
        "started_at": utc_now(),
        "status": "running",
    }
    try:
        width, height = setup_generation_size(brief.get("aspect"), settings.imagegen_max_side)
        jobs: list[dict[str, Any]] = []
        for candidate_index in range(1, settings.imagegen_candidates + 1):
            seed = deterministic_seed(
                run_dir.name,
                variant_id,
                "reroll",
                style,
                brief.get("aspect"),
                candidate_index,
            )
            output_path = variant_dir / "generated" / f"candidate_{candidate_index}.png"
            payload.append(
                {
                    "job_id": f"{variant_id}-{candidate_index}",
                    "seed": seed,
                    "output": str(output_path),
                    "width": width,
                    "height": height,
                    "highres_max_side": reference_max_side,
                }
            )
            jobs.append(
                {
                    "job_id": f"{variant_id}-{candidate_index}",
                    "prompt": brief["image_prompt"].rstrip() + f"\n\nArtistic style: {style}.",
                    "negative_prompt": brief.get("negative_prompt", ""),
                    "seed": seed,
                    "width": width,
                    "height": height,
                    "highres_max_side": reference_max_side,
                    "steps": settings.imagegen_steps,
                    "guidance": settings.imagegen_guidance,
                    "output": str(output_path),
                    "concept_id": concept_id,
                    "candidate_index": candidate_index,
                    "style": style,
                }
            )
        generation = generate_with_lease(settings, jobs, variant_dir, logger)
        write_json(variant_dir / "imagegen_results.json", generation)
        by_job = {
            str(item.get("job_id")): item
            for item in generation.get("jobs", [])
            if isinstance(item, dict)
        }
        entries: list[dict[str, Any]] = []
        for index, job in enumerate(payload, start=1):
            job_result = by_job.get(job["job_id"])
            output = Path(job["output"])
            if not job_result or not job_result.get("ok") or not output.is_file():
                continue
            similarity = compare_generated_to_references(
                output,
                parent.get("reference_thumbnails", []),
                threshold=settings.imagegen_similarity_threshold,
            )
            entries.append(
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
        acceptable = [entry for entry in entries if not entry["similarity"].get("near_copy")]
        if not acceptable:
            raise RerollError("all rerolled candidates were rejected by the similarity gate or generation failed")
        with LocalLLM(settings) as llm:
            generated_selection = choose_generated_candidate(
                settings, llm, brief_record, acceptable, variant_dir, logger
            )
        if generated_selection.get("chosen_id") is None:
            raise RerollError(
                "the VLM rejected every rerolled candidate: "
                + str(generated_selection.get("reason") or "no reason supplied")
            )
        chosen = next(entry for entry in acceptable if entry["id"] == generated_selection["chosen_id"])
        state["generated_candidates"] = entries
        state["generated_selection"] = generated_selection
        state["chosen_generated"] = chosen
        reference_dir = variant_dir / "download"
        reference_dir.mkdir(exist_ok=False)
        reference_path = reference_dir / "reference.png"
        with Image.open(chosen["path"]) as generated_image:
            generated_image.convert("RGB").save(reference_path, format="PNG")
        write_json(
            reference_dir / "reference.json",
            {
                "schema": "painter_inspiration_reroll_reference_v1",
                "created_at": utc_now(),
                "run_id": run_dir.name,
                "concept_id": concept_id,
                "variant_id": variant_id,
                "variant_of": concept_id,
                "style": style,
                "origin": "ai_generated_from_text_brief",
                "source_pixels_used_by_generator": False,
                "source_pixels_used_by_painter": False,
                "generated_file": chosen["path"],
                "seed": chosen["seed"],
                "image_prompt": brief["image_prompt"],
                "brief": brief,
                "generated_selection": generated_selection,
                "originality_check": chosen["similarity"],
                "inspiration_references": parent.get("inspiration_items", []),
                "reference_board_ids": parent.get("reference_board_ids", []),
                "files": {"reference_png": {"path": reference_path.name, "bytes": reference_path.stat().st_size}},
            },
        )
        state["painting_reference_path"] = str(reference_path)
        if oil_painting:
            paint = paint_with_hydrogen(settings, variant_dir, reference_path, logger, max_side=paint_max_side)
            final_export = finalize_png_export(variant_dir, paint, logger)
            elapsed = paint.get("duration_s")
        else:
            final_path = variant_dir / "final.png"
            shutil.copyfile(reference_path, final_path)
            with Image.open(final_path) as final_image:
                final_width, final_height = final_image.size
            paint = {
                "mode": "generated_image_only",
                "skipped_oil_painting": True,
                "duration_s": 0.0,
            }
            final_export = {
                "path": str(final_path),
                "width": final_width,
                "height": final_height,
                "sha256": hashlib.sha256(final_path.read_bytes()).hexdigest(),
            }
            elapsed = 0.0
        state.update(
            {
                "status": "completed",
                "paint": paint,
                "final_export": final_export,
                "elapsed_s": elapsed,
                "oil_painting": oil_painting,
                "completed_at": utc_now(),
            }
        )
        relative_final = variant_dir.joinpath("final.png").resolve().relative_to(run_root.resolve()).as_posix()
        variant_summary = {
            **variant_summary,
            "status": "completed",
            "seed": chosen["seed"],
            "similarity": chosen["similarity"],
            "rationale": generated_selection.get("reason"),
            "final_png": str(variant_dir / "final.png"),
            "relative_final_png": relative_final,
            "reference_png": str(reference_path),
            "painted_ora": str(variant_dir / "hydrogen" / "oil.ora") if oil_painting else None,
            "paint_duration_s": elapsed if oil_painting else None,
            "oil_painting": oil_painting,
            "width": final_export.get("width"),
            "height": final_export.get("height"),
            "sha256": final_export.get("sha256"),
            "completed_at": state["completed_at"],
            "result_json": str(variant_dir / "result.json"),
        }
        state["artifacts"] = {
            "run_dir": str(variant_dir),
            "run_log": str(variant_dir / "run.log"),
            "result_json": str(variant_dir / "result.json"),
            "final_png": str(variant_dir / "final.png"),
            "painted_ora": str(variant_dir / "hydrogen" / "oil.ora") if oil_painting else None,
            "generated_reference": str(reference_path),
        }
        parent.setdefault("variants", []).append(variant_summary)
        result["updated_at"] = utc_now()
        write_json(variant_dir / "result.json", state)
        write_json(result_path, result)
        logger.event(
            "reroll_completed",
            f"concept={concept_id} variant={variant_id} final={variant_dir / 'final.png'} elapsed_s={elapsed}",
            concept_id=concept_id,
            variant_id=variant_id,
            final_png=str(variant_dir / "final.png"),
        )
        return variant_summary
    except Exception as exc:
        state["status"] = "failed"
        state["error"] = {"type": type(exc).__name__, "message": str(exc)}
        variant_summary.update(
            {
                "status": "failed",
                "error": str(exc),
                "completed_at": utc_now(),
            }
        )
        parent.setdefault("variants", []).append(variant_summary)
        result["updated_at"] = utc_now()
        write_json(variant_dir / "result.json", state)
        write_json(result_path, result)
        logger.event("reroll_failed", f"concept={concept_id} variant={variant_id}: {type(exc).__name__}: {exc}", error=str(exc))
        raise RerollError(f"reroll failed: {type(exc).__name__}: {exc}") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Re-roll and repaint one saved concept on a different seed.")
    parser.add_argument("run_dir")
    parser.add_argument("concept_id")
    parser.add_argument("--workspace", default=None)
    parser.add_argument("--echo", action="store_true")
    args = parser.parse_args(argv)
    try:
        summary = reroll_concept(
            Path(args.run_dir),
            args.concept_id,
            workspace=Path(args.workspace) if args.workspace else None,
            echo=args.echo,
        )
        print(json.dumps(summary, ensure_ascii=False))
        return 0
    except Exception as exc:
        print(f"REROLL FAILED: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
