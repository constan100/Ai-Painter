from __future__ import annotations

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
from urllib.parse import unquote, urlparse

from .config import load_settings
from .providers import DISPLAY_NAMES, parse_source_ids
from .util import utc_now
from .viewer import _QuietThreadingHTTPServer


class StudioError(RuntimeError):
    pass


_STYLE_EXAMPLES = (
    "expressive painterly oil study",
    "cinematic",
    "moody",
    "impressionist",
    "minimalist",
    "vibrant",
    "dramatic chiaroscuro",
    "soft pastel",
    "film noir",
    "storybook illustration",
)


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)


class StudioManager:
    def __init__(self, settings: Any) -> None:
        self.settings = settings
        self.runs_dir = Path(settings.runs_dir)
        self.runs_dir.mkdir(parents=True, exist_ok=True)
        self.jobs_dir = Path(settings.workspace) / ".cache" / "studio-jobs"
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        self.source_order = parse_source_ids(settings.multi_sources)
        self.lock = threading.Lock()
        self.jobs: list[dict[str, Any]] = []
        self.active_job_id: str | None = None
        self._counter = 0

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
        return job

    def _log_tail(self, job: dict[str, Any], lines: int = 28) -> str:
        path = Path(str(job.get("log_path") or ""))
        try:
            return "\n".join(path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:])
        except OSError:
            return ""

    def _public_job(self, job: dict[str, Any]) -> dict[str, Any]:
        self._refresh_job(job)
        public = {
            key: job.get(key)
            for key in (
                "id", "kind", "status", "started_at", "ended_at", "subject", "style", "aspect",
                "concept_count", "resolution", "parallel", "sources", "run_id", "run_dir",
                "concept_id", "variant_id", "gallery_url", "exit_code", "error",
            )
        }
        public["log_tail"] = self._log_tail(job)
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
            concepts = int(payload.get("concepts", 0))
            resolution = int(payload.get("resolution", self.settings.paint_max_side))
            parallel = int(payload.get("parallel", self.settings.multi_paint_concurrency))
        except (TypeError, ValueError) as exc:
            raise StudioError("Concepts, resolution, and parallel must be numbers.") from exc
        if concepts < 0:
            raise StudioError("Concepts must be zero (auto) or positive.")
        if resolution < 256:
            raise StudioError("Resolution must be at least 256 pixels.")
        if parallel < 1:
            raise StudioError("Parallel must be at least 1.")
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
                style or "expressive painterly oil study",
                "--aspect",
                aspect,
                "--concepts",
                str(concepts),
                "--resolution",
                str(resolution),
                "--parallel",
                str(parallel),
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
                "sources": sources,
                "log_path": str(log_path),
                "process": process,
            }
            self.jobs.append(job)
            self.active_job_id = job_id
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
                "log_path": str(log_path),
                "process": process,
            }
            self.jobs.append(job)
            self.active_job_id = job_id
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
            self._kill_docker_containers(run_dir)
            deadline = time.monotonic() + 10
            while process is not None and process.poll() is None and time.monotonic() < deadline:
                time.sleep(0.1)
            self._refresh_job(job)
            if job.get("status") not in {"stopped", "failed", "completed"}:
                job["status"] = "stopped"
                job["ended_at"] = utc_now()
            job["error"] = "Stopped from the studio."
            return self._public_job(job)

    def _run_links(self, run_id: str, run_dir: Path) -> dict[str, str]:
        candidates = {
            "gallery": ("live.html", "Painting gallery"),
            "contact_sheet": ("contact-sheet.jpg", "Contact sheet"),
            "zip": ("paintings.zip", "Download ZIP"),
            "board": ("inspiration_board.html", "Inspiration board"),
            "result": ("result.json", "result.json"),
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
            concepts = []
            for state in result.get("concepts") or []:
                if not isinstance(state, dict):
                    continue
                concept_id = str(state.get("concept_id") or "")
                title = (state.get("brief") or {}).get("title") or concept_id
                final_rel = f"concepts/{concept_id}/final.png"
                concept = {
                    "concept_id": concept_id,
                    "title": title,
                    "status": state.get("status"),
                    "seed": (state.get("chosen_generated") or {}).get("seed"),
                    "final_url": f"/files/{run_id}/{final_rel}" if (run_dir / final_rel).is_file() else None,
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
                    "updated_at": result.get("updated_at") or result.get("completed_at") or result.get("started_at"),
                    "links": self._run_links(run_id, run_dir),
                    "concepts": concepts,
                }
            )
        return entries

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
                "resolution": self.settings.paint_max_side,
                "parallel": self.settings.multi_paint_concurrency,
            },
            "styles": list(_STYLE_EXAMPLES),
            "active": self._public_job(active) if active else None,
            "jobs": recent[:10],
            "runs": self.list_runs(),
            "workspace": str(self.settings.workspace),
        }


