import argparse
import importlib.util
import json
import sys
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

from PIL import Image

from painter_pipeline import image_generation
from painter_pipeline.config import load_settings
from painter_pipeline.runlog import RunLogger


ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("imagegen_worker_sdcpp_test", ROOT / "scripts" / "imagegen_worker.py")
worker = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
_spec.loader.exec_module(worker)


def _args(tmp_path, **overrides):
    values = {
        "sd_cli": str(tmp_path / "sd-cli.exe"),
        "model": str(tmp_path / "base.gguf"),
        "refiner_model": str(tmp_path / "refiner.gguf"),
        "sampling_method": "dpm++2m",
        "device": "cuda",
        "hires": True,
        "hires_max_side": 1600,
        "hires_steps": 12,
        "hires_denoise": 0.45,
        "hires_upscaler": "Lanczos",
        "refiner_strength": 0.22,
        "refiner_steps": 20,
        "stage_timeout_s": 60,
        "steps": 24,
    }
    values.update(overrides)
    return argparse.Namespace(**values)


def _job(tmp_path):
    return {
        "job_id": "concept_1-1",
        "prompt": "moody harbor at blue hour",
        "negative_prompt": "text, watermark",
        "seed": 123456,
        "width": 1024,
        "height": 768,
        "steps": 24,
        "guidance": 6.5,
        "highres_max_side": 1600,
        "output": str(tmp_path / "out" / "candidate_1.png"),
    }


def test_config_sdxl_defaults_and_diffusers_fallback(monkeypatch, tmp_path):
    monkeypatch.setenv("PAINTER_IMAGEGEN_BACKEND", "sd_cpp")
    settings = load_settings(workspace=tmp_path)
    assert settings.imagegen_backend == "sd_cpp"
    assert settings.imagegen_steps == 24
    assert settings.imagegen_guidance == 6.5
    assert settings.imagegen_max_side == 1024
    assert settings.imagegen_hires is True
    assert settings.imagegen_hires_max_side == 1600
    assert settings.imagegen_hires_upscaler == "Lanczos"
    monkeypatch.setenv("PAINTER_IMAGEGEN_BACKEND", "diffusers")
    fallback = load_settings(workspace=tmp_path)
    assert fallback.imagegen_steps == 2
    assert fallback.imagegen_guidance == 0.0
    assert fallback.imagegen_max_side == 896


def test_highres_target_size_preserves_aspect_on_sdxl_grid():
    assert worker.highres_target_size(1024, 768, 1600) == (1600, 1216)
    assert worker.highres_target_size(768, 1024, 1600) == (1216, 1600)
    assert worker.highres_target_size(1024, 1024, 1600) == (1600, 1600)
    assert worker.highres_target_size(1024, 768, 1024) == (1024, 768)


def test_sd_cpp_base_command_uses_gguf_hires_and_refiner_command(tmp_path):
    args = _args(tmp_path)
    job = _job(tmp_path)
    base_out = tmp_path / "stages" / "candidate_1-hires.png"
    command = worker.build_sd_cpp_base_command(args, job, base_out, hires_target=(1600, 1216))
    assert command[1:3] == ["-m", str(tmp_path / "base.gguf")]
    assert command[command.index("-p") + 1] == job["prompt"]
    assert command[command.index("-n") + 1] == job["negative_prompt"]
    assert command[command.index("--steps") + 1] == "24"
    assert command[command.index("--cfg-scale") + 1] == "6.5"
    assert command[command.index("--sampling-method") + 1] == "dpm++2m"
    assert command[command.index("--hires-width") + 1] == "1600"
    assert command[command.index("--hires-height") + 1] == "1216"
    assert command[command.index("--hires-denoising-strength") + 1] == "0.45"
    assert command[command.index("--hires-steps") + 1] == "12"
    assert command[command.index("--hires-upscaler") + 1] == "Lanczos"
    assert "--hires" in command and "--vae-tiling" in command
    assert command[command.index("-o") + 1] == str(base_out)
    refiner_out = tmp_path / "stages" / "candidate_1-refined.png"
    refined = worker.build_sd_cpp_refiner_command(
        args, job, base_out, refiner_out, 1600, 1216
    )
    assert refined[1:5] == ["-i", str(base_out), "-m", str(tmp_path / "refiner.gguf")]
    assert refined[refined.index("--strength") + 1] == "0.22"
    assert refined[refined.index("--steps") + 1] == "20"
    assert refined[refined.index("-W") + 1] == "1600"
    assert refined[refined.index("-H") + 1] == "1216"
    assert refined[refined.index("-o") + 1] == str(refiner_out)


