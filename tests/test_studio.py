import json
import threading
from pathlib import Path
from types import SimpleNamespace

import httpx
from PIL import Image

import painter_pipeline.studio as studio_module
from painter_pipeline.config import load_settings
from painter_pipeline.studio import StudioError, StudioManager, _StudioHandler
from painter_pipeline.viewer import _QuietThreadingHTTPServer


class FakeProcess:
    def __init__(self):
        self.pid = 43210
        self.poll_value = None
        self.allow_end = False

    def poll(self):
        if self.poll_value is not None:
            return self.poll_value
        return -15 if self.allow_end else None


def _manager(tmp_path, monkeypatch):
    settings = load_settings(workspace=tmp_path)
    created = []

    def fake_popen(command, **kwargs):
        proc = FakeProcess()
        created.append({"command": command, "kwargs": kwargs, "process": proc})
        return proc

    monkeypatch.setattr(studio_module.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(studio_module, "run_preflight", lambda *a, **k: [])
    manager = StudioManager(settings)
    return manager, created


def test_studio_starts_run_with_all_form_controls_and_tracks_log(tmp_path, monkeypatch):
    manager, created = _manager(tmp_path, monkeypatch)
    job = manager.start_run(
        {
            "subject": "a lantern-lit harbor",
            "sources": ["met", "nasa"],
            "style": "moody",
            "aspect": "portrait",
            "concepts": 3,
            "resolution": 1024,
        }
    )
    assert job["status"] == "running"
    assert created
    command = created[0]["command"]
    assert command[1:4] == ["-m", "painter_pipeline.cli", "a lantern-lit harbor"]
    for flag, value in (
        ("--style", "moody"),
        ("--aspect", "portrait"),
        ("--concepts", "3"),
        ("--resolution", "1024"),
        ("--parallel", "3"),
        ("--sources", "met,nasa"),
    ):
        assert command[command.index(flag) + 1] == value
    assert "--no-oil-painting" in command
    assert job["oil_painting"] is False
    assert job["parallel"] == 3
    assert "--no-browser" in command
    log_path = Path(manager.jobs[0]["log_path"])
    log_path.write_text(
        "[run_started] run_id=20990101-000000-test flow=shared_board\n"
        "[gallery_viewer_started] url=http://127.0.0.1:5555/ mode=gallery_sse\n",
        encoding="utf-8",
    )
    state = manager.snapshot()
    assert state["active"] is not None
    assert state["active"]["run_id"] == "20990101-000000-test"
    assert state["active"]["gallery_url"] == "http://127.0.0.1:5555/"
    assert "run_id=20990101-000000-test" in state["active"]["log_tail"]
    started_id = job["id"]
    created[0]["process"].poll_value = 0
    state = manager.snapshot()
    assert state["active"] is None
    finished = next(item for item in state["jobs"] if item["id"] == started_id)
    assert finished["status"] == "completed"
    assert finished["exit_code"] == 0


def test_studio_oil_painting_toggle_and_parallel_follows_concepts(tmp_path, monkeypatch):
    manager, created = _manager(tmp_path, monkeypatch)
    defaults = manager.snapshot()["defaults"]
    assert defaults["oil_painting"] is False
    job = manager.start_run(
        {
            "subject": "a candlelit studio",
            "sources": ["met"],
            "concepts": 2,
            "resolution": 1024,
            "oil_painting": True,
        }
    )
    command = created[0]["command"]
    assert "--oil-painting" in command
    assert command[command.index("--parallel") + 1] == "2"
    assert job["oil_painting"] is True
    assert job["parallel"] == 2
    assert manager.snapshot()["active"]["oil_painting"] is True


def test_studio_rejects_second_job_until_first_finishes(tmp_path, monkeypatch):
    manager, created = _manager(tmp_path, monkeypatch)
    manager.start_run({"subject": "first"})
    try:
        manager.start_run({"subject": "second"})
    except StudioError as exc:
        assert "already running" in str(exc)
    else:
        raise AssertionError("second job should be rejected")
    created[0]["process"].poll_value = 0
    manager.start_run({"subject": "second"})
    assert len(created) == 2


def test_studio_stop_marks_process_tree_job_stopped(tmp_path, monkeypatch):
    manager, created = _manager(tmp_path, monkeypatch)
    job = manager.start_run({"subject": "stop me"})
    proc = created[0]["process"]
    monkeypatch.setattr(manager, "_kill_docker_containers", lambda run_dir: None)

    def fake_run(command, **kwargs):
        proc.allow_end = True
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(studio_module.subprocess, "run", fake_run)
    result = manager.stop_active()
    assert result["status"] == "stopped"
    assert "Stopped from the studio" in result["error"]
    assert manager.snapshot()["active"] is None


def test_studio_reroll_job_points_to_saved_concept(tmp_path, monkeypatch):
    manager, created = _manager(tmp_path, monkeypatch)
    run_dir = manager.runs_dir / "20990101-000000-existing"
    run_dir.mkdir(parents=True)
    (run_dir / "result.json").write_text(
        json.dumps(
            {
                "subject": "existing lighthouse",
                "style": "cinematic",
                "status": "completed",
                "concepts": [
                    {
                        "concept_id": "concept_1",
                        "status": "completed",
                        "brief": {"title": "A new title"},
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    job = manager.start_reroll({"run_id": run_dir.name, "concept_id": "concept_1"})
    assert job["kind"] == "reroll" and job["status"] == "running"
    command = created[0]["command"]
    assert command[1:4] == ["-m", "painter_pipeline.reroll", str(run_dir)]
    assert command[4] == "concept_1"
    assert manager.snapshot()["active"]["run_id"] == run_dir.name


def test_studio_run_list_exposes_concepts_variants_and_links(tmp_path, monkeypatch):
    manager, _created = _manager(tmp_path, monkeypatch)
    run_dir = manager.runs_dir / "20990101-000000-board"
    concept_dir = run_dir / "concepts" / "concept_1"
    variant_dir = concept_dir / "variants" / "v2"
    concept_dir.mkdir(parents=True)
    variant_dir.mkdir(parents=True)
    Image.new("RGB", (32, 24), (120, 90, 60)).save(concept_dir / "final.png")
    Image.new("RGB", (32, 24), (60, 90, 120)).save(variant_dir / "final.png")
    for name in ("live.html", "contact-sheet.jpg", "paintings.zip", "inspiration_board.html"):
        (run_dir / name).write_bytes(b"x")
    (run_dir / "result.json").write_text(
        json.dumps(
            {
                "subject": "shared harbor",
                "style": "moody",
                "status": "completed",
                "updated_at": "2026-12-21T00:00:00Z",
                "concepts": [
                    {
                        "concept_id": "concept_1",
                        "status": "completed",
                        "brief": {"title": "Harbor in Blue"},
                        "chosen_generated": {"seed": 123},
                        "variants": [
                            {
                                "variant_id": "concept_1_v2",
                                "status": "completed",
                                "title": "Harbor in Blue",
                                "seed": 456,
                                "relative_final_png": "concepts/concept_1/variants/v2/final.png",
                            }
                        ],
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    runs = manager.list_runs()
    run = next(item for item in runs if item["run_id"] == run_dir.name)
    assert run["subject"] == "shared harbor" and run["style"] == "moody"
    assert run["links"]["board"] == f"/files/{run_dir.name}/inspiration_board.html"
    assert run["links"]["zip"] == f"/files/{run_dir.name}/paintings.zip"
    concept = run["concepts"][0]
    assert concept["title"] == "Harbor in Blue"
    assert concept["final_url"].endswith("/concepts/concept_1/final.png")
    assert concept["variants"][0]["variant_id"] == "concept_1_v2"
    assert concept["variants"][0]["final_url"].endswith("/variants/v2/final.png")


def _make_ui_run(manager):
    run_id = "20990101-000001-ui"
    run_dir = manager.runs_dir / run_id
    concept_dir = run_dir / "concepts" / "concept_1"
    variant_dir = concept_dir / "variants" / "v2"
    (concept_dir / "generated" / "stages").mkdir(parents=True)
    (concept_dir / "download").mkdir()
    (variant_dir / "generated" / "stages").mkdir(parents=True)
    (variant_dir / "download").mkdir()
    (run_dir / "sources" / "met" / "thumbs").mkdir(parents=True)
    for path, color in (
        (concept_dir / "final.png", (120, 100, 80)),
        (concept_dir / "download" / "reference.png", (70, 110, 150)),
        (concept_dir / "generated" / "candidate_1.png", (130, 120, 90)),
        (concept_dir / "generated" / "candidate_2.png", (90, 120, 130)),
        (concept_dir / "generated" / "stages" / "candidate_1-hires.png", (100, 130, 100)),
        (variant_dir / "final.png", (140, 100, 90)),
        (variant_dir / "download" / "reference.png", (80, 120, 160)),
        (variant_dir / "generated" / "candidate_1.png", (100, 140, 110)),
        (variant_dir / "generated" / "stages" / "candidate_1-hires.png", (110, 130, 140)),
    ):
        Image.new("RGB", (32, 24), color).save(path)
    Image.new("RGB", (32, 24), (90, 90, 90)).save(run_dir / "sources" / "met" / "thumbs" / "met-c001.jpg")
    for name in ("live.html", "contact-sheet.jpg", "paintings.zip", "inspiration_board.html", "run.log"):
        (run_dir / name).write_bytes(b"artifact")
    result = {
        "subject": "UI Harbor",
        "style": "moody",
        "status": "completed",
        "started_at": "2026-12-21T01:00:00Z",
        "completed_at": "2026-12-21T01:02:00Z",
        "imagegen_requested": {
            "backend": "sd_cpp",
            "model": "C:/models/sdxl-base.gguf",
            "device": "cuda",
            "steps": 24,
            "guidance": 6.5,
            "hires": True,
            "hires_max_side": 1600,
        },
        "summary": {
            "requested_sources": 1,
            "board_references": 1,
            "concepts_planned": 1,
            "completed_paintings": 1,
            "generated_candidates": 2,
            "max_side": 640,
            "parallel_workers": 1,
            "imagegen_device": "cuda",
        },
        "concepts": [
            {
                "concept_id": "concept_1",
                "status": "completed",
                "brief": {
                    "title": "The UI Harbor",
                    "style": "moody",
                    "image_prompt": "A quiet harbor with crisp detail.",
                    "negative_prompt": "text, watermark",
                },
                "source_providers": ["The Met"],
                "chosen_generated": {
                    "id": "generated_2",
                    "seed": 222,
                    "similarity": {"hamming_distance": 25, "threshold": 10},
                },
                "generated_selection": {"reason": "Strong depth and clean shapes."},
                "generated_candidates": [
                    {"id": "generated_1", "path": str(concept_dir / "generated" / "candidate_1.png"), "seed": 111, "similarity": {"hamming_distance": 31}},
                    {"id": "generated_2", "path": str(concept_dir / "generated" / "candidate_2.png"), "seed": 222, "similarity": {"hamming_distance": 25}},
                ],
                "painting_reference_path": str(concept_dir / "download" / "reference.png"),
                "inspiration_items": [
                    {
                        "title": "Harbor study",
                        "provider": "met",
                        "source_url": "https://example.test/harbor",
                        "image_path": str(run_dir / "sources" / "met" / "thumbs" / "met-c001.jpg"),
                    }
                ],
                "variants": [
                    {
                        "variant_id": "concept_1_v2",
                        "status": "completed",
                        "title": "The UI Harbor",
                        "seed": 333,
                        "similarity": {"hamming_distance": 28},
                        "rationale": "A fresh seed with stronger contrast.",
                        "relative_final_png": "concepts/concept_1/variants/v2/final.png",
                        "final_png": str(variant_dir / "final.png"),
                        "reference_png": str(variant_dir / "download" / "reference.png"),
                    }
                ],
            }
        ],
    }
    (run_dir / "result.json").write_text(json.dumps(result), encoding="utf-8")
    return run_id, run_dir, concept_dir, variant_dir


def test_studio_detail_collects_all_generation_artifacts_and_downloads(tmp_path, monkeypatch):
    manager, _created = _manager(tmp_path, monkeypatch)
    run_id, run_dir, concept_dir, variant_dir = _make_ui_run(manager)
    detail = manager.get_run_detail(run_id)
    assert detail["subject"] == "UI Harbor"
    assert detail["generator"]["backend"] == "sd_cpp"
    assert detail["download_links"]["zip"] == f"/download/{run_id}/paintings.zip"
    concept = detail["concepts"][0]
    assert concept["final"]["download_url"] == f"/download/{run_id}/concepts/concept_1/final.png"
    assert concept["reference"]["download_url"] == f"/download/{run_id}/concepts/concept_1/download/reference.png"
    assert len(concept["candidates"]) == 2
    assert concept["candidates"][1]["selected"] is True
    assert concept["candidates"][0]["selected"] is False
    assert concept["stages"][0]["download_url"].endswith("candidate_1-hires.png")
    assert len(concept["ideas"]) == 1
    assert concept["ideas"][0]["download_url"] == f"/download/{run_id}/sources/met/thumbs/met-c001.jpg"
    assert len(concept["variants"]) == 1
    variant = concept["variants"][0]
    assert variant["final"]["download_url"] == f"/download/{run_id}/concepts/concept_1/variants/v2/final.png"
    assert len(variant["candidates"]) == 1
    assert len(variant["stages"]) == 1
    listed = manager.list_runs()[0]
    assert listed["details_url"] == f"/run/{run_id}"
    assert listed["generator"]["backend"] == "sd_cpp"
    assert listed["summary"]["board_references"] == 1


def test_studio_detail_hides_byte_identical_generated_stage(tmp_path, monkeypatch):
    manager, _created = _manager(tmp_path, monkeypatch)
    run_id, _run_dir, concept_dir, _variant_dir = _make_ui_run(manager)
    candidate = concept_dir / "generated" / "candidate_1.png"
    stage = concept_dir / "generated" / "stages" / "candidate_1-hires.png"
    stage.write_bytes(candidate.read_bytes())
    detail = manager.get_run_detail(run_id)
    concept = detail["concepts"][0]
    assert len(concept["candidates"]) == 2
    assert concept["stages"] == []


def test_studio_http_home_detail_and_png_download(tmp_path, monkeypatch):
    manager, _created = _manager(tmp_path, monkeypatch)
    run_id, _run_dir, concept_dir, _variant_dir = _make_ui_run(manager)
    artworks = manager.gallery_artworks()
    assert len(artworks) == 1
    assert artworks[0]["title"] == "The UI Harbor"
    assert artworks[0]["final_url"] == f"/files/{run_id}/concepts/concept_1/final.png"
    assert artworks[0]["details_url"] == f"/run/{run_id}#concept_1"
    server = _QuietThreadingHTTPServer(("127.0.0.1", 0), _StudioHandler)
    server.daemon_threads = True
    server.manager = manager
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        with httpx.Client(timeout=10) as client:
            home = client.get(base + "/")
            assert home.status_code == 200
            assert '<select id="style">' in home.text
            assert "Open detailed page" in home.text
            assert "The studio is quiet" in home.text
            assert "The archive" in home.text
            assert '/assets/nocturne-logo.svg' in home.text
            assert 'nocturne-favicon.svg' in home.text
            logo = client.get(base + "/assets/nocturne-logo.svg")
            assert logo.status_code == 200 and logo.headers["content-type"].startswith("image/svg+xml")
            favicon = client.get(base + "/assets/nocturne-favicon.png")
            assert favicon.status_code == 200 and favicon.headers["content-type"].startswith("image/png")
            gallery = client.get(base + "/gallery")
            assert gallery.status_code == 200
            assert "The <em>Archive.</em>" in gallery.text
            assert "UI Harbor" in gallery.text
            assert 'id="gallerySearch"' in gallery.text
            assert f"/run/{run_id}#concept_1" in gallery.text
            state = client.get(base + "/api/state").json()
            assert state["styles"][0] == state["defaults"]["style"]
            assert state["generator"]["backend"]
            detail = client.get(base + f"/run/{run_id}")
            assert detail.status_code == 200
            for needle in (
                "From board to canvas",
                "Inspiration board",
                "Generated candidates",
                "Chosen reference",
                "Take it with you",
                "Re-rolls",
                "Re-roll &amp; repaint",
                "Download final painting",
                "Download PNG",
                "nocturne-logo.svg",
                f"/download/{run_id}/concepts/concept_1/generated/candidate_2.png",
                "Strong depth and clean shapes.",
            ):
                assert needle in detail.text, needle
            download = client.get(base + f"/download/{run_id}/concepts/concept_1/final.png")
            assert download.status_code == 200
            assert download.content == (concept_dir / "final.png").read_bytes()
            assert "attachment" in download.headers.get("content-disposition", "")
            assert download.headers.get("content-type", "").startswith("image/png")
            missing = client.get(base + "/run/does-not-exist")
            assert missing.status_code == 404 and "Return to the Studio" in missing.text
    finally:
        server.shutdown()
        server.server_close()
        thread.join(3)


def test_studio_live_concepts_reads_real_paint_progress(tmp_path, monkeypatch):
    manager, _created = _manager(tmp_path, monkeypatch)
    run_dir = manager.runs_dir / "20990101-000002-live"
    concept_dir = run_dir / "concepts" / "concept_1"
    (concept_dir / "preview").mkdir(parents=True)
    (concept_dir / "download").mkdir()
    (concept_dir / "brief.json").write_text(
        json.dumps({"brief": {"title": "The Live Harbor"}}), encoding="utf-8"
    )
    Image.new("RGB", (32, 24), (70, 100, 130)).save(concept_dir / "download" / "reference.png")
    (concept_dir / "preview" / "state.json").write_text(
        json.dumps(
            {
                "seq": 42,
                "phase_text": "Pass 2/6 - brush 28px - round 1/3",
                "pass_index": 2,
                "pass_total": 6,
                "round": 1,
                "round_total": 3,
                "elapsed_s": 33.5,
            }
        ),
        encoding="utf-8",
    )
    job = {"run_id": run_dir.name, "run_dir": str(run_dir)}
    concepts = manager._job_live_concepts(job)
    assert len(concepts) == 1
    concept = concepts[0]
    assert concept["title"] == "The Live Harbor"
    assert concept["status"] == "painting"
    assert concept["has_live_frame"] is True
    assert concept["seq"] == 42
    assert abs(concept["progress_pct"] - 22.2) < 0.2
    assert concept["phase_text"].startswith("Pass 2/6")
    assert concept["preview_url"] == f"/files/{run_dir.name}/concepts/concept_1/download/reference.png"
    public = manager._public_job(job)
    assert public["live_concepts"][0]["title"] == "The Live Harbor"


def test_concepts_are_capped_at_four_in_the_studio_api(tmp_path, monkeypatch):
    from painter_pipeline.config import MAX_CONCEPTS

    assert MAX_CONCEPTS == 4
    manager, _created = _manager(tmp_path, monkeypatch)
    for bad in (0, 5, 12):
        try:
            manager.start_run({"subject": "too many", "concepts": bad})
        except StudioError as exc:
            assert "between 1 and 4" in str(exc)
        else:
            raise AssertionError(f"{bad} concepts should be refused")
    assert manager.start_run({"subject": "just right", "concepts": 4})["concept_count"] == 4
    assert manager.snapshot()["defaults"]["max_concepts"] == 4
