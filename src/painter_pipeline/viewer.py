from __future__ import annotations

import base64
import html
import json
import shutil
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from PIL import Image

from .runlog import RunLogger


_CSS = """
:root { color-scheme: dark; --bg: #11161b; --panel: #1b232b; --text: #e8edf2; --muted: #a7b4c0; --accent: #6fd1c2; --line: #33414e; }
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--text); font-family: "Segoe UI", Arial, sans-serif; }
main { max-width: 1580px; margin: 0 auto; padding: 22px 24px 34px; }
header { display: flex; flex-wrap: wrap; align-items: baseline; justify-content: space-between; gap: 12px; margin-bottom: 14px; }
h1 { font-size: 23px; margin: 0; font-weight: 650; }
.muted { color: var(--muted); }
.status { border: 1px solid var(--line); background: var(--panel); border-radius: 999px; padding: 5px 11px; font-size: 13px; color: var(--accent); }
.grid { display: grid; grid-template-columns: minmax(250px, 0.72fr) minmax(420px, 1.55fr); gap: 16px; align-items: start; }
.card { background: var(--panel); border: 1px solid var(--line); border-radius: 12px; padding: 12px; }
.card h2 { margin: 1px 0 9px; font-size: 14px; font-weight: 600; color: var(--muted); }
.image-wrap { min-height: 160px; display: flex; align-items: center; justify-content: center; background: #0c1115; border-radius: 8px; overflow: hidden; }
.image-wrap > img { display: block; max-width: 100%; max-height: 70vh; object-fit: contain; }
.canvas-wrap { position: relative; display: inline-block; line-height: 0; max-width: 100%; margin: 0 auto; }
.canvas-wrap > img { display: block; width: auto; max-width: 100%; max-height: 70vh; height: auto; object-fit: contain; }
.placeholder { color: var(--muted); padding: 68px 18px; text-align: center; font-size: 15px; }
.meta { margin: 10px 2px 0; font-size: 13px; color: var(--muted); overflow-wrap: anywhere; }
.stage-note { margin: 8px 2px 0; font-size: 14px; color: var(--accent); }
.progress-card { margin-top: 16px; }
pre { margin: 0; max-height: 240px; overflow: auto; white-space: pre-wrap; color: #cfdbe6; font: 13px/1.55 Consolas, monospace; }
.links { display: flex; flex-wrap: wrap; gap: 14px; margin-top: 12px; font-size: 14px; }
a { color: var(--accent); }
.final-box { margin-top: 16px; border-color: #3e786f; }
.final-path { font: 14px/1.6 Consolas, monospace; overflow-wrap: anywhere; margin: 8px 0; }
.badge { display: inline-block; background: #174d45; color: #b9f4e9; border-radius: 999px; padding: 5px 11px; margin-right: 8px; }
#brushMarker { display: none; position: absolute; left: 0%; top: 0%; width: 10px; height: 10px; border-radius: 50%; transform: translate(-50%, -50%); pointer-events: none; border: 2px solid rgba(255,255,255,0.86); box-shadow: 0 0 0 3px rgba(10,15,20,0.28), 0 0 18px rgba(255,255,255,0.45); opacity: 0.9; z-index: 2; }
#brushMarker::after { content: ""; position: absolute; width: 2px; height: 26px; left: 50%; top: 50%; background: linear-gradient(rgba(255,255,255,0.8), rgba(255,255,255,0)); transform-origin: 0 0; transform: rotate(-35deg); opacity: 0.65; }
@media (max-width: 900px) { .grid { grid-template-columns: 1fr; } main { padding: 15px; } }
"""

