import json
from pathlib import Path
from types import SimpleNamespace

from PIL import Image

import painter_pipeline.studio as studio_module
from painter_pipeline.config import load_settings
from painter_pipeline.studio import StudioError, StudioManager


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
            "parallel": 2,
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
        ("--parallel", "2"),
        ("--sources", "met,nasa"),
    ):
        assert command[command.index(flag) + 1] == value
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
