import json

import httpx
from PIL import Image

from painter_pipeline.gallery_viewer import GalleryPaintingView
from painter_pipeline.runlog import RunLogger


def _read_first_event(base_url):
    with httpx.stream("GET", base_url + "events", timeout=5.0) as response:
        for line in response.iter_lines():
            if line.startswith("data: "):
                return json.loads(line[6:])
    raise AssertionError("gallery SSE stream closed without an event")


def _card(tmp_path, slug, label):
    work = tmp_path / "sources" / slug
    (work / "preview").mkdir(parents=True)
    (work / "download").mkdir()
    (work / "preview" / "state.json").write_text(
        json.dumps(
            {
                "seq": 12,
                "phase_text": "Pass 3/6 - brush 12px - round 1/3",
                "canvas_width": 1600,
                "canvas_height": 1067,
                "elapsed_s": 42.0,
                "pass_index": 2,
                "pass_total": 6,
                "round": 1,
                "round_total": 3,
                "marker": {
                    "points": [[0.1, 0.2], [0.4, 0.5]],
                    "size_px": 24,
                    "color": [220, 130, 80],
                    "opacity": 0.8,
                },
            }
        ),
        encoding="utf-8",
    )
    (work / "paint_stdout.log").write_text("first line\nsecond line\n", encoding="utf-8")
    (work / "live.jpg").write_bytes(b"live preview bytes")
    Image.new("RGB", (16, 12), (80, 90, 100)).save(work / "download" / "reference.png")
    return {
        "slug": slug,
        "provider_id": slug,
        "provider": label,
        "title": f"{label} lighthouse",
        "candidate_id": f"{slug}-c001",
        "source_url": f"https://example.test/{slug}",
        "license_text": "CC0 · An Artist",
        "work_dir": str(work),
        "reference_path": str(work / "download" / "reference.png"),
    }


def test_gallery_state_and_page_update_cards_without_meta_refresh(tmp_path):
    cards = [_card(tmp_path, "openverse", "Openverse"), _card(tmp_path, "met", "The Met")]
    view = GalleryPaintingView(
        tmp_path,
        "lighthouse",
        cards,
        RunLogger(tmp_path, echo=False),
        open_browser=False,
        linger_s=0,
    )
    view.set_worker_status("openverse", "painting", elapsed_s=0)
    state = view._build_state()
    first = state["cards"][0]
    second = state["cards"][1]
    assert first["status"] == "painting"
    assert first["image_url"] == "/frame/openverse?v=12"
    assert first["marker"]["points"][0] == [0.1, 0.2]
    assert first["friendly_stage"] == "Painting the piece"
    assert first["friendly_detail"] == "Building the scene"
    assert first["progress_pct"] == 22.2
    assert first["progress_text"].startswith("first line")
    assert first["license_text"] == "CC0 · An Artist"
    assert second["status"] == "queued"
    assert second["image_url"] is None
    assert second["marker"] is None
    assert state["overall_status"] == "painting"
    assert "1 queued" in state["summary_text"]

    page = view._live_page()
    assert "new EventSource('/events')" in page
    assert 'data-slot="openverse"' in page
    assert "Nocturne" in page
    assert "Live gallery" in page
    assert "NOCTURNE · LIVE GALLERY" in page
    assert 'data-role="bar"' in page
    assert "reference and progress" not in page.lower()
    assert 'http-equiv="refresh"' not in page.lower()
    assert "location.reload" not in page

    view.set_worker_status("openverse", "completed", elapsed_s=326.0)
    view.set_worker_status("met", "failed", error="painter stopped", elapsed_s=12.0)
    state = view._build_state()
    assert state["cards"][0]["status"] == "completed"
    assert state["cards"][0]["final_image_url"].startswith("/final/openverse?v=")
    assert state["cards"][1]["error"] == "painter stopped"
    assert state["overall_status"] == "finished"
    assert "1 completed" in state["summary_text"]
    assert "1 failed" in state["summary_text"]


def test_gallery_finish_writes_static_snapshot_using_relative_files(tmp_path):
    cards = [_card(tmp_path, "artic", "Art Institute of Chicago")]
    work = tmp_path / "sources" / "artic"
    Image.new("RGB", (20, 14), (180, 120, 80)).save(work / "final.png")
    view = GalleryPaintingView(
        tmp_path,
        "lighthouse",
        cards,
        RunLogger(tmp_path, echo=False),
        open_browser=False,
        linger_s=0,
    )
    view.set_worker_status("artic", "completed", elapsed_s=100.0)
    view.finish(result={"status": "completed"})
    page = (tmp_path / "live.html").read_text(encoding="utf-8")
    assert "NOCTURNE · LIVE GALLERY" in page
    assert "Ready to view" in page
    assert "sources/artic/final.png" in page
    assert "sources/artic/hydrogen/oil.ora" not in page
    assert "sources/artic/run.log" not in page
    assert "EventSource" not in page
    assert "Completed" not in page


