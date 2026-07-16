"""One place that writes logs. Every event goes to two places:

- logs/events.jsonl: one JSON object per line, append-only. This is the source
  of truth the UI (ui/server.py) reads from.
- stdout: a short, human-readable line, so `python -m src.main` is pleasant to
  watch directly on the server without needing the UI at all.

Deliberately not using Python's `logging` module -- a flat JSONL file + one
small class is easier to follow end-to-end than configuring handlers/formatters.
"""

from __future__ import annotations

import json
import sys
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Some terminals (notably Windows cp1252 consoles) can't encode the emoji
# below and would crash the whole daemon on the first log line. Force UTF-8
# with a safe fallback instead of failing.
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except (AttributeError, ValueError):
    pass

_LEVEL_ICON = {
    "info": "  ",
    "success": "✅",
    "warning": "⚠️ ",
    "error": "❌",
    "action": "\U0001f527",  # tool/action taken (git commit, MCP call, etc.)
}


class EventLogger:
    def __init__(self, log_file: Path):
        self.log_file = log_file
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def event(
        self,
        workflow: str,
        message: str,
        *,
        repo: str | None = None,
        pr_number: int | None = None,
        level: str = "info",
        raw: Any = None,
    ) -> None:
        record = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "workflow": workflow,
            "repo": repo,
            "pr_number": pr_number,
            "level": level,
            "message": message,
            "raw": raw,
        }
        with self._lock:
            with open(self.log_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")

        icon = _LEVEL_ICON.get(level, "  ")
        scope = f"{repo}#{pr_number}" if pr_number else (repo or workflow)
        ts = datetime.now().strftime("%H:%M:%S")
        print(f"[{ts}] {icon} [{scope}] {message}")
