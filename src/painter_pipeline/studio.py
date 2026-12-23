from __future__ import annotations

import argparse
import hashlib
import html
import json
import mimetypes
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote, urlparse

from PIL import Image

from . import nocturne_ui
from .atomic_io import atomic_write_bytes
from .access import Access
from .config import MAX_CONCEPTS, _load_dotenv, load_settings
from .image_generation import lease_state_path, restore_orphaned_lease
from .preflight import preflight_report, run_preflight
from .progress import compute_progress, load_history
from .providers import DISPLAY_NAMES, parse_source_ids
from .runlog import RunLogger
from .util import utc_now
from .viewer import _QuietThreadingHTTPServer


class StudioError(RuntimeError):
    pass


_STYLE_EXAMPLES = (
    "photorealistic cinematic",
    "3d render",
    "flat vector illustration",
    "anime key visual",
    "digital concept art",
    "watercolour and ink",
    "isometric low poly",
    "retro vintage print",
    "pixel art",
    "surreal dreamlike",
    "cartoon game item",
)


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def _run_relative(run_dir: Path, value: object) -> str | None:
    """Resolve an artifact path recorded in result.json to a run-relative POSIX path."""
    if not value:
        return None
    path = Path(str(value)).expanduser()
    if not path.is_absolute():
        path = run_dir / path
    try:
        return path.resolve().relative_to(run_dir.resolve()).as_posix()
    except (ValueError, OSError):
        return None


def _media_entry(run_id: str, run_dir: Path, relative: str | None, caption: str = "") -> dict[str, Any] | None:
    if not relative:
        return None
    path = (run_dir / relative).resolve()
    try:
        path.relative_to(run_dir.resolve())
    except ValueError:
        return None
    if not path.is_file():
        return None
    return {
        "relative": relative,
        "name": path.name,
        "caption": caption,
        "url": f"/files/{run_id}/{relative}",
        "download_url": f"/download/{run_id}/{relative}",
    }


_ERROR_HINTS = (
    (r"localhost:1235|ConnectError|Connection refused|LM Studio|llm endpoint", "Couldn't reach the local language model. Start LM Studio and load the model, then retry."),
    (r"docker.*(not running|daemon|pipe)|error during connect|Cannot connect to the Docker", "Docker isn't running. Start Docker Desktop, then retry."),
    (r"out of memory|CUDA error|OOM", "The graphics card ran out of memory. Close other GPU apps or lower the resolution, then retry."),
    (r"429|rate.?limit|Too Many Requests", "An inspiration source is rate-limiting requests. Wait a minute, then retry."),
    (r"image-generation worker exited|sd-cli|stable-diffusion", "The image generator failed. Check the SDXL model and sd-cli setup, then retry."),
    (r"no suitable inspiration|no usable|no eligible", "No usable inspiration was found for that subject. Try different wording or more sources."),
)


def friendly_error(log_tail: str, error: object = None) -> str | None:
    """Turn a failed job's log into one plain sentence, or None when nothing matches."""
    text = f"{log_tail}\n{error or ''}"
    for pattern, message in _ERROR_HINTS:
        if re.search(pattern, text, re.IGNORECASE):
            return message
    return None


def _parse_iso(value: object) -> datetime | None:
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


