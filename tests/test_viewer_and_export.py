import base64
import json
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
from PIL import Image

from painter_pipeline.exporting import finalize_png_export
from painter_pipeline.runlog import RunLogger
from painter_pipeline.viewer import LivePaintingView


def save_png(path: Path, color, size=(64, 48)):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color).save(path, format="PNG")


def make_run_dir(tmp_path: Path) -> Path:
    run_dir = tmp_path / "run"
    (run_dir / "download").mkdir(parents=True)
    (run_dir / "hydrogen").mkdir()
    save_png(run_dir / "download" / "reference.png", (30, 80, 120))
    return run_dir


def wait_until(predicate, timeout=4.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return bool(predicate())


def write_preview(run_dir: Path, seq: int, *, marker=None, text="70 0 100 True 20.5\n"):
    preview = run_dir / "preview"
    preview.mkdir(exist_ok=True)
    Image.new("RGB", (64, 48), (95 + seq, 50, 35)).save(run_dir / "live.jpg", format="JPEG")
    state = {
        "schema": "painter_live_preview_v1",
        "seq": seq,
        "phase": "drawing",
        "phase_text": f"Pass 1/6 - round {seq}",
        "pass_index": 1,
        "pass_total": 6,
        "round": seq,
        "round_total": 3,
        "diameter": 70.0,
        "stroke_total": 100,
        "canvas_width": 1600,
        "canvas_height": 1200,
        "marker": marker,
    }
    (preview / "state.json").write_text(json.dumps(state), encoding="utf-8")
    (run_dir / "paint_stdout.log").write_text(text, encoding="utf-8")


def read_first_event(base_url: str) -> dict:
    with httpx.stream("GET", base_url + "events", timeout=5.0) as response:
        for line in response.iter_lines():
            if line.startswith("data: "):
                return json.loads(line[6:])
    raise AssertionError("SSE stream closed without an event")


def read_until_final(base_url: str) -> dict:
    with httpx.stream("GET", base_url + "events", timeout=8.0) as response:
        for line in response.iter_lines():
            if line.startswith("data: "):
                state = json.loads(line[6:])
                if state.get("status") in {"completed", "failed"}:
                    return state
    raise AssertionError("SSE stream closed before a final state")


def test_live_viewer_streams_partial_updates_and_brush_marker(tmp_path):
    run_dir = make_run_dir(tmp_path)
    (run_dir / "selection.json").write_text(
        json.dumps({"chosen_url": "https://example.test/photo", "license": {"license_name": "CC0"}}),
        encoding="utf-8",
    )
    marker = {"points": [[0.2, 0.3], [0.4, 0.5], [0.6, 0.4]], "color": [90, 120, 150], "size_px": 15, "opacity": 0.9}
    write_preview(run_dir, 1, marker=marker)
    logger = RunLogger(run_dir, echo=False)
    viewer = LivePaintingView(run_dir, "Streaming test", logger, open_browser=False, refresh_s=0.05, linger_s=0.1)
    viewer.start()
    try:
        base = viewer.url
        page = httpx.get(base, timeout=5.0)
        assert page.status_code == 200
        assert "new EventSource('/events')" in page.text
        assert 'http-equiv="refresh"' not in page.text
        assert "id=\"brushMarker\"" in page.text
        frame = httpx.get(base + "frame", timeout=5.0)
        assert frame.status_code == 200 and frame.headers["content-type"].startswith("image/jpeg")
        assert frame.content
        assert httpx.get(base + "reference", timeout=5.0).status_code == 200

        first = read_first_event(base)
        assert first["status"] == "painting"
        assert first["seq"] == 1
        assert first["image_url"] == "/frame?v=1"
        assert first["marker"]["points"][1] == [0.4, 0.5]
        assert "70 0 100 True 20.5" in first["progress_text"]
        assert first["chosen_url"] == "https://example.test/photo"

        marker2 = {"points": [[0.7, 0.2], [0.8, 0.4]], "color": [20, 140, 100], "size_px": 9, "opacity": 0.8}
        write_preview(run_dir, 2, marker=marker2, text="70 0 100 True 20.5\n34 0 250 True 17.0\n")
        second = read_first_event(base)
        assert second["seq"] == 2 and second["image_url"] == "/frame?v=2"
        assert second["marker"]["points"][0] == [0.7, 0.2]
        assert "34 0 250 True 17.0" in second["progress_text"]

        final_png = run_dir / "final.png"
        save_png(final_png, (210, 170, 80), size=(80, 60))
        fake_result = {
            "artifacts": {
                "final_png": str(final_png),
                "painted_ora": str(run_dir / "hydrogen" / "oil.ora"),
                "run_log": str(run_dir / "run.log"),
            },
            "chosen": {"rationale": "Clear focal subject with strong light and simple shapes."},
        }
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(read_until_final, base)
            assert wait_until(lambda: viewer._active_sse > 0)
            viewer.finish(result=fake_result)
            final_state = future.result(timeout=6)
        assert final_state["status"] == "completed"
        assert final_state["final_image"].startswith("data:image/png;base64,")
        assert base64.b64decode(final_state["final_image"].split(",", 1)[1]).startswith(b"\x89PNG")
        assert final_state["final_png"].endswith("final.png")
        assert viewer.live_png_path.read_bytes() == final_png.read_bytes()
        assert viewer.live_jpg_path.is_file()
        final_html = viewer.html_path.read_text(encoding="utf-8")
        assert 'http-equiv="refresh"' not in final_html
        assert "Completed" in final_html and "final.png" in final_html
        assert "Clear focal subject" in final_html
        assert viewer._closed and not viewer._server_thread.is_alive()
    finally:
        viewer.finish(error="test cleanup")


def test_live_viewer_requests_default_browser_when_enabled(tmp_path, monkeypatch):
    run_dir = make_run_dir(tmp_path)
    calls = []
    monkeypatch.setattr(
        "painter_pipeline.viewer.webbrowser.open",
        lambda url, new=0: calls.append((url, new)) or True,
    )
    viewer = LivePaintingView(run_dir, "Browser test", RunLogger(run_dir, echo=False), open_browser=True, refresh_s=0.5)
    viewer.start()
    time.sleep(0.1)
    viewer.finish(error="done")
    assert calls
    assert calls[0][0].startswith("http://127.0.0.1:") and calls[0][0].endswith("/")
    assert calls[0][1] == 2
    assert viewer.url == calls[0][0]
    assert "done" in viewer.html_path.read_text(encoding="utf-8")


def test_finalize_png_export_copies_a_real_png_and_reports_project(tmp_path):
    run_dir = tmp_path / "run"
    out_dir = run_dir / "hydrogen"
    save_png(out_dir / "oil.png", (10, 20, 30), size=(80, 60))
    (out_dir / "oil.ora").write_bytes(b"placeholder project")
    logger = RunLogger(run_dir, echo=False)
    result = finalize_png_export(run_dir, {"output_dir": str(out_dir)}, logger)
    assert (run_dir / "final.png").is_file()
    assert result["source_format"] == "PNG"
    assert result["method"] == "copied_png"
    assert result["converted"] is False
    assert (result["width"], result["height"]) == (80, 60)
    with Image.open(run_dir / "final.png") as image:
        assert image.format == "PNG"


def test_finalize_png_export_converts_a_non_png_engine_output(tmp_path):
    run_dir = tmp_path / "run"
    out_dir = run_dir / "hydrogen"
    out_dir.mkdir(parents=True)
    Image.new("RGB", (72, 40), (120, 90, 50)).save(out_dir / "oil.png", format="JPEG")
    logger = RunLogger(run_dir, echo=False)
    result = finalize_png_export(run_dir, {"output_dir": str(out_dir)}, logger)
    assert result["source_format"] == "JPEG"
    assert result["method"] == "converted_to_png"
    assert result["converted"] is True
    with Image.open(run_dir / "final.png") as image:
        assert image.format == "PNG"
        assert image.size == (72, 40)


def test_finalize_png_export_extracts_png_from_ora_when_no_raster_exists(tmp_path):
    run_dir = tmp_path / "run"
    out_dir = run_dir / "hydrogen"
    out_dir.mkdir(parents=True)
    merged = run_dir / "merged.png"
    save_png(merged, (200, 60, 95), size=(96, 64))
    with zipfile.ZipFile(out_dir / "oil.ora", "w") as archive:
        archive.writestr("mimetype", "image/openraster")
        archive.write(merged, "mergedimage.png")
    logger = RunLogger(run_dir, echo=False)
    result = finalize_png_export(run_dir, {"output_dir": str(out_dir)}, logger)
    assert result["source_format"] == "OpenRaster"
    assert result["method"] == "extracted_ora_mergedimage_png"
    assert result["converted"] is False
    assert (result["width"], result["height"]) == (96, 64)
    with Image.open(run_dir / "final.png") as image:
        assert image.format == "PNG"
