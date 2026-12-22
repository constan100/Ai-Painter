from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path


MAX_CONCEPTS = 4  # the most concepts one run may create (Studio, CLI and pipeline all enforce it)
DEFAULT_LLM_URL = "http://localhost:1235/v1"
DEFAULT_TEXT_MODEL = "gemma4-12b-qat-uncensored-hauhaucs-balanced"
DEFAULT_VLM_MODEL = "gemma4-12b-qat-uncensored-hauhaucs-balanced"
DEFAULT_SEARXNG_URL = "http://localhost:8080"
DEFAULT_DOCKER_IMAGE = "painter-hydrogen-brush:local"
DEFAULT_USER_AGENT = (
    "PainterPipeline/0.1 (local personal Hydrogen Brush orchestration; "
    "contact: local operator mehdi on this PC)"
)


def _load_dotenv(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].lstrip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key, value = key.strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]
        values[key] = value
    return values


def _bool(env: dict[str, str], name: str, default: bool) -> bool:
    text = env.get(name)
    if text is None or text == "":
        return default
    return text.strip().lower() in {"1", "true", "yes", "on"}


def _int(env: dict[str, str], name: str, default: int) -> int:
    text = env.get(name)
    return int(text) if text not in (None, "") else default


def _float(env: dict[str, str], name: str, default: float) -> float:
    text = env.get(name)
    return float(text) if text not in (None, "") else default


@dataclass(frozen=True)
class Settings:
    workspace: Path
    hydrogen_dir: Path
    runs_dir: Path
    llm_base_url: str
    text_model: str
    vlm_model: str
    api_key: str | None
    selection_mode: str
    selection_max_tokens: int
    selection_attempts: int
    watermark_check: bool
    watermark_check_width: int
    watermark_check_attempts: int
    llm_timeout_s: float
    llm_low_reasoning: bool
    searxng_url: str
    search_mcp_command: tuple[str, ...]
    search_timeout_s: float
    results_per_query: int
    max_categories: int
    category_files_per_category: int
    max_candidates: int
    vlm_shortlist: int
    text_shortlist: int
    min_short_edge: int
    min_pixels: int
    min_aspect: float
    max_aspect: float
    allow_sharealike: bool
    thumbnail_width: int
    http_timeout_s: float
    user_agent: str
    docker_exe: str
    docker_image: str
    paint_timeout_s: int
    paint_push: float
    paint_elasticity: float
    paint_max_side: int
    preview_fps: float
    preview_max_side: int
    preview_capture_every: int
    preview_quality: int
    download_max_bytes: int
    fetch_source_page: bool
    fetch_mcp_command: tuple[str, ...]
    fetch_timeout_s: float
    idea_count: int
    idea_temperature: float
    idea_max_tokens: int
    idea_attempts: int
    open_viewer: bool
    viewer_refresh_s: float
    viewer_linger_s: float
    multi_sources: tuple[str, ...]
    inspiration_enabled: bool
    provider_scan_limit: int
    multi_candidates_per_source: int
    multi_paint_concurrency: int
    license_gate: bool
    imagegen_backend: str
    imagegen_model: str
    imagegen_device: str
    imagegen_steps: int
    imagegen_guidance: float
    imagegen_candidates: int
    imagegen_similarity_threshold: int
    imagegen_max_side: int
    imagegen_timeout_s: int
    imagegen_manage_llm: bool
    imagegen_python: Path
    imagegen_worker: Path
    imagegen_cache_dir: Path
    imagegen_sdcpp_exe: Path
    imagegen_sampling_method: str
    imagegen_hires: bool
    imagegen_hires_max_side: int
    imagegen_hires_steps: int
    imagegen_hires_denoise: float
    imagegen_hires_upscaler: str
    imagegen_refiner_model: str
    imagegen_refiner_strength: float
    imagegen_refiner_steps: int
    oil_painting: bool
    lms_exe: str
    style: str
    imagegen_aspect: str
    concept_count: int
    studio_host: str
    studio_port: int

    def to_public_dict(self) -> dict:
        data = asdict(self)
        data["workspace"] = str(self.workspace)
        data["hydrogen_dir"] = str(self.hydrogen_dir)
        data["runs_dir"] = str(self.runs_dir)
        data["imagegen_python"] = str(self.imagegen_python)
        data["imagegen_worker"] = str(self.imagegen_worker)
        data["imagegen_cache_dir"] = str(self.imagegen_cache_dir)
        data["imagegen_sdcpp_exe"] = str(self.imagegen_sdcpp_exe)
        data["search_mcp_command"] = list(self.search_mcp_command)
        data["fetch_mcp_command"] = list(self.fetch_mcp_command)
        data["multi_sources"] = list(self.multi_sources)
        data["api_key_present"] = bool(self.api_key)
        data.pop("api_key", None)
        return data


