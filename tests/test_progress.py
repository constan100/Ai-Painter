from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from painter_pipeline.progress import (
    compute_progress,
    parse_events,
    read_sd_progress,
    stage_durations,
)

T0 = datetime(2026, 12, 22, 0, 0, 0, tzinfo=timezone.utc)
SETTINGS = SimpleNamespace(imagegen_hires=True, imagegen_hires_steps=12)
HISTORY = {"plain": {"explore": 15.0, "brief": 60.0, "compose": 45.0}, "oil": {}}


def _line(seconds: float, name: str, rest: str = "") -> str:
    stamp = (T0 + timedelta(seconds=seconds)).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    return f"{stamp} {name:<22} {rest}"


def _write_log(run_dir: Path, lines: list[str]) -> None:
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "run.log").write_text("\n".join(lines) + "\n", encoding="utf-8")


def _bars(done: int, total: int, finished: bool = False) -> str:
    bars = "\r".join(f"  |=====>   | {i}/{total} -  28.57it/s\x1b[K" for i in range(1, done + 1))
    head = f"[I] sampling started: method=dpm++2m, steps={total} --- sampling.cpp:59\n"
    tail = "\n[I] sample completed in 14.27 s --- executor.cpp:22\n" + "\n".join(f"  |==| {i}/35 - 30.30it/s" for i in range(1, 36)) if finished else ""
    return head + bars + tail


def test_parse_events_and_sd_bars_across_two_passes(tmp_path):
    events = parse_events(_line(1, "RUN_STARTED", "run_id=x") + "\nnoise line\n" + _line(2, "BOARD_READY", "references=6"))
    assert [e.name for e in events] == ["RUN_STARTED", "BOARD_READY"]
    log = tmp_path / "s.log"
    log.write_text(_bars(35, 35, finished=True) + "\n" + _bars(5, 12), encoding="utf-8")
    progress = read_sd_progress(log)
    assert progress["passes"] == [35, 12] and progress["step"] == 5 and not progress["saved"]
    log.write_text("  |####| 178/178 - 547.56MB/s\n" + _bars(35, 35, finished=True) + "\n[I] save result image 0 to 'x.png'", encoding="utf-8")
    assert read_sd_progress(log)["saved"] is True


def test_sources_stage_counts_finished_providers(tmp_path):
    run = tmp_path / "run"
    _write_log(run, [
        _line(0, "RUN_STARTED", "run_id=x"),
        _line(1, "SOURCE_SEARCH_STARTED", "1/4 provider=met label=Met query='a'"),
        _line(2, "SOURCE_SEARCH_COMPLETE", "provider=met discovered=5"),
        _line(3, "SOURCE_SEARCH_STARTED", "2/4 provider=artic label=AIC query='a'"),
        _line(4, "SOURCE_FAILED", "provider=artic ProviderError"),
    ])
    p = compute_progress(run, concepts=1, oil=False, settings=SETTINGS, history=HISTORY, now=T0 + timedelta(seconds=5))
    assert p.stage == 0 and "2 of 4" in p.detail and 0 < p.percent < 20


def test_brief_stage_creeps_but_never_hits_a_wall(tmp_path):
    run = tmp_path / "run"
    base = [_line(0, "RUN_STARTED", "run_id=x"), _line(10, "BOARD_READY", "references=6"),
            _line(10, "CONCEPT_BRIEF_STARTED", "concept=concept_1 references=3")]
    _write_log(run, base)
    early = compute_progress(run, concepts=1, oil=False, settings=SETTINGS, history=HISTORY, now=T0 + timedelta(seconds=40))
    late = compute_progress(run, concepts=1, oil=False, settings=SETTINGS, history=HISTORY, now=T0 + timedelta(seconds=200))
    assert early.stage == late.stage == 1
    assert 0 < early.stage_fraction < late.stage_fraction < 1.0
    assert late.percent > early.percent


def test_compose_stage_follows_real_sd_steps_including_hires_pass(tmp_path):
    run = tmp_path / "run"
    _write_log(run, [
        _line(0, "RUN_STARTED", "run_id=x"), _line(10, "BOARD_READY", "references=6"),
        _line(10, "CONCEPT_BRIEF_STARTED", "concept=concept_1 references=3"),
        _line(70, "CONCEPT_BRIEF_CREATED", "concept=concept_1 title='t'"),
        _line(71, "IMAGEGEN_BATCH_REQUESTED", "concepts=1 jobs=1"),
    ])
    (run / "imagegen_jobs.json").write_text('[{"width":1024,"height":768,"highres_max_side":1600}]', encoding="utf-8")
    stages = run / "concepts" / "concept_1" / "generated" / "stages"
    stages.mkdir(parents=True)
    log = stages / "candidate_1-hires.log"
    log.write_text(_bars(10, 24), encoding="utf-8")
    first = compute_progress(run, concepts=1, oil=False, settings=SETTINGS, history=HISTORY, now=T0 + timedelta(seconds=90))
    log.write_text(_bars(24, 24, finished=True) + "\n" + _bars(6, 12), encoding="utf-8")
    second = compute_progress(run, concepts=1, oil=False, settings=SETTINGS, history=HISTORY, now=T0 + timedelta(seconds=110))
    assert first.stage == 2 and "step 10 of 24" in first.detail
    assert second.stage_fraction > first.stage_fraction and "Refining" in second.detail
    assert abs(second.stage_fraction - (0.1 + 0.8 * (24 + 6) / (24 + 12))) < 1e-9
    assert second.percent > first.percent


