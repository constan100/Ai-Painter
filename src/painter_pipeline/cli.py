from __future__ import annotations

import argparse
import sys
from typing import Sequence

from .pipeline import PipelineFailure, run_pipeline


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="painter-loop",
        description=(
            "Let the local LLM propose photo ideas, choose one by number, then search, "
            "license-check, select, paint, and export automatically with Hydrogen Brush."
        ),
    )
    parser.add_argument(
        "theme",
        nargs="?",
        help='optional known theme/query; if omitted the local LLM proposes numbered photo ideas',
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
    try:
        result = run_pipeline(
            args.theme,
            mode_override=args.mode,
            echo=not args.quiet,
            argv=["painter-loop", *list(argv if argv is not None else sys.argv[1:])],
            idea_count=args.ideas,
            idea_number=args.idea_number,
            open_viewer=False if args.no_browser else None,
            paint_max_side=args.resolution,
        )
    except PipelineFailure as exc:
        print(f"\nFAILED: {exc}", file=sys.stderr)
        print(f"Run directory: {exc.run_dir}", file=sys.stderr)
        print(f"Run log: {exc.run_dir / 'run.log'}", file=sys.stderr)
        return 2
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
