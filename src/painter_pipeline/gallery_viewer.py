from __future__ import annotations

import html
import json
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from .runlog import RunLogger
from .viewer import _QuietThreadingHTTPServer


_GALLERY_CSS = """
:root { color-scheme: dark; --bg:#10151a; --panel:#1a232b; --panel2:#131b22; --text:#e9eef3; --muted:#a9b6c2; --accent:#72d3c5; --line:#33424f; --warn:#ffb29d; }
* { box-sizing:border-box; }
body { margin:0; color:var(--text); background:var(--bg); font-family:"Segoe UI",Arial,sans-serif; }
main { max-width:1900px; margin:0 auto; padding:22px 24px 36px; }
header { display:flex; flex-wrap:wrap; align-items:baseline; justify-content:space-between; gap:12px; margin-bottom:16px; }
h1 { margin:0; font-size:24px; font-weight:650; }
.meta { color:var(--muted); font-size:13px; overflow-wrap:anywhere; }
.status { border:1px solid var(--line); background:var(--panel); color:var(--accent); border-radius:999px; padding:6px 12px; font-size:13px; }
.gallery { display:grid; grid-template-columns:repeat(auto-fit,minmax(360px,1fr)); gap:16px; align-items:start; }
.card { background:var(--panel); border:1px solid var(--line); border-radius:14px; padding:14px; min-width:0; }
.job-head { display:flex; align-items:flex-start; justify-content:space-between; gap:10px; }
.source { color:var(--accent); font-weight:650; font-size:13px; letter-spacing:.025em; text-transform:uppercase; }
.job-title { font-size:16px; font-weight:600; margin:4px 0 0; overflow-wrap:anywhere; }
.badge { flex:none; border:1px solid var(--line); border-radius:999px; padding:4px 9px; font-size:12px; color:var(--muted); }
.badge.painting { color:var(--accent); border-color:#3e786f; }
.badge.completed { color:#c6f8ef; background:#174d45; border-color:#3e786f; }
.badge.failed { color:#ffd4c7; background:#592f28; border-color:#875347; }
.canvas-wrap { position:relative; display:flex; align-items:center; justify-content:center; width:100%; min-height:230px; margin-top:12px; background:#0b1014; border-radius:9px; overflow:hidden; }
.canvas-wrap > img { display:block; width:100%; height:auto; max-height:68vh; object-fit:contain; }
.placeholder { color:var(--muted); padding:68px 16px; text-align:center; }
.brushMarker { display:none; position:absolute; left:0%; top:0%; width:10px; height:10px; border-radius:50%; transform:translate(-50%,-50%); pointer-events:none; border:2px solid rgba(255,255,255,.88); box-shadow:0 0 0 3px rgba(10,15,20,.3),0 0 18px rgba(255,255,255,.45); opacity:.9; z-index:2; }
.brushMarker::after { content:""; position:absolute; width:2px; height:26px; left:50%; top:50%; background:linear-gradient(rgba(255,255,255,.8),rgba(255,255,255,0)); transform-origin:0 0; transform:rotate(-35deg); opacity:.65; }
.stage-note { color:var(--accent); font-size:13px; margin-top:9px; min-height:19px; overflow-wrap:anywhere; }
.license { margin-top:5px; overflow-wrap:anywhere; }
.details { margin-top:11px; border-top:1px solid var(--line); padding-top:9px; }
.details summary { cursor:pointer; color:var(--muted); font-size:13px; }
.detail-grid { display:grid; grid-template-columns:minmax(100px,1fr) minmax(160px,1.2fr); gap:10px; margin-top:10px; align-items:start; }
.detail-grid img { width:100%; display:block; border-radius:7px; background:#0b1014; }
pre { margin:0; max-height:190px; overflow:auto; white-space:pre-wrap; color:#cfdbe6; font:12px/1.5 Consolas,monospace; }
.ideas { display:flex; flex-wrap:wrap; gap:8px; margin:12px 0 4px; }
.idea { width:76px; margin:0; color:var(--muted); font-size:10px; line-height:1.25; overflow-wrap:anywhere; }
.idea img { display:block; width:76px; height:58px; object-fit:cover; border-radius:6px; background:#0b1014; border:1px solid var(--line); }
.idea span { display:block; margin-top:3px; max-height:26px; overflow:hidden; }
.brief-meta { margin:11px 0 0; display:grid; gap:3px; color:var(--muted); font-size:12px; overflow-wrap:anywhere; }
.brief-meta strong { color:var(--text); font-weight:600; }
.prompt-text { margin-top:7px; white-space:pre-wrap; color:#cfdbe6; font-size:12px; line-height:1.5; overflow-wrap:anywhere; }
.downloads .links { margin-top:7px; }
.source-line { margin-top:9px; overflow-wrap:anywhere; }
a { color:var(--accent); }
.links { display:flex; flex-wrap:wrap; gap:12px; margin-top:10px; font-size:13px; }
.links a[hidden] { display:none; }
.summary-card { margin-top:16px; background:var(--panel); border:1px solid var(--line); border-radius:14px; padding:15px; }
.summary-card h2 { margin:0 0 8px; font-size:15px; color:var(--muted); font-weight:600; }
@media (max-width:700px) { main { padding:14px; } .gallery { grid-template-columns:1fr; } .detail-grid { grid-template-columns:1fr; } }
"""


