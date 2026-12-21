from __future__ import annotations

import json

import pytest

import painter_pipeline.image_generation as imagegen
import painter_pipeline.preflight as preflight
import painter_pipeline.studio as studio_module
from painter_pipeline.config import load_settings
from painter_pipeline.image_generation import (
    LMStudioLease,
    lease_state_path,
    restore_orphaned_lease,
)
from painter_pipeline.runlog import RunLogger
from painter_pipeline.studio import StudioError, StudioManager


class _FakeLms:
    """Stands in for the `lms` CLI: tracks loaded models."""

    def __init__(self, loaded):
        self.loaded = list(loaded)
        self.calls = []

    def json(self, exe, *args):
        self.calls.append(args)
        return list(self.loaded)

    def run(self, command, **kwargs):
        self.calls.append(tuple(command[1:]))
        verb = command[1]
        if verb == "unload":
            self.loaded = [m for m in self.loaded if m["identifier"] != command[2]]
        elif verb == "load":
            ident = command[command.index("--identifier") + 1]
            self.loaded.append({"identifier": ident, "modelKey": command[2]})

        class Done:
            returncode = 0
            stdout = ""
            stderr = ""

        return Done()


@pytest.fixture
def lms(monkeypatch, tmp_path):
    fake = _FakeLms([{"identifier": "gemma", "modelKey": "gemma-key", "contextLength": 4096}])
    monkeypatch.setattr(imagegen, "_lms_executable", lambda settings: "lms")
    monkeypatch.setattr(imagegen, "_lms_json", fake.json)
    monkeypatch.setattr(imagegen.subprocess, "run", fake.run)
    monkeypatch.setattr(imagegen.time, "sleep", lambda s: None)
    return fake


def _settings(tmp_path):
    return load_settings(workspace=tmp_path)


def test_lease_writes_state_and_clears_it_after_restore(tmp_path, lms):
    settings = _settings(tmp_path)
    logger = RunLogger(tmp_path / "run", echo=False)
    lease = LMStudioLease(settings, logger)
    lease.release()
    state = json.loads(lease_state_path(settings).read_text(encoding="utf-8"))
    assert state["models"][0]["identifier"] == "gemma"
    assert lms.loaded == []
    lease.restore()
    assert not lease_state_path(settings).exists()
    assert [m["identifier"] for m in lms.loaded] == ["gemma"]


def test_killed_run_is_recovered_from_state_file(tmp_path, lms):
    settings = _settings(tmp_path)
    logger = RunLogger(tmp_path / "run", echo=False)
    LMStudioLease(settings, logger).release()  # process "killed" here: restore() never runs
    assert lms.loaded == []
    assert restore_orphaned_lease(settings, logger) is True
    assert [m["identifier"] for m in lms.loaded] == ["gemma"]
    assert not lease_state_path(settings).exists()


def test_recovery_skips_models_already_reloaded_by_hand(tmp_path, lms):
    settings = _settings(tmp_path)
    logger = RunLogger(tmp_path / "run", echo=False)
    LMStudioLease(settings, logger).release()
    lms.loaded.append({"identifier": "gemma", "modelKey": "gemma-key"})  # user reloaded it
    lms.calls.clear()
    restore_orphaned_lease(settings, logger)
    assert not any(call and call[0] == "load" for call in lms.calls)
    assert not lease_state_path(settings).exists()


def test_recovery_without_state_file_is_a_noop(tmp_path, lms):
    settings = _settings(tmp_path)
    assert restore_orphaned_lease(settings, RunLogger(tmp_path / "run", echo=False)) is False


def test_preflight_reports_each_missing_dependency(tmp_path, monkeypatch):
    settings = _settings(tmp_path)

    def boom(*a, **k):
        raise OSError("down")

    monkeypatch.setattr(preflight.httpx, "get", boom)
    monkeypatch.setattr(preflight.shutil, "which", lambda name: None)
    issues = preflight.run_preflight(settings, oil_painting=True)
    components = {i.component for i in issues}
    assert "Local LLM" in components
    assert "Docker" in components
    # Docker is only required when oil painting is on.
    off = {i.component for i in preflight.run_preflight(settings, oil_painting=False)}
    assert "Docker" not in off


def test_start_run_is_blocked_by_preflight(tmp_path, monkeypatch):
    settings = _settings(tmp_path)
    monkeypatch.setattr(
        studio_module,
        "run_preflight",
        lambda *a, **k: [preflight.PreflightIssue("Local LLM", "cannot reach it.", "Start LM Studio.")],
    )
    manager = StudioManager(settings)
    with pytest.raises(StudioError, match="Local LLM"):
        manager.start_run({"subject": "a harbor"})