_STUDIO_CSS = """
:root { color-scheme:dark; --bg:#0d1318; --panel:#18222b; --panel2:#121a21; --text:#e9eef3; --muted:#a6b4c0; --accent:#70d5c6; --line:#31414e; --danger:#ffb29d; }
* { box-sizing:border-box; }
body { margin:0; background:var(--bg); color:var(--text); font-family:"Segoe UI",Arial,sans-serif; }
main { max-width:1500px; margin:0 auto; padding:24px 24px 40px; }
header { display:flex; flex-wrap:wrap; justify-content:space-between; align-items:baseline; gap:12px; margin-bottom:16px; }
h1 { font-size:26px; margin:0; } h2 { font-size:18px; margin:0 0 12px; } h3 { margin:0; font-size:16px; }
.muted { color:var(--muted); font-size:13px; }
.panel { background:var(--panel); border:1px solid var(--line); border-radius:14px; padding:17px; margin-bottom:16px; }
.layout { display:grid; grid-template-columns:minmax(300px, .75fr) minmax(420px, 1.25fr); gap:16px; align-items:start; }
label { display:block; color:var(--muted); font-size:12px; margin:11px 0 5px; }
input[type=text], input[type=number], select, textarea { width:100%; background:var(--panel2); color:var(--text); border:1px solid var(--line); border-radius:8px; padding:9px 10px; font:14px "Segoe UI",Arial,sans-serif; }
textarea { min-height:72px; resize:vertical; }
.sources { display:grid; grid-template-columns:1fr 1fr; gap:7px 10px; margin-top:6px; }
.sources label { display:flex; gap:7px; align-items:center; margin:0; color:var(--text); font-size:12px; }
.row { display:grid; grid-template-columns:repeat(3,1fr); gap:10px; }
button { background:var(--accent); color:#09221e; border:0; border-radius:8px; padding:10px 14px; font-weight:700; cursor:pointer; }
button.secondary { background:#243541; color:var(--text); border:1px solid var(--line); }
button.danger { background:#6e3a31; color:#ffe4dc; border:1px solid #985243; }
button:disabled { opacity:.45; cursor:not-allowed; }
.actions { display:flex; gap:9px; align-items:center; margin-top:15px; flex-wrap:wrap; }
.status { display:inline-block; border:1px solid var(--line); border-radius:999px; padding:5px 11px; font-size:12px; color:var(--accent); }
.status.running { color:#ffe4a4; border-color:#72613e; } .status.failed, .status.stopped { color:var(--danger); border-color:#875347; }
pre { margin:0; max-height:260px; overflow:auto; white-space:pre-wrap; color:#cfdbe6; font:12px/1.5 Consolas,monospace; background:var(--panel2); border-radius:8px; padding:11px; }
.links { display:flex; flex-wrap:wrap; gap:13px; margin-top:10px; font-size:13px; }
a { color:var(--accent); }
.jobline { display:flex; flex-wrap:wrap; justify-content:space-between; gap:8px; margin-bottom:8px; }
.error { color:var(--danger); margin-top:9px; min-height:18px; font-size:13px; }
.run { border-top:1px solid var(--line); padding:15px 0; }
.run:first-child { border-top:0; padding-top:0; }
.runhead { display:flex; flex-wrap:wrap; justify-content:space-between; gap:8px; align-items:flex-start; }
.concepts { display:grid; grid-template-columns:repeat(auto-fill,minmax(220px,1fr)); gap:12px; margin-top:12px; }
.concept { background:var(--panel2); border:1px solid var(--line); border-radius:10px; padding:10px; }
.concept img { display:block; width:100%; height:auto; max-height:310px; object-fit:contain; background:#0a1014; border-radius:7px; margin-bottom:8px; }
.concept .meta { color:var(--muted); font-size:11px; margin:4px 0 8px; }
.variants { display:flex; flex-wrap:wrap; gap:8px; margin-top:9px; }
.variant { width:92px; font-size:10px; color:var(--muted); }
.variant img { width:92px; height:68px; object-fit:cover; border-radius:5px; margin:0 0 3px; }
.empty { color:var(--muted); padding:14px; }
@media (max-width:1000px) { .layout { grid-template-columns:1fr; } }
"""


