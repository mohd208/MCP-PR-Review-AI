"""Flow #1: review new/updated open PRs and fix real issues on the same branch."""

from __future__ import annotations

from pathlib import Path

from src import claude_runner, git_ops
from src.config import Config
from src.github_client import GitHubClient
from src.logger import EventLogger
from src.state_store import StateStore

WORKFLOW = "pr_review"
PROMPTS_DIR = Path(__file__).resolve().parent.parent.parent / "prompts"
PROMPT_TEMPLATE = (PROMPTS_DIR / "review_and_fix.md").read_text(encoding="utf-8")


def check_repo(repo: str, cfg: Config, gh: GitHubClient, state: StateStore, logger: EventLogger) -> None:
    for pr in gh.list_open_pull_requests(repo):
        pr_number = pr["number"]
        head_sha = pr["head"]["sha"]
        branch = pr["head"]["ref"]

        if state.reviewed_sha(repo, pr_number) == head_sha:
            continue  # already reviewed this exact commit, skip (this is the token-saving guard)

        logger.event(WORKFLOW, f"New/updated PR detected: '{pr['title']}' @ {head_sha[:7]}", repo=repo, pr_number=pr_number)

        gh.post_issue_comment(repo, pr_number, "\U0001f440 Looking into this PR for issues...")

        files_changed = gh.get_pull_request_files(repo, pr_number)
        dest = cfg.workspace_dir / repo.replace("/", "__") / f"pr-{pr_number}"
        try:
            git_ops.prepare_clone(gh.clone_url(repo), branch, dest)
        except Exception as exc:  # noqa: BLE001 - surfaced to log, loop continues with next PR
            logger.event(WORKFLOW, f"Failed to clone branch {branch}: {exc}", repo=repo, pr_number=pr_number, level="error")
            continue

        prompt = PROMPT_TEMPLATE.format(
            pr_number=pr_number,
            pr_title=pr["title"],
            repo=repo,
            branch=branch,
            files_changed="\n".join(f"- {f}" for f in files_changed),
        )

        result = claude_runner.run(prompt, cwd=dest, cfg=cfg, logger=logger, repo=repo, pr_number=pr_number, workflow=WORKFLOW)

        state.set_reviewed_sha(repo, pr_number, head_sha)
        logger.event(WORKFLOW, f"Done: {result.summary}", repo=repo, pr_number=pr_number, level="success" if result.success else "warning")
