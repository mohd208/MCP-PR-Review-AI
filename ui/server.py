"""Local read-only dashboard. Run with:

    uvicorn ui.server:app --reload --port 8000

Reads logs/events.jsonl (written by src/logger.py) and serves it as JSON to a
plain HTML/JS page -- no build step, no framework, so it's easy to read end to
end. This process never talks to GitHub or Claude; it only tails a log file.
"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import FastAPI, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

PROJECT_ROOT = Path(__file__).resolve().parent.parent
LOG_FILE = PROJECT_ROOT / "logs" / "events.jsonl"
STATIC_DIR = Path(__file__).resolve().parent / "static"

app = FastAPI(title="PR-Reviewer-Agent-MCP Dashboard")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/api/events")
def get_events(limit: int = Query(500, le=5000)) -> list[dict]:
    """Returns the most recent `limit` events, oldest first, ready to render."""
    if not LOG_FILE.exists():
        return []

    events: list[dict] = []
    with open(LOG_FILE, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                continue

    return events[-limit:]
