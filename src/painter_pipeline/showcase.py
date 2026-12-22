"""Export the favourite paintings as a static showcase that Cloudflare can serve while this PC is off.

    painter-export-showcase                     # writes deploy/cloudflare/showcase (commit it)
    painter-export-showcase --max 24 --out some/folder

Only paintings you marked as favourites are exported: for each one a web-sized image (three sizes), and the same
gallery and detail data the live studio gives a visitor. The site reads this data when the studio is offline.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path
from typing import Any

from PIL import Image

from .config import load_settings
from .studio import StudioManager
from .util import utc_now

SIZES = {"full": 1600, "720": 720, "240": 240}
PREFIX = "showcase:"  # the site replaces this with the address of the showcase folder


def image_key(run_id: str, concept_id: str) -> str:
    return f"{run_id}__{concept_id}"


def _rewrite(value: Any, run_id: str) -> Any:
    """Point the live studio's /files, /thumb and /download links at the exported images."""
    if isinstance(value, str):
        parts = value.split("/")  # "", kind, run, "concepts", concept, ...
        if len(parts) >= 6 and parts[1] in {"files", "thumb", "download"} and parts[3] == "concepts":
            size = "720" if parts[1] == "thumb" else "full"
            return f"{PREFIX}img/{image_key(parts[2], parts[4])}__{size}.jpg"
        return value
    if isinstance(value, list):
        return [_rewrite(item, run_id) for item in value]
    if isinstance(value, dict):
        return {key: _rewrite(item, run_id) for key, item in value.items()}
    return value


def _write_images(source: Path, key: str, out_dir: Path) -> None:
    with Image.open(source) as original:
        rgb = original.convert("RGB")
        for name, side in SIZES.items():
            copy = rgb.copy()
            copy.thumbnail((side, side), Image.LANCZOS)
            copy.save(out_dir / "img" / f"{key}__{name}.jpg", "JPEG", quality=86 if name == "full" else 82, optimize=True, progressive=True)


def export_showcase(out_dir: Path, limit: int | None = None) -> dict[str, Any]:
    settings = load_settings()
    manager = StudioManager.read_only(settings)
    artworks = manager.public_artworks()
    if limit:
        artworks = artworks[:limit]
    if out_dir.exists():
        shutil.rmtree(out_dir)
    (out_dir / "img").mkdir(parents=True)
    (out_dir / "runs").mkdir()
    exported: list[dict[str, Any]] = []
    for artwork in artworks:
        run_id, concept_id = artwork["run_id"], artwork["concept_id"]
        source = manager.runs_dir / run_id / "concepts" / concept_id / "final.png"
        if not source.is_file():
            continue
        _write_images(source, image_key(run_id, concept_id), out_dir)
        exported.append(_rewrite({**artwork, "favorite": False, "download_url": f"/download/{run_id}/concepts/{concept_id}/final.png"}, run_id))
    runs = sorted({item["run_id"] for item in exported})
    exported_ids = {item["artwork_id"] for item in exported}
    for run_id in runs:
        detail = manager.public_run_detail(run_id)
        detail["concepts"] = [c for c in detail["concepts"] if f"{run_id}:{c['concept_id']}" in exported_ids]
        (out_dir / "runs" / f"{run_id}.json").write_text(json.dumps({"run": _rewrite(detail, run_id)}, ensure_ascii=False), encoding="utf-8")
    (out_dir / "gallery.json").write_text(json.dumps({"artworks": exported}, ensure_ascii=False), encoding="utf-8")
    # The studio's options (styles, defaults) so the painting form can still be shown when the computer is off.
    (out_dir / "state.json").write_text(json.dumps(manager.visitor_snapshot(), ensure_ascii=False), encoding="utf-8")
    meta = {"exported_at": utc_now(), "paintings": len(exported), "runs": len(runs)}
    (out_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    meta["bytes"] = sum(path.stat().st_size for path in out_dir.rglob("*") if path.is_file())
    return meta


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="painter-export-showcase", description="Export favourite paintings as a static gallery for the hosted site.")
    parser.add_argument("--out", type=Path, default=Path("deploy/cloudflare/showcase"), help="output folder")
    parser.add_argument("--max", type=int, default=None, help="export at most this many paintings (newest first)")
    args = parser.parse_args(argv)
    meta = export_showcase(args.out, args.max)
    if not meta["paintings"]:
        print("Warning: no favourite paintings found, so the public gallery will be empty. Star some paintings first.", file=sys.stderr)
    print(f"Exported {meta['paintings']} paintings from {meta['runs']} runs, {meta['bytes'] // 1024} KB, to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
