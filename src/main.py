"""Entry point. `python -m src.main`

A plain polling loop: every `poll_interval_seconds`, for every configured repo,
run all three detection flows in order. Each flow is cheap (a handful of REST
calls) except when it actually finds new work, at which point it's the one
that invokes Claude. This file has no GitHub or Claude logic itself -- it only
wires config + client + state + logger into the three workflow modules.
"""

from __future__ import annotations

import time

from src.config import load_config
from src.github_client import GitHubClient
from src.logger import EventLogger
from src.state_store import StateStore
from src.workflows import ci_watch, post_merge_watch, pr_review


def main() -> None:
    cfg = load_config()
    gh = GitHubClient(cfg.github_token)
    state = StateStore(cfg.state_file)
    logger = EventLogger(cfg.log_file)

    logger.event("main", f"Starting. Watching: {', '.join(cfg.repos)} (every {cfg.poll_interval_seconds}s)")

    while True:
        for repo in cfg.repos:
            for flow in (pr_review, ci_watch, post_merge_watch):
                try:
                    flow.check_repo(repo, cfg, gh, state, logger)
                except Exception as exc:  # noqa: BLE001 - one bad poll must not kill the daemon
                    logger.event(flow.WORKFLOW, f"Unexpected error: {exc}", repo=repo, level="error")
        time.sleep(cfg.poll_interval_seconds)


if __name__ == "__main__":
    main()