_GALLERY_PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__ - parallel painting gallery</title>
<style>__CSS__</style>
</head>
<body>
<main>
  <header>
    <div><h1>__TITLE__</h1><div class="meta" id="metaLine">run: __RUN__ · __COUNT__ sources</div></div>
    <div><span class="status" id="overallStatus">Preparing gallery</span> <span class="meta" id="elapsed">0s</span></div>
  </header>
  <div class="gallery" id="gallery">__CARDS__</div>
  <section class="summary-card" id="summaryCard">
    <h2>Parallel run</h2>
    <div class="meta" id="summaryText">Waiting for painting jobs to start.</div>
    <div class="links"><a href="/result.json" target="_blank" rel="noopener">result.json</a></div>
  </section>
  <section class="summary-card downloads" id="downloadsCard" style="display:none">
    <h2>Outputs</h2>
    <div class="links" id="outputLinks"></div>
  </section>
</main>
<script>
(function () {
  const gallery = document.getElementById('gallery');
  const overallStatus = document.getElementById('overallStatus');
  const overallElapsed = document.getElementById('elapsed');
  const summaryText = document.getElementById('summaryText');
  const downloadsCard = document.getElementById('downloadsCard');
  const outputLinks = document.getElementById('outputLinks');
  let lastOutputs = '';
  const lastSeq = {};
  const progressText = {};
  const markerToken = {};
  const markerFrame = {};

  function cardFor(slot) {
    return gallery.querySelector('[data-slot="' + slot + '"]');
  }
  function role(card, name) {
    return card.querySelector('[data-role="' + name + '"]');
  }
  function setBadge(badge, status) {
    const label = status === 'queued' ? 'Queued' : (status === 'painting' ? 'Painting' : (status === 'completed' ? 'Completed' : (status === 'failed' ? 'Failed' : status)));
    badge.textContent = label;
    badge.className = 'badge ' + status;
  }
  function placeMarker(marker, x, y) {
    marker.style.left = (x * 100) + '%';
    marker.style.top = (y * 100) + '%';
  }
  function hideMarker(marker, slot) {
    marker.style.display = 'none';
    if (markerFrame[slot]) cancelAnimationFrame(markerFrame[slot]);
  }
  function animateMarker(marker, slot, data, canvasWidth) {
    if (!data || !data.points || !data.points.length) { hideMarker(marker, slot); return; }
    const pts = data.points.map(function (p) { return {x:Number(p[0]), y:Number(p[1])}; });
    marker.style.display = 'block';
    const diameterPct = Math.max(1.2, Math.min(16, (Number(data.size_px || 12) / Math.max(1, canvasWidth || 1600)) * 100));
    marker.style.width = 'max(' + diameterPct + '%, 5px)';
    marker.style.height = 'auto';
    marker.style.aspectRatio = '1 / 1';
    const rgb = (data.color || [210,190,150]).slice(0,3).join(',');
    marker.style.background = 'rgba(' + rgb + ',0.86)';
    marker.style.opacity = String(Math.max(0.45, Math.min(1, Number(data.opacity || 0.9))));
    const token = (markerToken[slot] || 0) + 1;
    markerToken[slot] = token;
    if (markerFrame[slot]) cancelAnimationFrame(markerFrame[slot]);
    if (pts.length === 1) { placeMarker(marker, pts[0].x, pts[0].y); return; }
    const started = performance.now();
    const duration = Math.min(360, 160 + 70 * pts.length);
    function step(now) {
      if (token !== markerToken[slot]) return;
      const t = Math.min(1, (now - started) / duration);
      const seg = t * (pts.length - 1);
      const i = Math.min(pts.length - 2, Math.floor(seg));
      const f = seg - i;
      const a = pts[i], b = pts[i + 1];
      placeMarker(marker, a.x + (b.x - a.x) * f, a.y + (b.y - a.y) * f);
      if (t < 1) markerFrame[slot] = requestAnimationFrame(step);
    }
    markerFrame[slot] = requestAnimationFrame(step);
  }
  function applyCard(c) {
    const card = cardFor(c.slot);
    if (!card) return;
    const badge = role(card, 'badge');
    const stage = role(card, 'stage');
    const elapsed = role(card, 'elapsed');
    const progress = role(card, 'progress');
    const paint = role(card, 'paint');
    const placeholder = role(card, 'placeholder');
    const marker = role(card, 'marker');
    const license = role(card, 'license');
    const source = role(card, 'sourceLine');
    const links = role(card, 'links');
    setBadge(badge, c.status);
    stage.textContent = c.status === 'failed' ? (c.error || 'Painting failed') : (c.stage_text || 'Waiting for the painter.');
    elapsed.textContent = (c.elapsed_s == null ? '' : Math.round(Number(c.elapsed_s)) + 's');
    license.textContent = c.license_text || '';
    source.textContent = c.source_url || '';
    const newProgress = c.progress_text || '';
    if (progressText[c.slot] !== newProgress) {
      progressText[c.slot] = newProgress;
      progress.textContent = newProgress || 'Waiting for the first paint output...';
      progress.scrollTop = progress.scrollHeight;
    }
    if (links) links.hidden = c.status !== 'completed';
    if (c.status === 'completed' && c.final_image_url) {
      paint.dataset.mode = 'final';
      if (paint.src !== new URL(c.final_image_url, location.href).href) paint.src = c.final_image_url;
      paint.style.display = 'block';
      placeholder.style.display = 'none';
      hideMarker(marker, c.slot);
    } else if (c.status === 'painting') {
      if (c.image_url && Number(c.seq) > Number(lastSeq[c.slot] === undefined ? -1 : lastSeq[c.slot])) {
        lastSeq[c.slot] = Number(c.seq);
        const loader = new Image();
        loader.onload = function () {
          paint.dataset.mode = 'live';
          paint.src = loader.src;
          paint.style.display = 'block';
          placeholder.style.display = 'none';
          animateMarker(marker, c.slot, c.marker, c.canvas_width);
        };
        loader.src = c.image_url;
      } else if (!c.image_url) {
        hideMarker(marker, c.slot);
      }
    } else {
      if (c.status === 'failed' || c.status === 'queued') hideMarker(marker, c.slot);
      if (c.status === 'queued') paint.style.display = 'none';
      placeholder.textContent = c.status === 'queued' ? 'Waiting for a painting slot...' : (c.status === 'failed' ? 'This source did not finish.' : 'Waiting for the first stroke...');
      placeholder.style.display = 'block';
    }
  }
  function applyState(state) {
    (state.cards || []).forEach(applyCard);
    overallStatus.textContent = state.overall_status === 'finished' ? 'Completed' : (state.overall_status === 'stopped' ? 'Stopped' : 'Painting');
    if (typeof state.total_elapsed_s === 'number') overallElapsed.textContent = Math.round(state.total_elapsed_s) + 's';
    summaryText.textContent = state.summary_text || '';
    const outputs = state.output_links || [];
    const outputsKey = JSON.stringify(outputs);
    if (outputsKey !== lastOutputs) {
      lastOutputs = outputsKey;
      outputLinks.textContent = '';
      outputs.forEach(function (item) {
        const a = document.createElement('a');
        a.textContent = item.label;
        a.href = item.url;
        a.target = '_blank';
        a.rel = 'noopener';
        outputLinks.appendChild(a);
      });
      downloadsCard.style.display = outputs.length ? 'block' : 'none';
    }
  }
  const es = new EventSource('/events');
  es.onmessage = function (event) {
    try { applyState(JSON.parse(event.data)); } catch (err) {}
  };
  es.onerror = function () {
    if (overallStatus.textContent === 'Painting') overallStatus.textContent = 'Reconnecting...';
  };
})();
</script>
</body>
</html>
"""


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)


class _GalleryHandler(BaseHTTPRequestHandler):
    server_version = "PainterGallery/0.1"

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

    def _send_file(self, path: Path, content_type: str) -> None:
        try:
            data = path.read_bytes()
        except OSError:
            self._send(404, "text/plain; charset=utf-8", b"not available yet\n")
            return
        self._send(200, content_type, data)

    def do_GET(self) -> None:  # noqa: N802
        viewer: GalleryPaintingView = self.server.viewer  # type: ignore[attr-defined]
        path = urlparse(self.path).path
        try:
            if path == "/":
                self._send(200, "text/html; charset=utf-8", viewer._live_page().encode("utf-8"))
            elif path == "/events":
                viewer._serve_events(self)
            elif path.startswith("/frame/"):
                card = viewer._card(unquote(path[len("/frame/") :]))
                if card is None:
                    self._send(404, "text/plain; charset=utf-8", b"unknown painting\n")
                else:
                    self._send_file(Path(card["work_dir"]) / "live.jpg", "image/jpeg")
            elif path.startswith("/reference/"):
                card = viewer._card(unquote(path[len("/reference/") :]))
                if card is None:
                    self._send(404, "text/plain; charset=utf-8", b"unknown painting\n")
                else:
                    self._send_file(Path(card["work_dir"]) / "download" / "reference.png", "image/png")
            elif path.startswith("/final/"):
                card = viewer._card(unquote(path[len("/final/") :]))
                if card is None:
                    self._send(404, "text/plain; charset=utf-8", b"unknown painting\n")
                else:
                    self._send_file(Path(card["work_dir"]) / "final.png", "image/png")
            elif path.startswith("/idea/"):
                remainder = path[len("/idea/") :]
                slug, _separator, index_text = remainder.rpartition("/")
                idea_path = None
                if slug:
                    try:
                        idea_path = viewer._idea_path(unquote(slug), int(index_text))
                    except ValueError:
                        idea_path = None
                if idea_path is None:
                    self._send(404, "text/plain; charset=utf-8", b"unknown inspiration image\n")
                else:
                    self._send_file(idea_path, "image/jpeg")
            elif path == "/contact-sheet.jpg":
                self._send_file(viewer.run_dir / "contact-sheet.jpg", "image/jpeg")
            elif path == "/paintings.zip":
                self._send_file(viewer.run_dir / "paintings.zip", "application/zip")
            elif path == "/inspiration_board.html":
                self._send_file(viewer.run_dir / "inspiration_board.html", "text/html; charset=utf-8")
            elif path == "/run.log":
                self._send_file(viewer.run_dir / "run.log", "text/plain; charset=utf-8")
            elif path == "/result.json":
                self._send_file(viewer.run_dir / "result.json", "application/json; charset=utf-8")
            elif path == "/health":
                self._send(200, "text/plain; charset=utf-8", b"ok\n")
            else:
                self._send(404, "text/plain; charset=utf-8", b"not found\n")
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass


class GalleryPaintingView:
    """One localhost page showing several parallel paintings updating over SSE."""

    def __init__(
        self,
        run_dir: Path,
        theme: str,
        cards: list[dict[str, Any]],
        logger: RunLogger,
        *,
        open_browser: bool = True,
        refresh_s: float = 0.12,
        linger_s: float = 1.5,
        host: str = "127.0.0.1",
    ) -> None:
        self.run_dir = run_dir
        self.theme = theme
        self.cards = [dict(card) for card in cards]
        self.logger = logger
        self.open_browser = open_browser
        self.refresh_s = max(0.05, float(refresh_s))
        self.linger_s = max(0.0, float(linger_s))
        self.host = host
        self.html_path = run_dir / "live.html"
        self._cards = {str(card["slug"]): card for card in self.cards}
        self._statuses: dict[str, dict[str, Any]] = {
            str(card["slug"]): {"status": "queued", "error": None, "elapsed_s": None} for card in self.cards
        }
        self._lock = threading.Lock()
        self._server: _QuietThreadingHTTPServer | None = None
        self._server_thread: threading.Thread | None = None
        self._finished_event = threading.Event()
        self._client_lock = threading.Lock()
        self._active_sse = 0
        self._had_sse = False
        self._finished = False
        self._error: str | None = None
        self._result: dict[str, Any] | None = None
        self._started = time.monotonic()
        self._closed = False
        self.url: str | None = None

    def _card(self, slug: str) -> dict[str, Any] | None:
        return self._cards.get(slug)

    def start(self) -> None:
        server = _QuietThreadingHTTPServer((self.host, 0), _GalleryHandler)
        server.daemon_threads = True
        server.viewer = self  # type: ignore[attr-defined]
        self._server = server
        self.url = f"http://{self.host}:{server.server_address[1]}/"
        self._server_thread = threading.Thread(target=server.serve_forever, name="painter-gallery-viewer", daemon=True)
        self._server_thread.start()
        self.logger.event(
            "gallery_viewer_started",
            f"url={self.url} mode=gallery_sse partial_updates=true cards={len(self.cards)} poll_s={self.refresh_s:g} auto_open={self.open_browser}",
            url=self.url,
            mode="gallery_sse",
            partial_updates=True,
            cards=[card["slug"] for card in self.cards],
            poll_s=self.refresh_s,
            auto_open=self.open_browser,
        )
        if self.open_browser:
            threading.Thread(target=self._open_in_browser, name="painter-open-gallery", daemon=True).start()

    def _open_in_browser(self) -> None:
        try:
            opened = webbrowser.open(self.url or "", new=2)
            self.logger.event(
                "gallery_viewer_open_requested",
                f"opened={opened} url={self.url}",
                opened=bool(opened),
                url=self.url,
            )
        except Exception as exc:
            self.logger.event(
                "gallery_viewer_open_failed",
                f"could not open the gallery browser automatically: {exc}; open {self.url} manually",
                error=str(exc),
                url=self.url,
            )

    def set_worker_status(
        self,
        slug: str,
        status: str,
        *,
        error: str | None = None,
        elapsed_s: float | None = None,
    ) -> None:
        with self._lock:
            current = self._statuses.setdefault(slug, {})
            current["status"] = status
            if error is not None:
                current["error"] = error
            if elapsed_s is not None:
                current["elapsed_s"] = round(float(elapsed_s), 3)

    def _preview(self, work_dir: Path) -> dict[str, Any]:
        try:
            value = json.loads((work_dir / "preview" / "state.json").read_text(encoding="utf-8"))
            return value if isinstance(value, dict) else {}
        except Exception:
            return {}

    def _progress(self, work_dir: Path) -> str:
        try:
            return "\n".join((work_dir / "paint_stdout.log").read_text(encoding="utf-8", errors="replace").splitlines()[-14:])
        except OSError:
            return ""

    def _idea_path(self, slug: str, index: int) -> Path | None:
        card = self._card(slug)
        if card is None:
            return None
        items = card.get("inspiration_items") or []
        if index < 0 or index >= len(items):
            return None
        value = items[index].get("image_path") if isinstance(items[index], dict) else None
        if not value:
            return None
        path = Path(str(value))
        return path if path.is_file() else None

    def _output_links(self, *, relative: bool = False) -> list[dict[str, str]]:
        result = self._result if isinstance(self._result, dict) else {}
        artifacts = result.get("artifacts") if isinstance(result.get("artifacts"), dict) else {}
        options = [
            ("Contact sheet", "contact_sheet", "contact-sheet.jpg", "/contact-sheet.jpg"),
            ("Download bundle (ZIP)", "output_zip", "paintings.zip", "/paintings.zip"),
            ("Inspiration board", "inspiration_board_html", "inspiration_board.html", "/inspiration_board.html"),
            ("result.json", "result_json", "result.json", "/result.json"),
            ("run.log", "run_log", "run.log", "/run.log"),
        ]
        links: list[dict[str, str]] = []
        for label, key, filename, url in options:
            value = artifacts.get(key)
            if not value or not Path(str(value)).is_file():
                continue
            links.append({"label": label, "url": filename if relative else url})
        return links

    def _card_state(self, card: dict[str, Any]) -> dict[str, Any]:
        slug = str(card["slug"])
        with self._lock:
            status_info = dict(self._statuses.get(slug, {}))
        status = str(status_info.get("status", "queued"))
        work_dir = Path(card["work_dir"])
        preview = self._preview(work_dir)
        seq = int(preview.get("seq", 0) or 0)
        state: dict[str, Any] = {
            "slot": slug,
            "provider_id": card.get("provider_id", ""),
            "provider": card.get("provider", ""),
            "title": card.get("title", ""),
            "candidate_id": card.get("candidate_id", ""),
            "source_url": card.get("source_url", ""),
            "license_text": card.get("license_text", ""),
            "status": status,
            "error": status_info.get("error"),
            "seq": seq,
            "phase_text": preview.get("phase_text", "Preparing the canvas..."),
            "stage_text": preview.get("phase_text", "Preparing the canvas..."),
            "marker": preview.get("marker") if status == "painting" else None,
            "canvas_width": preview.get("canvas_width") or card.get("canvas_width") or 1600,
            "image_url": f"/frame/{slug}?v={seq}" if seq > 0 and status == "painting" else None,
            "final_image_url": f"/final/{slug}?v=final" if status == "completed" else None,
            "reference_url": f"/reference/{slug}",
            "progress_text": self._progress(work_dir) if status in {"painting", "completed"} else "",
            "elapsed_s": status_info.get("elapsed_s"),
            "final_png_url": f"/final/{slug}" if status == "completed" else None,
        }
        if status in {"queued", "painting"} and status_info.get("elapsed_s") is None:
            state["elapsed_s"] = preview.get("elapsed_s")
        return state

    def _build_state(self) -> dict[str, Any]:
        cards = [self._card_state(card) for card in self.cards]
        statuses = [item["status"] for item in cards]
        if self._error is not None:
            overall = "stopped"
        elif statuses and all(status == "completed" for status in statuses):
            overall = "finished"
        elif any(status in {"painting", "completed", "failed"} for status in statuses):
            overall = "painting" if any(status in {"painting", "queued"} for status in statuses) else "finished"
        else:
            overall = "painting"
        completed = sum(1 for status in statuses if status == "completed")
        failed = sum(1 for status in statuses if status == "failed")
        queued = sum(1 for status in statuses if status == "queued")
        painting = sum(1 for status in statuses if status == "painting")
        summary = f"{completed} completed · {painting} painting · {queued} queued · {failed} failed"
        if self._error:
            summary = f"{self._error} · {summary}"
        return {
            "cards": cards,
            "overall_status": overall,
            "total_elapsed_s": round(time.monotonic() - self._started, 1),
            "summary_text": summary,
            "result_json_url": "/result.json",
            "output_links": self._output_links(),
            "error": self._error,
        }

    def _serve_events(self, handler: _GalleryHandler) -> None:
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

    def _card_skeleton(self, card: dict[str, Any]) -> str:
        slug = str(card["slug"])
        ideas = []
        for index, item in enumerate(card.get("inspiration_items") or []):
            if not isinstance(item, dict):
                continue
            ideas.append(
                f'<a class="idea" href="{_esc(item.get("source_url", "#"))}" target="_blank" rel="noopener">'
                f'<img src="/idea/{_esc(slug)}/{index}" alt="{_esc(item.get("title", "Source idea"))}" loading="lazy">'
                f'<span>{_esc(item.get("title", "Source idea"))}</span></a>'
            )
        ideas_html = f'<div class="ideas">{"".join(ideas)}</div>' if ideas else ""
        style_text = card.get("style") or ""
        seed_text = card.get("seed")
        meta_bits = []
        if style_text:
            meta_bits.append(f"<div><strong>Style:</strong> {_esc(style_text)}</div>")
        if seed_text is not None:
            meta_bits.append(f"<div><strong>Seed:</strong> {_esc(seed_text)}</div>")
        brief_meta = f'<div class="brief-meta">{"".join(meta_bits)}</div>' if meta_bits else ""
        prompt_text = str(card.get("prompt") or "").strip()
        prompt_html = (
            f'<details class="details"><summary>Scene brief prompt</summary><div class="prompt-text">{_esc(prompt_text)}</div></details>'
            if prompt_text
            else ""
        )
        return f"""