class StudioManager:
    def __init__(self, settings: Any) -> None:
        self.settings = settings
        self.runs_dir = Path(settings.runs_dir)
        self.runs_dir.mkdir(parents=True, exist_ok=True)
        self.jobs_dir = Path(settings.workspace) / ".cache" / "studio-jobs"
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        self.jobs_path = self.jobs_dir / "jobs.json"
        self.favorites_path = Path(settings.workspace) / ".cache" / "favorites.json"
        self.thumbs_dir = Path(settings.workspace) / ".cache" / "thumbs"
        self.source_order = parse_source_ids(settings.multi_sources)
        self.lock = threading.Lock()
        self.jobs = self._load_jobs()
        active = next((job for job in reversed(self.jobs) if job.get("status") == "running"), None)
        self.active_job_id: str | None = str(active["id"]) if active else None
        self._counter = 0
        self._recovery_lock = threading.Lock()
        if self.jobs:
            self._persist_jobs()
        if self.active_job_id is None:
            self.recover_llm_async()

    @classmethod
    def read_only(cls, settings: Any) -> "StudioManager":
        """A manager that can read runs and favourites but starts nothing (used by the showcase export)."""
        self = cls.__new__(cls)
        self.settings = settings
        self.runs_dir = Path(settings.runs_dir)
        self.jobs_dir = Path(settings.workspace) / ".cache" / "studio-jobs"
        self.favorites_path = Path(settings.workspace) / ".cache" / "favorites.json"
        self.thumbs_dir = Path(settings.workspace) / ".cache" / "thumbs"
        self.lock = threading.Lock()
        self.jobs = []
        self.source_order = []
        self.active_job_id = None
        return self

    # ---- what a signed-out visitor may see: only paintings marked as favourites ------------------

    def public_artworks(self) -> list[dict[str, Any]]:
        return [item for item in self.gallery_artworks() if item.get("favorite")]

    def is_public_file(self, relative: str) -> bool:
        """True for an image that belongs to a favourite painting (run/concepts/<concept>/...)."""
        parts = relative.split("/")
        if len(parts) < 4 or parts[1] != "concepts" or ".." in parts:
            return False
        if Path(parts[-1]).suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp"}:
            return False
        return f"{parts[0]}:{parts[2]}" in self.favorites()

    def public_run_detail(self, run_id: str) -> dict[str, Any]:
        """The run page without private working material: only favourite paintings, their prompt and final image."""
        detail = self.get_run_detail(run_id)
        favorites = self.favorites()
        shown = []
        for concept in detail.get("concepts") or []:
            if f"{run_id}:{concept.get('concept_id')}" not in favorites:
                continue
            shown.append(
                {
                    key: concept.get(key)
                    for key in (
                        "concept_id", "title", "status", "seed", "style", "prompt", "negative_prompt",
                        "final", "width", "height",
                    )
                }
                | {"reference": None, "candidates": [], "stages": [], "ideas": [], "variants": [], "rationale": ""}
            )
        if not shown:
            raise StudioError("That painting is not part of the public gallery.")
        return {
            "run_id": run_id,
            "subject": detail.get("subject"),
            "style": detail.get("style"),
            "status": detail.get("status"),
            "oil_painting": detail.get("oil_painting"),
            "completed_at": detail.get("completed_at"),
            "links": {},
            "download_links": {},
            "summary": {},
            "generator": {},
            "error": "",
            "concepts": shown,
        }

    def visitor_snapshot(self) -> dict[str, Any]:
        """The studio state for someone who has not signed in: options only, nothing about running work."""
        snapshot = self.snapshot()
        return {
            "visitor": True,
            "defaults": snapshot["defaults"],
            "styles": snapshot["styles"],
            "sources": snapshot["sources"],
            "generator": {"backend": snapshot["generator"]["backend"]},
            "active": None,
            "jobs": [],
            "runs": [],
            "timing": {},
            "workspace": "",
        }

    def recover_llm_async(self) -> None:
        """Reload an LLM that a killed run left unloaded, without blocking the caller."""

        if not lease_state_path(self.settings).exists():
            return

        def worker() -> None:
            if not self._recovery_lock.acquire(blocking=False):
                return
            try:
                logger = RunLogger(self.jobs_dir / "llm-recovery", echo=False)
                restore_orphaned_lease(self.settings, logger)
            except Exception:
                pass
            finally:
                self._recovery_lock.release()

        threading.Thread(target=worker, name="llm-recovery", daemon=True).start()

    def _load_jobs(self) -> list[dict[str, Any]]:
        """Restore Studio history and mark jobs from a prior server process."""
        try:
            payload = json.loads(self.jobs_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        records = payload.get("jobs") if isinstance(payload, dict) else None
        if not isinstance(records, list):
            return []
        jobs: list[dict[str, Any]] = []
        for item in records:
            if not isinstance(item, dict) or not item.get("id"):
                continue
            job = dict(item)
            if job.get("status") in {"running", "stopping"}:
                if self._pid_alive(job.get("pid")):
                    job["status"] = "running"
                else:
                    job["status"] = "interrupted"
                    job["ended_at"] = utc_now()
                    job["error"] = "Studio restarted while this job was running. Resume it from its saved run checkpoint."
            jobs.append(job)
        return jobs[-50:]

    @staticmethod
    def _pid_alive(value: object) -> bool:
        try:
            pid = int(value)
            if pid < 1:
                return False
            os.kill(pid, 0)
            return True
        except (TypeError, ValueError, OSError):
            return False

    def _persist_jobs(self) -> None:
        records = []
        for job in self.jobs[-50:]:
            records.append({key: value for key, value in job.items() if key != "process"})
        payload = json.dumps({"schema": "painter_studio_jobs_v1", "jobs": records}, ensure_ascii=False, indent=2)
        atomic_write_bytes(self.jobs_path, (payload + "\n").encode("utf-8"))

    def sources(self) -> list[dict[str, str]]:
        return [{"id": item, "label": DISPLAY_NAMES[item]} for item in self.source_order]

    def _new_job_id(self, prefix: str) -> str:
        self._counter += 1
        return f"{prefix}-{datetime.now().strftime('%Y%m%d-%H%M%S')}-{self._counter:02d}"

    def _job(self, job_id: str | None) -> dict[str, Any] | None:
        if not job_id:
            return None
        return next((job for job in self.jobs if job["id"] == job_id), None)

    def _scan_job_log(self, job: dict[str, Any]) -> None:
        path = Path(str(job.get("log_path") or ""))
        if not path.is_file():
            return
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return
        if not job.get("run_id"):
            match = re.search(r"\[run_started\].*?run_id=([^\s]+)", text)
            if match:
                job["run_id"] = match.group(1)
                job["run_dir"] = str(self.runs_dir / job["run_id"])
        if not job.get("gallery_url"):
            match = re.search(r"\[gallery_viewer_started\].*?url=(\S+)", text)
            if match:
                job["gallery_url"] = match.group(1)

    def _refresh_job(self, job: dict[str, Any]) -> dict[str, Any]:
        process = job.get("process")
        self._scan_job_log(job)
        if process is not None:
            code = process.poll()
            if code is not None and job.get("status") in {"running", "stopping"}:
                if job.get("stop_requested"):
                    job["status"] = "stopped"
                elif code == 0:
                    job["status"] = "completed"
                else:
                    job["status"] = "failed"
                job["exit_code"] = code
                job["ended_at"] = utc_now()
                self._persist_jobs()
        elif job.get("status") == "running":
            if self._pid_alive(job.get("pid")):
                return job
            result_path = self.runs_dir / str(job.get("run_id") or "") / "result.json"
            try:
                checkpoint = json.loads(result_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                checkpoint = {}
            if checkpoint.get("status") in {"completed", "partial"}:
                job["status"] = "completed"
                job["exit_code"] = 0
            else:
                job["status"] = "interrupted"
                job["error"] = "The worker process ended before finalizing this run."
            job["ended_at"] = utc_now()
            self._persist_jobs()
        return job

    def _log_tail(self, job: dict[str, Any], lines: int = 28) -> str:
        path = Path(str(job.get("log_path") or ""))
        try:
            return "\n".join(path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:])
        except OSError:
            return ""

    def _job_preview_url(self, job: dict[str, Any]) -> str | None:
        run_id = job.get("run_id")
        if not run_id:
            return None
        run_dir = Path(str(job.get("run_dir") or (self.runs_dir / str(run_id))))
        candidates: list[Path] = []
        for pattern in (
            "concepts/*/generated/candidate_*.png",
            "concepts/*/variants/*/generated/candidate_*.png",
        ):
            candidates.extend(path for path in run_dir.glob(pattern) if path.is_file())
        if candidates:
            latest = max(candidates, key=lambda path: path.stat().st_mtime)
            return f"/files/{run_id}/{latest.relative_to(run_dir).as_posix()}"
        finals = [path for path in run_dir.glob("concepts/*/final.png") if path.is_file()]
        if finals:
            latest = max(finals, key=lambda path: path.stat().st_mtime)
            return f"/files/{run_id}/{latest.relative_to(run_dir).as_posix()}"
        return None

    def _job_live_concepts(self, job: dict[str, Any]) -> list[dict[str, Any]]:
        """Describe each concept currently being generated or painted."""
        run_id = job.get("run_id")
        if not run_id:
            return []
        run_dir = Path(str(job.get("run_dir") or (self.runs_dir / str(run_id))))
        concepts_dir = run_dir / "concepts"
        if not concepts_dir.is_dir():
            return []
        concepts: list[dict[str, Any]] = []
        try:
            folders = sorted(path for path in concepts_dir.glob("concept_*") if path.is_dir())
        except OSError:
            return concepts
        for concept_dir in folders:
            concept_id = concept_dir.name
            title = concept_id
            try:
                brief_doc = json.loads((concept_dir / "brief.json").read_text(encoding="utf-8"))
                brief = brief_doc.get("brief") if isinstance(brief_doc.get("brief"), dict) else brief_doc
                title = str(brief.get("title") or title)
            except Exception:
                pass
            preview_rel: str | None = None
            for rel in ("final.png", "download/reference.png"):
                if (concept_dir / rel).is_file():
                    preview_rel = f"concepts/{concept_id}/{rel}"
                    break
            if preview_rel is None:
                generated = concept_dir / "generated"
                candidates = sorted(generated.glob("candidate_*.png"), key=lambda path: path.stat().st_mtime, reverse=True) if generated.is_dir() else []
                if candidates:
                    preview_rel = candidates[0].relative_to(run_dir).as_posix()
            phase_text = ""
            progress_pct: float | None = None
            seq = 0
            paint_elapsed_s: float | None = None
            preview_path = concept_dir / "preview" / "state.json"
            if preview_path.is_file():
                try:
                    preview = json.loads(preview_path.read_text(encoding="utf-8"))
                    seq = int(preview.get("seq") or 0)
                    phase_text = str(preview.get("phase_text") or "")
                    paint_elapsed_s = preview.get("elapsed_s")
                    pass_total = int(preview.get("pass_total") or 0)
                    pass_index = int(preview.get("pass_index") or 0)
                    round_index = int(preview.get("round") or 0)
                    round_total = int(preview.get("round_total") or 0)
                    if pass_total > 0:
                        fraction = (round_index / round_total) if round_total else 0.0
                        progress_pct = round(
                            max(0.0, min(1.0, ((pass_index - 1) + fraction) / pass_total)) * 100.0, 1
                        )
                except Exception:
                    pass
            has_live_frame = seq > 0 and progress_pct is not None
            if (concept_dir / "final.png").is_file():
                status = "completed"
            elif has_live_frame:
                status = "painting"
            elif (concept_dir / "download" / "reference.png").is_file():
                status = "ready"
            elif preview_rel:
                # The generator writes candidate_N.png only once that image is finished, so it can be shown right away
                # even though the run reports every concept together after the whole batch.
                status = "ready"
            else:
                status = "preparing"
            concepts.append(
                {
                    "concept_id": concept_id,
                    "title": title,
                    "preview_url": f"/files/{run_id}/{preview_rel}" if preview_rel else None,
                    "has_live_frame": has_live_frame,
                    "progress_pct": progress_pct,
                    "phase_text": phase_text,
                    "paint_elapsed_s": paint_elapsed_s,
                    "seq": seq,
                    "status": status,
                }
            )
        return concepts

    def _stage_history(self) -> dict[str, dict[str, float]]:
        """Average stage durations of recent finished runs; re-read at most once a minute."""
        cached = getattr(self, "_history_cache", None)
        if cached is None or time.monotonic() - cached[0] > 60:
            cached = (time.monotonic(), load_history(self.runs_dir))
            self._history_cache = cached
        return cached[1]

    def _job_progress(self, job: dict[str, Any], live_concepts: list[dict[str, Any]]) -> dict[str, Any] | None:
        """Measured progress for a running pipeline job; None when it cannot be measured (resume, re-roll)."""
        run_id = job.get("run_id")
        if job.get("kind") != "run" or not run_id or job.get("status") not in {"running", "stopping"}:
            return None
        try:
            result = compute_progress(
                Path(str(job.get("run_dir") or (self.runs_dir / str(run_id)))),
                concepts=int(job.get("concept_count") or 1),
                oil=bool(job.get("oil_painting")),
                settings=self.settings,
                history=self._stage_history(),
                live_concepts=live_concepts,
            )
        except Exception:
            return None
        if result is None:
            return None
        data = result.as_dict()
        # Never let the bar move backwards between polls.
        data["percent"] = max(int(job.get("_progress_max") or 0), data["percent"])
        job["_progress_max"] = data["percent"]
        return data

    def _public_job(self, job: dict[str, Any]) -> dict[str, Any]:
        self._refresh_job(job)
        public = {
            key: job.get(key)
            for key in (
                "id", "kind", "status", "started_at", "ended_at", "subject", "style", "aspect",
                "concept_count", "resolution", "parallel", "sources", "run_id", "run_dir",
                "concept_id", "variant_id", "gallery_url", "oil_painting", "exit_code", "error",
            )
        }
        public["log_tail"] = self._log_tail(job)
        if public.get("status") in {"failed", "interrupted", "stopped"}:
            public["error_hint"] = friendly_error(public["log_tail"], public.get("error"))
            public["can_retry"] = job.get("kind") in {"run", "resume"} and bool(job.get("subject") or job.get("run_id"))
        public["preview_url"] = self._job_preview_url(job)
        public["live_concepts"] = self._job_live_concepts(job)
        public["progress"] = self._job_progress(job, public["live_concepts"])
        run_id = job.get("run_id")
        if run_id:
            try:
                checkpoint = json.loads((self.runs_dir / str(run_id) / "result.json").read_text(encoding="utf-8"))
                public["resume_available"] = checkpoint.get("status") not in {"completed", "partial"} and checkpoint.get("pipeline_stage") in {
                    "ready_to_paint", "painting", "resuming_saved_references"
                }
            except (OSError, ValueError):
                public["resume_available"] = False
        else:
            public["resume_available"] = False
        return public

    def _active(self) -> dict[str, Any] | None:
        job = self._job(self.active_job_id)
        if job is None:
            return None
        self._refresh_job(job)
        if job.get("status") in {"completed", "failed", "stopped"}:
            return None
        return job

    def start_run(self, payload: dict[str, Any]) -> dict[str, Any]:
        subject = " ".join(str(payload.get("subject") or "").split())
        if not subject:
            raise StudioError("Enter something to paint.")
        if len(subject) > 500:
            raise StudioError("Subject is too long (maximum 500 characters).")
        source_values = payload.get("sources") or self.source_order
        if isinstance(source_values, str):
            source_values = [part.strip() for part in source_values.split(",") if part.strip()]
        sources = parse_source_ids(list(source_values))
        style = " ".join(str(payload.get("style") or self.settings.style).split())[:200]
        aspect = str(payload.get("aspect") or "auto").strip().lower()
        if aspect not in {"auto", "landscape", "portrait", "square"}:
            raise StudioError("Aspect must be auto, landscape, portrait, or square.")
        try:
            concepts = int(payload.get("concepts", self.settings.concept_count))
            resolution = int(payload.get("resolution", self.settings.paint_max_side))
        except (TypeError, ValueError) as exc:
            raise StudioError("Concepts and resolution must be numbers.") from exc
        raw_oil = payload.get("oil_painting", payload.get("paint_enabled", False))
        if isinstance(raw_oil, str):
            oil_painting = raw_oil.strip().lower() in {"1", "true", "yes", "on"}
        else:
            oil_painting = bool(raw_oil)
        parallel = concepts
        if not 1 <= concepts <= MAX_CONCEPTS:
            raise StudioError(f"Concepts must be between 1 and {MAX_CONCEPTS}.")
        if resolution < 256:
            raise StudioError("Resolution must be at least 256 pixels.")
        if parallel < 1:
            raise StudioError("Parallel must be at least 1.")
        if self._recovery_lock.locked():
            raise StudioError("The local LLM is being reloaded after the last stopped run. Try again in a minute.")
        problems = run_preflight(self.settings, oil_painting=oil_painting)
        if problems:
            raise StudioError("Cannot start yet - " + " ".join(str(p) for p in problems))
        with self.lock:
            if self._active() is not None:
                raise StudioError("A job is already running. Stop it or wait for it to finish.")
            job_id = self._new_job_id("run")
            log_path = self.jobs_dir / f"{job_id}.log"
            command = [
                sys.executable,
                "-m",
                "painter_pipeline.cli",
                subject,
                "--no-browser",
                "--sources",
                ",".join(sources),
                "--style",
                style or "photorealistic cinematic",
                "--aspect",
                aspect,
                "--concepts",
                str(concepts),
                "--resolution",
                str(resolution),
                "--parallel",
                str(parallel),
                "--oil-painting" if oil_painting else "--no-oil-painting",
            ]
            log_file = log_path.open("wb")
            creationflags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) if os.name == "nt" else 0
            process = subprocess.Popen(
                command,
                cwd=str(self.settings.workspace),
                stdin=subprocess.DEVNULL,
                stdout=log_file,
                stderr=subprocess.STDOUT,
                creationflags=creationflags,
            )
            log_file.close()
            job = {
                "id": job_id,
                "kind": "run",
                "status": "running",
                "started_at": utc_now(),
                "subject": subject,
                "style": style,
                "aspect": aspect,
                "concept_count": concepts,
                "resolution": resolution,
                "parallel": parallel,
                "oil_painting": oil_painting,
                "sources": sources,
                "log_path": str(log_path),
                "pid": process.pid,
                "process": process,
            }
            self.jobs.append(job)
            self.active_job_id = job_id
            self._persist_jobs()
            return self._public_job(job)

    def start_reroll(self, payload: dict[str, Any]) -> dict[str, Any]:
        run_id = str(payload.get("run_id") or "").strip()
        concept_id = str(payload.get("concept_id") or "").strip()
        if not run_id or not concept_id:
            raise StudioError("run_id and concept_id are required.")
        run_dir = (self.runs_dir / run_id).resolve()
        try:
            run_dir.relative_to(self.runs_dir.resolve())
        except ValueError as exc:
            raise StudioError("invalid run id") from exc
        result_path = run_dir / "result.json"
        if not result_path.is_file():
            raise StudioError("Run result not found.")
        result = json.loads(result_path.read_text(encoding="utf-8"))
        parent = next(
            (item for item in result.get("concepts") or [] if item.get("concept_id") == concept_id),
            None,
        )
        if parent is None or parent.get("status") != "completed":
            raise StudioError("Only a completed concept can be re-rolled.")
        with self.lock:
            if self._active() is not None:
                raise StudioError("A job is already running. Stop it or wait for it to finish.")
            job_id = self._new_job_id("reroll")
            log_path = self.jobs_dir / f"{job_id}.log"
            command = [
                sys.executable,
                "-m",
                "painter_pipeline.reroll",
                str(run_dir),
                concept_id,
                "--workspace",
                str(self.settings.workspace),
            ]
            log_file = log_path.open("wb")
            creationflags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) if os.name == "nt" else 0
            process = subprocess.Popen(
                command,
                cwd=str(self.settings.workspace),
                stdin=subprocess.DEVNULL,
                stdout=log_file,
                stderr=subprocess.STDOUT,
                creationflags=creationflags,
            )
            log_file.close()
            job = {
                "id": job_id,
                "kind": "reroll",
                "status": "running",
                "started_at": utc_now(),
                "run_id": run_id,
                "run_dir": str(run_dir),
                "concept_id": concept_id,
                "subject": result.get("subject") or result.get("theme"),
                "style": result.get("style"),
                "oil_painting": bool(result.get("oil_painting", result.get("paint_enabled", True))),
                "log_path": str(log_path),
                "pid": process.pid,
                "process": process,
            }
            self.jobs.append(job)
            self.active_job_id = job_id
            self._persist_jobs()
            return self._public_job(job)

    def start_resume(self, payload: dict[str, Any]) -> dict[str, Any]:
        run_id = str(payload.get("run_id") or "").strip()
        if not run_id or "/" in run_id or "\\" in run_id or run_id in {".", ".."}:
            raise StudioError("A valid run_id is required.")
        run_dir = (self.runs_dir / run_id).resolve()
        try:
            run_dir.relative_to(self.runs_dir.resolve())
        except ValueError as exc:
            raise StudioError("invalid run id") from exc
        result_path = run_dir / "result.json"
        if not result_path.is_file():
            raise StudioError("Run checkpoint not found.")
        try:
            result = json.loads(result_path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise StudioError(f"Could not read run checkpoint: {exc}") from exc
        if result.get("schema") != "painter_inspiration_result_v2":
            raise StudioError("Only shared-board inspiration runs can be resumed.")
        if result.get("pipeline_stage") not in {"ready_to_paint", "painting", "resuming_saved_references"}:
            raise StudioError("This run has no saved generated-reference checkpoint yet.")
        with self.lock:
            if self._active() is not None:
                raise StudioError("A job is already running. Stop it or wait for it to finish.")
            job_id = self._new_job_id("resume")
            log_path = self.jobs_dir / f"{job_id}.log"
            command = [sys.executable, "-m", "painter_pipeline.cli", "--resume-run", run_id, "--quiet"]
            log_file = log_path.open("wb")
            creationflags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) if os.name == "nt" else 0
            process = subprocess.Popen(
                command,
                cwd=str(self.settings.workspace),
                stdin=subprocess.DEVNULL,
                stdout=log_file,
                stderr=subprocess.STDOUT,
                creationflags=creationflags,
            )
            log_file.close()
            job = {
                "id": job_id,
                "kind": "resume",
                "status": "running",
                "started_at": utc_now(),
                "run_id": run_id,
                "run_dir": str(run_dir),
                "subject": result.get("subject") or result.get("theme"),
                "style": result.get("style"),
                "oil_painting": bool(result.get("oil_painting", False)),
                "log_path": str(log_path),
                "pid": process.pid,
                "process": process,
            }
            self.jobs.append(job)
            self.active_job_id = job_id
            self._persist_jobs()
            return self._public_job(job)

    def _kill_docker_containers(self, run_dir: Path | None) -> None:
        docker = shutil.which("docker")
        if not docker or run_dir is None or not run_dir.is_dir():
            return
        names = []
        for folder in ("concepts", "sources"):
            for directory in (run_dir / folder).glob("*"):
                if not directory.is_dir():
                    continue
                digest = hashlib.sha1(str(directory.resolve()).encode("utf-8")).hexdigest()[:12]
                names.append(f"painter-loop-{digest}")
        for name in dict.fromkeys(names):
            subprocess.run(
                [docker, "kill", name],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=20,
                check=False,
            )

    def stop_active(self) -> dict[str, Any]:
        with self.lock:
            job = self._active()
            if job is None:
                raise StudioError("No job is running.")
            job["stop_requested"] = True
            job["status"] = "stopping"
            process = job.get("process")
            run_dir = Path(str(job["run_dir"])) if job.get("run_dir") else None
            if process is not None:
                if os.name == "nt":
                    subprocess.run(
                        ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        timeout=30,
                        check=False,
                    )
                else:
                    try:
                        os.killpg(os.getpgid(process.pid), 15)
                    except OSError:
                        pass
            elif self._pid_alive(job.get("pid")):
                try:
                    if os.name == "nt":
                        subprocess.run(
                            ["taskkill", "/PID", str(job["pid"]), "/T", "/F"],
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            timeout=30,
                            check=False,
                        )
                    else:
                        os.kill(int(job["pid"]), 15)
                except (OSError, subprocess.SubprocessError, ValueError):
                    pass
            self._kill_docker_containers(run_dir)
            deadline = time.monotonic() + 10
            while process is not None and process.poll() is None and time.monotonic() < deadline:
                time.sleep(0.1)
            self._refresh_job(job)
            if job.get("status") not in {"stopped", "failed", "completed"}:
                job["status"] = "stopped"
                job["ended_at"] = utc_now()
            job["error"] = "Stopped from the studio."
            self._persist_jobs()
            # taskkill /F skips the worker's finally block; reload the LLM if it was unloaded.
            self.recover_llm_async()
            return self._public_job(job)

    def _run_dir(self, run_id: str) -> Path:
        if not run_id or "/" in run_id or "\\" in run_id or run_id in {".", ".."}:
            raise StudioError("Run not found.")
        run_dir = (self.runs_dir / run_id).resolve()
        try:
            run_dir.relative_to(self.runs_dir.resolve())
        except ValueError as exc:
            raise StudioError("Run not found.") from exc
        if not run_dir.is_dir() or not (run_dir / "result.json").is_file():
            raise StudioError("Run not found.")
        return run_dir

    def _scan_pngs(
        self,
        run_id: str,
        run_dir: Path,
        directory: Path,
        *,
        caption_prefix: str = "",
    ) -> list[dict[str, Any]]:
        entries: list[dict[str, Any]] = []
        if not directory.is_dir():
            return entries
        for path in sorted(directory.glob("*.png")):
            relative = _run_relative(run_dir, path)
            media = _media_entry(run_id, run_dir, relative, f"{caption_prefix}{path.stem}")
            if media:
                entries.append(media)
        return entries

    def get_run_detail(self, run_id: str) -> dict[str, Any]:
        run_dir = self._run_dir(run_id)
        result = json.loads((run_dir / "result.json").read_text(encoding="utf-8"))
        links = self._run_links(run_id, run_dir)
        download_links = {
            key: f"/download/{run_id}/{url.rsplit('/', 1)[-1]}" for key, url in links.items()
        }
        concepts: list[dict[str, Any]] = []
        for state in result.get("concepts") or []:
            if not isinstance(state, dict):
                continue
            concept_id = str(state.get("concept_id") or "")
            concept_dir = run_dir / "concepts" / concept_id
            brief = state.get("brief") or {}
            chosen = state.get("chosen_generated") or {}
            selection = state.get("generated_selection") or {}
            final_rel = f"concepts/{concept_id}/final.png"
            reference_rel = _run_relative(run_dir, state.get("painting_reference_path"))
            if not reference_rel:
                reference_rel = f"concepts/{concept_id}/download/reference.png"
            candidates: list[dict[str, Any]] = []
            for entry in state.get("generated_candidates") or []:
                if not isinstance(entry, dict):
                    continue
                media = _media_entry(run_id, run_dir, _run_relative(run_dir, entry.get("path")))
                if not media:
                    continue
                media.update(
                    {
                        "id": entry.get("id"),
                        "seed": entry.get("seed"),
                        "selected": entry.get("id") == chosen.get("id"),
                        "similarity": (entry.get("similarity") or {}).get("hamming_distance"),
                    }
                )
                candidates.append(media)
            stages = self._scan_pngs(
                run_id, run_dir, concept_dir / "generated" / "stages"
            )
            # The generator copies its final stage to candidate_1.png. Do not show
            # that byte-identical copy again as a separate "stage" thumbnail.
            seen_digests: set[str] = set()
            for candidate in candidates:
                try:
                    seen_digests.add(
                        hashlib.sha256(Path(str(run_dir / candidate["relative"])).read_bytes()).hexdigest()
                    )
                except OSError:
                    continue
            if seen_digests:
                deduped_stages = []
                for stage in stages:
                    try:
                        digest = hashlib.sha256(
                            Path(str(run_dir / stage["relative"])).read_bytes()
                        ).hexdigest()
                    except OSError:
                        digest = ""
                    if digest in seen_digests:
                        continue
                    seen_digests.add(digest)
                    deduped_stages.append(stage)
                stages = deduped_stages
            ideas: list[dict[str, Any]] = []
            for item in state.get("inspiration_items") or []:
                if not isinstance(item, dict):
                    continue
                media = _media_entry(
                    run_id,
                    run_dir,
                    _run_relative(run_dir, item.get("image_path")),
                    str(item.get("title") or ""),
                )
                if not media:
                    continue
                media.update(
                    {
                        "title": item.get("title"),
                        "provider": item.get("provider"),
                        "source_url": item.get("source_url"),
                    }
                )
                ideas.append(media)
            variants: list[dict[str, Any]] = []
            for variant in state.get("variants") or []:
                if not isinstance(variant, dict):
                    continue
                variant_final_rel = variant.get("relative_final_png") or _run_relative(
                    run_dir, variant.get("final_png")
                )
                variant_dir = (run_dir / variant_final_rel).parent if variant_final_rel else None
                variant_candidates = (
                    self._scan_pngs(run_id, run_dir, variant_dir / "generated")
                    if variant_dir is not None
                    else []
                )
                variant_stages = (
                    self._scan_pngs(run_id, run_dir, variant_dir / "generated" / "stages")
                    if variant_dir is not None
                    else []
                )
                variants.append(
                    {
                        "variant_id": variant.get("variant_id"),
                        "status": variant.get("status"),
                        "title": variant.get("title") or brief.get("title"),
                        "seed": variant.get("seed"),
                        "rationale": variant.get("rationale"),
                        "similarity": (variant.get("similarity") or {}).get("hamming_distance"),
                        "error": variant.get("error"),
                        "final": _media_entry(run_id, run_dir, variant_final_rel, "Re-roll final"),
                        "reference": _media_entry(
                            run_id,
                            run_dir,
                            _run_relative(run_dir, variant.get("reference_png")),
                            "Re-roll generated reference",
                        ),
                        "candidates": variant_candidates,
                        "stages": variant_stages,
                    }
                )
            concepts.append(
                {
                    "concept_id": concept_id,
                    "title": brief.get("title") or concept_id,
                    "status": state.get("status"),
                    "seed": chosen.get("seed"),
                    "style": brief.get("style") or result.get("style"),
                    "prompt": brief.get("image_prompt") or "",
                    "negative_prompt": brief.get("negative_prompt") or "",
                    "rationale": selection.get("reason") or "",
                    "originality_check": chosen.get("similarity") or {},
                    "source_providers": state.get("source_providers") or [],
                    "final": _media_entry(run_id, run_dir, final_rel, "Final oil painting"),
                    "reference": _media_entry(run_id, run_dir, reference_rel, "Chosen generated reference"),
                    "candidates": candidates,
                    "stages": stages,
                    "ideas": ideas,
                    "variants": variants,
                    "paint_duration_s": state.get("elapsed_s")
                    or (state.get("paint") or {}).get("duration_s"),
                    "width": (
                        (state.get("final_export") or {}).get("width")
                        or ((state.get("paint") or {}).get("outputs") or {}).get("oil_png", {}).get("width")
                    ),
                    "height": (
                        (state.get("final_export") or {}).get("height")
                        or ((state.get("paint") or {}).get("outputs") or {}).get("oil_png", {}).get("height")
                    ),
                }
            )
        return {
            "run_id": run_id,
            "subject": result.get("subject") or result.get("theme") or run_id,
            "theme": result.get("theme"),
            "style": result.get("style"),
            "status": result.get("status"),
            "schema": result.get("schema"),
            "oil_painting": bool(result.get("oil_painting", result.get("paint_enabled", True))),
            "started_at": result.get("started_at"),
            "completed_at": result.get("completed_at"),
            "updated_at": result.get("updated_at"),
            "summary": result.get("summary") or {},
            "generator": result.get("imagegen_requested") or {},
            "error": result.get("error") or "",
            "links": links,
            "download_links": download_links,
            "concepts": concepts,
        }

    def _run_links(self, run_id: str, run_dir: Path) -> dict[str, str]:
        candidates = {
            "gallery": ("live.html", "Painting gallery"),
            "contact_sheet": ("contact-sheet.jpg", "Contact sheet"),
            "zip": ("paintings.zip", "Download ZIP"),
            "board": ("inspiration_board.html", "Inspiration board"),
            "result": ("result.json", "result.json"),
            "run_log": ("run.log", "Run log"),
        }
        links: dict[str, str] = {}
        for key, (filename, label) in candidates.items():
            if (run_dir / filename).is_file():
                links[key] = f"/files/{run_id}/{filename}"
        return links

    def list_runs(self, limit: int = 12) -> list[dict[str, Any]]:
        entries: list[dict[str, Any]] = []
        try:
            folders = [path for path in self.runs_dir.iterdir() if path.is_dir() and (path / "result.json").is_file()]
        except OSError:
            return entries
        folders.sort(key=lambda path: (path / "result.json").stat().st_mtime, reverse=True)
        for run_dir in folders[:limit]:
            run_id = run_dir.name
            try:
                result = json.loads((run_dir / "result.json").read_text(encoding="utf-8"))
            except Exception:
                continue
            requested = result.get("imagegen_requested") or {}
            model_value = requested.get("model") or (result.get("summary") or {}).get("imagegen_model")
            model_name = Path(str(model_value)).name if model_value else None
            concepts = []
            for state in result.get("concepts") or []:
                if not isinstance(state, dict):
                    continue
                concept_id = str(state.get("concept_id") or "")
                title = (state.get("brief") or {}).get("title") or concept_id
                final_rel = f"concepts/{concept_id}/final.png"
                final_path = run_dir / final_rel
                final_export = state.get("final_export") or {}
                paint_output = ((state.get("paint") or {}).get("outputs") or {}).get("oil_png") or {}
                width = final_export.get("width") or paint_output.get("width")
                height = final_export.get("height") or paint_output.get("height")
                if final_path.is_file() and (not width or not height):
                    try:
                        with Image.open(final_path) as image:
                            width, height = image.size
                    except Exception:
                        width = height = None
                concept = {
                    "concept_id": concept_id,
                    "title": title,
                    "status": state.get("status"),
                    "seed": (state.get("chosen_generated") or {}).get("seed"),
                    "width": width,
                    "height": height,
                    "final_url": f"/files/{run_id}/{final_rel}" if final_path.is_file() else None,
                    "final_download_url": f"/download/{run_id}/{final_rel}" if final_path.is_file() else None,
                    "reference_url": f"/files/{run_id}/concepts/{concept_id}/download/reference.png"
                    if (run_dir / "concepts" / concept_id / "download" / "reference.png").is_file()
                    else None,
                    "variants": [],
                }
                for variant in state.get("variants") or []:
                    if not isinstance(variant, dict):
                        continue
                    relative = variant.get("relative_final_png")
                    concept["variants"].append(
                        {
                            "variant_id": variant.get("variant_id"),
                            "status": variant.get("status"),
                            "title": variant.get("title"),
                            "seed": variant.get("seed"),
                            "error": variant.get("error"),
                            "final_url": f"/files/{run_id}/{relative}"
                            if relative and (run_dir / relative).is_file()
                            else None,
                        }
                    )
                concepts.append(concept)
            entries.append(
                {
                    "run_id": run_id,
                    "subject": result.get("subject") or result.get("theme"),
                    "style": result.get("style"),
                    "status": result.get("status"),
                    "schema": result.get("schema"),
                    "oil_painting": bool(result.get("oil_painting", result.get("paint_enabled", False))),
                    "updated_at": result.get("updated_at") or result.get("completed_at") or result.get("started_at"),
                    "started_at": result.get("started_at"),
                    "completed_at": result.get("completed_at"),
                    "details_url": f"/run/{run_id}",
                    "links": self._run_links(run_id, run_dir),
                    "summary": result.get("summary") or {},
                    "generator": {
                        "backend": requested.get("backend"),
                        "model": model_name,
                        "device": requested.get("device") or (result.get("summary") or {}).get("imagegen_device"),
                        "hires_max_side": requested.get("hires_max_side"),
                        "hires": requested.get("hires"),
                    },
                    "error": result.get("error") or "",
                    "concepts": concepts,
                }
            )
        return entries

    # ---- favourites, thumbnails, timing, retry -------------------------------------------
    def favorites(self) -> set[str]:
        try:
            data = json.loads(self.favorites_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return set()
        return {str(item) for item in data} if isinstance(data, list) else set()

    def set_favorite(self, artwork_id: str, favorite: bool) -> bool:
        artwork_id = str(artwork_id or "").strip()
        if not artwork_id or len(artwork_id) > 300 or ":" not in artwork_id:
            raise StudioError("A valid artwork_id is required.")
        with self.lock:
            current = self.favorites()
            if favorite:
                current.add(artwork_id)
            else:
                current.discard(artwork_id)
            self.favorites_path.parent.mkdir(parents=True, exist_ok=True)
            atomic_write_bytes(self.favorites_path, json.dumps(sorted(current)).encode("utf-8"))
        return favorite

    def thumbnail_path(self, run_id: str, subpath: str, width: int = 640) -> Path | None:
        """Return a cached JPEG thumbnail for a run file, creating it on first use."""
        width = max(120, min(int(width), 1600))
        base = (self.runs_dir / run_id).resolve()
        source = (base / subpath).resolve()
        try:
            source.relative_to(base)
        except ValueError:
            return None
        if not source.is_file():
            return None
        stamp = f"{source}:{source.stat().st_mtime_ns}:{width}"
        target = self.thumbs_dir / f"{hashlib.sha1(stamp.encode('utf-8')).hexdigest()}.jpg"
        if target.is_file():
            return target
        try:
            with Image.open(source) as image:
                image = image.convert("RGB")
                image.thumbnail((width, width * 2), Image.Resampling.LANCZOS)
                self.thumbs_dir.mkdir(parents=True, exist_ok=True)
                temp = target.with_suffix(".tmp")
                image.save(temp, "JPEG", quality=82, optimize=True)
                temp.replace(target)
        except (OSError, ValueError):
            return None
        return target

    def timing_stats(self) -> dict[str, Any]:
        """Average seconds per concept from finished jobs, split by oil painting on/off."""
        buckets: dict[str, list[float]] = {"oil": [], "plain": []}
        for job in self.jobs:
            if job.get("kind") != "run" or job.get("status") != "completed":
                continue
            started, ended = _parse_iso(job.get("started_at")), _parse_iso(job.get("ended_at"))
            if not started or not ended:
                continue
            seconds = (ended - started).total_seconds()
            concepts = max(1, int(job.get("concept_count") or 1))
            if 10 <= seconds <= 6 * 3600:
                buckets["oil" if job.get("oil_painting") else "plain"].append(seconds / concepts)
        result: dict[str, Any] = {}
        for key, values in buckets.items():
            values = values[-8:]
            result[key] = {
                "per_concept_s": round(sum(values) / len(values)) if values else None,
                "samples": len(values),
            }
        return result

    def retry_job(self, job_id: str) -> dict[str, Any]:
        job = self._job(str(job_id or ""))
        if job is None:
            raise StudioError("That job no longer exists.")
        if job.get("status") not in {"failed", "interrupted", "stopped"}:
            raise StudioError("Only a stopped or failed job can be retried.")
        if job.get("kind") == "resume" and job.get("run_id"):
            return self.start_resume({"run_id": job["run_id"]})
        if job.get("kind") != "run" or not job.get("subject"):
            raise StudioError("This kind of job can't be retried from here.")
        return self.start_run(
            {
                "subject": job.get("subject"),
                "sources": job.get("sources"),
                "style": job.get("style"),
                "aspect": job.get("aspect"),
                "concepts": job.get("concept_count"),
                "resolution": job.get("resolution"),
                "oil_painting": job.get("oil_painting"),
            }
        )

    def gallery_artworks(self, limit: int | None = None) -> list[dict[str, Any]]:
        """Return every painted concept with a final PNG, newest runs first."""
        artworks: list[dict[str, Any]] = []
        favorites = self.favorites()
        try:
            folders = [
                path for path in self.runs_dir.iterdir() if path.is_dir() and (path / "result.json").is_file()
            ]
        except OSError:
            return artworks
        folders.sort(key=lambda path: (path / "result.json").stat().st_mtime, reverse=True)
        for run_dir in folders:
            run_id = run_dir.name
            try:
                result = json.loads((run_dir / "result.json").read_text(encoding="utf-8"))
            except Exception:
                continue
            run_status = str(result.get("status") or "unknown")
            for order, state in enumerate(result.get("concepts") or []):
                if not isinstance(state, dict):
                    continue
                concept_id = str(state.get("concept_id") or "")
                final_rel = f"concepts/{concept_id}/final.png"
                final_path = run_dir / final_rel
                if not final_path.is_file():
                    continue
                brief = state.get("brief") or {}
                chosen = state.get("chosen_generated") or {}
                width = (state.get("final_export") or {}).get("width")
                height = (state.get("final_export") or {}).get("height")
                if not width or not height:
                    try:
                        with Image.open(final_path) as image:
                            width, height = image.size
                    except Exception:
                        width = height = None
                artworks.append(
                    {
                        "artwork_id": f"{run_id}:{concept_id}",
                        "run_id": run_id,
                        "concept_id": concept_id,
                        "order": order,
                        "title": brief.get("title") or concept_id,
                        "subject": result.get("subject") or result.get("theme") or brief.get("title") or "",
                        "style": brief.get("style") or result.get("style") or "—",
                        "status": state.get("status") or run_status,
                        "width": width,
                        "height": height,
                        "seed": chosen.get("seed"),
                        "board_ideas": len(state.get("inspiration_items") or []),
                        "candidates": len(state.get("generated_candidates") or []),
                        "concept_count": len(result.get("concepts") or []),
                        "style_label": state.get("source_providers") or [],
                        "completed_at": result.get("updated_at")
                        or result.get("completed_at")
                        or result.get("started_at"),
                        "final_url": f"/files/{run_id}/{final_rel}",
                        "thumb_url": f"/thumb/{run_id}/{final_rel}",
                        "favorite": f"{run_id}:{concept_id}" in favorites,
                        "download_url": f"/download/{run_id}/{final_rel}",
                        "details_url": f"/run/{run_id}#{concept_id}",
                    }
                )
        if limit is not None:
            return artworks[:limit]
        return artworks

    def snapshot(self) -> dict[str, Any]:
        with self.lock:
            recent = [self._public_job(job) for job in self.jobs[-10:]]
            active = self._active()
        seen = {job["id"] for job in recent}
        if active and active["id"] not in seen:
            recent.append(self._public_job(active))
        recent.sort(key=lambda job: str(job.get("started_at") or ""), reverse=True)
        return {
            "sources": self.sources(),
            "defaults": {
                "style": self.settings.style,
                "aspect": self.settings.imagegen_aspect,
                "concepts": self.settings.concept_count,
                "max_concepts": MAX_CONCEPTS,
                "inspiration": bool(self.settings.inspiration_enabled),
                "resolution": self.settings.paint_max_side,
                  "parallel": self.settings.multi_paint_concurrency,
                  "oil_painting": self.settings.oil_painting,
            },
            "styles": list(dict.fromkeys([str(self.settings.style), *_STYLE_EXAMPLES])),
            "generator": {
                "backend": self.settings.imagegen_backend,
                "model": Path(str(self.settings.imagegen_model)).name
                if Path(str(self.settings.imagegen_model)).is_file()
                else self.settings.imagegen_model,
                "hires": bool(self.settings.imagegen_hires),
                "hires_max_side": self.settings.imagegen_hires_max_side,
                "steps": self.settings.imagegen_steps,
                "guidance": self.settings.imagegen_guidance,
                "refiner": bool(self.settings.imagegen_refiner_model),
            },
            "active": self._public_job(active) if active else None,
            "timing": self.timing_stats(),
            "jobs": recent[:10],
            "runs": self.list_runs(),
            "workspace": str(self.settings.workspace),
        }


class _StudioHandler(BaseHTTPRequestHandler):
    server_version = "PainterStudio/0.1"

    @property
    def _access(self) -> Access:
        return getattr(self.server, "access", None) or Access()

    def _client_id(self) -> str:
        return self.headers.get("CF-Connecting-IP") or self.headers.get("X-Forwarded-For") or self.client_address[0]

    def _is_protected(self, path: str) -> bool:
        return path.startswith(("/api/", "/files/", "/thumb/", "/download/")) and path not in {
            "/api/session",
            "/api/login",
            "/api/logout",
        }

    def _deny_if_locked(self, path: str) -> bool:
        """Answer 401 and return True when this internet request has no valid login."""
        if self._is_protected(path) and not self._access.authorized(self.headers):
            self._json(401, {"error": "Sign in to use Painter Studio.", "auth_required": True})
            return True
        return False

    def _visitor_get(self, manager: StudioManager, path: str) -> bool:
        """Serve the public part of the studio to someone who has not signed in. True when the request is finished."""
        if not self._is_protected(path) or self._access.authorized(self.headers):
            return False
        if path == "/api/state":
            self._json(200, manager.visitor_snapshot())
        elif path == "/api/gallery":
            self._json(200, {"artworks": manager.public_artworks()})
        elif path.startswith("/api/run/"):
            try:
                self._json(200, {"run": manager.public_run_detail(unquote(path[len("/api/run/") :]).strip("/"))})
            except (StudioError, OSError, ValueError):
                self._json(404, {"error": "That painting is not part of the public gallery."})
        elif path.startswith(("/files/", "/thumb/", "/download/")):
            relative = unquote(path.split("/", 2)[2])
            if manager.is_public_file(relative):
                return False  # an image of a favourite painting: served the normal way
            self._send(404, "text/plain; charset=utf-8", b"not found\n")
        else:
            self._json(401, {"error": "Sign in to use Painter Studio.", "auth_required": True})
        return True

    def do_OPTIONS(self) -> None:  # noqa: N802
        headers = self._access.cors_headers(self.headers.get("Origin"))
        self.send_response(204 if headers else 403)
        for name, value in headers.items():
            self.send_header(name, value)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def _send(
        self,
        status: int,
        content_type: str,
        data: bytes,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        if "Cache-Control" not in (headers or {}):
            self.send_header("Cache-Control", "no-store")
        for name, value in {**self._access.cors_headers(self.headers.get("Origin")), **(headers or {})}.items():
            self.send_header(name, value)
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass

    def _json(self, status: int, payload: Any) -> None:
        self._send(status, "application/json; charset=utf-8", json.dumps(payload, ensure_ascii=False).encode("utf-8"))

    def _frontend_root(self) -> Path:
        manager: StudioManager = self.server.manager  # type: ignore[attr-defined]
        return Path(manager.settings.workspace) / "frontend" / "dist"

    def _send_frontend_page(self) -> bool:
        index = self._frontend_root() / "index.html"
        try:
            data = index.read_bytes()
        except OSError:
            return False
        self._send(200, "text/html; charset=utf-8", data)
        return True

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length") or "0")
        if length > 1_000_000:
            raise StudioError("Request is too large.")
        if length <= 0:
            return {}
        try:
            value = json.loads(self.rfile.read(length).decode("utf-8"))
        except Exception as exc:
            raise StudioError(f"Invalid JSON body: {exc}") from exc
        if not isinstance(value, dict):
            raise StudioError("JSON body must be an object.")
        return value

    def do_GET(self) -> None:  # noqa: N802
        manager: StudioManager = self.server.manager  # type: ignore[attr-defined]
        path = urlparse(self.path).path
        # French pages (/fr, /fr/gallery, /fr/run/...) are the same app; it reads the language from the address.
        if path == "/fr" or path.startswith("/fr/"):
            page = path[3:] or "/"
            if page in {"/", "/gallery"} or page.startswith("/run/"):
                path = page
        try:
            if path == "/api/session":
                access = self._access
                self._json(
                    200,
                    {
                        "auth_required": access.needs_login(self.headers),
                        "authenticated": access.authorized(self.headers),
                    },
                )
                return
            if self._visitor_get(manager, path):
                return
            if path == "/":
                if not self._send_frontend_page():
                    artworks = manager.gallery_artworks(limit=4)
                    page = nocturne_ui.render_studio_page(
                        artworks, artworks[0]["final_url"] if artworks else None
                    )
                    self._send(200, "text/html; charset=utf-8", page.encode("utf-8"))
            elif path.startswith(("/ui/", "/nocturne-ui/")):
                # /ui/ is the local build; /nocturne-ui/ is the build made for www.example.com/nocturne (see docs/hosting.md).
                hosted = path.startswith("/nocturne-ui/")
                root = self._frontend_root().resolve()
                if hosted:
                    root = (root.parent / "dist-nocturne").resolve()
                target = (root / unquote(path[len("/nocturne-ui/" if hosted else "/ui/") :])).resolve()
                try:
                    target.relative_to(root)
                except ValueError:
                    self._send(403, "text/plain; charset=utf-8", b"forbidden\n")
                    return
                if not target.is_file():
                    self._send(404, "text/plain; charset=utf-8", b"not found\n")
                    return
                content_type = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
                self._send(200, content_type, target.read_bytes())
            elif path == "/gallery":
                if not self._send_frontend_page():
                    page = nocturne_ui.render_gallery_page(manager.gallery_artworks())
                    self._send(200, "text/html; charset=utf-8", page.encode("utf-8"))
            elif path == "/api/state":
                self._json(200, manager.snapshot())
            elif path == "/api/preflight":
                query = urlparse(self.path).query
                oil = "oil_painting=1" in query or "oil_painting=true" in query
                report = preflight_report(manager.settings, oil_painting=oil)
                report["llm_recovering"] = manager._recovery_lock.locked()
                self._json(200, report)
            elif path == "/api/gallery":
                self._json(200, {"artworks": manager.gallery_artworks()})
            elif path.startswith("/api/run/"):
                run_id = unquote(path[len("/api/run/") :]).strip("/")
                try:
                    self._json(200, {"run": manager.get_run_detail(run_id)})
                except StudioError as exc:
                    self._json(404, {"error": str(exc)})
            elif path.startswith("/assets/"):
                asset = nocturne_ui.asset(unquote(path[len("/assets/") :]))
                if asset is None:
                    self._send(404, "text/plain; charset=utf-8", b"not found\n")
                else:
                    content_type, data = asset
                    self._send(200, content_type, data)
            elif path.startswith("/run/"):
                if not self._send_frontend_page():
                    run_id = unquote(path[len("/run/") :]).strip("/")
                    try:
                        detail = manager.get_run_detail(run_id)
                        page = nocturne_ui.render_run_detail_page(detail)
                        self._send(200, "text/html; charset=utf-8", page.encode("utf-8"))
                    except StudioError as exc:
                        self._send(
                            404,
                            "text/html; charset=utf-8",
                            nocturne_ui.render_not_found_page(str(exc)).encode("utf-8"),
                        )
                    except Exception as exc:
                        self._send(
                            500,
                            "text/html; charset=utf-8",
                            nocturne_ui.render_not_found_page(f"Could not load run details: {exc}").encode("utf-8"),
                        )
            elif path.startswith("/thumb/"):
                self._serve_thumb(manager, unquote(path[len("/thumb/") :]), urlparse(self.path).query)
            elif path.startswith("/download/"):
                self._serve_file(manager, unquote(path[len("/download/") :]), download=True)
            elif path.startswith("/files/"):
                self._serve_file(manager, unquote(path[len("/files/") :]))
            else:
                self._send(404, "text/plain; charset=utf-8", b"not found\n")
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass

    def _serve_thumb(self, manager: StudioManager, relative: str, query: str) -> None:
        run_id, separator, subpath = relative.partition("/")
        width = 640
        match = re.search(r"(?:^|&)w=(\d+)", query or "")
        if match:
            width = int(match.group(1))
        target = manager.thumbnail_path(run_id, subpath, width) if separator and run_id and subpath else None
        if target is None:
            self._send(404, "text/plain; charset=utf-8", b"not found\n")
            return
        try:
            self._send(200, "image/jpeg", target.read_bytes(), {"Cache-Control": "public, max-age=86400"})
        except OSError:
            self._send(404, "text/plain; charset=utf-8", b"not found\n")

    def _serve_file(self, manager: StudioManager, relative: str, *, download: bool = False) -> None:
        run_id, separator, subpath = relative.partition("/")
        if not separator or not run_id or not subpath:
            self._send(404, "text/plain; charset=utf-8", b"not found\n")
            return
        base = (manager.runs_dir / run_id).resolve()
        target = (base / subpath).resolve()
        try:
            target.relative_to(base)
        except ValueError:
            self._send(403, "text/plain; charset=utf-8", b"forbidden\n")
            return
        if not target.is_file():
            self._send(404, "text/plain; charset=utf-8", b"not found\n")
            return
        content_type = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        if target.suffix.lower() in {".json", ".log", ".txt"}:
            content_type += "; charset=utf-8"
        try:
            headers = None
            if download:
                headers = {
                    "Content-Disposition": f"attachment; filename*=UTF-8''{quote(target.name, safe='')}"
                }
            self._send(200, content_type, target.read_bytes(), headers)
        except OSError:
            self._send(404, "text/plain; charset=utf-8", b"not found\n")

    def do_POST(self) -> None:  # noqa: N802
        manager: StudioManager = self.server.manager  # type: ignore[attr-defined]
        path = urlparse(self.path).path
        try:
            if self._deny_if_locked(path):
                return
            payload = self._read_json()
            if path == "/api/login":
                access = self._access
                ok, reason = access.check_password(str(payload.get("password") or ""), self._client_id())
                if not ok:
                    self._json(401, {"error": reason})
                    return
                self._send(
                    200,
                    "application/json; charset=utf-8",
                    b'{"authenticated": true}',
                    {"Set-Cookie": access.cookie_header(self.headers)},
                )
            elif path == "/api/logout":
                self._send(
                    200,
                    "application/json; charset=utf-8",
                    b'{"authenticated": false}',
                    {"Set-Cookie": self._access.cookie_header(self.headers, clear=True)},
                )
            elif path == "/api/run":
                self._json(200, {"job": manager.start_run(payload), "state": manager.snapshot()})
            elif path == "/api/stop":
                self._json(200, {"job": manager.stop_active(), "state": manager.snapshot()})
            elif path == "/api/reroll":
                self._json(200, {"job": manager.start_reroll(payload), "state": manager.snapshot()})
            elif path == "/api/resume":
                self._json(200, {"job": manager.start_resume(payload), "state": manager.snapshot()})
            elif path == "/api/retry":
                self._json(200, {"job": manager.retry_job(payload.get("job_id")), "state": manager.snapshot()})
            elif path == "/api/favorite":
                favorite = manager.set_favorite(payload.get("artwork_id"), bool(payload.get("favorite")))
                self._json(200, {"artwork_id": payload.get("artwork_id"), "favorite": favorite})
            else:
                self._send(404, "text/plain; charset=utf-8", b"not found\n")
        except StudioError as exc:
            self._json(409, {"error": str(exc)})
        except Exception as exc:
            self._json(500, {"error": f"{type(exc).__name__}: {exc}"})


def serve_studio(
    *,
    host: str | None = None,
    port: int | None = None,
    open_browser: bool = True,
) -> int:
    settings = load_settings()
    manager = StudioManager(settings)
    bind_host = host or settings.studio_host
    bind_port = int(settings.studio_port if port is None else port)
    try:
        server = _QuietThreadingHTTPServer((bind_host, bind_port), _StudioHandler)
    except OSError as exc:
        print(f"Could not bind Painter Studio on {bind_host}:{bind_port}: {exc}", file=sys.stderr)
        return 1
    server.daemon_threads = True
    server.manager = manager  # type: ignore[attr-defined]
    access_env = dict(_load_dotenv(Path(settings.workspace) / ".env"))
    access_env.update(os.environ)
    server.access = Access.from_env(access_env)  # type: ignore[attr-defined]
    if server.access.enabled:
        print("Password gate is on for requests that arrive through a tunnel or proxy.")
    url = f"http://{bind_host}:{bind_port}/"
    print(f"Painter Studio: {url}")
    print("Press Ctrl+C to stop the studio server. Running jobs are separate processes.")
    if open_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url, new=2)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping Painter Studio.")
    finally:
        server.server_close()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="painter-studio",
        description="Run the Painter Studio web interface without starting a painting run.",
    )
    parser.add_argument(
        "--host",
        default=None,
        help="bind address (default: PAINTER_STUDIO_HOST or 127.0.0.1)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=None,
        help="port (default: PAINTER_STUDIO_PORT or 8765)",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="start the server without opening a browser tab",
    )
    args = parser.parse_args(argv)
    return serve_studio(host=args.host, port=args.port, open_browser=not args.no_browser)


if __name__ == "__main__":
    raise SystemExit(main())
