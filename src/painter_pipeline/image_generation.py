from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from PIL import Image

from .config import Settings
from .runlog import RunLogger
from .util import utc_now, write_json


class ImageGenerationError(RuntimeError):
    pass


def dhash64(path: Path) -> int:
    """A small perceptual difference hash for near-copy screening."""
    with Image.open(path) as source:
        image = source.convert("L").resize((9, 8), Image.Resampling.LANCZOS)
        flattened = getattr(image, "get_flattened_data", image.getdata)
        pixels = list(flattened())
    value = 0
    for row in range(8):
        base = row * 9
        for column in range(8):
            value = (value << 1) | int(pixels[base + column] > pixels[base + column + 1])
    return value


def hamming_distance(left: int, right: int) -> int:
    return (left ^ right).bit_count()


def compare_generated_to_references(
    generated_path: Path,
    references: list[dict[str, Any]],
    *,
    threshold: int,
) -> dict[str, Any]:
    generated_hash = dhash64(generated_path)
    best_distance: int | None = None
    closest: dict[str, Any] | None = None
    checked = 0
    for reference in references:
        path_value = reference.get("path") if isinstance(reference, dict) else None
        if not path_value:
            continue
        try:
            distance = hamming_distance(generated_hash, dhash64(Path(str(path_value))))
        except Exception:
            continue
        checked += 1
        if best_distance is None or distance < best_distance:
            best_distance = distance
            closest = reference
    near_copy = best_distance is not None and best_distance <= threshold
    return {
        "generated_hash": f"{generated_hash:016x}",
        "closest_reference": (
            {
                "candidate_id": closest.get("candidate_id"),
                "path": closest.get("path"),
                "title": closest.get("title"),
            }
            if closest
            else None
        ),
        "hamming_distance": best_distance,
        "hash_bits": 64,
        "threshold": threshold,
        "near_copy": near_copy,
        "references_checked": checked,
    }


