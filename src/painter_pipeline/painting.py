from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from PIL import Image

from .config import Settings
from .runlog import RunLogger
from .util import sha256_file, write_json


class PaintError(RuntimeError):
    pass


def _relative_artifact(path: Path, run_dir: Path) -> str:
    try:
        return str(path.resolve().relative_to(run_dir.resolve())).replace("\\", "/")
    except ValueError:
        return str(path)


def paint_with_hydrogen(
    settings: Settings,
    run_dir: Path,
    reference_path: Path,
    logger: RunLogger,
    *,
    max_side: int | None = None,
) -> dict[str, Any]:
    """Run the instrumented oil loop on Hydrogen Brush's unchanged engine."""
    max_side = int(settings.paint_max_side if max_side is None else max_side)
    if max_side < 256:
        raise PaintError("max_side must be at least 256 pixels")
    docker = shutil.which(settings.docker_exe)
    if not docker:
        raise PaintError(f"Docker executable {settings.docker_exe!r} was not found on PATH")
    bridge = settings.hydrogen_dir / "engine" / "_mypaint_bridge.so"
    if not bridge.is_file() or bridge.stat().st_size == 0:
        raise PaintError(f"Native bridge {bridge} is missing. Run scripts/setup.ps1 first.")
    if not reference_path.is_file():
        raise PaintError(f"Reference image does not exist: {reference_path}")
    image_check = subprocess.run(
        [docker, "image", "inspect", settings.docker_image],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
        timeout=30,
    )
    if image_check.returncode != 0:
        raise PaintError(
            f"Docker image {settings.docker_image!r} is unavailable: {image_check.stderr.strip()[:500]}. "
            "Run scripts/setup.ps1 first."
        )
    out_dir = run_dir / "hydrogen"
    if out_dir.exists():
        raise PaintError(f"Hydrogen Brush output directory already exists (must be fresh): {out_dir}")

    workspace = settings.workspace.resolve()
    repo = settings.hydrogen_dir.resolve()

    def container_path(path: Path) -> str:
        try:
            relative = path.resolve().relative_to(workspace).as_posix()
        except ValueError as exc:
            raise PaintError(f"{path} must be inside the workspace {workspace} for Docker mounting") from exc
        return "/workspace/" + relative

    ref_container = container_path(reference_path)
    out_container = container_path(out_dir)
    digest = hashlib.sha1(str(run_dir.resolve()).encode("utf-8")).hexdigest()[:12]
    container_name = f"painter-loop-{digest}"
    runner_args = [
        "python",
        "-m",
        "painter_pipeline.oil_live_runner",
        ref_container,
        out_container,
        "--push",
        f"{settings.paint_push:g}",
        "--elasticity",
        f"{settings.paint_elasticity:g}",
        "--max-side",
        str(max_side),
        "--preview-fps",
        f"{settings.preview_fps:g}",
        "--preview-max-side",
        str(settings.preview_max_side),
        "--preview-capture-every",
        str(settings.preview_capture_every),
        "--preview-quality",
        str(settings.preview_quality),
    ]
    command = [
        docker,
        "run",
        "--rm",
        "--name",
        container_name,
        "--volume",
        f"{workspace}:/workspace",
        "--workdir",
        "/workspace/" + repo.relative_to(workspace).as_posix(),
        "--env",
        "PYTHONPATH=/workspace/src",
        settings.docker_image,
        *runner_args,
    ]
    display = subprocess.list2cmdline(command)
    stdout_path = run_dir / "paint_stdout.log"
    write_json(
        run_dir / "paint_command.json",
        {
            "docker_argv": command,
            "docker_argv_display": display,
            "host_cwd": str(workspace),
            "hydrogen_command_inside_container": runner_args,
            "entry_point": "painter_pipeline.oil_live_runner",
            "based_on": "examples.oil_from_blank",
            "max_side": max_side,
            "preview_fps": settings.preview_fps,
            "preview_max_side": settings.preview_max_side,
            "preview_capture_every": settings.preview_capture_every,
        },
    )
    logger.event(
        "paint_started",
        f"entry_point=python -m painter_pipeline.oil_live_runner reference={ref_container} out={out_container} "
        f"max_side={max_side} push={settings.paint_push:g} elasticity={settings.paint_elasticity:g} "
        f"preview_fps={settings.preview_fps:g} preview_max_side={settings.preview_max_side}",
        docker_command=display,
        container_name=container_name,
        reference_container_path=ref_container,
        output_container_path=out_container,
        max_side=max_side,
        preview_fps=settings.preview_fps,
        preview_max_side=settings.preview_max_side,
    )
    started = time.monotonic()
    try:
        with stdout_path.open("wb") as output_handle:
            proc = subprocess.Popen(
                command,
                cwd=str(workspace),
                stdin=subprocess.DEVNULL,
                stdout=output_handle,
                stderr=subprocess.STDOUT,
            )
            try:
                return_code = proc.wait(timeout=settings.paint_timeout_s)
            except subprocess.TimeoutExpired:
                subprocess.run(
                    [docker, "rm", "-f", container_name],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=30,
                )
                proc.kill()
                proc.wait(timeout=10)
                raise PaintError(f"Hydrogen Brush exceeded {settings.paint_timeout_s}s and was stopped") from None
    except OSError as exc:
        raise PaintError(f"Could not launch Docker paint command: {exc}") from exc
    elapsed = round(time.monotonic() - started, 3)
    output_text = stdout_path.read_text(encoding="utf-8", errors="replace")
    tail = output_text.splitlines()[-8:]
    runner_summary: dict[str, Any] | None = None
    for line in reversed(output_text.splitlines()):
        candidate_summary = line.strip()
        if not candidate_summary.startswith("{"):
            continue
        try:
            parsed_summary = json.loads(candidate_summary)
            if isinstance(parsed_summary, dict) and "passes" in parsed_summary:
                runner_summary = parsed_summary
                break
        except ValueError:
            continue
    if tail:
        logger.event("paint_output_tail", " | ".join(tail))
    if return_code != 0:
        logger.event(
            "paint_failed",
            f"exit_code={return_code} elapsed_s={elapsed}; see {stdout_path.name}",
            exit_code=return_code,
            elapsed_s=elapsed,
            stdout_path=str(stdout_path),
        )
        raise PaintError(f"Hydrogen Brush exited with code {return_code}. See {stdout_path}")

    oil_png = out_dir / "oil.png"
    oil_ora = out_dir / "oil.ora"
    stats_path = out_dir / "stats.json"
    if not oil_png.is_file() or oil_png.stat().st_size == 0:
        raise PaintError(f"Hydrogen Brush finished but did not produce {oil_png}")
    if not oil_ora.is_file() or oil_ora.stat().st_size == 0:
        raise PaintError(f"Hydrogen Brush finished but did not produce {oil_ora}")
    with Image.open(oil_png) as rendered:
        rendered.load()
        width, height = rendered.size
        mode = rendered.mode
        png_format = rendered.format
    stats: list[dict[str, Any]] = []
    if stats_path.is_file():
        try:
            loaded = json.loads(stats_path.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                stats = loaded
        except Exception as exc:
            logger.event("paint_stats_warning", f"could not parse stats.json: {exc}")
    pass_images = sorted(str(path.relative_to(run_dir)).replace("\\", "/") for path in out_dir.glob("pass_*.png"))
    result = {
        "entry_point": "python -m painter_pipeline.oil_live_runner",
        "based_on": "examples.oil_from_blank",
        "max_side": max_side,
        "preview_fps": settings.preview_fps,
        "preview_max_side": settings.preview_max_side,
        "container_command": runner_args,
        "docker_command": display,
        "exit_code": return_code,
        "duration_s": elapsed,
        "output_dir": str(out_dir),
        "outputs": {
            "oil_png": {
                "path": str(oil_png),
                "relative_path": _relative_artifact(oil_png, run_dir),
                "bytes": oil_png.stat().st_size,
                "sha256": sha256_file(oil_png),
                "width": width,
                "height": height,
                "mode": mode,
                "format": png_format,
            },
            "oil_ora": {
                "path": str(oil_ora),
                "relative_path": _relative_artifact(oil_ora, run_dir),
                "bytes": oil_ora.stat().st_size,
                "sha256": sha256_file(oil_ora),
            },
            "stats_json": str(stats_path) if stats_path.is_file() else None,
            "pass_images": pass_images,
            "stdout_log": str(stdout_path),
        },
        "final_pass": stats[-1] if stats else None,
        "pass_count": len(stats),
        "stdout_tail": tail,
        "runner_summary": runner_summary,
    }
    logger.event(
        "paint_output_verified",
        f"path=hydrogen/oil.png bytes={oil_png.stat().st_size} size={width}x{height} sha256={result['outputs']['oil_png']['sha256']} "
        f"ora_bytes={oil_ora.stat().st_size} pass_records={len(stats)} elapsed_s={elapsed}",
        output_path=str(oil_png),
        output_sha256=result["outputs"]["oil_png"]["sha256"],
        width=width,
        height=height,
        bytes=oil_png.stat().st_size,
        ora_bytes=oil_ora.stat().st_size,
        pass_records=len(stats),
        elapsed_s=elapsed,
    )
    return result
