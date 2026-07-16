"""Wraps the `claude` CLI as a subprocess. This is the ONLY place in the
project that spends LLM tokens or talks to Claude -- everything upstream of
this (github_client.py, workflows/*.py) is plain deterministic Python.

Why the CLI and not the API: the whole point is to ride your existing
`claude` login / Claude Pro subscription on the server, not add a separate
billed API key.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from src.config import Config
from src.logger import EventLogger


@dataclass
class ClaudeResult:
    success: bool
    summary: str
    raw_final_text: str
    cost_usd: float | None


def render_mcp_config(cfg: Config) -> Path:
    """Substitutes ${GITHUB_TOKEN} into a temp copy of config/mcp.json.

    Rendering to a temp file (instead of relying on the CLI to expand env vars,
    or baking the token into the checked-in template) keeps the real token out
    of any file that lives in the repo, while still giving Claude a working
    GitHub MCP connection for this one run.
    """
    template = cfg.mcp_config_template.read_text(encoding="utf-8")
    rendered = template.replace("${GITHUB_TOKEN}", cfg.github_token)

    tmp = tempfile.NamedTemporaryFile(
        mode="w", suffix=".mcp.json", delete=False, encoding="utf-8"
    )
    tmp.write(rendered)
    tmp.close()
    return Path(tmp.name)


def _describe_tool_use(name: str, tool_input: dict) -> str:
    """Turns a raw tool_use block into one short, human-readable line."""
    if name == "Edit" or name == "Write":
        return f"✏️ edited {tool_input.get('file_path', '?')}"
    if name == "Read":
        return f"\U0001f4d6 read {tool_input.get('file_path', '?')}"
    if name in ("Grep", "Glob"):
        return f"\U0001f50d searched for '{tool_input.get('pattern', '?')}'"
    if name == "Bash":
        cmd = tool_input.get("command", "?")
        return f"▶ ran: {cmd}"
    if name.startswith("mcp__github__"):
        tool = name.replace("mcp__github__", "")
        return f"\U0001f527 MCP github.{tool}({tool_input})"
    return f"\U0001f527 used tool {name}({tool_input})"


def run(
    prompt: str,
    *,
    cwd: Path,
    cfg: Config,
    logger: EventLogger,
    repo: str,
    pr_number: int,
    workflow: str,
) -> ClaudeResult:
    if shutil.which("claude") is None:
        raise RuntimeError(
            "`claude` CLI not found on PATH. Install/login Claude Code on this "
            "server first (this project does not bundle it)."
        )

    mcp_config_path = render_mcp_config(cfg)

    cmd = [
        "claude",
        "-p",
        prompt,
        "--mcp-config",
        str(mcp_config_path),
        "--output-format",
        "stream-json",
        "--verbose",
        "--allowedTools",
        cfg.allowed_tools,
    ]
    if cfg.claude_model:
        cmd += ["--model", cfg.claude_model]

    logger.event(workflow, "Starting Claude Code session...", repo=repo, pr_number=pr_number, level="action")

    final_text = ""
    cost_usd: float | None = None

    try:
        proc = subprocess.Popen(
            cmd,
            cwd=str(cwd),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        )
        assert proc.stdout is not None
        for line in proc.stdout:
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue  # non-JSON noise on stdout, ignore

            _handle_stream_event(event, logger, repo=repo, pr_number=pr_number, workflow=workflow)

            if event.get("type") == "result":
                final_text = event.get("result", "") or final_text
                cost_usd = event.get("total_cost_usd")

        stderr_output = proc.stderr.read() if proc.stderr else ""
        proc.wait()

        if proc.returncode != 0:
            logger.event(
                workflow,
                f"claude CLI exited with code {proc.returncode}: {stderr_output[-500:]}",
                repo=repo,
                pr_number=pr_number,
                level="error",
            )
            return ClaudeResult(success=False, summary="Claude CLI process failed.", raw_final_text=final_text, cost_usd=cost_usd)
    finally:
        mcp_config_path.unlink(missing_ok=True)

    summary_line = next(
        (l for l in final_text.splitlines() if l.startswith(("FIXED:", "CLEAN:", "UNRESOLVED:"))),
        final_text[:200],
    )
    success = not summary_line.startswith("UNRESOLVED:")

    logger.event(
        workflow,
        f"Session finished ({'cost $%.4f' % cost_usd if cost_usd else 'cost unknown'}): {summary_line}",
        repo=repo,
        pr_number=pr_number,
        level="success" if success else "warning",
    )

    return ClaudeResult(success=success, summary=summary_line, raw_final_text=final_text, cost_usd=cost_usd)


def _handle_stream_event(event: dict, logger: EventLogger, *, repo: str, pr_number: int, workflow: str) -> None:
    """Best-effort translation of one stream-json line into a log line.

    The exact stream-json schema can shift between CLI versions, so this is
    deliberately defensive: unrecognized shapes are just skipped rather than
    raising, and the raw event is always preserved in logs/events.jsonl via
    the `raw=` field for anyone who needs the exact payload.
    """
    etype = event.get("type")

    if etype == "assistant":
        for block in event.get("message", {}).get("content", []):
            if block.get("type") == "text" and block.get("text", "").strip():
                logger.event(workflow, block["text"].strip()[:300], repo=repo, pr_number=pr_number, level="info", raw=event)
            elif block.get("type") == "tool_use":
                msg = _describe_tool_use(block.get("name", "?"), block.get("input", {}))
                logger.event(workflow, msg, repo=repo, pr_number=pr_number, level="action", raw=event)