_STUDIO_PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Painter Studio</title><style>__CSS__</style></head>
<body><main>
  <header><div><h1>Painter Studio</h1><div class="muted">Shared board · original generation · parallel oil painting · local only</div></div><div class="muted" id="workspaceLine"></div></header>
  <div class="layout">
    <section class="panel">
      <h2>New painting run</h2>
      <label for="subject">What do you want to paint?</label>
      <textarea id="subject" placeholder="A weathered lighthouse on a rocky coast at blue hour"></textarea>
      <label>Inspiration sources</label>
      <div class="sources" id="sourceChecks"></div>
      <label for="style">Style</label>
      <input id="style" type="text" list="styleList" placeholder="moody, cinematic, impressionist…">
      <datalist id="styleList"></datalist>
      <div class="row">
        <div><label for="aspect">Aspect</label><select id="aspect"><option value="auto">Auto</option><option value="landscape">Landscape</option><option value="portrait">Portrait</option><option value="square">Square</option></select></div>
        <div><label for="concepts">Concepts (0 = auto)</label><input id="concepts" type="number" min="0" value="0"></div>
        <div><label for="parallel">Parallel paints</label><input id="parallel" type="number" min="1" value="4"></div>
      </div>
      <label for="resolution">Painting long side (px)</label>
      <input id="resolution" type="number" min="256" step="32" value="1600">
      <div class="actions"><button id="startBtn">Start painting run</button><button id="stopBtn" class="danger" style="display:none">Stop current job</button></div>
      <div class="error" id="formError"></div>
      <div class="muted" style="margin-top:11px">The pipeline temporarily unloads the LM Studio LLM, generates on CUDA, restores the LLM, then paints. Re-roll buttons below paint a new variant from a saved brief without repeating searches.</div>
    </section>
    <section class="panel">
      <h2>Live job</h2>
      <div id="activeBox" class="empty">No job is running.</div>
      <div class="links" id="activeLinks"></div>
    </section>
  </div>
  <section class="panel" style="margin-top:16px">
    <h2>Runs</h2>
    <div id="runsBox" class="empty">Loading…</div>
  </section>
</main>
<script>
const sourceChecks = document.getElementById('sourceChecks');
const styleInput = document.getElementById('style');
const aspect = document.getElementById('aspect');
const concepts = document.getElementById('concepts');
const parallel = document.getElementById('parallel');
const resolution = document.getElementById('resolution');
const subject = document.getElementById('subject');
const startBtn = document.getElementById('startBtn');
const stopBtn = document.getElementById('stopBtn');
const formError = document.getElementById('formError');
const activeBox = document.getElementById('activeBox');
const activeLinks = document.getElementById('activeLinks');
const runsBox = document.getElementById('runsBox');
const workspaceLine = document.getElementById('workspaceLine');
let lastRunsKey = '';
let lastActiveId = '';

