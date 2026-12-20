"""Instrumented Hydrogen Brush oil runner used inside the Docker runtime.

This follows upstream examples/oil_from_blank.py's deterministic loop, using the
same MyPaintCanvas, oil plan(), and metrics(). It adds:
  * a configurable long-edge resolution and scaled passes;
  * periodic compressed preview frames written while strokes are still drawing;
  * the approximate current stroke path/colour/size for the browser brush marker.

Upstream files, including examples/oil_from_blank.py and engine/*.py, are not
modified. This module must run with cv2/numpy/Pillow installed (inside the
painter-hydrogen-brush:local image).
"""

from __future__ import annotations

import argparse
import io
import json
import time
import types
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image

from painter_pipeline.atomic_io import atomic_write_bytes
from painter_pipeline.paint_plan import scaled_passes


def _json_bytes(payload: dict[str, Any]) -> bytes:
    return (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")


def _marker_from_stroke(stroke: dict[str, Any] | None) -> dict[str, Any] | None:
    if not isinstance(stroke, dict):
        return None
    raw_points = stroke.get("points") or []
    points: list[list[float]] = []
    for point in raw_points:
        if isinstance(point, (list, tuple)) and len(point) >= 2:
            try:
                points.append(
                    [
                        round(max(0.0, min(1.0, float(point[0]))), 5),
                        round(max(0.0, min(1.0, float(point[1]))), 5),
                    ]
                )
            except (TypeError, ValueError):
                pass
    if not points:
        return None
    color_raw = stroke.get("color") or [210, 190, 150]
    if isinstance(color_raw, (list, tuple)) and color_raw and isinstance(color_raw[0], (list, tuple)):
        color_raw = color_raw[0]
    try:
        color = [int(max(0, min(255, int(round(float(value)))))) for value in color_raw[:3]]
    except (TypeError, ValueError):
        color = [210, 190, 150]
    while len(color) < 3:
        color.append(180)
    try:
        size = float(stroke.get("size_px") or 12.0)
    except (TypeError, ValueError):
        size = 12.0
    try:
        opacity = float(stroke.get("opacity") if stroke.get("opacity") is not None else 0.9)
    except (TypeError, ValueError):
        opacity = 0.9
    return {
        "points": points,
        "color": color,
        "size_px": round(size, 2),
        "opacity": round(max(0.0, min(1.0, opacity)), 3),
    }


def _fast_preview(
    canvas: Any,
    max_side: int,
    layer_cache: dict[str, tuple[np.ndarray, np.ndarray]],
) -> Image.Image:
    """Composite a small preview from the engine's cached layers.

    Lower layers are cached as small RGBA arrays. All layers used by the oil loop
    have normal blending at full opacity, so Pillow's C alpha compositor is used
    for speed. Unusual canvases fall back to the engine's blend helper.
    """
    from engine.canvas_geometry import _blend_layer

    width, height = canvas.width, canvas.height
    scale = min(1.0, max_side / float(max(width, height)))
    preview_width = max(1, int(round(width * scale)))
    preview_height = max(1, int(round(height * scale)))
    layers = [
        layer
        for layer in canvas.layers
        if layer.visible and layer.name not in ("construction", "reference")
    ]
    simple_normal = all(
        layer.mix_mode == "normal" and layer.opacity >= 0.999 and not layer.has_clipping
        for layer in layers
    )
    if simple_normal:
        base = Image.new("RGBA", (preview_width, preview_height), (0, 0, 0, 0))
        for layer in layers:
            full = canvas._get_layer_rgba(layer)
            cached = layer_cache.get(layer.name)
            if cached is not None and cached[0] is full:
                small = cached[1]
            else:
                if (preview_width, preview_height) == (width, height):
                    small = full
                else:
                    small = cv2.resize(full, (preview_width, preview_height), interpolation=cv2.INTER_AREA)
                layer_cache[layer.name] = (full, small)
            base.alpha_composite(Image.fromarray(small, "RGBA"))
        return base.convert("RGB")

    accum = np.zeros((preview_height, preview_width, 3), dtype=np.float32)
    previous_full: np.ndarray | None = None
    for layer in layers:
        rgba = canvas._get_layer_rgba(layer)
        if layer.has_clipping and previous_full is not None:
            clip_alpha = previous_full[:, :, 3].astype(np.float32) / 255.0
            rgba = rgba.copy()
            rgba[:, :, 3] = np.clip(rgba[:, :, 3].astype(np.float32) * clip_alpha, 0, 255).astype(np.uint8)
        else:
            previous_full = rgba
        if (preview_width, preview_height) != (width, height):
            rgba = cv2.resize(rgba, (preview_width, preview_height), interpolation=cv2.INTER_AREA)
        accum = _blend_layer(accum, rgba, layer.mix_mode, layer.opacity)
    return Image.fromarray(np.clip(accum * 255.0, 0, 255).astype(np.uint8), mode="RGB")


class PreviewRecorder:
    """Throttled atomic writer for live.jpg, preview/state.json and stroke markers."""

    def __init__(
        self,
        run_dir: Path,
        *,
        fps: float,
        max_side: int,
        quality: int,
        canvas_width: int,
        canvas_height: int,
    ) -> None:
        self.run_dir = run_dir
        self.preview_dir = run_dir / "preview"
        self.state_path = self.preview_dir / "state.json"
        self.live_jpg_path = run_dir / "live.jpg"
        self.enabled = fps > 0 and max_side > 0
        self.min_interval = 1.0 / fps if fps > 0 else 1e9
        self.max_side = max_side
        self.quality = max(35, min(95, quality))
        self.canvas_width = canvas_width
        self.canvas_height = canvas_height
        self.preview_width = canvas_width
        self.preview_height = canvas_height
        self.start = time.monotonic()
        self.last_emit = 0.0
        self.seq = 0
        self.phase = "starting"
        self.phase_text = "Preparing the canvas"
        self.pass_index = 0
        self.pass_total = 0
        self.round_index = 0
        self.round_total = 0
        self.diameter: float | None = None
        self.budget: int | None = None
        self.brush: str | None = None
        self.layer: str | None = None
        self.stroke_total = 0
        self._active_strokes: list[dict[str, Any]] = []
        self._capture_every = 1
        self._capture_count = 0
        self._last_marker: dict[str, Any] | None = None
        self._last_kept: bool | None = None
        self._layer_cache: dict[str, tuple[np.ndarray, np.ndarray]] = {}
        self.preview_dir.mkdir(parents=True, exist_ok=True)

    def _state(self) -> dict[str, Any]:
        return {
            "schema": "painter_live_preview_v1",
            "seq": self.seq,
            "phase": self.phase,
            "phase_text": self.phase_text,
            "pass_index": self.pass_index,
            "pass_total": self.pass_total,
            "round": self.round_index,
            "round_total": self.round_total,
            "diameter": self.diameter,
            "budget": self.budget,
            "brush": self.brush,
            "layer": self.layer,
            "stroke_total": self.stroke_total,
            "canvas_width": self.canvas_width,
            "canvas_height": self.canvas_height,
            "preview_width": self.preview_width,
            "preview_height": self.preview_height,
            "marker": self._last_marker,
            "last_round_kept": self._last_kept,
            "elapsed_s": round(time.monotonic() - self.start, 2),
        }

    def _write_state(self) -> None:
        atomic_write_bytes(self.state_path, _json_bytes(self._state()))

    def set_phase(
        self,
        phase: str,
        text: str,
        *,
        pass_index: int,
        pass_total: int,
        round_index: int,
        round_total: int,
        diameter: float,
        budget: int,
        brush: str,
        layer: str,
    ) -> None:
        self.phase = phase
        self.phase_text = text
        self.pass_index = pass_index
        self.pass_total = pass_total
        self.round_index = round_index
        self.round_total = round_total
        self.diameter = diameter
        self.budget = budget
        self.brush = brush
        self.layer = layer
        self._last_marker = None
        self._last_kept = None
        self._write_state()

    def emit(self, canvas: Any, marker: dict[str, Any] | None, *, force: bool = False) -> None:
        if not self.enabled:
            return
        now = time.monotonic()
        if not force and (now - self.last_emit) < self.min_interval:
            return
        started = time.monotonic()
        image = _fast_preview(canvas, self.max_side, self._layer_cache)
        image.thumbnail((self.max_side, self.max_side), Image.Resampling.LANCZOS)
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=self.quality, optimize=False)
        atomic_write_bytes(self.live_jpg_path, buffer.getvalue())
        self.preview_width, self.preview_height = image.size
        self.seq += 1
        self._last_marker = marker
        self.last_emit = time.monotonic()
        self.phase = "drawing" if marker is not None else self.phase
        self._write_state()
        self._last_emit_cost_ms = round((self.last_emit - started) * 1000.0, 2)

    def begin_batch(
        self,
        *,
        strokes: list[dict[str, Any]],
        capture_every: int,
        pass_index: int,
        pass_total: int,
        round_index: int,
        round_total: int,
        diameter: float,
        budget: int,
        brush: str,
        layer: str,
    ) -> None:
        self._active_strokes = strokes
        self._capture_every = max(1, capture_every)
        self._capture_count = 0
        self.stroke_total = len(strokes)
        self.phase = "drawing"
        self.phase_text = (
            f"Pass {pass_index}/{pass_total} - brush {diameter:g}px - "
            f"round {round_index}/{round_total}"
        )
        self.pass_index, self.pass_total = pass_index, pass_total
        self.round_index, self.round_total = round_index, round_total
        self.diameter, self.budget = diameter, budget
        self.brush, self.layer = brush, layer

    def on_engine_capture(self, canvas: Any, stage: str, layer: str, note: str) -> None:
        if not self.enabled or not self._active_strokes:
            return
        now = time.monotonic()
        if (now - self.last_emit) < self.min_interval:
            return
        self._capture_count += 1
        index = min(len(self._active_strokes) - 1, self._capture_count * self._capture_every - 1)
        marker = _marker_from_stroke(self._active_strokes[max(0, index)])
        self.emit(canvas, marker, force=True)

    def after_round(self, canvas: Any, *, kept: bool) -> None:
        self._last_kept = bool(kept)
        marker = (
            _marker_from_stroke(self._active_strokes[-1])
            if kept and self._active_strokes
            else None
        )
        self.phase = "drawing"
        self.emit(canvas, marker, force=True)
        self._active_strokes = []
        self._capture_count = 0


