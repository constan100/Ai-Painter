from __future__ import annotations

import io
import shutil
import zipfile
from pathlib import Path
from typing import Any

from PIL import Image

from .runlog import RunLogger
from .util import sha256_file, utc_now


class ExportError(RuntimeError):
    pass


def _copy_or_convert(source: Path, target: Path) -> dict[str, Any]:
    try:
        with Image.open(source) as image:
            image.load()
            source_format = image.format
            width, height = image.size
            mode = image.mode
            if source_format == "PNG":
                target.write_bytes(source.read_bytes())
                return {
                    "source_format": source_format,
                    "method": "copied_png",
                    "converted": False,
                    "width": width,
                    "height": height,
                    "mode": mode,
                }
            has_alpha = image.mode in {"RGBA", "LA"} or (
                image.mode == "P" and "transparency" in image.info
            )
            work = image.copy().convert("RGBA" if has_alpha else "RGB")
            work.save(target, format="PNG")
            return {
                "source_format": source_format,
                "method": "converted_to_png",
                "converted": True,
                "width": work.width,
                "height": work.height,
                "mode": work.mode,
            }
    except Exception as exc:
        raise ExportError(f"could not export {source} as PNG: {exc}") from exc


def _extract_ora_merged_image(ora_path: Path, target: Path) -> dict[str, Any]:
    try:
        with zipfile.ZipFile(ora_path) as archive:
            names = archive.namelist()
            merged = next((name for name in names if name.lower() == "mergedimage.png"), None)
            if merged is None:
                merged = next((name for name in names if name.lower().endswith("mergedimage.png")), None)
            if merged is None:
                raise ExportError("OpenRaster archive has no mergedimage.png")
            data = archive.read(merged)
        with Image.open(io.BytesIO(data)) as image:
            image.load()
            source_format = image.format
            if source_format == "PNG":
                target.write_bytes(data)
                width, height, mode = image.width, image.height, image.mode
                method = "extracted_ora_mergedimage_png"
                converted = False
            else:
                work = image.convert("RGBA" if image.mode in {"RGBA", "LA"} else "RGB")
                work.save(target, format="PNG")
                width, height, mode = work.width, work.height, work.mode
                method = "converted_ora_mergedimage_to_png"
                converted = True
        return {
            "source_format": "OpenRaster",
            "method": method,
            "converted": converted,
            "width": width,
            "height": height,
            "mode": mode,
            "ora_member": merged,
        }
    except ExportError:
        raise
    except Exception as exc:
        raise ExportError(f"could not export a PNG from OpenRaster archive {ora_path}: {exc}") from exc


def finalize_png_export(run_dir: Path, paint_result: dict[str, Any], logger: RunLogger) -> dict[str, Any]:
    """Create runs/<id>/final.png from the engine output, converting if needed."""
    output_dir = Path(paint_result["output_dir"])
    target = run_dir / "final.png"
    preferred = [output_dir / "oil.png", output_dir / "final.png", output_dir / "result.png"]
    excluded = {"flat.png", "reverse.png"}
    extras = sorted(
        (
            path
            for path in output_dir.glob("*.png")
            if path.name not in excluded and not path.name.startswith("pass_")
        ),
        key=lambda path: path.stat().st_mtime_ns,
        reverse=True,
    )
    source: Path | None = None
    for path in [*preferred, *extras]:
        if path.is_file() and path.stat().st_size > 0:
            source = path
            break
    if source is not None:
        info = _copy_or_convert(source, target)
    else:
        ora_path = output_dir / "oil.ora"
        if not ora_path.is_file():
            raise ExportError(f"no raster or OpenRaster output found in {output_dir}")
        source = ora_path
        info = _extract_ora_merged_image(ora_path, target)

    with Image.open(target) as check:
        check.load()
        if check.format != "PNG":
            raise ExportError(f"final export is not actually a PNG: {target}")
        width, height, mode = check.width, check.height, check.mode
    result = {
        "schema": "painter_final_export_v1",
        "created_at": utc_now(),
        "path": str(target),
        "relative_path": "final.png",
        "source_path": str(source),
        "source_format": info["source_format"],
        "method": info["method"],
        "converted": bool(info["converted"]),
        "bytes": target.stat().st_size,
        "sha256": sha256_file(target),
        "width": width,
        "height": height,
        "mode": mode,
        "project_path": str(output_dir / "oil.ora") if (output_dir / "oil.ora").is_file() else None,
    }
    logger.event(
        "final_export_verified",
        f"final_png={target} source={source.name} source_format={info['source_format']} "
        f"method={info['method']} converted={info['converted']} size={width}x{height} "
        f"bytes={result['bytes']} sha256={result['sha256']}",
        final_png=str(target),
        source_path=str(source),
        source_format=info["source_format"],
        method=info["method"],
        converted=info["converted"],
        width=width,
        height=height,
        bytes=result["bytes"],
        sha256=result["sha256"],
    )
    return result