function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c])); }
function statusLabel(s) { return s === 'running' ? 'Running' : s === 'stopping' ? 'Stopping' : s === 'completed' ? 'Completed' : s === 'stopped' ? 'Stopped' : s === 'partial' ? 'Partial' : s === 'failed' ? 'Failed' : (s || 'Unknown'); }
function makeLink(url, text) { const a = document.createElement('a'); a.href = url; a.target = '_blank'; a.rel = 'noopener'; a.textContent = text; return a; }
function fillForm(state) {
  if (sourceChecks.children.length === 0) {
    state.sources.forEach(src => {
      const label = document.createElement('label');
      const box = document.createElement('input'); box.type = 'checkbox'; box.value = src.id; box.checked = true;
      label.appendChild(box); label.appendChild(document.createTextNode(src.label)); sourceChecks.appendChild(label);
    });
    styleInput.value = state.defaults.style;
    aspect.value = state.defaults.aspect;
    concepts.value = state.defaults.concepts;
    parallel.value = state.defaults.parallel;
    resolution.value = state.defaults.resolution;
    const list = document.getElementById('styleList');
    state.styles.forEach(value => { const o = document.createElement('option'); o.value = value; list.appendChild(o); });
  }
}
async function postJson(url, body) {
  const response = await fetch(url, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body || {})});
  let data = null; try { data = await response.json(); } catch (_) {}
  if (!response.ok) throw new Error((data && data.error) || ('HTTP ' + response.status));
  return data;
}
async function loadState() {
  try {
    const response = await fetch('/api/state', {cache:'no-store'});
    const state = await response.json();
    fillForm(state);
    workspaceLine.textContent = state.workspace || '';
    startBtn.disabled = !!state.active;
    stopBtn.disabled = !state.active;
    stopBtn.style.display = state.active ? 'inline-block' : 'none';
    if (state.active) {
      const job = state.active;
      if (lastActiveId !== job.id) { activeBox.innerHTML = ''; lastActiveId = job.id; }
      activeBox.className = '';
      activeBox.innerHTML = '<div class="jobline"><strong>' + esc(job.kind === 'reroll' ? 'Re-roll ' + job.concept_id : job.subject) + '</strong><span class="status running">' + esc(statusLabel(job.status)) + '</span></div><div class="muted">' + esc(job.id) + (job.style ? ' · style: ' + esc(job.style) : '') + '</div><pre id="activeLog"></pre>';
      activeBox.querySelector('#activeLog').textContent = job.log_tail || 'Waiting for output...';
      activeLinks.textContent = '';
      if (job.gallery_url) activeLinks.appendChild(makeLink(job.gallery_url, 'Open live gallery'));
      if (job.run_id) activeLinks.appendChild(makeLink('/files/' + encodeURIComponent(job.run_id) + '/live.html', 'Current gallery snapshot'));
    } else if (lastActiveId) {
      activeBox.className = 'empty'; activeBox.textContent = 'No job is running.'; activeLinks.textContent = ''; lastActiveId = '';
    }
    const runsKey = JSON.stringify(state.runs);
    if (runsKey !== lastRunsKey) { lastRunsKey = runsKey; renderRuns(state.runs, state.active); }
  } catch (err) {
    formError.textContent = 'Studio connection failed: ' + err.message;
  }
}
function renderRuns(runs, active) {
  if (!runs.length) { runsBox.className = 'empty'; runsBox.textContent = 'No completed runs yet.'; return; }
  runsBox.className = ''; runsBox.innerHTML = '';
  runs.forEach(run => {
    const section = document.createElement('div'); section.className = 'run';
    const links = document.createElement('div'); links.className = 'links';
    const linkMap = {gallery:'Painting gallery', contact_sheet:'Contact sheet', zip:'Download ZIP', board:'Inspiration board', result:'result.json'};
    Object.entries(run.links || {}).forEach(([key, url]) => links.appendChild(makeLink(url, linkMap[key] || key)));
    const head = document.createElement('div'); head.className = 'runhead';
    const title = document.createElement('div');
    title.innerHTML = '<h3>' + esc(run.subject || run.run_id) + '</h3><div class="muted">' + esc(run.run_id) + (run.style ? ' · style: ' + esc(run.style) : '') + '</div>';
    const badge = document.createElement('span'); badge.className = 'status ' + (run.status || ''); badge.textContent = statusLabel(run.status);
    head.appendChild(title); head.appendChild(badge); section.appendChild(head);
    if (links.childNodes.length) section.appendChild(links);
    if (run.concepts && run.concepts.length) {
      const grid = document.createElement('div'); grid.className = 'concepts';
      run.concepts.forEach(concept => {
        const card = document.createElement('div'); card.className = 'concept';
        if (concept.final_url) {
          const img = document.createElement('img'); img.loading = 'lazy'; img.src = concept.final_url + '?v=' + encodeURIComponent(run.updated_at || '1'); img.alt = concept.title || concept.concept_id; card.appendChild(img);
        }
        const heading = document.createElement('div'); heading.innerHTML = '<h3>' + esc(concept.title || concept.concept_id) + '</h3><div class="meta">' + esc(concept.concept_id) + (concept.seed != null ? ' · seed ' + esc(concept.seed) : '') + ' · ' + esc(concept.status) + '</div>'; card.appendChild(heading);
        const btn = document.createElement('button'); btn.className = 'secondary'; btn.textContent = 'Re-roll & repaint'; btn.disabled = !!active || concept.status !== 'completed'; btn.dataset.run = run.run_id; btn.dataset.concept = concept.concept_id;
        btn.addEventListener('click', () => reroll(run.run_id, concept.concept_id)); card.appendChild(btn);
        if (concept.variants && concept.variants.length) {
          const variants = document.createElement('div'); variants.className = 'variants';
          concept.variants.forEach(v => {
            const item = document.createElement('div'); item.className = 'variant';
            if (v.final_url) { const im = document.createElement('img'); im.loading='lazy'; im.src=v.final_url + '?v=' + encodeURIComponent(run.updated_at || '1'); im.alt=v.variant_id; item.appendChild(im); }
            const txt = document.createElement('div'); txt.textContent = (v.variant_id || 'variant') + ' · ' + (v.status || '') + (v.seed != null ? ' · seed ' + v.seed : ''); item.appendChild(txt); variants.appendChild(item);
          });
          card.appendChild(variants);
        }
        grid.appendChild(card);
      });
      section.appendChild(grid);
    }
    runsBox.appendChild(section);
  });
}
async function reroll(runId, conceptId) {
  formError.textContent = '';
  try { await postJson('/api/reroll', {run_id: runId, concept_id: conceptId}); await loadState(); }
  catch (err) { formError.textContent = err.message; }
}
startBtn.addEventListener('click', async () => {
  formError.textContent = '';
  const sources = Array.from(sourceChecks.querySelectorAll('input:checked')).map(x => x.value);
  if (!subject.value.trim()) { formError.textContent = 'Enter something to paint.'; return; }
  if (!sources.length) { formError.textContent = 'Choose at least one inspiration source.'; return; }
  try {
    await postJson('/api/run', {subject: subject.value.trim(), sources, style: styleInput.value, aspect: aspect.value, concepts: concepts.value, resolution: resolution.value, parallel: parallel.value});
    await loadState();
  } catch (err) { formError.textContent = err.message; }
});
stopBtn.addEventListener('click', async () => {
  formError.textContent = '';
  try { await postJson('/api/stop', {}); await loadState(); } catch (err) { formError.textContent = err.message; }
});
loadState(); setInterval(loadState, 1200);
</script></body></html>
"""


class _StudioHandler(BaseHTTPRequestHandler):
    server_version = "PainterStudio/0.1"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def _send(self, status: int, content_type: str, data: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass

    def _json(self, status: int, payload: Any) -> None:
        self._send(status, "application/json; charset=utf-8", json.dumps(payload, ensure_ascii=False).encode("utf-8"))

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
        try:
            if path == "/":
                page = (
                    _STUDIO_PAGE.replace("__CSS__", _STUDIO_CSS)
                )
                self._send(200, "text/html; charset=utf-8", page.encode("utf-8"))
            elif path == "/api/state":
                self._json(200, manager.snapshot())
            elif path.startswith("/files/"):
                self._serve_file(manager, unquote(path[len("/files/") :]))
            else:
                self._send(404, "text/plain; charset=utf-8", b"not found\n")
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass

    def _serve_file(self, manager: StudioManager, relative: str) -> None:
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
            self._send(200, content_type, target.read_bytes())
        except OSError:
            self._send(404, "text/plain; charset=utf-8", b"not found\n")

    def do_POST(self) -> None:  # noqa: N802
        manager: StudioManager = self.server.manager  # type: ignore[attr-defined]
        path = urlparse(self.path).path
        try:
            payload = self._read_json()
            if path == "/api/run":
                self._json(200, {"job": manager.start_run(payload), "state": manager.snapshot()})
            elif path == "/api/stop":
                self._json(200, {"job": manager.stop_active(), "state": manager.snapshot()})
            elif path == "/api/reroll":
                self._json(200, {"job": manager.start_reroll(payload), "state": manager.snapshot()})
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


def main() -> int:
    return serve_studio()


if __name__ == "__main__":
    raise SystemExit(main())