_LIVE_PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__ - live painting</title>
<style>__CSS__</style>
</head>
<body>
<main>
  <header>
    <div><h1>__TITLE__</h1><div class="meta" id="metaLine">run: __RUN__</div></div>
    <div><span class="status" id="statusBadge">Starting</span> <span class="muted" id="elapsed">0s</span></div>
  </header>
  <div class="grid">
    <section class="card">
      <h2>Reference</h2>
      <div class="image-wrap"><img id="refImg" src="/reference?v=__RUN__" alt="Chosen reference image" onerror="this.style.display='none'"></div>
    </section>
    <section class="card">
      <h2>Current painting</h2>
      <div class="image-wrap"><div class="canvas-wrap" id="canvasWrap">
        <div class="placeholder" id="paintPlaceholder">Waiting for the first stroke...</div>
        <img id="paintImg" alt="Current painting" style="display:none">
        <div id="brushMarker" aria-hidden="true"></div>
      </div></div>
      <div class="stage-note" id="stageNote">Preparing the canvas...</div>
      <div class="meta" id="chosenUrl"></div>
    </section>
  </div>
  <section class="card progress-card">
    <h2>Progress</h2>
    <pre id="progress">Waiting for the first paint output...</pre>
    <div class="links"><a href="/frame" target="_blank" rel="noopener">live.jpg</a><a href="/reference" target="_blank" rel="noopener">reference.png</a><a href="/final" target="_blank" rel="noopener">final.png</a></div>
  </section>
  <section class="card final-box" id="finalBox" style="display:none">
    <div><span class="badge" id="finalBadge">Completed</span></div>
    <h2 id="finalHeading">Final files</h2>
    <div class="final-path"><strong>PNG:</strong> <span id="finalPngPath"></span></div>
    <div class="final-path"><strong>Project:</strong> <span id="finalOraPath"></span></div>
    <div class="final-path"><strong>Run log:</strong> <span id="finalLogPath"></span></div>
    <div class="meta" id="finalRationale"></div>
    <div class="links"><a id="finalPngLink" href="/final" target="_blank" rel="noopener">Open final PNG</a><a href="/result.json" target="_blank" rel="noopener">result.json</a></div>
  </section>
