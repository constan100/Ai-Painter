"""Batch game-asset maker: one cartoon object per image, cut out, shrunk and packed for mobile.

    painter-assets toaster "red kettle" "pumpkin" --size 256
    painter-assets --list objects.txt --variants 3 --out game-assets/kitchen

Each object is drawn by the local SDXL generator on a plain white background in the "cartoon game item"
style, the background is removed (a flood fill from the border, so white parts *inside* an outlined object
survive), the result is cropped to the object, scaled down to a phone-friendly size and written as a small
transparent PNG (or WebP). All items are also packed into one atlas with a Phaser/Unity-style JSON index.

Nothing here needs extra packages beyond Pillow.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops, ImageFilter

from .config import load_settings
from .image_generation import deterministic_seed, generate_with_lease
from .pipeline import new_run_dir
from .runlog import RunLogger
from .styles import compose_image_prompt
from .util import utc_now, write_json

ASSET_STYLE = "cartoon game item"
NEGATIVE = (
    "background scenery, floor, table, ground shadow, cast shadow, text, letters, watermark, signature, "
    "multiple objects, many objects, sticker sheet, collection, set, pattern, grid, icon pack, duplicate, cropped, cut off, "
    "face, eyes, smile, mouth, character, mascot, kawaii, person, hands, photo, blurry, noise"
)
GEN_SIDE = 1024


@dataclass(frozen=True)
class AssetRequest:
    name: str
    size: int

    @property
    def slug(self) -> str:
        return re.sub(r"[^a-z0-9]+", "-", self.name.lower()).strip("-") or "item"


def parse_objects(lines: list[str], default_size: int) -> list[AssetRequest]:
    """One object per entry. ``name @128`` overrides the size for that object; blank lines and # comments are skipped."""
    requests: list[AssetRequest] = []
    seen: dict[str, int] = {}
    for raw in lines:
        text = raw.strip()
        if not text or text.startswith("#"):
            continue
        size = default_size
        match = re.search(r"\s@(\d{2,4})$", text)
        if match:
            size = int(match.group(1))
            text = text[: match.start()].strip()
        if not text:
            continue
        request = AssetRequest(text, size)
        count = seen.get(request.slug, 0) + 1
        seen[request.slug] = count
        if count > 1:  # keep file names unique when the same object is listed twice
            request = AssetRequest(f"{text} {count}", size)
        requests.append(request)
    return requests


def asset_prompt(name: str) -> str:
    body = (
        f"only one {name} alone, a single item, centered, the whole object visible with a margin around it, three-quarter top-down view, "
        "isolated on a plain flat pure white background, no gradient, no vignette, no ground shadow, no text, no other objects."
    )
    return compose_image_prompt(body, ASSET_STYLE)


# ---- background removal -----------------------------------------------------------------------------


def _is_backdrop(pixel: tuple[int, int, int]) -> bool:
    """Light and nearly colourless: white paper, a grey vignette or a soft ground shadow, never an outline or paint."""
    return min(pixel) >= 105 and max(pixel) - min(pixel) <= 30


def cut_out(image: Image.Image, work_side: int = 512) -> Image.Image:
    """Return an RGBA copy whose backdrop (connected to the border) is transparent.

    The backdrop is found by a flood fill from the border that moves from pixel to pixel while the colour changes
    only slightly, so a grey vignette or a soft shadow is removed too, and it stops at the dark outline. White or
    pale parts *inside* an outlined object are not reachable and stay opaque.
    """
    rgb = image.convert("RGB")
    small = rgb.copy()
    small.thumbnail((work_side, work_side), Image.LANCZOS)
    width, height = small.size
    pixels = small.load()
    seen = bytearray(width * height)
    stack: list[tuple[int, int]] = []
    for x in range(width):
        stack += [(x, 0), (x, height - 1)]
    for y in range(height):
        stack += [(0, y), (width - 1, y)]
    stack = [(x, y) for x, y in stack if _is_backdrop(pixels[x, y])]
    for x, y in stack:
        seen[y * width + x] = 1
    while stack:
        x, y = stack.pop()
        here = pixels[x, y]
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= nx < width and 0 <= ny < height and not seen[ny * width + nx]:
                there = pixels[nx, ny]
                if _is_backdrop(there) and max(abs(there[0] - here[0]), abs(there[1] - here[1]), abs(there[2] - here[2])) <= 14:
                    seen[ny * width + nx] = 1
                    stack.append((nx, ny))
    background = Image.frombytes("L", (width, height), bytes(255 if value else 0 for value in seen))
    background = background.resize(rgb.size, Image.BILINEAR)
    alpha = ImageChops.invert(background)
    # Pull the edge in a pixel to drop the pale halo, then soften it so it scales cleanly.
    alpha = alpha.filter(ImageFilter.MinFilter(5)).filter(ImageFilter.GaussianBlur(1.0))
    alpha = alpha.point(lambda value: 0 if value < 40 else min(255, int(value * 1.15)))
    out = rgb.convert("RGBA")
    out.putalpha(alpha)
    return out


