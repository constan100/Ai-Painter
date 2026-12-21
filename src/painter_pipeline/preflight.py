from __future__ import annotations

import shutil
import subprocess
from dataclasses import asdict, dataclass
from typing import Any

import httpx

from .config import Settings


@dataclass(frozen=True)
class PreflightIssue:
    component: str
    message: str
    fix: str

    def as_dict(self) -> dict[str, str]:
        return asdict(self)

    def __str__(self) -> str:
        return f"{self.component}: {self.message} {self.fix}".strip()


def _check_llm(settings: Settings) -> list[PreflightIssue]:
    url = f"{settings.llm_base_url}/models"
    try:
        response = httpx.get(url, timeout=3.0)
        response.raise_for_status()
    except Exception as exc:
        return [
            PreflightIssue(
                "Local LLM",
                f"cannot reach {settings.llm_base_url} ({type(exc).__name__}).",
                "Start LM Studio / Bionic and load the model.",
            )
        ]
    return []


def _check_imagegen(settings: Settings) -> list[PreflightIssue]:
    issues: list[PreflightIssue] = []
    if not settings.imagegen_python.is_file():
        issues.append(
            PreflightIssue(
                "Image generator",
                f"runtime missing at {settings.imagegen_python}.",
                "Run scripts/setup.ps1.",
            )
        )
    if not settings.imagegen_worker.is_file():
        issues.append(
            PreflightIssue("Image generator", f"worker script missing at {settings.imagegen_worker}.", "")
        )
    if settings.imagegen_backend == "sd_cpp":
        if not settings.imagegen_sdcpp_exe.is_file():
            issues.append(
                PreflightIssue(
                    "stable-diffusion.cpp",
                    f"sd-cli.exe not found at {settings.imagegen_sdcpp_exe}.",
                    "Run scripts/setup-sdcpp.ps1.",
                )
            )
        model = settings.imagegen_model
        if not model or not _is_file(model):
            issues.append(
                PreflightIssue(
                    "SDXL model",
                    f"model file not found: {model or '(unset)'}.",
                    "Download the SDXL Base GGUF or set PAINTER_IMAGEGEN_MODEL.",
                )
            )
    return issues


def _is_file(value: str) -> bool:
    from pathlib import Path

    try:
        return Path(value).expanduser().is_file()
    except OSError:
        return False


def _check_docker(settings: Settings) -> list[PreflightIssue]:
    docker = shutil.which("docker")
    if not docker:
        return [PreflightIssue("Docker", "the docker CLI was not found.", "Install Docker Desktop.")]
    try:
        info = subprocess.run(
            [docker, "info", "--format", "{{.ServerVersion}}"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        info = None
    if info is None or info.returncode != 0:
        return [PreflightIssue("Docker", "the Docker engine is not responding.", "Start Docker Desktop.")]
    try:
        image = subprocess.run(
            [docker, "image", "inspect", settings.docker_image],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return []
    if image.returncode != 0:
        return [
            PreflightIssue(
                "Docker",
                f"image {settings.docker_image} is missing.",
                "Run scripts/setup.ps1 to build it.",
            )
        ]
    return []


def run_preflight(settings: Settings, *, oil_painting: bool) -> list[PreflightIssue]:
    """Return every missing dependency for a run; empty means ready to start."""
    issues = _check_llm(settings) + _check_imagegen(settings)
    if oil_painting:
        issues += _check_docker(settings)
    return issues


def preflight_report(settings: Settings, *, oil_painting: bool) -> dict[str, Any]:
    issues = run_preflight(settings, oil_painting=oil_painting)
    return {"ok": not issues, "oil_painting": oil_painting, "issues": [i.as_dict() for i in issues]}