</main>
<script>
(function () {
  const img = document.getElementById('paintImg');
  const placeholder = document.getElementById('paintPlaceholder');
  const marker = document.getElementById('brushMarker');
  const pre = document.getElementById('progress');
  const statusBadge = document.getElementById('statusBadge');
  const elapsed = document.getElementById('elapsed');
  const stageNote = document.getElementById('stageNote');
  const metaLine = document.getElementById('metaLine');
  const chosenUrl = document.getElementById('chosenUrl');
  const finalBox = document.getElementById('finalBox');
  let lastSeq = -1;
  let lastProgress = '';
  let canvasWidth = 1600;
  let markerToken = 0;

  function placeMarker(x, y) {
    marker.style.left = (x * 100) + '%';
    marker.style.top = (y * 100) + '%';
  }

  function animateMarker(data) {
    if (!data || !data.points || !data.points.length) {
      marker.style.display = 'none';
      return;
    }
    const pts = data.points.map(function (p) { return { x: Number(p[0]), y: Number(p[1]) }; });
    marker.style.display = 'block';
    const diameterPct = Math.max(1.2, Math.min(16, (Number(data.size_px || 12) / Math.max(1, canvasWidth)) * 100));
    marker.style.width = diameterPct + '%';
    marker.style.height = 'auto';
    marker.style.aspectRatio = '1 / 1';
    const rgb = (data.color || [210, 190, 150]).slice(0, 3).join(',');
    marker.style.background = 'rgba(' + rgb + ', 0.86)';
    marker.style.opacity = String(Math.max(0.45, Math.min(1, Number(data.opacity || 0.9))));
    if (pts.length === 1) { placeMarker(pts[0].x, pts[0].y); return; }
    const token = ++markerToken;
    const started = performance.now();
    const duration = Math.min(360, 160 + 70 * pts.length);
    function step(now) {
      if (token !== markerToken) return;
      const t = Math.min(1, (now - started) / duration);
      const seg = t * (pts.length - 1);
      const i = Math.min(pts.length - 2, Math.floor(seg));
      const f = seg - i;
      const a = pts[i], b = pts[i + 1];
      placeMarker(a.x + (b.x - a.x) * f, a.y + (b.y - a.y) * f);
      if (t < 1) requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
  }

  function applyState(s) {
    if (s.canvas_width) canvasWidth = Number(s.canvas_width);
    if (s.meta_line) metaLine.textContent = s.meta_line;
    if (s.chosen_url) chosenUrl.textContent = s.chosen_url;
    if (s.phase_text) stageNote.textContent = s.phase_text;
    statusBadge.textContent = s.status === 'completed' ? 'Completed' : (s.status === 'failed' ? 'Failed' : 'Painting');
    if (typeof s.elapsed_s === 'number') elapsed.textContent = Math.round(s.elapsed_s) + 's';
    if (s.progress_text !== lastProgress) {
      lastProgress = s.progress_text || '';
      pre.textContent = lastProgress;
      pre.scrollTop = pre.scrollHeight;
    }
    if (s.final_image) {
      img.style.display = 'block'; placeholder.style.display = 'none';
      img.src = s.final_image;
      marker.style.display = 'none';
    } else if (s.seq > lastSeq && s.image_url) {
      lastSeq = s.seq;
      const loader = new Image();
      loader.onload = function () {
        img.style.display = 'block'; placeholder.style.display = 'none'; img.src = loader.src;
        if (s.marker) animateMarker(s.marker);
        else marker.style.display = 'none';
      };
      loader.src = s.image_url;
    }
    if (s.status === 'completed' || s.status === 'failed') {
      finalBox.style.display = 'block';
      document.getElementById('finalBadge').textContent = s.status === 'completed' ? 'Completed' : 'Failed';
      document.getElementById('finalHeading').textContent = s.status === 'completed' ? 'Final files' : 'Run stopped';
      document.getElementById('finalPngPath').textContent = s.final_png || '';
      document.getElementById('finalOraPath').textContent = s.project_ora || '';
      document.getElementById('finalLogPath').textContent = s.run_log || '';
      document.getElementById('finalRationale').textContent = s.rationale || s.error || '';
      const finalLink = document.getElementById('finalPngLink');
      if (s.status === 'completed' && s.final_png) finalLink.href = s.final_png_url || '/final';
      else finalLink.style.display = 'none';
      es.close();
    }
  }

  const es = new EventSource('/events');
  es.onmessage = function (event) {
    try { applyState(JSON.parse(event.data)); } catch (err) {}
  };
  es.onerror = function () {
    if (statusBadge.textContent === 'Painting') statusBadge.textContent = 'Reconnecting...';
  };
})();
</script>
</body>
</html>
"""


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def _format_bytes(data: bytes) -> str:
    return "data:image/png;base64," + base64.b64encode(data).decode("ascii")


class _ViewerHandler(BaseHTTPRequestHandler):
    server_version = "PainterLiveView/0.2"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def _send(self, status: int, content_type: str, data: bytes, *, cache: bool = False) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store" if not cache else "no-cache")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass

    def _redirect(self, location: str) -> None:
        self.send_response(302)
        self.send_header("Location", location)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        viewer: LivePaintingView = self.server.viewer  # type: ignore[attr-defined]
        path = urlparse(self.path).path
        try:
            if path == "/":
                self._send(200, "text/html; charset=utf-8", viewer._live_page().encode("utf-8"))
            elif path == "/events":
                viewer._serve_events(self)
            elif path == "/frame":
                viewer._serve_file(self, viewer.live_jpg_path, "image/jpeg")
            elif path == "/reference":
                viewer._serve_file(self, viewer.reference_path, "image/png")
            elif path == "/final":
                viewer._serve_file(self, viewer.run_dir / "final.png", "image/png")
            elif path == "/result.json":
                viewer._serve_file(self, viewer.run_dir / "result.json", "application/json; charset=utf-8")
            elif path == "/live.jpg":
                self._redirect("/frame")
            elif path == "/health":
                self._send(200, "text/plain; charset=utf-8", b"ok\n")
            else:
                self._send(404, "text/plain; charset=utf-8", b"not found\n")
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass


class _QuietThreadingHTTPServer(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request: Any, client_address: Any) -> None:
        exc = sys.exc_info()[1]
        if isinstance(exc, OSError):
            return
        super().handle_error(request, client_address)


class LivePaintingView:
    """Localhost SSE viewer with partial DOM updates and final static snapshot."""

    def __init__(
        self,
        run_dir: Path,
        theme: str,
        logger: RunLogger,
        *,
        open_browser: bool = True,
        refresh_s: float = 0.12,
        linger_s: float = 1.5,
        host: str = "127.0.0.1",
    ) -> None:
        self.run_dir = run_dir
        self.theme = theme
        self.logger = logger
        self.open_browser = open_browser
        self.refresh_s = max(0.05, float(refresh_s))
        self.linger_s = max(0.0, float(linger_s))
        self.host = host
        self.html_path = run_dir / "live.html"
        self.live_jpg_path = run_dir / "live.jpg"
        self.live_png_path = run_dir / "live.png"
        self.preview_state_path = run_dir / "preview" / "state.json"
        self.paint_log_path = run_dir / "paint_stdout.log"
        self.reference_path = run_dir / "download" / "reference.png"
        self._server: ThreadingHTTPServer | None = None
        self._server_thread: threading.Thread | None = None
        self._finished_event = threading.Event()
        self._client_lock = threading.Lock()
        self._active_sse = 0
        self._had_sse = False
        self._finished = False
        self._result: dict[str, Any] | None = None
        self._error: str | None = None
        self._final_data_url: str | None = None
        self._started_monotonic = time.monotonic()
        self.url: str | None = None
        self._closed = False

    def start(self) -> None:
        server = _QuietThreadingHTTPServer((self.host, 0), _ViewerHandler)
        server.daemon_threads = True
        server.viewer = self  # type: ignore[attr-defined]
        self._server = server
        self.url = f"http://{self.host}:{server.server_address[1]}/"
        self._server_thread = threading.Thread(target=server.serve_forever, name="painter-live-viewer", daemon=True)
        self._server_thread.start()
        self.logger.event(
            "live_viewer_started",
            f"url={self.url} mode=sse partial_updates=true poll_s={self.refresh_s:g} auto_open={self.open_browser}",
            url=self.url,
            mode="sse",
            partial_updates=True,
            poll_s=self.refresh_s,
            auto_open=self.open_browser,
        )
        if self.open_browser:
            threading.Thread(target=self._open_in_browser, name="painter-open-viewer", daemon=True).start()

    def _open_in_browser(self) -> None:
        try:
            opened = webbrowser.open(self.url or "", new=2)
            self.logger.event(
                "live_viewer_open_requested",
                f"opened={opened} url={self.url}",
                opened=bool(opened),
                url=self.url,
            )
        except Exception as exc:
            self.logger.event(
                "live_viewer_open_failed",
                f"could not open a browser automatically: {exc}; open {self.url} manually",
                error=str(exc),
                url=self.url,
            )

    def _preview_state(self) -> dict[str, Any]:
        try:
            data = json.loads(self.preview_state_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _selection_info(self) -> dict[str, Any]:
        try:
            data = json.loads((self.run_dir / "selection.json").read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _progress_lines(self) -> list[str]:
        try:
            return self.paint_log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-28:]
        except OSError:
            return []

    def _build_state(self) -> dict[str, Any]:
        preview = self._preview_state()
        selection = self._selection_info()
        finished = self._finished
        ok = finished and self._error is None
        status = "completed" if ok else ("failed" if finished else "painting")
        elapsed = round(time.monotonic() - self._started_monotonic, 1)
        progress = "\n".join(self._progress_lines()) or "Waiting for the first paint output..."
        license_info = selection.get("license") if isinstance(selection.get("license"), dict) else {}
        run_log = str(self.run_dir / "run.log")
        artifacts = (self._result or {}).get("artifacts", {}) if ok else {}
        chosen = (self._result or {}).get("chosen", {}) if ok else {}
        state: dict[str, Any] = {
            "seq": int(preview.get("seq", 0) or 0),
            "status": status,
            "phase": preview.get("phase", "starting"),
            "phase_text": preview.get("phase_text", "Preparing the canvas..."),
            "pass_index": preview.get("pass_index"),
            "pass_total": preview.get("pass_total"),
            "round": preview.get("round"),
            "round_total": preview.get("round_total"),
            "diameter": preview.get("diameter"),
            "stroke_total": preview.get("stroke_total"),
            "canvas_width": preview.get("canvas_width"),
            "canvas_height": preview.get("canvas_height"),
            "marker": preview.get("marker") if not ok else None,
            "image_url": f"/frame?v={int(preview.get('seq', 0) or 0)}" if int(preview.get("seq", 0) or 0) > 0 else None,
            "progress_text": progress,
            "elapsed_s": elapsed,
            "run_id": self.run_dir.name,
            "chosen_url": selection.get("chosen_url"),
            "meta_line": f"run: {self.run_dir.name}" + (f" | license: {license_info.get('license_name')}" if license_info.get("license_name") else ""),
            "error": self._error,
            "result_json_url": "/result.json",
        }
        if ok:
            state.update(
                {
                    "final_image": self._final_data_url,
                    "final_png": artifacts.get("final_png"),
                    "project_ora": artifacts.get("painted_ora"),
                    "run_log": artifacts.get("run_log", run_log),
                    "rationale": chosen.get("rationale", ""),
                    "final_png_url": "/final",
                }
            )
        elif finished:
            state.update({"final_png": None, "project_ora": None, "run_log": run_log, "rationale": None})
        return state

    def _serve_events(self, handler: _ViewerHandler) -> None:
        handler.send_response(200)
        handler.send_header("Content-Type", "text/event-stream")
        handler.send_header("Cache-Control", "no-cache")
        handler.send_header("Connection", "keep-alive")
        handler.send_header("X-Accel-Buffering", "no")
        handler.end_headers()
        with self._client_lock:
            self._active_sse += 1
            self._had_sse = True
        try:
            last_text: str | None = None
            while True:
                state = self._build_state()
                text = json.dumps(state, ensure_ascii=False, separators=(",", ":"))
                if text != last_text:
                    handler.wfile.write(("data: " + text + "\n\n").encode("utf-8"))
                    handler.wfile.flush()
                    last_text = text
                if self._finished_event.is_set():
                    break
                time.sleep(self.refresh_s)
        except (BrokenPipeError, ConnectionResetError, OSError, ValueError):
            pass
        finally:
            with self._client_lock:
                self._active_sse = max(0, self._active_sse - 1)

    def _serve_file(self, handler: _ViewerHandler, path: Path, content_type: str) -> None:
        try:
            data = path.read_bytes()
        except OSError:
            handler._send(404, "text/plain; charset=utf-8", b"not available yet\n")
            return
        handler._send(200, content_type, data)

    def _live_page(self) -> str:
        return (
            _LIVE_PAGE.replace("__TITLE__", _esc(self.theme))
            .replace("__RUN__", _esc(self.run_dir.name))
            .replace("__CSS__", _CSS)
        )

    def _write_final_html(self, result: dict[str, Any] | None, error: str | None) -> None:
        lines = self._progress_lines()
        progress = "\n".join(lines[-24:]) or "No progress lines were recorded."
        reference_html = (
            '<img src="download/reference.png" alt="Chosen reference image">'
            if self.reference_path.is_file()
            else '<div class="placeholder">Reference image is not available.</div>'
        )
        if result and error is None:
            artifacts = result.get("artifacts", {})
            chosen = result.get("chosen", {})
            body = f"""
  <div class="grid">
    <section class="card"><h2>Reference</h2><div class="image-wrap">{reference_html}</div></section>
    <section class="card"><h2>Current painting</h2><div class="image-wrap"><img src="final.png" alt="Final painting"></div>
      <div class="stage-note">Final painting is ready.</div>
      <div class="meta">{_esc(chosen.get('source_url', ''))}</div>
    </section>
  </div>
  <section class="card progress-card"><h2>Progress</h2><pre>{_esc(progress)}</pre>
    <div class="links"><a href="final.png">Open final.png</a><a href="live.jpg">live.jpg</a><a href="live.png">live.png</a></div>
  </section>
  <section class="card final-box">
    <div><span class="badge">Completed</span></div>
    <h2>Final files</h2>
    <div class="final-path"><strong>PNG:</strong> <a href="final.png">{_esc(artifacts.get('final_png', 'final.png'))}</a></div>
    <div class="final-path"><strong>Project:</strong> <a href="hydrogen/oil.ora">{_esc(artifacts.get('painted_ora', 'hydrogen/oil.ora'))}</a></div>
    <div class="final-path"><strong>Run log:</strong> <a href="run.log">{_esc(artifacts.get('run_log', 'run.log'))}</a></div>
    <div class="meta"><strong>Why this image:</strong> {_esc(chosen.get('rationale', ''))}</div>
  </section>"""
            title = self.theme
            badge = "Completed"
        else:
            live_file = self.live_jpg_path if self.live_jpg_path.is_file() else self.reference_path
            if live_file.is_file():
                rel = live_file.relative_to(self.run_dir).as_posix()
                image_html = f'<img src="{_esc(rel)}" alt="Latest painting preview">'
            else:
                image_html = '<div class="placeholder">No painting preview was produced.</div>'
            body = f"""
  <section class="card"><h2>Current painting</h2><div class="image-wrap">{image_html}</div>
    <div class="stage-note" style="color:#ffb29d">Run stopped before a final image was produced.</div></section>
  <section class="card progress-card"><h2>Progress</h2><pre>{_esc(progress)}</pre>
    <div class="links"><a href="run.log">Open run.log</a><a href="result.json">result.json</a></div>
  </section>
  <section class="card final-box"><div><span class="badge">Failed</span></div>
    <h2>Run stopped</h2><div class="final-path">{_esc(error or 'Unknown error')}</div></section>"""
            title = self.theme
            badge = "Failed"
        page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_esc(title)} - live painting snapshot</title><style>{_CSS}</style></head>
<body><main>
  <header><div><h1>{_esc(title)}</h1><div class="meta">run: {_esc(self.run_dir.name)}</div></div><div><span class="status">{badge}</span></div></header>
  {body}
</main></body></html>
"""
        self.html_path.write_text(page, encoding="utf-8", newline="\n")

    def finish(self, *, result: dict[str, Any] | None = None, error: str | None = None) -> None:
        if self._finished:
            return
        self._result = result
        self._error = error
        if error is None and result is not None:
            final_path = self.run_dir / "final.png"
            if final_path.is_file():
                try:
                    self._final_data_url = _format_bytes(final_path.read_bytes())
                    shutil.copyfile(final_path, self.live_png_path)
                    with Image.open(final_path) as final_image:
                        rgb = final_image.convert("RGB")
                        rgb.save(self.live_jpg_path, format="JPEG", quality=88, optimize=False)
                except Exception as exc:
                    self.logger.event("live_viewer_warning", f"could not prepare final live image: {exc}", error=str(exc))
        self._finished = True
        try:
            self._write_final_html(result, error)
        except OSError:
            pass
        self._finished_event.set()
        # Give connected browsers a moment to receive the final SSE event and image.
        deadline = time.monotonic() + self.linger_s
        while time.monotonic() < deadline:
            with self._client_lock:
                active = self._active_sse
                had = self._had_sse
            if had and active == 0:
                break
            time.sleep(0.05)
        self._shutdown_server()
        self.logger.event(
            "live_viewer_finished",
            f"url={self.url} html={self.html_path} live_jpg={self.live_jpg_path} ok={error is None}",
            url=self.url,
            html_path=str(self.html_path),
            live_jpg_path=str(self.live_jpg_path),
            ok=error is None,
            error=error,
        )

    def _shutdown_server(self) -> None:
        if self._closed:
            return
        self._closed = True
        server = self._server
        if server is not None:
            try:
                server.shutdown()
            except Exception:
                pass
            try:
                server.server_close()
            except Exception:
                pass
        if self._server_thread is not None and self._server_thread.is_alive():
            self._server_thread.join(timeout=3)
