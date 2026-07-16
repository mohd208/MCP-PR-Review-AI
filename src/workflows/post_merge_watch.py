"""Flow #3: watch the default branch's CI (post-merge). On failure, create a
new branch off the default branch, fix it there, push, and open a new PR --
never push directly to the default branch."""

from __future__ import annotations

from pathlib import Path

from src import claude_runner, git_ops
from src.config import Config
from src.github_client import GitHubClient
from src.logger import EventLogger
from src.state_store import StateStore

WORKFLOW = "post_merge_watch"
PROMPTS_DIR = Path(__file__).resolve().parent.parent.parent / "prompts"
PROMPT_TEMPLATE = (PROMPTS_DIR / "post_merge_fix.md").read_text(encoding="utf-8")


def check_repo(repo: str, cfg: Config, gh: GitHubClient, state: StateStore, logger: EventLogger) -> None:
    runs = gh.list_latest_workflow_runs(repo, cfg.default_branch, event="push")
    failed_run = next((r for r in runs if r.get("status") == "completed" and r.get("conclusion") == "failure"), None)
    if failed_run is None:
        return

    if state.is_workflow_run_handled(repo, failed_run["id"]):
        return

    head_sha = failed_run["head_sha"]
    run_id = failed_run["id"]
    branch = f"fix/{head_sha[:7]}-{run_id}"

    logger.event(
        WORKFLOW,
        f"'{cfg.default_branch}' is broken after merge: '{failed_run['name']}' failed @ {head_sha[:7]}",
        repo=repo,
        level="error",
    )

    try:
        gh.create_branch(repo, branch, head_sha)
    except Exception as exc:  # noqa: BLE001
        logger.event(WORKFLOW, f"Failed to create fix branch {branch}: {exc}", repo=repo, level="error")
        return

    log_tail = gh.get_failure_log_tail(repo, head_sha)

    dest = cfg.workspace_dir / repo.replace("/", "__") / f"postmerge-{run_id}"
    try:
        git_ops.prepare_clone(gh.clone_url(repo), branch, dest)
    except Exception as exc:  # noqa: BLE001
        logger.event(WORKFLOW, f"Failed to clone branch {branch}: {exc}", repo=repo, level="error")
        return

    prompt = PROMPT_TEMPLATE.format(
        repo=repo,
        default_branch=cfg.default_branch,
        workflow_name=failed_run["name"],
        run_id=run_id,
        conclusion=failed_run.get("conclusion", "failure"),
        log_tail=log_tail or "(no log tail available -- use the GitHub MCP tools to fetch it)",
        branch=branch,
    )

    result = claude_runner.run(prompt, cwd=dest, cfg=cfg, logger=logger, repo=repo, pr_number=0, workflow=WORKFLOW)

    state.mark_workflow_run_handled(repo, run_id)

    if result.success:
        pr = gh.open_pull_request(
            repo,
            head=branch,
            base=cfg.default_branch,
            title=f"fix: repair {cfg.default_branch} after failed run #{run_id}",
            body=f"Auto-generated fix for a failing post-merge run of '{failed_run['name']}'.\n\n{result.summary}",
        )
        logger.event(WORKFLOW, f"Opened PR #{pr['number']} with the fix: {result.summary}", repo=repo, level="success")
    else:
        logger.event(WORKFLOW, f"Could not fix automatically, branch '{branch}' left pushed for manual follow-up: {result.summary}", repo=repo, level="warning")
