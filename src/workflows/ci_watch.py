"""Flow #2: watch each open PR's checks; on failure, find the root cause and
fix it on the same branch. Bounded by cfg.max_fix_attempts per PR."""

from __future__ import annotations

from pathlib import Path

from src import claude_runner, git_ops
from src.config import Config
from src.github_client import GitHubClient
from src.logger import EventLogger
from src.state_store import StateStore

WORKFLOW = "ci_watch"
PROMPTS_DIR = Path(__file__).resolve().parent.parent.parent / "prompts"
PROMPT_TEMPLATE = (PROMPTS_DIR / "ci_failure_fix.md").read_text(encoding="utf-8")


def check_repo(repo: str, cfg: Config, gh: GitHubClient, state: StateStore, logger: EventLogger) -> None:
    for pr in gh.list_open_pull_requests(repo):
        pr_number = pr["number"]
        head_sha = pr["head"]["sha"]
        branch = pr["head"]["ref"]

        failed_run = next(
            (
                cr
                for cr in gh.list_check_runs_for_ref(repo, head_sha)
                if cr.get("status") == "completed" and cr.get("conclusion") == "failure"
            ),
            None,
        )
        if failed_run is None:
            continue

        if state.is_check_run_handled(repo, failed_run["id"]):
            continue

        attempts = state.fix_attempts(repo, pr_number)
        if attempts >= cfg.max_fix_attempts:
            logger.event(
                WORKFLOW,
                f"Check '{failed_run['name']}' still failing after {attempts} attempts -- needs a human.",
                repo=repo,
                pr_number=pr_number,
                level="error",
            )
            state.mark_check_run_handled(repo, failed_run["id"])
            gh.post_issue_comment(
                repo,
                pr_number,
                f"⚠️ I tried {attempts} times but couldn't fix the failing check "
                f"'{failed_run['name']}' automatically. This needs a human look.",
            )
            continue

        logger.event(WORKFLOW, f"Check '{failed_run['name']}' failed, investigating...", repo=repo, pr_number=pr_number, level="warning")

        log_tail = gh.get_failure_log_tail(repo, head_sha)

        dest = cfg.workspace_dir / repo.replace("/", "__") / f"pr-{pr_number}"
        try:
            git_ops.prepare_clone(gh.clone_url(repo), branch, dest)
        except Exception as exc:  # noqa: BLE001
            logger.event(WORKFLOW, f"Failed to clone branch {branch}: {exc}", repo=repo, pr_number=pr_number, level="error")
            continue

        attempt_number = state.increment_fix_attempts(repo, pr_number)

        prompt = PROMPT_TEMPLATE.format(
            pr_number=pr_number,
            pr_title=pr["title"],
            repo=repo,
            branch=branch,
            check_name=failed_run["name"],
            conclusion=failed_run.get("conclusion", "failure"),
            log_tail=log_tail or "(no log tail available -- use the GitHub MCP tools to fetch it)",
            attempt_number=attempt_number,
            max_fix_attempts=cfg.max_fix_attempts,
        )

        result = claude_runner.run(prompt, cwd=dest, cfg=cfg, logger=logger, repo=repo, pr_number=pr_number, workflow=WORKFLOW)

        state.mark_check_run_handled(repo, failed_run["id"])
        if result.success:
            state.reset_fix_attempts(repo, pr_number)
        logger.event(WORKFLOW, f"Done: {result.summary}", repo=repo, pr_number=pr_number, level="success" if result.success else "warning")
