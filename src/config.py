"""Loads config/config.yaml + .env into one plain object. Nothing else in this
project reads YAML or env vars directly -- this is the single source of truth."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import yaml
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent


@dataclass
class Config:
    repos: list[str]
    poll_interval_seconds: int
    max_fix_attempts: int
    claude_model: str
    allowed_tools: str
    default_branch: str
    workspace_dir: Path
    log_file: Path
    state_file: Path
    github_token: str
    mcp_config_template: Path = field(default_factory=lambda: PROJECT_ROOT / "config" / "mcp.json")
    prompts_dir: Path = field(default_factory=lambda: PROJECT_ROOT / "prompts")


def load_config(config_path: str | Path = PROJECT_ROOT / "config" / "config.yaml") -> Config:
    load_dotenv(PROJECT_ROOT / ".env")

    with open(config_path, "r", encoding="utf-8") as f:
        raw = yaml.safe_load(f)

    token = os.environ.get("GITHUB_TOKEN", "")
    if not token:
        raise RuntimeError(
            "GITHUB_TOKEN is not set. Copy .env.example to .env and fill in a token."
        )

    return Config(
        repos=raw["repos"],
        poll_interval_seconds=int(raw.get("poll_interval_seconds", 60)),
        max_fix_attempts=int(raw.get("max_fix_attempts", 3)),
        claude_model=raw.get("claude_model", "") or "",
        allowed_tools=raw.get("allowed_tools", "Read,Grep,Glob,Edit,Bash(git *)"),
        default_branch=raw.get("default_branch", "main"),
        workspace_dir=PROJECT_ROOT / raw.get("workspace_dir", "workspace"),
        log_file=PROJECT_ROOT / raw.get("log_file", "logs/events.jsonl"),
        state_file=PROJECT_ROOT / raw.get("state_file", "state/state.json"),
        github_token=token,
    )