def fill_ratio(cutout: Image.Image) -> tuple[float, bool]:
    """(share of the frame the object covers, whether it touches the frame edge)."""
    alpha = cutout.getchannel("A")
    box = alpha.getbbox()
    if not box:
        return 0.0, True
    width, height = alpha.size
    touches = box[0] <= 1 or box[1] <= 1 or box[2] >= width - 1 or box[3] >= height - 1
    covered = sum(alpha.point(lambda value: 255 if value > 128 else 0).histogram()[255:]) / (width * height)
    return covered, touches


def piece_count(cutout: Image.Image, side: int = 96) -> int:
    """Separate blobs of any real size: a sheet of many objects has many, a single object has one or two."""
    alpha = cutout.getchannel("A").resize((side, side), Image.BILINEAR)
    data = alpha.tobytes()
    on = bytearray(1 if value > 100 else 0 for value in data)
    total = sum(on) or 1
    sizes: list[int] = []
    for start in range(side * side):
        if not on[start]:
            continue
        on[start] = 0
        stack, area = [start], 0
        while stack:
            cell = stack.pop()
            area += 1
            x, y = cell % side, cell // side
            for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if 0 <= nx < side and 0 <= ny < side and on[ny * side + nx]:
                    on[ny * side + nx] = 0
                    stack.append(ny * side + nx)
        sizes.append(area)
    return sum(1 for area in sizes if area >= total * 0.06)


def pick_best(cutouts: list[Image.Image]) -> int:
    """Prefer a candidate that is one complete object (not a sheet, not touching the edge) filling a good part of the frame."""
    best_index, best_score = 0, -1.0
    for index, cutout in enumerate(cutouts):
        covered, touches = fill_ratio(cutout)
        score = covered if 0.12 <= covered <= 0.75 else covered * 0.4
        if touches:
            score *= 0.25
        pieces = piece_count(cutout)
        if pieces > 2:
            score *= 0.15 / (pieces - 1)
        if score > best_score:
            best_index, best_score = index, score
    return best_index


