"""Every direct GitHub REST call the agent makes lives here, in plain
`requests` calls. This is the "deterministic, zero-token" layer described in
the README -- nothing in this file calls Claude. Keeping it in one small file
means every GitHub API call the agent can possibly make is visible in one
place, which matters for auditing what an autonomous agent is allowed to do.
"""

from __future__ import annotations

from typing import Any

import requests

API_ROOT = "https://api.github.com"


class GitHubClient:
    def __init__(self, token: str):
        self.token = token
        self.session = requests.Session()
        self.session.headers.update(
            {
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            }
        )

    def clone_url(self, repo: str) -> str:
        """https URL with the token embedded, so `git push` works non-interactively."""
        return f"https://x-access-token:{self.token}@github.com/{repo}.git"

    # -- Pull requests -----------------------------------------------------

    def list_open_pull_requests(self, repo: str) -> list[dict[str, Any]]:
        resp = self.session.get(f"{API_ROOT}/repos/{repo}/pulls", params={"state": "open", "per_page": 100})
        resp.raise_for_status()
        return resp.json()

    def get_pull_request_files(self, repo: str, pr_number: int) -> list[str]:
        resp = self.session.get(f"{API_ROOT}/repos/{repo}/pulls/{pr_number}/files", params={"per_page": 100})
        resp.raise_for_status()
        return [f["filename"] for f in resp.json()]

    def post_issue_comment(self, repo: str, pr_number: int, body: str) -> None:
        # PRs are issues under the hood in the GitHub API; this is the correct
        # endpoint for a plain top-level PR comment.
        resp = self.session.post(f"{API_ROOT}/repos/{repo}/issues/{pr_number}/comments", json={"body": body})
        resp.raise_for_status()

    # -- Checks --------------------------------------------------------------

    def list_check_runs_for_ref(self, repo: str, ref: str) -> list[dict[str, Any]]:
        resp = self.session.get(f"{API_ROOT}/repos/{repo}/commits/{ref}/check-runs", params={"per_page": 100})
        resp.raise_for_status()
        return resp.json().get("check_runs", [])

    # -- Actions (workflow runs / jobs / logs) --------------------------------

    def list_workflow_runs_for_sha(self, repo: str, sha: str) -> list[dict[str, Any]]:
        resp = self.session.get(f"{API_ROOT}/repos/{repo}/actions/runs", params={"head_sha": sha, "per_page": 20})
        resp.raise_for_status()
        return resp.json().get("workflow_runs", [])

    def list_latest_workflow_runs(self, repo: str, branch: str, event: str = "push") -> list[dict[str, Any]]:
        resp = self.session.get(
            f"{API_ROOT}/repos/{repo}/actions/runs",
            params={"branch": branch, "event": event, "per_page": 5},
        )
        resp.raise_for_status()
        return resp.json().get("workflow_runs", [])

    def list_jobs_for_run(self, repo: str, run_id: int) -> list[dict[str, Any]]:
        resp = self.session.get(f"{API_ROOT}/repos/{repo}/actions/runs/{run_id}/jobs", params={"per_page": 100})
        resp.raise_for_status()
        return resp.json().get("jobs", [])

    def get_job_log_tail(self, repo: str, job_id: int, max_chars: int = 4000) -> str:
        """Best-effort log fetch for the prompt. If this fails for any reason
        (permissions, log expired, etc.) we just return "" -- Claude can still
        pull the log itself via the GitHub MCP `get_job_logs` tool."""
        try:
            resp = self.session.get(f"{API_ROOT}/repos/{repo}/actions/jobs/{job_id}/logs")
            resp.raise_for_status()
            text = resp.text
            return text[-max_chars:]
        except requests.RequestException:
            return ""

    def get_failure_log_tail(self, repo: str, head_sha: str, max_chars: int = 4000) -> str:
        """Convenience: find the first failed job for a commit and return its log tail."""
        for run in self.list_workflow_runs_for_sha(repo, head_sha):
            if run.get("conclusion") != "failure":
                continue
            for job in self.list_jobs_for_run(repo, run["id"]):
                if job.get("conclusion") == "failure":
                    return self.get_job_log_tail(repo, job["id"], max_chars)
        return ""

    # -- Branches & PR creation (post-merge fix flow) -------------------------

    def create_branch(self, repo: str, new_branch: str, from_sha: str) -> None:
        resp = self.session.post(
            f"{API_ROOT}/repos/{repo}/git/refs",
            json={"ref": f"refs/heads/{new_branch}", "sha": from_sha},
        )
        resp.raise_for_status()

    def open_pull_request(self, repo: str, head: str, base: str, title: str, body: str) -> dict[str, Any]:
        resp = self.session.post(
            f"{API_ROOT}/repos/{repo}/pulls",
            json={"head": head, "base": base, "title": title, "body": body},
        )
        resp.raise_for_status()
        return resp.json()
