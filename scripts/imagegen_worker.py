"""Text-to-image worker for Painter's inspiration mode.

Run this with the isolated `.tools/imagegen-venv` Python. It receives only text
prompts, seeds, and output paths. Source photos are never passed to this process.
"""

from __future__ import annotations

import argparse
import json
import os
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
    parser.add_argument("--model", default="stabilityai/sdxl-turbo")
    parser.add_argument("--cache-dir", required=True)
    parser.add_argument("--device", choices=["auto", "cuda", "cpu"], default="auto")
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

