"""Text-to-image worker for Painter's inspiration mode.

Run this with the isolated `.tools/imagegen-venv` Python. It receives only text
prompts, seeds, and output paths. Source photos are never passed to this process.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import traceback
from pathlib import Path
from typing import Any


def _log(message: str) -> None:
    print(message, flush=True)


def resolve_device(requested: str) -> tuple[str, str]:
    import torch

    if requested == "cpu":
        return "cpu", "cpu"
    if requested == "cuda":
        if not torch.cuda.is_available():
            raise RuntimeError("CUDA was requested but torch.cuda.is_available() is false")
        return "cuda", "cuda"
    if requested != "auto":
        raise ValueError("device must be auto, cuda, or cpu")
    if torch.cuda.is_available():
        free_bytes, total_bytes = torch.cuda.mem_get_info()
        free_gib = free_bytes / (1024**3)
        total_gib = total_bytes / (1024**3)
        _log(f"CUDA free={free_gib:.2f} GiB total={total_gib:.2f} GiB")
        # SDXL-Turbo fp16 needs roughly 8-9 GiB including activations.
        if free_bytes >= int(8.0 * 1024**3):
            return "cuda", f"cuda:{torch.cuda.current_device()}"
        _log("Not enough free VRAM for SDXL fp16; falling back to CPU. Close the LLM for GPU speed.")
    return "cpu", "cpu"


def load_pipeline(model: str, cache_dir: str, device: str, dtype_name: str):
    import torch
    from diffusers import AutoPipelineForText2Image

    dtype = torch.float16 if dtype_name == "float16" else torch.float32
    kwargs: dict[str, Any] = {
        "torch_dtype": dtype,
        "use_safetensors": True,
        "cache_dir": cache_dir,
    }
    if device == "cuda":
        kwargs["variant"] = "fp16"
    try:
        pipe = AutoPipelineForText2Image.from_pretrained(model, **kwargs)
    except Exception as exc:
        if "variant" not in kwargs:
            raise
        _log(f"fp16 variant load failed ({exc}); retrying without variant")
        kwargs.pop("variant", None)
        pipe = AutoPipelineForText2Image.from_pretrained(model, **kwargs)
    pipe.to(device)
    try:
        pipe.enable_vae_slicing()
    except Exception:
        pass
    if device == "cpu":
        try:
            pipe.enable_attention_slicing()
        except Exception:
            pass
    try:
        pipe.set_progress_bar_config(disable=True)
    except Exception:
        pass
    return pipe


def run_download(model: str, cache_dir: str) -> None:
    from huggingface_hub import snapshot_download

    started = time.monotonic()
    path = snapshot_download(
        model,
        cache_dir=cache_dir,
        ignore_patterns=["*.bin", "*.onnx", "*.msgpack"],
    )
    _log(f"MODEL_PATH {path} elapsed_s={round(time.monotonic() - started, 1)}")


def highres_target_size(width: int, height: int, max_side: int) -> tuple[int, int]:
    """Scale to the requested long side, aligned to the SDXL latent grid."""
    if max_side <= max(width, height):
        return int(width), int(height)
    scale = float(max_side) / float(max(width, height))
    return (
        max(64, int(round(width * scale / 64.0)) * 64),
        max(64, int(round(height * scale / 64.0)) * 64),
    )


def _sd_cpp_common(args: argparse.Namespace, job: dict[str, Any]) -> list[str]:
    prompt = str(job["prompt"])
    negative = str(job.get("negative_prompt") or "").strip()
    width = int(job.get("width", 1024))
    height = int(job.get("height", 1024))
    command = [
        str(args.sd_cli),
        "-p",
        prompt,
        "-W",
        str(width),
        "-H",
        str(height),
        "--steps",
        str(int(job.get("steps", 24))),
        "--cfg-scale",
        str(float(job.get("guidance", 6.5))),
        "--sampling-method",
        str(args.sampling_method),
        "-s",
        str(int(job["seed"])),
        "--vae-tiling",
    ]
    if negative:
        command[1:1] = ["-n", negative]
    if str(args.device).lower() == "cpu":
        command += ["--backend", "cpu"]
    return command


def build_sd_cpp_base_command(
    args: argparse.Namespace,
    job: dict[str, Any],
    output_path: Path,
    *,
    hires_target: tuple[int, int] | None = None,
) -> list[str]:
    command = _sd_cpp_common(args, job)
    command[1:1] = ["-m", str(Path(args.model).expanduser())]
    if hires_target and tuple(hires_target) != (int(job.get("width", 1024)), int(job.get("height", 1024))):
        target_width, target_height = hires_target
        command += [
            "--hires",
            "--hires-upscaler",
            str(args.hires_upscaler),
            "--hires-width",
            str(int(target_width)),
            "--hires-height",
            str(int(target_height)),
            "--hires-denoising-strength",
            str(float(args.hires_denoise)),
            "--hires-steps",
            str(int(args.hires_steps)),
        ]
    command += ["-o", str(output_path)]
    return command


def build_sd_cpp_refiner_command(
    args: argparse.Namespace,
    job: dict[str, Any],
    input_path: Path,
    output_path: Path,
    width: int,
    height: int,
) -> list[str]:
    command = _sd_cpp_common(args, job)
    command[1:1] = ["-m", str(Path(args.refiner_model).expanduser())]
    command[1:1] = ["-i", str(input_path)]
    command[command.index("--steps") + 1] = str(int(args.refiner_steps))
    # Image-to-image uses --strength rather than the base text-to-image step count.
    command.insert(command.index("--steps"), "--strength")
    command.insert(command.index("--steps"), str(float(args.refiner_strength)))
    command[command.index("-W") + 1] = str(int(width))
    command[command.index("-H") + 1] = str(int(height))
    command += ["-o", str(output_path)]
    return command


def _run_sd_cpp_stage(
    command: list[str],
    log_path: Path,
    label: str,
    *,
    cwd: Path,
    timeout_s: int,
) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    _log(f"sd_cpp stage={label} log={log_path}")
    with log_path.open("w", encoding="utf-8", errors="replace") as handle:
        try:
            process = subprocess.run(
                command,
                cwd=str(cwd),
                stdin=subprocess.DEVNULL,
                stdout=handle,
                stderr=subprocess.STDOUT,
                timeout=timeout_s,
                check=False,
            )
        except subprocess.TimeoutExpired:
            raise RuntimeError(f"sd-cli stage {label!r} timed out after {timeout_s}s")
    if process.returncode != 0:
        text = log_path.read_text(encoding="utf-8", errors="replace").replace("\r", "\n")
        lines = [line for line in text.splitlines() if line.strip() and not line.lstrip().startswith("|")]
        raise RuntimeError(
            f"sd-cli stage {label!r} failed exit {process.returncode}: " + " | ".join(lines[-4:])
        )


def run_sd_cpp_jobs(args: argparse.Namespace) -> dict[str, Any]:
    """Run jobs through stable-diffusion.cpp with an optional hires/refiner workflow."""
    from PIL import Image

    jobs = json.loads(Path(args.jobs).read_text(encoding="utf-8"))
    if not isinstance(jobs, list):
        raise ValueError("jobs file must contain a JSON list")
    cli_path = Path(str(args.sd_cli or "")).expanduser()
    model_path = Path(str(args.model)).expanduser()
    if not cli_path.is_file():
        raise FileNotFoundError(
            f"stable-diffusion.cpp sd-cli.exe is missing at {cli_path}; run scripts/setup-sdcpp.ps1"
        )
    if not model_path.is_file():
        raise FileNotFoundError(
            f"SDXL GGUF model is missing at {model_path}; set PAINTER_IMAGEGEN_MODEL to the .gguf file"
        )
    refiner_path = Path(str(args.refiner_model)).expanduser() if str(args.refiner_model or "").strip() else None
    if refiner_path is not None and not refiner_path.is_file():
        raise FileNotFoundError(f"configured refiner GGUF is missing at {refiner_path}")
    device_label = "cpu" if str(args.device).lower() == "cpu" else "cuda"
    _log(
        f"stable-diffusion.cpp backend model={model_path.name} device={device_label} "
        f"hires={args.hires} refiner={refiner_path.name if refiner_path else 'none'}"
    )
    results: list[dict[str, Any]] = []
    for index, job in enumerate(jobs, start=1):
        job_id = str(job.get("job_id") or f"job-{index}")
        output_path = Path(str(job["output"]))
        started = time.monotonic()
        try:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            stages = output_path.parent / "stages"
            stages.mkdir(exist_ok=True)
            width = int(job.get("width", 1024))
            height = int(job.get("height", 1024))
            target_max = int(job.get("highres_max_side") or args.hires_max_side or 0)
            target_size = (
                highres_target_size(width, height, target_max)
                if args.hires and target_max > max(width, height)
                else (width, height)
            )
            use_hires = tuple(target_size) != (width, height)
            stage_name = "hires" if use_hires else "base"
            base_output = stages / f"{output_path.stem}-{stage_name}.png"
            base_command = build_sd_cpp_base_command(
                args, job, base_output, hires_target=target_size if use_hires else None
            )
            _run_sd_cpp_stage(
                base_command,
                stages / f"{output_path.stem}-{stage_name}.log",
                stage_name,
                cwd=cli_path.parent,
                timeout_s=int(args.stage_timeout_s),
            )
            current = base_output
            refiner_used = False
            refiner_error = ""
            if refiner_path is not None:
                try:
                    with Image.open(current) as image:
                        current_width, current_height = image.size
                    refined_output = stages / f"{output_path.stem}-refined.png"
                    refiner_command = build_sd_cpp_refiner_command(
                        args,
                        job,
                        current,
                        refined_output,
                        current_width,
                        current_height,
                    )
                    _run_sd_cpp_stage(
                        refiner_command,
                        stages / f"{output_path.stem}-refiner.log",
                        "refiner",
                        cwd=cli_path.parent,
                        timeout_s=int(args.stage_timeout_s),
                    )
                    current = refined_output
                    refiner_used = True
                except Exception as exc:
                    refiner_error = f"{type(exc).__name__}: {exc}"
                    _log(f"[{index}/{len(jobs)}] {job_id} refiner skipped: {refiner_error}")
            shutil.copyfile(current, output_path)
            with Image.open(output_path) as image:
                final_width, final_height = image.size
            result = {
                "job_id": job_id,
                "ok": True,
                "output": str(output_path),
                "seed": int(job["seed"]),
                "width": final_width,
                "height": final_height,
                "base_size": [width, height],
                "hires_target": [target_size[0], target_size[1]] if use_hires else None,
                "hires_used": use_hires,
                "refiner_used": refiner_used,
                "refiner_error": refiner_error,
                "stage_files": {
                    "final_before_copy": str(current),
                    "base_stage_log": str(stages / f"{output_path.stem}-{stage_name}.log"),
                },
                "elapsed_s": round(time.monotonic() - started, 3),
            }
            _log(
                f"[{index}/{len(jobs)}] {job_id} OK {final_width}x{final_height} seed={job['seed']} "
                f"backend=sd_cpp hires={use_hires} refiner={refiner_used} elapsed_s={result['elapsed_s']}"
            )
        except Exception as exc:
            result = {
                "job_id": job_id,
                "ok": False,
                "error": f"{type(exc).__name__}: {exc}",
                "traceback": traceback.format_exc(),
                "elapsed_s": round(time.monotonic() - started, 3),
            }
            _log(f"[{index}/{len(jobs)}] {job_id} FAILED {result['error']}")
        results.append(result)
    return {
        "schema": "painter_imagegen_results_v1",
        "model": str(model_path),
        "backend": "sd_cpp",
        "device": device_label,
        "dtype": "quantized_gguf",
        "worker": "stable-diffusion.cpp",
        "sd_cli": str(cli_path),
        "sampling_method": args.sampling_method,
        "hires": {
            "enabled": bool(args.hires),
            "max_side": int(args.hires_max_side),
            "steps": int(args.hires_steps),
            "denoise": float(args.hires_denoise),
            "upscaler": args.hires_upscaler,
        },
        "refiner_model": str(refiner_path) if refiner_path else None,
        "jobs": results,
    }


def run_jobs(args: argparse.Namespace) -> dict[str, Any]:
    import diffusers
    import torch

    jobs = json.loads(Path(args.jobs).read_text(encoding="utf-8"))
    if not isinstance(jobs, list):
        raise ValueError("jobs file must contain a JSON list")
    device, torch_device = resolve_device(args.device)
    dtype_name = "float16" if device == "cuda" else "float32"
    _log(
        f"Loading {args.model} on {device} with {dtype_name}; "
        f"torch={torch.__version__} diffusers={diffusers.__version__} cuda={torch.cuda.is_available()}"
    )
    started_load = time.monotonic()
    pipe = load_pipeline(args.model, args.cache_dir, device, dtype_name)
    _log(f"Pipeline loaded on {device} in {round(time.monotonic() - started_load, 1)}s")
    results: list[dict[str, Any]] = []
    for index, job in enumerate(jobs, start=1):
        job_id = str(job.get("job_id") or f"job-{index}")
        output_path = Path(str(job["output"]))
        started = time.monotonic()
        try:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            generator = torch.Generator(device=torch_device).manual_seed(int(job["seed"]))
            call: dict[str, Any] = {
                "prompt": str(job["prompt"]),
                "num_inference_steps": int(job.get("steps", 2)),
                "guidance_scale": float(job.get("guidance", 0.0)),
                "width": int(job.get("width", 896)),
                "height": int(job.get("height", 896)),
                "generator": generator,
            }
            negative = str(job.get("negative_prompt") or "").strip()
            if negative:
                call["negative_prompt"] = negative
            image = pipe(**call).images[0]
            image.save(output_path, format="PNG")
            result = {
                "job_id": job_id,
                "ok": True,
                "output": str(output_path),
                "seed": int(job["seed"]),
                "width": int(image.width),
                "height": int(image.height),
                "elapsed_s": round(time.monotonic() - started, 3),
            }
            _log(
                f"[{index}/{len(jobs)}] {job_id} OK {image.width}x{image.height} "
                f"seed={job['seed']} elapsed_s={result['elapsed_s']}"
            )
        except Exception as exc:
            result = {
                "job_id": job_id,
                "ok": False,
                "error": f"{type(exc).__name__}: {exc}",
                "traceback": traceback.format_exc(),
                "elapsed_s": round(time.monotonic() - started, 3),
            }
            _log(f"[{index}/{len(jobs)}] {job_id} FAILED {result['error']}")
        results.append(result)
    return {
        "schema": "painter_imagegen_results_v1",
        "model": args.model,
        "backend": "diffusers",
        "device": device,
        "dtype": dtype_name,
        "torch_version": torch.__version__,
        "diffusers_version": diffusers.__version__,
        "jobs": results,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backend", choices=["diffusers", "sd_cpp"], default="diffusers")
    parser.add_argument("--model", default="stabilityai/sdxl-turbo")
    parser.add_argument("--cache-dir", required=True)
    parser.add_argument("--device", choices=["auto", "cuda", "cpu"], default="auto")
    parser.add_argument("--sd-cli", default="")
    parser.add_argument("--sampling-method", default="dpm++2m")
    parser.add_argument("--hires", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--hires-max-side", type=int, default=1600)
    parser.add_argument("--hires-steps", type=int, default=12)
    parser.add_argument("--hires-denoise", type=float, default=0.45)
    parser.add_argument("--hires-upscaler", default="Lanczos")
    parser.add_argument("--refiner-model", default="")
    parser.add_argument("--refiner-strength", type=float, default=0.22)
    parser.add_argument("--refiner-steps", type=int, default=20)
    parser.add_argument("--stage-timeout-s", type=int, default=1800)
    parser.add_argument("--jobs", help="JSON list of text-only generation jobs")
    parser.add_argument("--results", help="where to write JSON results")
    parser.add_argument("--download-only", action="store_true")
    args = parser.parse_args(argv)
    os.environ.setdefault("HF_HOME", str(Path(args.cache_dir).resolve()))
    os.environ.setdefault("HF_HUB_CACHE", str(Path(args.cache_dir).resolve() / "hub"))
    try:
        if args.download_only:
            run_download(args.model, args.cache_dir)
            return 0
        if not args.jobs or not args.results:
            parser.error("--jobs and --results are required unless --download-only is used")
        if args.backend == "sd_cpp":
            payload = run_sd_cpp_jobs(args)
        else:
            payload = run_jobs(args)
        Path(args.results).write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        return 0 if all(item.get("ok") for item in payload["jobs"]) else 3
    except Exception as exc:
        _log(f"FATAL {type(exc).__name__}: {exc}")
        traceback.print_exc()
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
