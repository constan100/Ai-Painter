import os
from pathlib import Path

import pytest

from painter_pipeline.atomic_io import atomic_write_bytes


def test_atomic_write_retries_transient_permission_denied(tmp_path, monkeypatch):
    target = tmp_path / "preview" / "state.json"
    original_replace = os.replace
    calls = []

    def flaky_replace(source, destination):
        calls.append((str(source), str(destination)))
        if len(calls) < 4:
            raise PermissionError(13, "simulated Windows sharing violation")
        return original_replace(source, destination)

    monkeypatch.setattr("painter_pipeline.atomic_io.os.replace", flaky_replace)
    atomic_write_bytes(target, b'{"seq": 12}\n', attempts=8, base_delay_s=0, max_delay_s=0)
    assert target.read_bytes() == b'{"seq": 12}\n'
    assert len(calls) == 4
    assert not target.with_name("state.json.tmp").exists()


def test_atomic_write_fails_after_retry_budget(tmp_path, monkeypatch):
    target = tmp_path / "state.json"

    def always_denied(source, destination):
        raise PermissionError(13, "still held open")

    monkeypatch.setattr("painter_pipeline.atomic_io.os.replace", always_denied)
    with pytest.raises(PermissionError, match="failed after 3 attempts"):
        atomic_write_bytes(target, b"data", attempts=3, base_delay_s=0, max_delay_s=0)
    assert not target.exists()


def test_atomic_write_does_not_retry_unrelated_errors(tmp_path, monkeypatch):
    target = tmp_path / "state.json"
    calls = []

    def wrong_error(source, destination):
        calls.append(1)
        raise OSError(28, "no space left")

    monkeypatch.setattr("painter_pipeline.atomic_io.os.replace", wrong_error)
    with pytest.raises(OSError, match="no space left"):
        atomic_write_bytes(target, b"data", attempts=5, base_delay_s=0, max_delay_s=0)
    assert len(calls) == 1