<article class="card job" data-slot="{_esc(slug)}">
  <div class="job-head"><div><div class="source">{_esc(card.get('provider', slug))}</div><h2 class="job-title">{_esc(card.get('title', ''))}</h2></div><span class="badge queued" data-role="badge">Queued</span></div>
  <div class="meta license" data-role="license">{_esc(card.get('license_text', ''))}</div>
  <div class="canvas-wrap"><div class="placeholder" data-role="placeholder">Waiting for a painting slot...</div><img data-role="paint" alt="Painting from {_esc(card.get('provider', slug))}" style="display:none"><div class="brushMarker" data-role="marker" aria-hidden="true"></div></div>
  <div class="stage-note" data-role="stage">Waiting for the painter.</div>
  <div class="meta">elapsed <span data-role="elapsed"></span></div>
  <details class="details"><summary>Reference and progress</summary>
    <div class="detail-grid"><img data-role="reference" src="/reference/{_esc(slug)}" alt="Reference from {_esc(card.get('provider', slug))}" loading="lazy"><pre data-role="progress">Waiting for the first paint output...</pre></div>
  </details>
  {ideas_html}
  {brief_meta}
  {prompt_html}
  <div class="meta source-line" data-role="sourceLine">{_esc(card.get('source_url', ''))}</div>
  <div class="links" data-role="links" hidden><a href="/final/{_esc(slug)}" target="_blank" rel="noopener">final.png</a><a href="/result.json" target="_blank" rel="noopener">result.json</a></div>