def fit_to_box(cutout: Image.Image, size: int, pad: int = 2) -> Image.Image:
    """Crop to the object and scale it to fit a size x size box (aspect kept), premultiplied so edges stay clean."""
    box = cutout.getchannel("A").getbbox()
    if box:
        cutout = cutout.crop(box)
    inner = max(1, size - 2 * pad)
    scale = min(inner / cutout.width, inner / cutout.height)
    target = (max(1, round(cutout.width * scale)), max(1, round(cutout.height * scale)))
    r, g, b, a = cutout.split()
    premult = Image.merge("RGBA", (ImageChops.multiply(r, a), ImageChops.multiply(g, a), ImageChops.multiply(b, a), a))
    small = premult.resize(target, Image.LANCZOS)
    # Un-premultiply (channel * 255 / alpha) so semi-transparent edge pixels keep the object's colour, not black.
    alphas = small.getchannel("A").tobytes()
    channels = []
    for band in small.split()[:3]:
        data = bytes(min(255, (c * 255) // a) if a else 0 for c, a in zip(band.tobytes(), alphas))
        channels.append(Image.frombytes("L", target, data))
    result = Image.merge("RGBA", (*channels, small.getchannel("A")))
    canvas = Image.new("RGBA", (target[0] + 2 * pad, target[1] + 2 * pad), (0, 0, 0, 0))
    canvas.paste(result, (pad, pad))
    return canvas


def save_item(item: Image.Image, path: Path, fmt: str, palette: bool) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "webp":
        item.save(path, "WEBP", quality=88, method=6)
    else:
        out = item.quantize(colors=256, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE) if palette else item
        out.save(path, "PNG", optimize=True)
    return path.stat().st_size


# ---- atlas --------------------------------------------------------------------------------------------


def pack_atlases(
    items: list[tuple[str, Image.Image]], max_side: int = 2048, gap: int = 2
) -> list[tuple[Image.Image, dict[str, dict[str, int]]]]:
    """Shelf-pack items into as many atlas pages (each at most max_side wide and tall) as needed."""
    order = sorted(items, key=lambda entry: entry[1].height, reverse=True)
    pages: list[list[tuple[str, Image.Image, int, int]]] = []
    page: list[tuple[str, Image.Image, int, int]] = []
    x = y = shelf = 0
    for name, image in order:
        if image.width + gap > max_side or image.height + gap > max_side:
            raise ValueError(f"{name!r} ({image.width}x{image.height}) does not fit a {max_side}px atlas page")
        if x + image.width + gap > max_side:
            x, y, shelf = 0, y + shelf + gap, 0
        if y + image.height + gap > max_side:
            pages.append(page)
            page, x, y, shelf = [], 0, 0, 0
        page.append((name, image, x, y))
        x += image.width + gap
        shelf = max(shelf, image.height)
    if page:
        pages.append(page)
    result: list[tuple[Image.Image, dict[str, dict[str, int]]]] = []
    for entries in pages:
        width = max(px + img.width for _, img, px, _ in entries)
        height = max(py + img.height for _, img, _, py in entries)
        sheet = Image.new("RGBA", (_pot(width), _pot(height)), (0, 0, 0, 0))
        frames: dict[str, dict[str, int]] = {}
        for name, img, px, py in entries:
            sheet.paste(img, (px, py))
            frames[name] = {"x": px, "y": py, "w": img.width, "h": img.height}
        result.append((sheet, frames))
    return result


def _pot(value: int) -> int:
    size = 1
    while size < value:
        size *= 2
    return size


def atlas_json(image_name: str, sheet: Image.Image, frames: dict[str, dict[str, int]]) -> dict[str, Any]:
    """TexturePacker 'JSON Hash' layout, which Phaser, PixiJS and Godot importers read directly."""
    return {
        "frames": {
            name: {
                "frame": dict(frame),
                "rotated": False,
                "trimmed": False,
                "spriteSourceSize": {"x": 0, "y": 0, "w": frame["w"], "h": frame["h"]},
                "sourceSize": {"w": frame["w"], "h": frame["h"]},
            }
            for name, frame in frames.items()
        },
        "meta": {"image": image_name, "size": {"w": sheet.width, "h": sheet.height}, "scale": "1", "format": "RGBA8888"},
    }


def contact_sheet(items: list[tuple[str, Image.Image]], cell: int = 160, columns: int = 6) -> Image.Image:
    rows = (len(items) + columns - 1) // columns
    sheet = Image.new("RGB", (columns * cell, max(1, rows) * cell), (236, 228, 214))
    for index, (_, image) in enumerate(items):
        thumb = image.copy()
        thumb.thumbnail((cell - 16, cell - 16))
        sheet.paste(thumb, ((index % columns) * cell + (cell - thumb.width) // 2, (index // columns) * cell + (cell - thumb.height) // 2), thumb)
    return sheet


# ---- the batch ----------------------------------------------------------------------------------------


def run_batch(
    requests: list[AssetRequest],
    out_dir: Path,
    *,
    variants: int = 2,
    fmt: str = "png",
    palette: bool = True,
    seed: int | None = None,
    echo: bool = True,
    reuse: Path | None = None,
) -> dict[str, Any]:
    if not requests:
        raise ValueError("give at least one object")
    settings = load_settings()
    run_dir = new_run_dir(settings, "game-assets")
    logger = RunLogger(run_dir, echo=echo)
    out_dir.mkdir(parents=True, exist_ok=True)
    jobs: list[dict[str, Any]] = []
    for request in requests:
        for variant in range(1, variants + 1):
            jobs.append(
                {
                    "job_id": f"{request.slug}-v{variant}",
                    "prompt": asset_prompt(request.name),
                    "negative_prompt": NEGATIVE,
                    "seed": deterministic_seed("asset", request.slug, variant, seed if seed is not None else 0),
                    "width": GEN_SIDE,
                    "height": GEN_SIDE,
                    "highres_max_side": GEN_SIDE,
                    "steps": settings.imagegen_steps,
                    "guidance": settings.imagegen_guidance,
                    "output": str(run_dir / "raw" / f"{request.slug}-v{variant}.png"),
                    "style": ASSET_STYLE,
                }
            )
    # Resume after an interruption: pictures already drawn in an earlier run folder are used as they are.
    reuse_raw = (reuse / "raw") if reuse else None
    done_before = {job["job_id"] for job in jobs if reuse_raw and (reuse_raw / f"{job['job_id']}.png").is_file()}
    jobs = [job for job in jobs if job["job_id"] not in done_before]
    logger.event("assets_started", f"objects={len(requests)} variants={variants} jobs={len(jobs)} reused={len(done_before)} out={out_dir}")
    payload = generate_with_lease(settings, jobs, run_dir, logger) if jobs else {"jobs": []}
    ok = {str(item.get("job_id")): item for item in payload.get("jobs", []) if isinstance(item, dict) and item.get("ok")}
    ok.update({job_id: {} for job_id in done_before})
    finished: list[tuple[AssetRequest, Image.Image]] = []
    report: list[dict[str, Any]] = []
    for request in requests:
        cutouts: list[Image.Image] = []
        for variant in range(1, variants + 1):
            job_id = f"{request.slug}-v{variant}"
            raw = (reuse_raw / f"{job_id}.png") if job_id in done_before else run_dir / "raw" / f"{job_id}.png"
            if job_id in ok and raw.is_file():
                cutouts.append(cut_out(Image.open(raw)))
        if not cutouts:
            report.append({"name": request.name, "status": "failed"})
            continue
        best = pick_best(cutouts)
        item = fit_to_box(cutouts[best], request.size)
        file_path = out_dir / "items" / f"{request.slug}.{'webp' if fmt == 'webp' else 'png'}"
        size_bytes = save_item(item, file_path, fmt, palette)
        finished.append((request, item))
        report.append(
            {"name": request.name, "status": "ok", "file": str(file_path.relative_to(out_dir)), "pixels": [item.width, item.height], "bytes": size_bytes, "variant": best + 1}
        )
    pages = pack_atlases([(request.slug, item) for request, item in finished])
    atlas_files: list[str] = []
    for number, (sheet, frames) in enumerate(pages, start=1):
        suffix = "" if len(pages) == 1 else f"-{number}"
        image_name = f"atlas{suffix}.{'webp' if fmt == 'webp' else 'png'}"
        save_item(sheet, out_dir / image_name, fmt, palette)
        write_json(out_dir / f"atlas{suffix}.json", atlas_json(image_name, sheet, frames))
        atlas_files.append(image_name)
    if finished:
        contact_sheet([(request.slug, item) for request, item in finished]).save(out_dir / "contact-sheet.jpg", quality=88)
    manifest = {
        "schema": "painter_game_assets_v1",
        "created_at": utc_now(),
        "style": ASSET_STYLE,
        "format": fmt,
        "items": report,
        "atlases": atlas_files,
        "run_dir": str(run_dir),
    }
    write_json(out_dir / "manifest.json", manifest)
    logger.event("assets_finished", f"ok={sum(1 for r in report if r['status'] == 'ok')} failed={sum(1 for r in report if r['status'] != 'ok')}")
    return manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="painter-assets", description="Generate one cut-out cartoon image per game object, plus a sprite atlas.")
    parser.add_argument("objects", nargs="*", help='object names, e.g. toaster "red kettle"; add " @128" to a name for a smaller image')
    parser.add_argument("--list", type=Path, help="text file with one object per line (# comments allowed)")
    parser.add_argument("--size", type=int, default=256, help="longest side of each item in pixels (default 256)")
    parser.add_argument("--variants", type=int, default=2, help="candidates per object; the most complete one is kept (default 2)")
    parser.add_argument("--format", choices=["png", "webp"], default="png")
    parser.add_argument("--full-colour", action="store_true", help="keep full-colour PNGs instead of a 256-colour palette")
    parser.add_argument("--seed", type=int, help="change this to get different pictures for the same list")
    parser.add_argument("--resume-from", type=Path, help="an earlier run folder: pictures it already drew are reused, only the rest is generated")
    parser.add_argument("--out", type=Path, default=None, help="output folder (default game-assets/<first object>)")
    args = parser.parse_args(argv)
    lines = list(args.objects)
    if args.list:
        lines += args.list.read_text(encoding="utf-8").splitlines()
    requests = parse_objects(lines, args.size)
    if not requests:
        parser.error("give some objects, or --list a file")
    out_dir = args.out or Path("game-assets") / requests[0].slug
    manifest = run_batch(requests, out_dir, variants=max(1, args.variants), fmt=args.format, palette=not args.full_colour, seed=args.seed, reuse=args.resume_from)
    failed = [item["name"] for item in manifest["items"] if item["status"] != "ok"]
    print(f"\nWrote {len(manifest['items']) - len(failed)} items to {out_dir}")
    if failed:
        print("Failed: " + ", ".join(failed), file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