def test_run_sd_cpp_jobs_runs_hires_then_refiner_and_writes_final(monkeypatch, tmp_path):
    cli = tmp_path / "sd-cli.exe"
    model = tmp_path / "base.gguf"
    refiner = tmp_path / "refiner.gguf"
    for path in (cli, model, refiner):
        path.write_bytes(b"dummy")
    jobs = [_job(tmp_path)]
    jobs_file = tmp_path / "jobs.json"
    jobs_file.write_text(json.dumps(jobs), encoding="utf-8")
    calls = []

    def fake_stage(command, log_path, label, *, cwd, timeout_s):
        calls.append((label, command))
        output = Path(command[command.index("-o") + 1])
        output.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (1600, 1216), (120, 100, 80)).save(output)

    monkeypatch.setattr(worker, "_run_sd_cpp_stage", fake_stage)
    args = _args(tmp_path, jobs=str(jobs_file))
    payload = worker.run_sd_cpp_jobs(args)
    assert payload["backend"] == "sd_cpp"
    assert payload["device"] == "cuda"
    assert payload["hires"]["upscaler"] == "Lanczos"
    result = payload["jobs"][0]
    assert result["ok"] is True
    assert result["hires_used"] is True and result["refiner_used"] is True
    assert [call[0] for call in calls] == ["hires", "refiner"]
    output = Path(result["output"])
    assert output.is_file()
    assert result["width"] == 1600 and result["height"] == 1216
    assert result["stage_files"]["final_before_copy"].endswith("candidate_1-refined.png")
    assert result["stage_files"]["base_stage_log"].endswith("candidate_1-hires.log")


def test_run_sd_cpp_keeps_hires_if_refiner_fails(monkeypatch, tmp_path):
    cli = tmp_path / "sd-cli.exe"
    model = tmp_path / "base.gguf"
    refiner = tmp_path / "refiner.gguf"
    for path in (cli, model, refiner):
        path.write_bytes(b"dummy")
    jobs = [_job(tmp_path)]
    jobs_file = tmp_path / "jobs.json"
    jobs_file.write_text(json.dumps(jobs), encoding="utf-8")

    def fake_stage(command, log_path, label, *, cwd, timeout_s):
        if label == "refiner":
            raise RuntimeError("refiner shape mismatch")
        output = Path(command[command.index("-o") + 1])
        output.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (1600, 1216), (120, 100, 80)).save(output)

    monkeypatch.setattr(worker, "_run_sd_cpp_stage", fake_stage)
    payload = worker.run_sd_cpp_jobs(_args(tmp_path, jobs=str(jobs_file)))
    result = payload["jobs"][0]
    assert result["ok"] is True
    assert result["hires_used"] is True
    assert result["refiner_used"] is False
    assert "refiner shape mismatch" in result["refiner_error"]
    assert Path(result["output"]).is_file()


def test_run_imagegen_worker_passes_sd_cpp_settings(monkeypatch, tmp_path):
    cli = tmp_path / "sd-cli.exe"
    model = tmp_path / "base.gguf"
    cli.write_bytes(b"dummy")
    model.write_bytes(b"dummy")
    settings = replace(
        load_settings(workspace=tmp_path),
        imagegen_backend="sd_cpp",
        imagegen_model=str(model),
        imagegen_sdcpp_exe=cli,
        imagegen_python=Path(sys.executable),
        imagegen_worker=ROOT / "scripts" / "imagegen_worker.py",
        imagegen_steps=24,
        imagegen_guidance=6.5,
    )
    captured = []

    class FakeProcess:
        def wait(self, timeout=None):
            return 0

        def kill(self):
            return None

    def fake_popen(command, **kwargs):
        captured.append(command)
        results_path = Path(command[command.index("--results") + 1])
        results_path.write_text(
            json.dumps(
                {
                    "schema": "painter_imagegen_results_v1",
                    "model": str(model),
                    "backend": "sd_cpp",
                    "device": "cuda",
                    "jobs": [{"job_id": "one", "ok": True, "output": "x.png"}],
                }
            ),
            encoding="utf-8",
        )
        return FakeProcess()

    monkeypatch.setattr(image_generation.subprocess, "Popen", fake_popen)
    payload = image_generation.run_imagegen_worker(
        settings,
        [{"job_id": "one", "prompt": "a harbor", "seed": 1, "output": str(tmp_path / "x.png"), "width": 1024, "height": 768}],
        tmp_path / "run",
        RunLogger(tmp_path / "run", echo=False),
    )
    assert payload["backend"] == "sd_cpp"
    command = captured[0]
    assert command[command.index("--backend") + 1] == "sd_cpp"
    assert command[command.index("--model") + 1] == str(model)
    assert command[command.index("--sd-cli") + 1] == str(tmp_path / "sd-cli.exe")
    assert command[command.index("--hires-upscaler") + 1] == "Lanczos"
    assert command[command.index("--hires-denoise") + 1] == "0.45"
    assert command[command.index("--hires-steps") + 1] == "12"
    assert "--hires" in command