</article>"""

    def _live_page(self) -> str:
        cards_html = "".join(self._card_skeleton(card) for card in self.cards)
        return (
            _GALLERY_PAGE.replace("__TITLE__", _esc(self.theme))
            .replace("__RUN__", _esc(self.run_dir.name))
            .replace("__COUNT__", str(len(self.cards)))
            .replace("__CARDS__", cards_html)
            .replace("__CSS__", _GALLERY_CSS)
        )

    def _static_page(self, error: str | None) -> str:
        state = self._build_state()
        cards = {item["slot"]: item for item in state["cards"]}
        blocks: list[str] = []
        for card in self.cards:
            slug = str(card["slug"])
            current = cards.get(slug, {})
            work_dir = Path(card["work_dir"])
            rel_dir = self._relative_dir(work_dir)
            status = str(current.get("status", "queued"))
            if status == "completed" and (work_dir / "final.png").is_file():
                image = f'<img src="{_esc(rel_dir)}/final.png" alt="Final painting from {_esc(card.get("provider", slug))}">'
                stage = "Final painting is ready."
            elif (work_dir / "live.jpg").is_file():
                image = f'<img src="{_esc(rel_dir)}/live.jpg" alt="Latest painting preview from {_esc(card.get("provider", slug))}">'
                stage = _esc(current.get("stage_text", ""))
            elif (work_dir / "download" / "reference.png").is_file():
                image = f'<img src="{_esc(rel_dir)}/download/reference.png" alt="Reference from {_esc(card.get("provider", slug))}">'
                stage = "Painting did not start."
            else:
                image = '<div class="placeholder">No painting preview was produced.</div>'
                stage = _esc(current.get("error") or "No painting was produced.")
            progress_html = ""
            if (work_dir / "paint_stdout.log").is_file():
                try:
                    lines = (work_dir / "paint_stdout.log").read_text(encoding="utf-8", errors="replace").splitlines()[-24:]
                    progress_html = f'<details class="details"><summary>Progress</summary><pre>{_esc(chr(10).join(lines))}</pre></details>'
                except OSError:
                    pass
            idea_parts = []
            for item in card.get("inspiration_items") or []:
                if not isinstance(item, dict) or not item.get("image_path"):
                    continue
                rel_idea = self._relative_path(Path(str(item["image_path"])))
                idea_parts.append(
                    f'<a class="idea" href="{_esc(item.get("source_url", "#"))}" target="_blank" rel="noopener">'
                    f'<img src="{_esc(rel_idea)}" alt="{_esc(item.get("title", "Source idea"))}" loading="lazy">'
                    f'<span>{_esc(item.get("title", "Source idea"))}</span></a>'
                )
            ideas_html = f'<div class="ideas">{"".join(idea_parts)}</div>' if idea_parts else ""
            meta_bits = []
            if card.get("style"):
                meta_bits.append(f"<div><strong>Style:</strong> {_esc(card['style'])}</div>")
            if card.get("seed") is not None:
                meta_bits.append(f"<div><strong>Seed:</strong> {_esc(card['seed'])}</div>")
            brief_meta = f'<div class="brief-meta">{"".join(meta_bits)}</div>' if meta_bits else ""
            prompt_html = (
                f'<details class="details"><summary>Scene brief prompt</summary><div class="prompt-text">{_esc(card.get("prompt"))}</div></details>'
                if card.get("prompt")
                else ""
            )
            links = [f'<a href="{_esc(rel_dir)}/run.log">run.log</a>']
            if (work_dir / "result.json").is_file():
                links.append(f'<a href="{_esc(rel_dir)}/result.json">result.json</a>')
            if status == "completed":
                links.insert(0, f'<a href="{_esc(rel_dir)}/final.png">final.png</a>')
                if (work_dir / "hydrogen" / "oil.ora").is_file():
                    links.insert(1, f'<a href="{_esc(rel_dir)}/hydrogen/oil.ora">oil.ora</a>')
            badge = "Completed" if status == "completed" else ("Failed" if status == "failed" else "Not finished")
            blocks.append(
                f"""
