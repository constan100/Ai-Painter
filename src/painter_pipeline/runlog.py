from __future__ import annotations

import json
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class RunLogger:
    """Write the same events to a readable run.log and a structured JSONL file."""

    def __init__(self, run_dir: Path, *, echo: bool = True) -> None:
        self.run_dir = run_dir
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.log_path = run_dir / "run.log"
        self.events_path = run_dir / "events.jsonl"
        self.echo = echo
        self._lock = threading.Lock()

    def event(self, event: str, message: str = "", **data: Any) -> dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
        record: dict[str, Any] = {"ts": now, "event": event}
        if message:
            record["message"] = " ".join(str(message).split())
        record.update(data)
        line = f"{now} {event.upper():22}"
        if message:
            line += f" {' '.join(str(message).split())}"
        with self._lock:
            with self.events_path.open("a", encoding="utf-8", newline="\n") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            with self.log_path.open("a", encoding="utf-8", newline="\n") as handle:
                handle.write(line + "\n")
            if self.echo:
                console_line = f"[{event}] {record.get('message', '')}".rstrip()
                try:
                    print(console_line, flush=True)
                except UnicodeEncodeError:
                    encoding = sys.stdout.encoding or "ascii"
                    print(console_line.encode(encoding, "backslashreplace").decode(encoding, "replace"), flush=True)
        return record