def _args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--push", type=float, default=0.0)
    parser.add_argument("--elasticity", type=float, default=0.0)
    parser.add_argument("--max-side", type=int, default=1600)
    parser.add_argument("--preview-fps", type=float, default=8.0)
    parser.add_argument("--preview-max-side", type=int, default=900)
    parser.add_argument("--preview-capture-every", type=int, default=20)
    parser.add_argument("--preview-quality", type=int, default=82)
    return parser.parse_args()


def main() -> None:
    args = _args()
    from engine.mypaint_canvas import MyPaintCanvas
    from engine.oil_planner import plan
    from examples.oil_benchmark import metrics

    if args.max_side < 256:
        raise SystemExit("--max-side must be at least 256")
    if args.preview_fps < 0:
        raise SystemExit("--preview-fps must not be negative")
    capture_every = max(1, int(args.preview_capture_every))
    out = args.out
    out.mkdir(parents=True, exist_ok=False)
    run_dir = out.parent

    img = Image.open(args.reference).convert("RGB")
    source_size = img.size
    img.thumbnail((args.max_side, args.max_side), Image.Resampling.LANCZOS)
    ref = np.asarray(img)
    passes = scaled_passes(args.max_side)
    recorder = PreviewRecorder(
        run_dir,
        fps=args.preview_fps,
        max_side=args.preview_max_side,
        quality=args.preview_quality,
        canvas_width=img.width,
        canvas_height=img.height,
    )

    c = MyPaintCanvas(*img.size, bg_color=(163, 151, 128), grain=0)
    c.oil_strength = 0.23

    # Proxy the canvas's capture hook so frames are written immediately rather
    # than accumulating full-size timeline arrays in memory.
    def _capture_hook(canvas_self: Any, stage: str, layer: str, note: str) -> None:
        recorder.on_engine_capture(canvas_self, stage, layer, note)

    c.capture_frame = types.MethodType(_capture_hook, c)
    rng = np.random.default_rng(2026)
    canvas = np.asarray(c.render())
    recorder.emit(c, None, force=True)
    stats: list[dict[str, Any]] = []
    begin = time.monotonic()
    try:
        for pass_index, paint_pass in enumerate(passes, start=1):
            d = paint_pass.diameter
            target = cv2.GaussianBlur(ref, (0, 0), max(0.5, d * 0.16))
            for round_index in range(1, paint_pass.rounds + 1):
                recorder.set_phase(
                    "planning",
                    f"Planning pass {pass_index}/{len(passes)} - round {round_index}/{paint_pass.rounds}",
                    pass_index=pass_index,
                    pass_total=len(passes),
                    round_index=round_index,
                    round_total=paint_pass.rounds,
                    diameter=float(d),
                    budget=paint_pass.budget,
                    brush=paint_pass.brush,
                    layer=paint_pass.layer,
                )
                strokes = plan(
                    target,
                    canvas,
                    d,
                    rng,
                    paint_pass.budget,
                    structure=None,
                )
                if not strokes:
                    recorder.set_phase(
                        "planning",
                        f"Pass {pass_index}/{len(passes)} - no more candidate strokes",
                        pass_index=pass_index,
                        pass_total=len(passes),
                        round_index=round_index,
                        round_total=paint_pass.rounds,
                        diameter=float(d),
                        budget=paint_pass.budget,
                        brush=paint_pass.brush,
                        layer=paint_pass.layer,
                    )
                    break
                for j, stroke in enumerate(strokes):
                    stroke.update(
                        seed=j,
                        paint_load=0.95,
                        wetness=0.6,
                        push=args.push,
                        elasticity=args.elasticity,
                    )
                    if paint_pass.brush == "oil_impasto":
                        stroke["thickness"] = 0.62
                effective_capture = capture_every
                if recorder.enabled:
                    effective_capture = max(1, min(capture_every, len(strokes) // 24))
                recorder.begin_batch(
                    strokes=strokes,
                    capture_every=effective_capture,
                    pass_index=pass_index,
                    pass_total=len(passes),
                    round_index=round_index,
                    round_total=paint_pass.rounds,
                    diameter=float(d),
                    budget=paint_pass.budget,
                    brush=paint_pass.brush,
                    layer=paint_pass.layer,
                )
                count = c.draw_brush_strokes(
                    paint_pass.layer,
                    "detail",
                    paint_pass.brush,
                    strokes,
                    capture_every=(effective_capture if recorder.enabled else 0),
                )
                candidate = np.asarray(c.render())
                keep = cv2.absdiff(ref, candidate).mean() < cv2.absdiff(ref, canvas).mean()
                if not keep and count:
                    c.undo()
                canvas = np.asarray(c.render())
                c.timeline.clear()
                c._undo_stack.clear()
                stats.append(
                    {
                        "size": d,
                        "push": args.push,
                        "elasticity": args.elasticity,
                        "brush": paint_pass.brush,
                        "paths": count,
                        "keep": bool(keep),
                        "seconds": time.monotonic() - begin,
                        **metrics(ref, canvas),
                    }
                )
                recorder.after_round(c, kept=bool(keep))
                print(d, round_index - 1, count, keep, stats[-1]["rgb_mae"], flush=True)
                (out / "stats.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")
                if not keep:
                    break
            Image.fromarray(canvas).save(out / paint_pass.filename)
        c.render().save(out / "oil.png")
        c.render(relief=False).save(out / "flat.png")
        c.render(light_angle=135).save(out / "reverse.png")
        c.export_ora(out / "oil.ora")
        print(
            json.dumps(
                {
                    "source_size": list(source_size),
                    "output_size": [img.width, img.height],
                    "max_side": args.max_side,
                    "scale": args.max_side / 900.0,
                    "passes": [
                        {
                            "diameter": pass_item.diameter,
                            "budget": pass_item.budget,
                            "rounds": pass_item.rounds,
                            "brush": pass_item.brush,
                            "layer": pass_item.layer,
                        }
                        for pass_item in passes
                    ],
                }
            ),
            flush=True,
        )
    finally:
        c.close()


if __name__ == "__main__":
    main()