def test_gallery_queued_cards_appear_before_workers_start(tmp_path):
    cards = [_card(tmp_path, "cleveland", "Cleveland Museum of Art")]
    view = GalleryPaintingView(
        tmp_path,
        "lighthouse",
        cards,
        RunLogger(tmp_path, echo=False),
        open_browser=False,
        linger_s=0,
    )
    state = view._build_state()
    assert state["cards"][0]["status"] == "queued"
    assert state["cards"][0]["image_url"] is None
    assert state["cards"][0]["title"] == "Cleveland Museum of Art lighthouse"


def test_gallery_serves_combined_page_sse_and_per_card_files(tmp_path):
    cards = [_card(tmp_path, "openverse", "Openverse"), _card(tmp_path, "met", "The Met")]
    view = GalleryPaintingView(
        tmp_path,
        "lighthouse",
        cards,
        RunLogger(tmp_path, echo=False),
        open_browser=False,
        refresh_s=0.05,
        linger_s=0.1,
    )
    view.start()
    try:
        base = view.url
        page = httpx.get(base, timeout=5.0)
        assert page.status_code == 200
        assert "new EventSource('/events')" in page.text
        assert 'data-slot="openverse"' in page.text and 'data-slot="met"' in page.text
        assert 'http-equiv="refresh"' not in page.text.lower()
        frame = httpx.get(base + "frame/openverse", timeout=5.0)
        assert frame.status_code == 200 and frame.headers["content-type"].startswith("image/jpeg")
        assert frame.content == b"live preview bytes"
        assert httpx.get(base + "reference/met", timeout=5.0).status_code == 200
        view.set_worker_status("openverse", "painting", elapsed_s=0)
        first = _read_first_event(base)
        card = next(item for item in first["cards"] if item["slot"] == "openverse")
        assert card["status"] == "painting"
        assert card["image_url"] == "/frame/openverse?v=12"
        assert card["marker"]["points"][0] == [0.1, 0.2]
        met = next(item for item in first["cards"] if item["slot"] == "met")
        assert met["status"] == "queued"
        assert first["summary_text"].startswith("0 completed")
    finally:
        view.finish(error="test cleanup")
    assert view._closed and not view._server_thread.is_alive()
    assert "Stopped" in (tmp_path / "live.html").read_text(encoding="utf-8")


def test_gallery_hides_technical_metadata_and_keeps_clean_static_snapshot(tmp_path):
    cards = [_card(tmp_path, "concept_1", "Concept 1")]
    idea_path = tmp_path / "sources" / "met" / "thumbs" / "met-c001.jpg"
    idea_path.parent.mkdir(parents=True)
    Image.new("RGB", (80, 60), (130, 110, 90)).save(idea_path)
    cards[0].update(
        {
            "style": "moody",
            "seed": 4242,
            "prompt": "An original quiet harbor at blue hour with warm lantern reflections.",
            "inspiration_items": [
                {
                    "title": "Reference idea",
                    "source_url": "https://example.test/source",
                    "image_path": str(idea_path),
                }
            ],
        }
    )
    for name in ("contact-sheet.jpg", "paintings.zip", "inspiration_board.html"):
        (tmp_path / name).write_bytes(b"artifact")
    view = GalleryPaintingView(
        tmp_path,
        "moody harbor",
        cards,
        RunLogger(tmp_path, echo=False),
        open_browser=False,
        linger_s=0,
    )
    live = view._live_page()
    assert "/idea/concept_1/0" not in live
    assert "Scene brief prompt" not in live
    assert "An original quiet harbor" not in live
    assert "Nocturne" in live and "Live gallery" in live
    view.set_worker_status("concept_1", "completed", elapsed_s=12.0)
    result = {
        "artifacts": {
            "result_json": str(tmp_path / "result.json"),
            "run_log": str(tmp_path / "run.log"),
            "contact_sheet": str(tmp_path / "contact-sheet.jpg"),
            "output_zip": str(tmp_path / "paintings.zip"),
            "inspiration_board_html": str(tmp_path / "inspiration_board.html"),
        }
    }
    (tmp_path / "result.json").write_text("{}", encoding="utf-8")
    (tmp_path / "run.log").write_text("run\n", encoding="utf-8")
    view.finish(result=result)
    static = (tmp_path / "live.html").read_text(encoding="utf-8")
    assert "moody" in static
    assert "Seed" not in static
    assert "sources/met/thumbs/met-c001.jpg" not in static
    assert "contact-sheet.jpg" not in static
    assert "inspiration_board.html" not in static
