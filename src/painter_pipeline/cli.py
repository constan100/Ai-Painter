from __future__ import annotations

import argparse
import sys
from typing import Sequence

from .config import MAX_CONCEPTS
from .inspiration_pipeline import run_inspiration_pipeline
from .pipeline import PipelineFailure, run_pipeline
from .providers import parse_source_ids


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="painter-loop",
        description=(
            "Give a subject (or let the local LLM propose ideas). Gather inspiration from "
            "key-free sources onto a shared board, write new cross-source concepts, generate "
            "original references locally, then paint the generated references in parallel."
        ),
    )
    parser.add_argument(
        "theme",
        nargs="?",
        help='what to paint, e.g. "a lighthouse on a cliff"; if omitted the local LLM proposes numbered photo ideas',
    )
    parser.add_argument(
        "--mode",
        choices=["text", "vlm"],
        default=None,
        help="override PAINTER_SELECTION_MODE for this run (default: vlm)",
    )
    parser.add_argument("--quiet", action="store_true", help="write logs but do not echo events to the console")
    parser.add_argument(
        "--ideas",
        type=int,
        default=None,
        metavar="N",
        help="number of photo ideas to generate when no theme is supplied (default: 5)",
    )
    parser.add_argument(
        "--idea-number",
        type=int,
        default=None,
        metavar="N",
        help="preselect idea N instead of waiting for typed input (for automation/tests)",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="run the localhost live viewer but do not open a browser automatically",
    )
    parser.add_argument(
        "--resolution",
        type=int,
        default=None,
        metavar="PIXELS",
        help="maximum painted image side in pixels (default: 1600; use 900 for the old size)",
    )
    parser.add_argument(
        "--sources",
        default=None,
        metavar="LIST",
        help="comma-separated inspiration sources: wikimedia_commons,openverse,met,artic,cleveland,nasa,loc,rijksmuseum,internet_archive (aliases: commons,met,aic,cma,rijks,ia)",
    )
    parser.add_argument(
        "--parallel",
        type=int,
        default=None,
        metavar="N",
        help="maximum paintings to render simultaneously (default: 4)",
    )
    parser.add_argument(
        "--oil-painting",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="paint the chosen generated references with Hydrogen Brush (default: off; use the generated image as final)",
    )
    parser.add_argument(
        "--style",
        default=None,
        metavar="STYLE",
        help='visual style, e.g. moody, cinematic, impressionist, minimalist, vibrant; default: expressive painterly oil study',
    )
    parser.add_argument(
        "--aspect",
        choices=["auto", "landscape", "portrait", "square"],
        default=None,
        help="generated reference aspect ratio (default: auto, chosen by the VLM)",
    )
    parser.add_argument(
        "--concepts",
        type=int,
        default=None,
        metavar="N",
        help=f"number of cross-source concepts to generate and paint, 1 to {MAX_CONCEPTS} (default: 1)",
    )
    parser.add_argument(
        "--ui",
        action="store_true",
        help="open the local interactive studio instead of starting a CLI run",
    )
    parser.add_argument(
        "--resume-run",
        metavar="RUN_ID",
        help="resume a shared-board run from its saved generated-reference checkpoint",
    )
    parser.add_argument(
        "--single-source",
        action="store_true",
        help="use the original Commons-only single-painting flow",
    )
    parser.add_argument("--show-config", action="store_true", help="print effective non-secret settings and exit")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            try:
                reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    if args.show_config:
        import json

        from .config import load_settings

        settings = load_settings(mode_override=args.mode)
        print(json.dumps(settings.to_public_dict(), ensure_ascii=False, indent=2))
        return 0
    if args.theme is not None and args.idea_number is not None:
        parser.error("--idea-number is only valid when no theme is supplied")
    if args.theme is not None and args.ideas is not None:
        parser.error("--ideas is only valid when no theme is supplied")
    if args.ideas is not None and args.ideas < 1:
        parser.error("--ideas must be at least 1")
    if args.idea_number is not None and args.idea_number < 1:
        parser.error("--idea-number must be at least 1")
    if args.resolution is not None and args.resolution < 256:
        parser.error("--resolution must be at least 256 pixels")
    if args.parallel is not None and args.parallel < 1:
        parser.error("--parallel must be at least 1")
    if args.concepts is not None and not 1 <= args.concepts <= MAX_CONCEPTS:
        parser.error(f"--concepts must be between 1 and {MAX_CONCEPTS}")
    if args.single_source and args.sources is not None:
        parser.error("--sources cannot be combined with --single-source")
    if args.single_source and args.parallel is not None:
        parser.error("--parallel cannot be combined with --single-source")
    if args.single_source and any(value is not None for value in (args.style, args.aspect, args.concepts)):
        parser.error("--style, --aspect, and --concepts cannot be combined with --single-source")
    if args.single_source and args.ui:
        parser.error("--ui cannot be combined with --single-source")
    if args.resume_run and (
        args.theme is not None
        or args.single_source
        or args.ui
        or args.sources is not None
        or args.parallel is not None
        or args.style is not None
        or args.aspect is not None
        or args.concepts is not None
        or args.oil_painting is not None
        or args.resolution is not None
        or args.ideas is not None
        or args.idea_number is not None
    ):
        parser.error("--resume-run cannot be combined with run options")
    if args.ui:
        if args.theme is not None:
            parser.error("--ui opens the studio; enter the subject in the web page")
        from .studio import serve_studio

        return serve_studio(open_browser=not args.no_browser)
    sources: list[str] | None = None
    if args.sources is not None:
        try:
            sources = parse_source_ids(args.sources)
        except ValueError as exc:
            parser.error(str(exc))
    try:
        if args.resume_run:
            from pathlib import Path

            from .config import load_settings
            from .resume import resume_inspiration_run

            settings = load_settings(mode_override=args.mode)
            run_dir = (settings.runs_dir / args.resume_run).resolve()
            try:
                run_dir.relative_to(settings.runs_dir.resolve())
            except ValueError:
                parser.error("--resume-run must be a run ID inside the configured runs directory")
            if not run_dir.is_dir() or Path(args.resume_run).name != args.resume_run:
                parser.error(f"run not found: {args.resume_run}")
            result = resume_inspiration_run(run_dir, echo=not args.quiet)
            print(f"\nRESUMED {result.get('status', '').upper()}")
            print(f"Run:            {run_dir}")
            print(f"Contact sheet:  {result.get('artifacts', {}).get('contact_sheet')}")
            print(f"Download ZIP:   {result.get('artifacts', {}).get('output_zip')}")
            return 0
        common = dict(
            mode_override=args.mode,
            echo=not args.quiet,
            argv=["painter-loop", *list(argv if argv is not None else sys.argv[1:])],
            idea_count=args.ideas,
            idea_number=args.idea_number,
            open_viewer=False if args.no_browser else None,
            paint_max_side=args.resolution,
        )
        if args.single_source:
            result = run_pipeline(args.theme, **common)
        else:
            result = run_inspiration_pipeline(
                args.theme,
                concurrency=args.parallel,
                source_ids=sources,
                style=args.style,
                aspect=args.aspect,
                concept_count=args.concepts,
                oil_painting=args.oil_painting,
                **common,
            )
    except PipelineFailure as exc:
        print(f"\nFAILED: {exc}", file=sys.stderr)
        print(f"Run directory: {exc.run_dir}", file=sys.stderr)
        print(f"Run log: {exc.run_dir / 'run.log'}", file=sys.stderr)
        return 2
    if result.get("schema") == "painter_inspiration_result_v2":
        print("\nCOMPLETED" if result.get("status") == "completed" else f"\n{str(result.get('status')).upper()}")
        print(f"Subject:        {result.get('subject') or result.get('theme')}")
        print(f"Style:          {result.get('style')}")
        print(f"Gallery:        {result.get('artifacts', {}).get('live_html')}")
        print(f"Board:          {result.get('artifacts', {}).get('inspiration_board_html')}")
        print(f"Contact sheet:  {result.get('artifacts', {}).get('contact_sheet')}")
        print(f"Download ZIP:   {result.get('artifacts', {}).get('output_zip')}")
        print(f"Imagegen log:   {result.get('artifacts', {}).get('imagegen_log')}")
        print(f"Run log:        {result.get('artifacts', {}).get('run_log')}")
        print(f"Result JSON:    {result.get('artifacts', {}).get('result_json')}")
        paintings = result.get("paintings") or []
        for index, painting in enumerate(paintings, start=1):
            print(f"\nPainting {index}/{len(paintings)} — {painting.get('provider')}")
            print(f"  Generated ref: {painting.get('generated_reference')}")
            print(f"  Seed:          {painting.get('seed')}")
            print(f"  Title:         {painting.get('title')}")
            print(f"  Final PNG:     {painting.get('final_png')}")
            print(f"  Project ORA:   {painting.get('painted_ora')}")
            print(f"  Inspired by:   {len(painting.get('reference_urls') or [])} source reference(s)")
        summary = result.get("summary") or {}
        print(
            f"\nOriginal references painted: {summary.get('completed_paintings', len(paintings))}/"
            f"{summary.get('concepts_planned', len(paintings))} with "
            f"{summary.get('parallel_workers', 0)} parallel worker(s). "
            f"Imagegen device: {summary.get('imagegen_device')}."
        )
        if summary.get("failed_concepts"):
            print(f"Failed concepts: {', '.join(summary['failed_concepts'])}")
        if summary.get("failed_sources"):
            print(f"Failed sources: {', '.join(summary['failed_sources'])}")
        if summary.get("skipped_sources"):
            print(f"Skipped sources: {', '.join(summary['skipped_sources'])}")
        return 0
    if result.get("schema") == "painter_multi_source_result_v1":
        print("\nCOMPLETED" if result.get("status") == "completed" else f"\n{str(result.get('status')).upper()}")
        print(f"Subject:        {result.get('subject') or result.get('theme')}")
        print(f"Gallery:        {result.get('artifacts', {}).get('live_html')}")
        print(f"Run log:        {result.get('artifacts', {}).get('run_log')}")
        print(f"Result JSON:    {result.get('artifacts', {}).get('result_json')}")
        paintings = result.get("paintings") or []
        for index, painting in enumerate(paintings, start=1):
            print(f"\nPainting {index}/{len(paintings)} — {painting.get('provider')}")
            print(f"  Title:        {painting.get('title')}")
            print(f"  Final PNG:    {painting.get('final_png')}")
            print(f"  Project ORA:  {painting.get('painted_ora')}")
            print(f"  Source:       {painting.get('source_url')}")
            print(f"  License:      {(painting.get('license') or {}).get('license_name')} ({(painting.get('license') or {}).get('license_id')})")
        summary = result.get("summary") or {}
        print(
            f"\nWinners painted: {summary.get('completed_paintings', len(paintings))}/{summary.get('selected_sources', len(paintings))} "
            f"with {summary.get('parallel_workers', 0)} parallel worker(s)."
        )
        if summary.get("failed_sources"):
            print(f"Failed sources: {', '.join(summary['failed_sources'])}")
        if summary.get("skipped_sources"):
            print(f"Skipped sources: {', '.join(summary['skipped_sources'])}")
        return 0
    chosen = result["chosen"]
    print("\nCOMPLETED")
    idea = (result.get("idea_selection") or {}).get("idea")
    if idea:
        print(f"Idea chosen:    {idea['number']}. {idea['title']}")
    print(f"Final PNG:      {result['artifacts']['final_png']}")
    print(f"Painted PNG:    {result['artifacts']['painted_png']}")
    print(f"Project ORA:    {result['artifacts']['painted_ora']}")
    print(f"Live view:      {result['artifacts']['live_html']}")
    print(f"Run log:        {result['artifacts']['run_log']}")
    print(f"Chosen URL:     {chosen['source_url']}")
    print(f"License:        {chosen['license'].get('license_name')} ({chosen['license'].get('license_id')})")
    print(f"Rationale:      {chosen['rationale']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