def load_settings(mode_override: str | None = None, workspace: Path | None = None) -> Settings:
    workspace = (workspace or Path(__file__).resolve().parents[2]).resolve()
    env = dict(_load_dotenv(workspace / ".env"))
    env.update(os.environ)

    selection_mode = (mode_override or env.get("PAINTER_SELECTION_MODE") or "vlm").strip().lower()
    if selection_mode not in {"text", "vlm"}:
        raise ValueError("PAINTER_SELECTION_MODE must be 'text' or 'vlm'")

    command = env.get("PAINTER_SEARCH_MCP_COMMAND", "node").strip() or "node"
    args_text = env.get("PAINTER_SEARCH_MCP_ARGS")
    if args_text:
        try:
            args = json.loads(args_text)
        except json.JSONDecodeError as exc:
            raise ValueError("PAINTER_SEARCH_MCP_ARGS must be a JSON array of strings") from exc
        if not isinstance(args, list) or not all(isinstance(v, str) for v in args):
            raise ValueError("PAINTER_SEARCH_MCP_ARGS must be a JSON array of strings")
    else:
        cli = workspace / ".tools" / "mcp-searxng" / "node_modules" / "mcp-searxng" / "dist" / "cli.js"
        args = [str(cli)]

    fetch_command = env.get("PAINTER_FETCH_MCP_COMMAND", "uvx").strip() or "uvx"
    fetch_args_text = env.get("PAINTER_FETCH_MCP_ARGS")
    if fetch_args_text:
        try:
            fetch_args = json.loads(fetch_args_text)
        except json.JSONDecodeError as exc:
            raise ValueError("PAINTER_FETCH_MCP_ARGS must be a JSON array of strings") from exc
        if not isinstance(fetch_args, list) or not all(isinstance(v, str) for v in fetch_args):
            raise ValueError("PAINTER_FETCH_MCP_ARGS must be a JSON array of strings")
    else:
        fetch_args = ["mcp-server-fetch"]

    searxng_url = env.get("PAINTER_SEARXNG_URL", DEFAULT_SEARXNG_URL).rstrip("/")
    default_sdcpp_exe = (workspace / ".tools" / "stable-diffusion.cpp" / "sd-cli.exe").resolve()
    default_sdcpp_model = (
        Path.home()
        / ".lmstudio"
        / "models"
        / "kostakoff"
        / "stable-diffusion-xl-base-1.0-GGUF"
        / "sd_xl_base_1.0_0_Q4_K.gguf"
    ).resolve()
    default_backend = (
        "sd_cpp" if default_sdcpp_model.is_file() and default_sdcpp_exe.is_file() else "diffusers"
    )
    imagegen_backend = env.get("PAINTER_IMAGEGEN_BACKEND", default_backend).strip().lower()
    if imagegen_backend == "auto":
        imagegen_backend = default_backend
    if imagegen_backend not in {"diffusers", "sd_cpp"}:
        raise ValueError("PAINTER_IMAGEGEN_BACKEND must be 'diffusers', 'sd_cpp', or 'auto'")
    default_imagegen_model = (
        str(default_sdcpp_model) if imagegen_backend == "sd_cpp" else "stabilityai/sdxl-turbo"
    )
    sdcpp_exe_value = Path(
        env.get("PAINTER_IMAGEGEN_SDCPP_EXE", str(default_sdcpp_exe))
    ).expanduser()
    if not sdcpp_exe_value.is_absolute():
        sdcpp_exe_value = workspace / sdcpp_exe_value
    imagegen_sdcpp_exe = sdcpp_exe_value.resolve()
    refiner_value = env.get("PAINTER_IMAGEGEN_REFINER_MODEL", "").strip()
    if refiner_value:
        refiner_path = Path(refiner_value).expanduser()
        if not refiner_path.is_absolute():
            refiner_path = workspace / refiner_path
        refiner_value = str(refiner_path.resolve())
    return Settings(
        workspace=workspace,
        hydrogen_dir=Path(env.get("PAINTER_HYDROGEN_DIR", workspace / "hydrogen-brush-public")).resolve(),
        runs_dir=Path(env.get("PAINTER_RUNS_DIR", workspace / "runs")).resolve(),
        llm_base_url=env.get("PAINTER_LLM_BASE_URL", DEFAULT_LLM_URL).rstrip("/"),
        text_model=env.get("PAINTER_TEXT_MODEL", DEFAULT_TEXT_MODEL),
        vlm_model=env.get("PAINTER_VLM_MODEL", DEFAULT_VLM_MODEL),
        api_key=env.get("PAINTER_LLM_API_KEY") or None,
        selection_mode=selection_mode,
        selection_max_tokens=_int(env, "PAINTER_SELECTION_MAX_TOKENS", 4096),
        selection_attempts=_int(env, "PAINTER_SELECTION_ATTEMPTS", 3),
        watermark_check=_bool(env, "PAINTER_WATERMARK_CHECK", True),
        watermark_check_width=_int(env, "PAINTER_WATERMARK_CHECK_WIDTH", 1280),
        watermark_check_attempts=_int(env, "PAINTER_WATERMARK_CHECK_ATTEMPTS", 2),
        llm_timeout_s=_float(env, "PAINTER_LLM_TIMEOUT_S", 300.0),
        llm_low_reasoning=_bool(env, "PAINTER_LLM_LOW_REASONING", True),
        searxng_url=searxng_url,
        search_mcp_command=(command, *args),
        search_timeout_s=_float(env, "PAINTER_SEARCH_TIMEOUT_S", 100.0),
        results_per_query=_int(env, "PAINTER_RESULTS_PER_QUERY", 15),
        max_categories=_int(env, "PAINTER_MAX_CATEGORIES", 2),
        category_files_per_category=_int(env, "PAINTER_CATEGORY_FILES", 6),
        max_candidates=_int(env, "PAINTER_MAX_CANDIDATES", 18),
        vlm_shortlist=_int(env, "PAINTER_VLM_SHORTLIST", 6),
        text_shortlist=_int(env, "PAINTER_TEXT_SHORTLIST", 12),
        min_short_edge=_int(env, "PAINTER_MIN_SHORT_EDGE", 800),
        min_pixels=_int(env, "PAINTER_MIN_PIXELS", 1_000_000),
        min_aspect=_float(env, "PAINTER_MIN_ASPECT", 0.6),
        max_aspect=_float(env, "PAINTER_MAX_ASPECT", 1.8),
        allow_sharealike=_bool(env, "PAINTER_ALLOW_SHAREALIKE", False),
        thumbnail_width=_int(env, "PAINTER_THUMBNAIL_WIDTH", 448),
        http_timeout_s=_float(env, "PAINTER_HTTP_TIMEOUT_S", 35.0),
        user_agent=env.get("PAINTER_USER_AGENT", DEFAULT_USER_AGENT),
        docker_exe=env.get("PAINTER_DOCKER_EXE", "docker"),
        docker_image=env.get("PAINTER_DOCKER_IMAGE", DEFAULT_DOCKER_IMAGE),
        paint_timeout_s=_int(env, "PAINTER_PAINT_TIMEOUT_S", 3600),
        paint_push=_float(env, "PAINTER_PAINT_PUSH", 0.28),
        paint_elasticity=_float(env, "PAINTER_PAINT_ELASTICITY", 0.75),
        paint_max_side=_int(env, "PAINTER_PAINT_MAX_SIDE", 1600),
        preview_fps=_float(env, "PAINTER_PREVIEW_FPS", 10.0),
        preview_max_side=_int(env, "PAINTER_PREVIEW_MAX_SIDE", 720),
        preview_capture_every=_int(env, "PAINTER_PREVIEW_CAPTURE_EVERY", 8),
        preview_quality=_int(env, "PAINTER_PREVIEW_JPEG_QUALITY", 82),
        download_max_bytes=_int(env, "PAINTER_DOWNLOAD_MAX_BYTES", 60_000_000),
        fetch_source_page=_bool(env, "PAINTER_FETCH_SOURCE_PAGE", True),
        fetch_mcp_command=(fetch_command, *fetch_args),
        fetch_timeout_s=_float(env, "PAINTER_FETCH_TIMEOUT_S", 90.0),
        idea_count=_int(env, "PAINTER_IDEA_COUNT", 5),
        idea_temperature=_float(env, "PAINTER_IDEA_TEMPERATURE", 0.8),
        idea_max_tokens=_int(env, "PAINTER_IDEA_MAX_TOKENS", 4096),
        idea_attempts=_int(env, "PAINTER_IDEA_ATTEMPTS", 3),
        open_viewer=_bool(env, "PAINTER_OPEN_VIEWER", True),
        viewer_refresh_s=_float(env, "PAINTER_VIEWER_REFRESH_S", 0.12),
        viewer_linger_s=_float(env, "PAINTER_VIEWER_LINGER_S", 1.5),
        # Testing switch: with PAINTER_INSPIRATION unset or 0 the nine source searches are skipped and the
        # local LLM writes each brief from the typed subject alone. Set PAINTER_INSPIRATION=1 to bring them back.
        inspiration_enabled=_bool(env, "PAINTER_INSPIRATION", False),
        multi_sources=tuple(
            part.strip()
            for part in env.get(
                "PAINTER_MULTI_SOURCES",
                "wikimedia_commons,openverse,met,artic,cleveland,nasa,loc,rijksmuseum,internet_archive",
            ).split(",")
            if part.strip()
        ),
        provider_scan_limit=_int(env, "PAINTER_PROVIDER_SCAN_LIMIT", 30),
        multi_candidates_per_source=_int(env, "PAINTER_MULTI_CANDIDATES_PER_SOURCE", 5),
        multi_paint_concurrency=_int(env, "PAINTER_MULTI_PAINT_CONCURRENCY", 4),
        license_gate=_bool(env, "PAINTER_LICENSE_GATE", False),
        imagegen_backend=imagegen_backend,
        imagegen_model=env.get("PAINTER_IMAGEGEN_MODEL", default_imagegen_model),
        imagegen_device=env.get("PAINTER_IMAGEGEN_DEVICE", "auto").strip().lower(),
        imagegen_steps=_int(env, "PAINTER_IMAGEGEN_STEPS", 24 if imagegen_backend == "sd_cpp" else 2),
        imagegen_guidance=_float(
            env, "PAINTER_IMAGEGEN_GUIDANCE", 6.5 if imagegen_backend == "sd_cpp" else 0.0
        ),
        imagegen_candidates=_int(env, "PAINTER_IMAGEGEN_CANDIDATES", 1),
        imagegen_similarity_threshold=_int(env, "PAINTER_IMAGEGEN_SIMILARITY_THRESHOLD", 10),
        imagegen_max_side=_int(env, "PAINTER_IMAGEGEN_MAX_SIDE", 1024 if imagegen_backend == "sd_cpp" else 896),
        imagegen_timeout_s=_int(env, "PAINTER_IMAGEGEN_TIMEOUT_S", 3600),
        imagegen_manage_llm=_bool(env, "PAINTER_IMAGEGEN_MANAGE_LLM", True),
        imagegen_python=Path(
            env.get(
                "PAINTER_IMAGEGEN_PYTHON",
                workspace / ".tools" / "imagegen-venv" / "Scripts" / "python.exe",
            )
        ).resolve(),
        imagegen_worker=Path(
            env.get("PAINTER_IMAGEGEN_WORKER", workspace / "scripts" / "imagegen_worker.py")
        ).resolve(),
        imagegen_cache_dir=Path(
            env.get("PAINTER_IMAGEGEN_CACHE_DIR", workspace / ".cache" / "huggingface")
        ).resolve(),
        imagegen_sdcpp_exe=imagegen_sdcpp_exe,
        imagegen_sampling_method=env.get("PAINTER_IMAGEGEN_SAMPLING_METHOD", "dpm++2m").strip().lower(),
        imagegen_hires=_bool(env, "PAINTER_IMAGEGEN_HIRES", True),
        imagegen_hires_max_side=_int(env, "PAINTER_IMAGEGEN_HIRES_MAX_SIDE", 1600),
        imagegen_hires_steps=_int(env, "PAINTER_IMAGEGEN_HIRES_STEPS", 16),
        imagegen_hires_denoise=_float(env, "PAINTER_IMAGEGEN_HIRES_DENOISE", 0.40),
        imagegen_hires_upscaler=env.get("PAINTER_IMAGEGEN_HIRES_UPSCALER", "Lanczos").strip() or "Lanczos",
        imagegen_refiner_model=refiner_value,
        imagegen_refiner_strength=_float(env, "PAINTER_IMAGEGEN_REFINER_STRENGTH", 0.22),
        imagegen_refiner_steps=_int(env, "PAINTER_IMAGEGEN_REFINER_STEPS", 20),
        oil_painting=_bool(env, "PAINTER_OIL_PAINTING", False),
        lms_exe=env.get("PAINTER_LMS_EXE", "lms"),
        style=env.get("PAINTER_STYLE", "photorealistic cinematic").strip(),
        imagegen_aspect=env.get("PAINTER_IMAGEGEN_ASPECT", "auto").strip().lower(),
        concept_count=min(MAX_CONCEPTS, max(1, _int(env, "PAINTER_CONCEPT_COUNT", 1))),
        studio_host=env.get("PAINTER_STUDIO_HOST", "127.0.0.1"),
        studio_port=_int(env, "PAINTER_STUDIO_PORT", 8765),
    )
