"""Real progress for a running Studio job, read from files the pipeline already writes.

The local LLM cannot report its own progress, so nothing here asks it to. Instead each stage reports a
measured fraction:

* Explore Ideas   inspiration sources finished out of the sources being searched (``run.log`` events)
* Analyze Visuals concept briefs written, plus elapsed time against the typical brief time
* Compose Scene   the step counter that stable-diffusion.cpp prints into its stage log
* Paint Details   the Hydrogen Brush pass/round fraction (only when oil painting is on)
* Finalize        the closing events

The overall percentage weights the stages by how long they really took in earlier runs (parsed from
those runs' own logs), so it moves at the speed the work actually happens.
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# The rail shows only the steps that take real time: oil painting adds a fourth one.
STAGE_NAMES = ("Explore Ideas", "Write the Concept", "Generate the Image", "Oil Painting")


def stage_names(oil: bool) -> tuple[str, ...]:
    return STAGE_NAMES if oil else STAGE_NAMES[:3]

_EVENT_RE = re.compile(r"^(\d{4}-\d\d-\d\dT[\d:.]+Z)\s+([A-Z][A-Z_]+)\s*(.*)$")
# Sampling bars end in an it/s or s/it rate; model-loading bars use MB/s or GB/s and must not be counted.
_BAR_RE = re.compile(r"\|\s*(\d+)\s*/\s*(\d+)\s*-\s*[\d.]+\s*(?:it/s|s/it)")
_SAMPLING_RE = re.compile(r"sampling started:.*?steps=(\d+)")
_CONCEPT_RE = re.compile(r"\bconcept=(\w+)")
_SEARCH_RE = re.compile(r"^(\d+)/(\d+)\s+provider=(\w+)")
_PROVIDER_RE = re.compile(r"provider=(\w+)")

DEFAULT_DURATIONS = {"explore": 15.0, "brief": 60.0, "compose": 45.0, "paint_oil": 240.0, "paint_plain": 0.5, "finalize": 2.0}
IMAGEGEN_STARTUP_S = 40.0


@dataclass
class Event:
    at: datetime
    name: str
    rest: str


def _parse_time(value: str) -> datetime | None:
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def parse_events(text: str) -> list[Event]:
    events: list[Event] = []
    for line in text.splitlines():
        match = _EVENT_RE.match(line)
        if not match:
            continue
        at = _parse_time(match.group(1))
        if at is not None:
            events.append(Event(at, match.group(2), match.group(3)))
    return events


def _concept(event: Event) -> str:
    match = _CONCEPT_RE.search(event.rest)
    return match.group(1) if match else ""


# ---- history: how long each stage took in earlier runs --------------------------------------------


def stage_durations(events: list[Event]) -> dict[str, Any] | None:
    """Per-stage seconds of one finished run, or None when it did not finish cleanly."""
    by_name: dict[str, list[Event]] = {}
    for event in events:
        by_name.setdefault(event.name, []).append(event)
    start = (by_name.get("RUN_STARTED") or [None])[0]
    board = (by_name.get("BOARD_READY") or [None])[0]
    done = (by_name.get("RUN_COMPLETED") or [None])[0]
    batch = (by_name.get("IMAGEGEN_BATCH_REQUESTED") or [None])[0]
    ready = by_name.get("GENERATED_REFERENCE_READY") or []
    created = by_name.get("CONCEPT_BRIEF_CREATED") or []
    if not (start and board and done and batch and ready and created):
        return None
    briefs = len(created)
    started_at = {_concept(e): e.at for e in by_name.get("CONCEPT_BRIEF_STARTED") or []}
    brief_total = sum((e.at - started_at[_concept(e)]).total_seconds() for e in created if _concept(e) in started_at)
    oil = "OIL_PAINTING_SKIPPED" not in by_name
    paint = (done.at - max(e.at for e in ready)).total_seconds() if oil else 0.0
    return {
        "oil": oil,
        "explore": (board.at - start.at).total_seconds(),
        "brief": brief_total / briefs if briefs else None,
        "compose": (max(e.at for e in ready) - batch.at).total_seconds() / max(1, len(ready)),
        "paint": paint / max(1, len(ready)) if oil else None,
    }


def load_history(runs_dir: Path, limit: int = 12) -> dict[str, dict[str, float]]:
    """Average stage durations over recent finished runs, split by oil painting on/off."""
    buckets: dict[str, dict[str, list[float]]] = {"oil": {}, "plain": {}}
    try:
        folders = sorted((p for p in runs_dir.iterdir() if (p / "run.log").is_file()), key=lambda p: p.stat().st_mtime, reverse=True)[:limit]
    except OSError:
        folders = []
    for folder in folders:
        try:
            durations = stage_durations(parse_events((folder / "run.log").read_text(encoding="utf-8", errors="replace")))
        except OSError:
            continue
        if not durations:
            continue
        bucket = buckets["oil" if durations["oil"] else "plain"]
        for key in ("explore", "brief", "compose", "paint"):
            value = durations.get(key)
            if value is not None and 0 <= value < 6 * 3600:
                bucket.setdefault(key, []).append(value)
    return {mode: {key: sum(v) / len(v) for key, v in values.items() if v} for mode, values in buckets.items()}


def _creeping(elapsed: float, typical: float) -> float:
    """Fraction for work of uncertain length: ~80% at the typical time, ~96% at twice it, never a hard stop."""
    if typical <= 0:
        return 0.0
    return min(0.98, 1.0 - math.exp(-1.6 * max(0.0, elapsed) / typical))


def _durations(history: dict[str, dict[str, float]], oil: bool, concepts: int) -> list[float]:
    known = history.get("oil" if oil else "plain", {})
    # Explore/brief/compose do not depend on oil painting, so borrow them from the other mode when missing.
    other = history.get("plain" if oil else "oil", {})
    pick = lambda key, default: known.get(key) or other.get(key) or default  # noqa: E731
    return [
        pick("explore", DEFAULT_DURATIONS["explore"]),
        pick("brief", DEFAULT_DURATIONS["brief"]) * concepts,
        pick("compose", DEFAULT_DURATIONS["compose"]) * concepts,
        (known.get("paint") or DEFAULT_DURATIONS["paint_oil"]) * concepts if oil else DEFAULT_DURATIONS["paint_plain"],
        DEFAULT_DURATIONS["finalize"],
    ]


# ---- the stage readers -----------------------------------------------------------------------------


def read_sd_progress(path: Path) -> dict[str, Any]:
    """Parse a stable-diffusion.cpp stage log into its sampling passes.

    Only bars between "sampling started" and "sample completed" count: the log also holds model-loading,
    VAE-tile and upscaler-tile bars that are not denoising steps.
    """
    try:
        text = path.read_text(encoding="utf-8", errors="replace").replace("\r", "\n")
    except OSError:
        return {"passes": [], "step": 0, "saved": False}
    passes: list[int] = []
    step = 0
    sampling = False
    for line in text.splitlines():
        started = _SAMPLING_RE.search(line)
        if started:
            passes.append(int(started.group(1)))
            step, sampling = 0, True
        elif "sample completed" in line:
            step, sampling = (passes[-1] if passes else 0), False
        elif sampling:
            bar = _BAR_RE.search(line)
            if bar and int(bar.group(2)) == passes[-1]:
                step = int(bar.group(1))
    return {"passes": passes, "step": step, "saved": "save result image" in text, "sampling": sampling}


def _sd_fraction(progress: dict[str, Any], expected_extra_steps: int) -> float:
    passes: list[int] = progress["passes"]
    if progress["saved"]:
        return 1.0
    if not passes:
        return 0.0
    done = sum(passes[:-1]) + progress["step"]
    total = sum(passes) + (expected_extra_steps if len(passes) < 2 else 0)
    # Model loading, prompt encoding and VAE decoding sit around the sampling steps (~25% of the stage).
    return 0.1 + 0.8 * min(1.0, done / total) if total else 0.0


def _expected_hires_steps(run_dir: Path, settings: Any) -> int:
    """Steps of the second (hires) pass the generator will still run, 0 when it will not hire."""
    try:
        jobs = json.loads((run_dir / "imagegen_jobs.json").read_text(encoding="utf-8"))
        job = jobs[0]
        wide = max(int(job.get("width", 0)), int(job.get("height", 0)))
        target = int(job.get("highres_max_side") or 0)
    except (OSError, ValueError, IndexError, TypeError):
        return 0
    if getattr(settings, "imagegen_hires", False) and target > wide:
        return int(getattr(settings, "imagegen_hires_steps", 0) or 0)
    return 0


@dataclass
class RunProgress:
    percent: int
    stage: int
    stage_fraction: float
    eta_s: int | None
    detail: str
    fractions: list[float] = field(default_factory=list)
    oil: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "percent": self.percent,
            "stage": self.stage,
            "steps": list(stage_names(self.oil)),
            "stage_name": stage_names(self.oil)[min(self.stage, len(stage_names(self.oil)) - 1)],
            "stage_fraction": round(self.stage_fraction, 3),
            "eta_s": self.eta_s,
            "detail": self.detail,
            "fractions": [round(f, 3) for f in self.fractions],
        }


def compute_progress(
    run_dir: Path,
    *,
    concepts: int,
    oil: bool,
    settings: Any,
    history: dict[str, dict[str, float]],
    live_concepts: list[dict[str, Any]] | None = None,
    now: datetime | None = None,
) -> RunProgress | None:
    """Measured progress of a ``kind == run`` job, or None before the run has logged anything."""
    now = now or datetime.now(timezone.utc)
    try:
        events = parse_events((run_dir / "run.log").read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return None
    if not events:
        return None
    concepts = max(1, int(concepts or 1))
    durations = _durations(history, oil, concepts)
    known = history.get("oil" if oil else "plain", {}) or history.get("plain" if oil else "oil", {})
    typical_brief = known.get("brief") or DEFAULT_DURATIONS["brief"]
    typical_explore = durations[0]

    names = {e.name for e in events}
    run_started = next((e for e in events if e.name == "RUN_STARTED"), events[0])
    if "RUN_COMPLETED" in names:
        return RunProgress(100, len(stage_names(oil)) - 1, 1.0, 0, "Finished", [1.0] * 5, oil)
    elapsed = max(0.0, (now - run_started.at).total_seconds())
    fractions = [0.0] * 5
    detail = "Starting up"

    # 0 Explore Ideas: sources finished out of sources being searched
    if "BOARD_READY" in names:
        fractions[0] = 1.0
    else:
        total = 0
        finished: set[str] = set()
        for event in events:
            search = _SEARCH_RE.match(event.rest) if event.name == "SOURCE_SEARCH_STARTED" else None
            if search:
                total = max(total, int(search.group(2)))
            if event.name in {"SOURCE_SEARCH_COMPLETE", "SOURCE_FAILED", "SOURCE_SKIPPED"}:
                provider = _PROVIDER_RE.search(event.rest)
                if provider:
                    finished.add(provider.group(1))
        by_count = len(finished) / total if total else 0.0
        by_time = _creeping(elapsed, typical_explore)
        fractions[0] = min(0.98, max(by_count, by_time * 0.6))
        detail = f"Searching inspiration sources ({len(finished)} of {total or '?'})"

    # 1 Analyze Visuals: concept briefs written by the local LLM
    if "BOARD_READY" in names:
        created = {_concept(e) for e in events if e.name == "CONCEPT_BRIEF_CREATED"}
        started = {_concept(e): e.at for e in events if e.name == "CONCEPT_BRIEF_STARTED"}
        partial = sum(_creeping((now - at).total_seconds(), typical_brief) for cid, at in started.items() if cid not in created)
        fractions[1] = 1.0 if len(created) >= concepts else min(0.98, (len(created) + partial) / concepts)
        if fractions[1] < 1.0:
            detail = f"Writing the concept brief ({min(concepts, len(created) + 1)} of {concepts})"

    # 2 Compose Scene: image generation steps
    ready = {_concept(e) for e in events if e.name == "GENERATED_REFERENCE_READY"}
    if len(ready) >= concepts:
        fractions[2] = 1.0
    elif fractions[1] >= 1.0:
        batch = next((e for e in events if e.name == "IMAGEGEN_BATCH_REQUESTED"), None)
        # The generator paints the concepts one after another and reports them all at the end, so a concept
        # whose stage log already says "save result image" is done even before GENERATED_REFERENCE_READY.
        painted = set(ready)
        logs: list[Path] = []
        for stage_log in (run_dir / "concepts").glob("concept_*/generated/stages/*.log"):
            concept_id = stage_log.parent.parent.parent.name
            if concept_id in ready:
                continue
            if read_sd_progress(stage_log)["saved"]:
                painted.add(concept_id)
            else:
                logs.append(stage_log)
        current = 0.0
        if logs:
            newest = max(logs, key=lambda p: p.stat().st_mtime)
            progress = read_sd_progress(newest)
            current = _sd_fraction(progress, _expected_hires_steps(run_dir, settings))
            if progress["passes"]:
                steps_done = progress["step"]
                detail = f"Generating the image · step {steps_done} of {progress['passes'][-1]}"
                if len(progress["passes"]) > 1:
                    detail = f"Refining the image · step {steps_done} of {progress['passes'][-1]}"
        if current == 0.0 and batch is not None:
            waited = (now - batch.at).total_seconds()
            current = min(0.1, 0.1 * waited / IMAGEGEN_STARTUP_S)
            detail = "Starting the image generator"
        if len(painted) >= concepts:
            detail = "Saving the paintings"
        elif concepts > 1 and detail:
            detail = f"{detail} · painting {len(painted) + 1} of {concepts}"
        fractions[2] = min(0.99, (len(painted) + current) / concepts)

    # 3 Paint Details: Hydrogen Brush, when oil painting is on
    if fractions[2] >= 1.0:
        if oil:
            live = {c.get("concept_id"): c for c in (live_concepts or [])}
            parts = []
            for cid in [f"concept_{i}" for i in range(1, concepts + 1)]:
                item = live.get(cid) or {}
                if item.get("status") == "completed":
                    parts.append(1.0)
                else:
                    parts.append(min(0.99, float(item.get("progress_pct") or 0.0) / 100.0))
            fractions[3] = min(0.99, sum(parts) / concepts)
            detail = f"Painting with oil · {round(fractions[3] * 100)}%"
        else:
            fractions[3] = 1.0
    # 4 Finalize
    if fractions[3] >= 1.0:
        fractions[4] = 0.5
        detail = "Adding the finishing touches"

    weights = durations
    total_weight = sum(weights) or 1.0
    done_weight = sum(w * f for w, f in zip(weights, fractions))
    percent = min(99, int(100 * done_weight / total_weight))
    # Finalize and (without oil) the instant paint pass are not rail steps: they belong to the last one.
    stage = min(next((i for i, f in enumerate(fractions) if f < 1.0), 4), len(stage_names(oil)) - 1)
    remaining = sum(w * (1 - f) for w, f in zip(weights, fractions))
    scale = 1.0
    if done_weight > 10 and elapsed > 10:
        scale = max(0.5, min(3.0, elapsed / done_weight))
    return RunProgress(percent, stage, fractions[stage], int(remaining * scale), detail, fractions, oil)