def test_several_concepts_are_painted_one_after_another_without_the_percent_resetting(tmp_path):
    run = tmp_path / "run"
    lines = [_line(0, "RUN_STARTED", "run_id=x"), _line(10, "BOARD_READY", "references=6")]
    for i in (1, 2, 3):
        lines += [_line(10 * i, "CONCEPT_BRIEF_STARTED", f"concept=concept_{i}"), _line(10 * i + 5, "CONCEPT_BRIEF_CREATED", f"concept=concept_{i}")]
    lines.append(_line(40, "IMAGEGEN_BATCH_REQUESTED", "concepts=3 jobs=3"))
    _write_log(run, lines)
    (run / "imagegen_jobs.json").write_text('[{"width":1024,"height":768,"highres_max_side":1600}]', encoding="utf-8")
    for i, text in ((1, _bars(24, 24, finished=True) + "\n" + _bars(16, 16, finished=True) + "\nsave result image"), (2, _bars(24, 24, finished=True) + "\n" + _bars(8, 16))):
        stages = run / "concepts" / f"concept_{i}" / "generated" / "stages"
        stages.mkdir(parents=True)
        (stages / "candidate_1-hires.log").write_text(text, encoding="utf-8")
    # No GENERATED_REFERENCE_READY yet (the worker reports all concepts at the very end): concept 1 still counts as done.
    p = compute_progress(run, concepts=3, oil=False, settings=SETTINGS, history=HISTORY, now=T0 + timedelta(seconds=120))
    assert p.stage == 2 and "painting 2 of 3" in p.detail
    assert p.stage_fraction > 1 / 3


def test_oil_painting_uses_live_brush_progress_and_completion_is_100(tmp_path):
    run = tmp_path / "run"
    lines = [
        _line(0, "RUN_STARTED", "run_id=x"), _line(10, "BOARD_READY", "references=6"),
        _line(10, "CONCEPT_BRIEF_STARTED", "concept=concept_1"), _line(40, "CONCEPT_BRIEF_CREATED", "concept=concept_1"),
        _line(41, "IMAGEGEN_BATCH_REQUESTED", "jobs=1"), _line(80, "GENERATED_REFERENCE_READY", "concept=concept_1 seed=1"),
    ]
    _write_log(run, lines)
    live = [{"concept_id": "concept_1", "status": "painting", "progress_pct": 50.0}]
    p = compute_progress(run, concepts=1, oil=True, settings=SETTINGS, history=HISTORY, live_concepts=live, now=T0 + timedelta(seconds=120))
    assert p.stage == 3 and abs(p.stage_fraction - 0.5) < 0.01 and "50%" in p.detail
    _write_log(run, lines + [_line(300, "RUN_COMPLETED", "status=completed")])
    assert compute_progress(run, concepts=1, oil=True, settings=SETTINGS, history=HISTORY).percent == 100


def test_rail_has_three_steps_without_oil_and_four_with_oil(tmp_path):
    run = tmp_path / "run"
    lines = [
        _line(0, "RUN_STARTED", "run_id=x"), _line(10, "BOARD_READY", "references=6"),
        _line(10, "CONCEPT_BRIEF_STARTED", "concept=concept_1"), _line(40, "CONCEPT_BRIEF_CREATED", "concept=concept_1"),
        _line(41, "IMAGEGEN_BATCH_REQUESTED", "jobs=1"), _line(80, "GENERATED_REFERENCE_READY", "concept=concept_1 seed=1"),
    ]
    _write_log(run, lines)
    plain = compute_progress(run, concepts=1, oil=False, settings=SETTINGS, history=HISTORY, now=T0 + timedelta(seconds=81)).as_dict()
    assert plain["steps"] == ["Explore Ideas", "Write the Concept", "Generate the Image"]
    assert plain["stage"] == 2 and plain["stage_name"] == "Generate the Image" and plain["percent"] >= 90
    oil = compute_progress(run, concepts=1, oil=True, settings=SETTINGS, history=HISTORY, now=T0 + timedelta(seconds=81)).as_dict()
    assert oil["steps"][-1] == "Oil Painting" and oil["stage"] == 3
    done = compute_progress(run, concepts=1, oil=False, settings=SETTINGS, history=HISTORY, now=T0 + timedelta(seconds=81))
    _write_log(run, lines + [_line(90, "RUN_COMPLETED", "status=completed")])
    assert compute_progress(run, concepts=1, oil=False, settings=SETTINGS, history=HISTORY).as_dict()["stage"] == 2


def test_stage_durations_need_a_finished_run():
    full = [
        _line(0, "RUN_STARTED"), _line(14, "BOARD_READY"), _line(14, "CONCEPT_BRIEF_STARTED", "concept=concept_1"),
        _line(80, "CONCEPT_BRIEF_CREATED", "concept=concept_1"), _line(81, "IMAGEGEN_BATCH_REQUESTED"),
        _line(120, "GENERATED_REFERENCE_READY", "concept=concept_1"), _line(121, "OIL_PAINTING_SKIPPED"), _line(122, "RUN_COMPLETED"),
    ]
    d = stage_durations(parse_events("\n".join(full)))
    assert d and d["oil"] is False and round(d["explore"]) == 14 and round(d["brief"]) == 66 and round(d["compose"]) == 39
    assert stage_durations(parse_events("\n".join(full[:-1]))) is None
