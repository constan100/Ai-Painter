from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path


def main() -> int:
    """Run the Studio API and the Vite dev server together (Ctrl+C stops both)."""
    workspace = Path(__file__).resolve().parents[2]
    frontend = workspace / "frontend"
    npm = shutil.which("npm")
    if not (frontend / "package.json").is_file():
        print(f"Frontend not found at {frontend}", file=sys.stderr)
        return 1
    if not npm:
        print("npm was not found. Install Node.js, or run `uv run painter-studio` for the built UI.", file=sys.stderr)
        return 1
    if not (frontend / "node_modules").is_dir():
        print("Installing frontend dependencies (first run)...", flush=True)
        if subprocess.run([npm, "install"], cwd=frontend, check=False).returncode != 0:
            return 1
    print("Starting Painter Studio (API on :8765, UI on http://127.0.0.1:5173/ui/). Ctrl+C stops both.", flush=True)
    try:
        return subprocess.run([npm, "run", "dev:studio"], cwd=frontend, check=False).returncode
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
