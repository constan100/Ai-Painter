from __future__ import annotations

import html
import json
import zipfile
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont, ImageOps


def _esc(value: object) -> str:
    return html.escape(str(value), quote=True)


def _font(size: int) -> ImageFont.ImageFont:
    for candidate in (
        "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ):
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _short(text: object, limit: int = 64) -> str:
    value = " ".join(str(text or "").split())
    return value if len(value) <= limit else value[: limit - 1].rstrip() + "…"


def build_contact_sheet(
    entries: list[dict[str, Any]],
    destination: Path,
    *,
    subject: str,
    style: str = "",
    oil_painting: bool = True,
) -> Path | None:
    """Create a labeled JPEG overview of completed generated-reference paintings."""
    usable = [
        entry for entry in entries
        if entry.get("final_png") and Path(str(entry["final_png"])).is_file()
    ]
    if not usable:
        return None
    count = len(usable)
    columns = 1 if count == 1 else (2 if count <= 4 else 3)
    rows = (count + columns - 1) // columns
    cell = 460 if count > 1 else 900
    gap = 22
    margin = 26
    header_height = 92
    label_height = 56
    width = margin * 2 + columns * cell + (columns - 1) * gap
    height = margin + header_height + rows * (cell + label_height + gap) + margin
    canvas = Image.new("RGB", (width, height), (16, 22, 28))
    draw = ImageDraw.Draw(canvas)
    title_font = _font(30)
    small_font = _font(18)
    draw.text((margin, margin), _short(subject, 90), fill=(236, 242, 247), font=title_font)
    subtitle = f"{'Painted oil' if oil_painting else 'Generated image'} contact sheet · {count} concept(s)"
    if style:
        subtitle += f" · style: {style}"
    draw.text((margin, margin + 42), _short(subtitle, 140), fill=(167, 182, 194), font=small_font)
    for index, entry in enumerate(usable):
        row, column = divmod(index, columns)
        x = margin + column * (cell + gap)
        y = margin + header_height + row * (cell + label_height + gap)
        draw.rounded_rectangle(
            (x - 5, y - 5, x + cell + 5, y + cell + label_height + 5),
            radius=12,
            fill=(25, 34, 43),
            outline=(51, 66, 79),
            width=1,
        )
        try:
            with Image.open(str(entry["final_png"])) as source:
                image = ImageOps.contain(source.convert("RGB"), (cell - 18, cell - 18), Image.Resampling.LANCZOS)
            px = x + (cell - image.width) // 2
            py = y + (cell - image.height) // 2
            canvas.paste(image, (px, py))
        except Exception:
            draw.text((x + 16, y + 16), "Image unavailable", fill=(255, 178, 157), font=small_font)
        label = f"{entry.get('provider') or entry.get('source')}: {entry.get('title') or ''}"
        draw.text((x + 12, y + cell + 8), _short(label, 68), fill=(232, 238, 243), font=small_font)
        meta = f"seed {entry.get('seed')}" if entry.get("seed") is not None else ""
        if entry.get("width") and entry.get("height"):
            meta += f" · {entry['width']}×{entry['height']}"
        if meta:
            draw.text((x + 12, y + cell + 31), meta[:90], fill=(114, 211, 197), font=small_font)
    destination.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(destination, format="JPEG", quality=92, optimize=False)
    return destination


def write_inspiration_board_html(run_dir: Path, board: dict[str, Any], destination: Path) -> Path:
    references = board.get("references") or []
    concepts = board.get("concepts") or []
    usage: dict[str, list[str]] = {}
    for concept in concepts:
        for board_id in concept.get("reference_board_ids") or []:
            usage.setdefault(str(board_id), []).append(str(concept.get("title") or concept.get("concept_id")))
    cards = []
    for reference in references:
        board_id = str(reference.get("board_id") or "")
        thumb = str(reference.get("thumbnail") or "")
        used = usage.get(board_id, [])
        used_html = (
            '<div class="used">Inspired: ' + _esc(" · ".join(used)) + "</div>"
            if used else '<div class="used muted">Board reserve</div>'
        )
        cards.append(
            f"""
<article class="ref">
  <a href="{_esc(reference.get('source_page_url',''))}" target="_blank" rel="noopener"><img src="{_esc(thumb)}" alt="{_esc(reference.get('title',''))}" loading="lazy"></a>
  <div class="refmeta">
    <div class="source">{_esc(reference.get('provider_label') or reference.get('provider'))} · {_esc(board_id)}</div>
    <div class="title">{_esc(reference.get('title'))}</div>
    {used_html}
  </div>
</article>"""
        )
    concept_cards = []
    for concept in concepts:
        concept_cards.append(
            f'<span class="chip">{_esc(concept.get("title") or concept.get("concept_id"))}'
            f' <small>{len(concept.get("reference_board_ids") or [])} ideas</small></span>'
        )
    style = _esc(board.get("style") or "")
    subject = _esc(board.get("subject") or board.get("theme") or "")
    page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{subject} - inspiration board</title>
<style>
:root {{ color-scheme:dark; --bg:#10151a; --panel:#1a232b; --text:#e9eef3; --muted:#a9b6c2; --accent:#72d3c5; --line:#33424f; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; background:var(--bg); color:var(--text); font-family:"Segoe UI",Arial,sans-serif; }}
main {{ max-width:1600px; margin:0 auto; padding:24px; }}
h1 {{ margin:0 0 6px; font-size:25px; }}
h2 {{ margin:28px 0 12px; font-size:17px; color:var(--muted); }}
.muted {{ color:var(--muted); }}
.top {{ display:flex; flex-wrap:wrap; justify-content:space-between; gap:12px; align-items:flex-start; }}
.links a {{ color:var(--accent); margin-left:14px; }}
.chips {{ display:flex; flex-wrap:wrap; gap:9px; }}
.chip {{ background:var(--panel); border:1px solid var(--line); border-radius:999px; padding:7px 12px; }}
.chip small {{ color:var(--muted); }}
.grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(220px,1fr)); gap:14px; }}
.ref {{ background:var(--panel); border:1px solid var(--line); border-radius:11px; overflow:hidden; }}
.ref > a {{ display:block; background:#0b1014; aspect-ratio:4/3; overflow:hidden; }}
.ref img {{ display:block; width:100%; height:100%; object-fit:cover; }}
.refmeta {{ padding:10px 11px 12px; }}
.source {{ color:var(--accent); font-size:11px; text-transform:uppercase; letter-spacing:.03em; font-weight:650; }}
.title {{ font-size:13px; line-height:1.35; margin-top:4px; overflow-wrap:anywhere; }}
.used {{ margin-top:7px; color:#c6f8ef; font-size:11px; line-height:1.35; }}
</style></head>
<body><main>
  <div class="top"><div><h1>{subject}</h1><div class="muted">Shared inspiration board · style: {style}</div></div>
  <div class="links"><a href="live.html">Painting gallery</a><a href="result.json">result.json</a><a href="run.log">run.log</a></div></div>
  <h2>Concepts</h2><div class="chips">{''.join(concept_cards) if concept_cards else '<span class="muted">No concepts assigned.</span>'}</div>
  <h2>Reference thumbnails ({len(references)})</h2><div class="grid">{''.join(cards)}</div>
</main></body></html>
"""
    destination.write_text(page, encoding="utf-8", newline="\n")
    return destination


def build_output_bundle(
    run_dir: Path,
    result: dict[str, Any],
    destination: Path,
    *,
    contact_sheet: Path | None = None,
) -> Path:
    """Zip the final paintings, generated refs, briefs, metadata, and optional sheet."""
    topic = str(result.get("subject") or result.get("theme") or "")
    oil_painting = bool(result.get("oil_painting", True))
    lines = [
        "Painter Loop — inspiration generation output bundle",
        f"Run: {run_dir.name}",
        f"Subject: {topic}",
        f"Style: {result.get('style', '')}",
        "",
        (
            "Each final painting was made by Hydrogen Brush from an AI-generated reference."
            if oil_painting
            else "Each final image is the VLM-selected AI-generated reference. Oil painting was skipped for this run."
        ),
        "The diffusion worker received written prompts only; source photos were used only for inspiration.",
        "",
        "Concepts:",
    ]
    for painting in result.get("paintings") or []:
        lines.extend(
            [
                f"- {painting.get('provider')}: {painting.get('title')}",
                f"  seed: {painting.get('seed')}",
                f"  prompt: {painting.get('image_prompt', '')}",
                f"  final: {painting.get('relative_final_png', '')}",
            ]
        )
    readme = "\n".join(lines) + "\n"
    destination.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("README.txt", readme)
        top_files = [
            ("result.json", run_dir / "result.json"),
            ("run.log", run_dir / "run.log"),
            ("inspiration_board.json", run_dir / "inspiration_board.json"),
            ("inspiration_board.html", run_dir / "inspiration_board.html"),
        ]
        if contact_sheet and contact_sheet.is_file():
            top_files.append((contact_sheet.name, contact_sheet))
        for name, path in top_files:
            if path.is_file():
                archive.write(path, name)
        for concept in result.get("concepts") or []:
            if concept.get("status") != "completed":
                continue
            concept_id = str(concept.get("concept_id") or "")
            source_dir = Path(str(concept.get("source_dir") or ""))
            if not concept_id or not source_dir.is_dir():
                continue
            wanted = [
                "final.png",
                "download/reference.png",
                "download/reference.json",
                "brief.json",
                "generated_selection.json",
                "result.json",
                "hydrogen/oil.ora",
            ]
            for relative in wanted:
                path = source_dir / relative
                if not path.is_file():
                    continue
                arcname = f"concepts/{concept_id}/{relative}"
                compression = zipfile.ZIP_STORED if path.suffix.lower() in {".png", ".ora", ".jpg", ".jpeg"} else zipfile.ZIP_DEFLATED
                archive.write(path, arcname, compress_type=compression)
    return destination