def setup_generation_size(aspect: str | None, max_side: int) -> tuple[int, int]:
    side = max(512, min(int(max_side), 1024))
    side = (side // 32) * 32
    short = ((side * 3) // 4 // 32) * 32
    if str(aspect).lower() == "landscape":
        return side, short
    if str(aspect).lower() == "portrait":
        return short, side
    return side, side


def deterministic_seed(*parts: object) -> int:
    digest = hashlib.sha256(":".join(str(part) for part in parts).encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "big") & 0x7FFFFFFF


def _lms_executable(settings: Settings) -> str | None:
    found = shutil.which(settings.lms_exe)
    if found:
        return found
    candidate = Path(settings.lms_exe).expanduser()
    return str(candidate) if candidate.is_file() else None


def _lms_json(exe: str, *arguments: str) -> Any:
    process = subprocess.run(
        [exe, *arguments],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=45,
        check=False,
    )
    if process.returncode != 0:
        raise ImageGenerationError(process.stderr.strip() or process.stdout.strip() or "lms command failed")
    text = (process.stdout or "").strip()
    if not text:
        return []
    return json.loads(text)


def lease_state_path(settings: Settings) -> Path:
    """Marker file recording which LLMs were unloaded and not yet restored."""
    return Path(settings.workspace) / ".cache" / "llm_lease.json"


class LMStudioLease:
    """Temporarily unload LM Studio's LLMs for the diffusion worker, then restore them.

    The unloaded models are also written to ``lease_state_path`` so that a hard kill
    (the Studio's Stop uses ``taskkill /F``, which skips ``finally`` blocks) can be
    recovered later by :func:`restore_orphaned_lease`.
    """

    def __init__(self, settings: Settings, logger: RunLogger) -> None:
        self.settings = settings
        self.logger = logger
        self.loaded: list[dict[str, Any]] = []
        self.released = False

    def _write_state(self) -> None:
        try:
            path = lease_state_path(self.settings)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                json.dumps({"unloaded_at": utc_now(), "models": self.loaded}, indent=2),
                encoding="utf-8",
            )
        except OSError as exc:
            self.logger.event("imagegen_llm_lease_state_warning", f"could not record the LLM lease: {exc}")

    def _clear_state(self) -> None:
        try:
            lease_state_path(self.settings).unlink(missing_ok=True)
        except OSError:
            pass

    def release(self) -> None:
        if not self.settings.imagegen_manage_llm or self.settings.imagegen_device == "cpu":
            return
        executable = _lms_executable(self.settings)
        if not executable:
            self.logger.event(
                "imagegen_llm_lease_skipped",
                "LM Studio CLI `lms` was not found; the generator will use CPU if VRAM is insufficient",
            )
            return
        try:
            loaded = _lms_json(executable, "ps", "--json")
            self.loaded = [item for item in loaded if isinstance(item, dict) and item.get("identifier")]
            if not self.loaded:
                return
            # Record intent before unloading so a kill mid-unload is still recoverable.
            self._write_state()
            for item in self.loaded:
                identifier = str(item["identifier"])
                process = subprocess.run(
                    [executable, "unload", identifier],
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=120,
                    check=False,
                )
                if process.returncode != 0:
                    raise ImageGenerationError(
                        process.stderr.strip() or process.stdout.strip() or f"could not unload {identifier}"
                    )
            self.released = True
            self.logger.event(
                "imagegen_llm_unloaded",
                f"temporarily unloaded {', '.join(str(item['identifier']) for item in self.loaded)} to free GPU memory",
                identifiers=[str(item["identifier"]) for item in self.loaded],
            )
            time.sleep(1.0)
        except Exception as exc:
            self.logger.event(
                "imagegen_llm_unload_warning",
                f"could not unload the local LLM: {exc}; the generator will use available VRAM or CPU",
                error=str(exc),
            )

    def restore(self) -> None:
        if not self.released or not self.loaded:
            # Unload may have failed part-way (state already written); clean up if nothing is held.
            if not self.loaded:
                self._clear_state()
            return
        executable = _lms_executable(self.settings)
        if not executable:
            self.logger.event("imagegen_llm_restore_warning", "LM Studio CLI disappeared before model restore")
            return
        failures = 0
        for item in self.loaded:
            identifier = str(item["identifier"])
            command = [
                executable,
                "load",
                str(item.get("modelKey") or identifier),
                "--identifier",
                identifier,
                "--gpu",
                "max",
                "--context-length",
                str(int(item.get("contextLength") or 4096)),
                "--parallel",
                str(int(item.get("parallel") or 1)),
                "-y",
            ]
            try:
                process = subprocess.run(
                    command,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=360,
                    check=False,
                )
                if process.returncode != 0:
                    raise ImageGenerationError(
                        process.stderr.strip() or process.stdout.strip() or f"could not reload {identifier}"
                    )
                self.logger.event(
                    "imagegen_llm_restored",
                    f"reloaded {identifier} after image generation",
                    identifier=identifier,
                )
            except Exception as exc:
                failures += 1
                self.logger.event(
                    "imagegen_llm_restore_failed",
                    f"could not restore {identifier}: {exc}. Reload it in LM Studio before the next VLM step.",
                    identifier=identifier,
                    error=str(exc),
                )
        self.released = False
        if failures == 0:
            self._clear_state()


def restore_orphaned_lease(settings: Settings, logger: RunLogger) -> bool:
    """Reload LLMs left unloaded by a run that was killed before its ``finally`` ran.

    Returns True when a pending lease was found (whether or not every model reloaded).
    Models LM Studio already reports as loaded are skipped, so a manual reload is safe.
    """
    path = lease_state_path(settings)
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    models = payload.get("models") if isinstance(payload, dict) else None
    models = [m for m in (models or []) if isinstance(m, dict) and m.get("identifier")]
    lease = LMStudioLease(settings, logger)
    if not models:
        lease._clear_state()
        return False
    executable = _lms_executable(settings)
    if executable:
        try:
            already = {
                str(item.get("identifier"))
                for item in _lms_json(executable, "ps", "--json")
                if isinstance(item, dict)
            }
        except Exception:
            already = set()
        models = [m for m in models if str(m["identifier"]) not in already]
    lease.loaded = models
    lease.released = True
    logger.event(
        "imagegen_llm_orphan_recovery",
        "a previous run was stopped while the LLM was unloaded; reloading it",
        identifiers=[str(m["identifier"]) for m in models],
    )
    lease.restore()
    return True


def run_imagegen_worker(
    settings: Settings,
    jobs: list[dict[str, Any]],
    run_dir: Path,
    logger: RunLogger,
    *,
    lease: LMStudioLease | None = None,
) -> dict[str, Any]:
    if settings.imagegen_backend not in {"diffusers", "sd_cpp"}:
        raise ImageGenerationError(
            f"unsupported PAINTER_IMAGEGEN_BACKEND={settings.imagegen_backend!r}; use 'diffusers' or 'sd_cpp'"
        )
    if not jobs:
        return {"schema": "painter_imagegen_results_v1", "jobs": [], "model": settings.imagegen_model}
    if not settings.imagegen_python.is_file():
        raise ImageGenerationError(
            f"image-generation runtime is missing: {settings.imagegen_python}. Run scripts/setup-imagegen.ps1."
        )
    if not settings.imagegen_worker.is_file():
        raise ImageGenerationError(f"image-generation worker is missing: {settings.imagegen_worker}")
    if settings.imagegen_backend == "sd_cpp":
        if not settings.imagegen_sdcpp_exe.is_file():
            raise ImageGenerationError(
                f"stable-diffusion.cpp runtime is missing: {settings.imagegen_sdcpp_exe}. "
                "Run scripts/setup-sdcpp.ps1."
            )
        model_path = Path(settings.imagegen_model).expanduser()
        if not model_path.is_absolute():
            model_path = settings.workspace / model_path
        if not model_path.is_file():
            raise ImageGenerationError(
                f"SDXL GGUF model is missing: {model_path}. Set PAINTER_IMAGEGEN_MODEL to the .gguf file."
            )
    jobs_path = run_dir / "imagegen_jobs.json"
    results_path = run_dir / "imagegen_results.json"
    log_path = run_dir / "imagegen_worker.log"
    write_json(jobs_path, jobs)
    if results_path.exists():
        results_path.unlink()
    settings.imagegen_cache_dir.mkdir(parents=True, exist_ok=True)
    command = [
        str(settings.imagegen_python),
        str(settings.imagegen_worker),
        "--backend",
        settings.imagegen_backend,
        "--model",
        settings.imagegen_model,
        "--cache-dir",
        str(settings.imagegen_cache_dir),
        "--device",
        settings.imagegen_device,
        "--sd-cli",
        str(settings.imagegen_sdcpp_exe),
        "--sampling-method",
        settings.imagegen_sampling_method,
        "--hires" if settings.imagegen_hires else "--no-hires",
        "--hires-max-side",
        str(settings.imagegen_hires_max_side),
        "--hires-steps",
        str(settings.imagegen_hires_steps),
        "--hires-denoise",
        str(settings.imagegen_hires_denoise),
        "--hires-upscaler",
        settings.imagegen_hires_upscaler,
        "--refiner-model",
        settings.imagegen_refiner_model,
        "--refiner-strength",
        str(settings.imagegen_refiner_strength),
        "--refiner-steps",
        str(settings.imagegen_refiner_steps),
        "--stage-timeout-s",
        str(max(60, settings.imagegen_timeout_s)),
        "--jobs",
        str(jobs_path),
        "--results",
        str(results_path),
    ]
    environment = os.environ.copy()
    environment["HF_HOME"] = str(settings.imagegen_cache_dir)
    environment["HF_HUB_CACHE"] = str(settings.imagegen_cache_dir / "hub")
    environment["PYTHONUTF8"] = "1"
    logger.event(
        "imagegen_worker_started",
        f"jobs={len(jobs)} model={settings.imagegen_model} device={settings.imagegen_device} "
        f"backend={settings.imagegen_backend} log={log_path.name}",
        jobs=len(jobs),
        model=settings.imagegen_model,
        device=settings.imagegen_device,
        jobs_path=str(jobs_path),
    )
    started = time.monotonic()
    with log_path.open("wb") as output_handle:
        process = subprocess.Popen(
            command,
            cwd=str(settings.workspace),
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=output_handle,
            stderr=subprocess.STDOUT,
        )
        try:
            return_code = process.wait(timeout=settings.imagegen_timeout_s)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=10)
            raise ImageGenerationError(
                f"image-generation worker exceeded {settings.imagegen_timeout_s}s; see {log_path}"
            ) from None
    elapsed = round(time.monotonic() - started, 3)
    text = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else ""
    tail = "\n".join(text.splitlines()[-12:])
    if not results_path.is_file():
        raise ImageGenerationError(
            f"image-generation worker exited {return_code} without results. Last log lines:\n{tail}"
        )
    try:
        payload = json.loads(results_path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise ImageGenerationError(f"could not parse image-generation results: {exc}") from exc
    payload.setdefault("jobs", [])
    payload.update(
        {
            "worker_exit_code": return_code,
            "wall_elapsed_s": elapsed,
            "worker_log": str(log_path),
            "jobs_file": str(jobs_path),
            "results_file": str(results_path),
            "finished_at": utc_now(),
        }
    )
    write_json(results_path, payload)
    logger.event(
        "imagegen_worker_finished",
        f"exit={return_code} jobs={len(payload['jobs'])} ok={sum(1 for item in payload['jobs'] if item.get('ok'))} "
        f"elapsed_s={elapsed} device={payload.get('device')}",
        exit_code=return_code,
        elapsed_s=elapsed,
        device=payload.get("device"),
        successful_jobs=sum(1 for item in payload["jobs"] if item.get("ok")),
        log_path=str(log_path),
    )
    if return_code not in {0, 3}:
        raise ImageGenerationError(
            f"image-generation worker exited {return_code}; see {log_path}\n{tail}"
        )
    return payload


def generate_with_lease(
    settings: Settings,
    jobs: list[dict[str, Any]],
    run_dir: Path,
    logger: RunLogger,
) -> dict[str, Any]:
    lease = LMStudioLease(settings, logger)
    lease.release()
    try:
        return run_imagegen_worker(settings, jobs, run_dir, logger, lease=lease)
    finally:
        lease.restore()