<article class="card job">
  <div class="job-head"><div><div class="source">{_esc(card.get('provider', slug))}</div><h2 class="job-title">{_esc(card.get('title', ''))}</h2></div><span class="badge {_esc(status)}">{badge}</span></div>
  <div class="meta license">{_esc(card.get('license_text', ''))}</div>
  <div class="canvas-wrap">{image}</div>
  <div class="stage-note" style="color:{'#ffb29d' if status == 'failed' else 'var(--accent)'}">{stage}</div>
  {progress_html}
  {ideas_html}
  {brief_meta}
  {prompt_html}
  <div class="meta source-line">{_esc(card.get('source_url', ''))}</div>
  <div class="links">{''.join(links)}</div>
</article>"""
            )
        overall_text = "Completed" if error is None else "Stopped"
        if error:
            summary = f"Run stopped: {_esc(error)}"
        else:
            summary = _esc(state.get("summary_text", ""))
        output_links = self._output_links(relative=True)
        output_html = (
            '<div class="links">'
            + "".join(f'<a href="{_esc(item["url"])}">{_esc(item["label"])}</a>' for item in output_links)
            + "</div>"
            if output_links
            else ""
        )
        return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_esc(self.theme)} - parallel painting snapshot</title><style>{_GALLERY_CSS}</style></head>
<body><main>
  <header><div><h1>{_esc(self.theme)}</h1><div class="meta">run: {_esc(self.run_dir.name)} · {len(self.cards)} concepts</div></div><div><span class="status">{overall_text}</span></div></header>
  <div class="gallery">{''.join(blocks)}</div>
  <section class="summary-card"><h2>Parallel run</h2><div class="meta">{summary}</div><div class="links"><a href="result.json">result.json</a><a href="run.log">run.log</a></div></section>
  <section class="summary-card downloads"><h2>Outputs</h2>{output_html}</section>
</main></body></html>
"""

    def _relative_dir(self, work_dir: Path) -> str:
        try:
            return work_dir.resolve().relative_to(self.run_dir.resolve()).as_posix()
        except ValueError:
            return work_dir.as_posix()

    def _relative_path(self, path: Path) -> str:
        try:
            return path.resolve().relative_to(self.run_dir.resolve()).as_posix()
        except ValueError:
            return path.as_posix()

    def finish(self, *, result: dict[str, Any] | None = None, error: str | None = None) -> None:
        if self._finished:
            return
        self._result = result
        self._error = error
        self._finished = True
        try:
            self.html_path.write_text(self._static_page(error), encoding="utf-8", newline="\n")
        except OSError:
            pass
        self._finished_event.set()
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
            "gallery_viewer_finished",
            f"url={self.url} html={self.html_path} ok={error is None}",
            url=self.url,
            html_path=str(self.html_path),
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
