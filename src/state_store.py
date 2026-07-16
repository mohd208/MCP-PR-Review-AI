"""Tiny JSON-file state store.

This is the whole reason we don't burn tokens re-reviewing a PR that hasn't
changed, or re-fixing a check-run failure we already handled. No database --
one JSON file, read fully into memory, saved back after every mutation. This
process is single-threaded and single-instance, so no locking is needed.
"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any


class StateStore:
    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._data: dict[str, Any] = self._load()

    def _load(self) -> dict[str, Any]:
        if self.path.exists():
            with open(self.path, "r", encoding="utf-8") as f:
                return json.load(f)
        return {"repos": {}}

    def _save(self) -> None:
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self._data, f, indent=2)

    def _repo(self, repo: str) -> dict[str, Any]:
        return self._data["repos"].setdefault(
            repo, {"prs": {}, "handled_check_runs": [], "handled_workflow_runs": []}
        )

    def _pr(self, repo: str, pr_number: int) -> dict[str, Any]:
        prs = self._repo(repo)["prs"]
        return prs.setdefault(str(pr_number), {"reviewed_sha": None, "fix_attempts": 0})

    # -- PR review (flow #1) --------------------------------------------

    def reviewed_sha(self, repo: str, pr_number: int) -> str | None:
        return self._pr(repo, pr_number)["reviewed_sha"]

    def set_reviewed_sha(self, repo: str, pr_number: int, sha: str) -> None:
        with self._lock:
            self._pr(repo, pr_number)["reviewed_sha"] = sha
            self._save()

    # -- CI check-run fixes (flow #2) ------------------------------------

    def is_check_run_handled(self, repo: str, check_run_id: int) -> bool:
        return check_run_id in self._repo(repo)["handled_check_runs"]

    def mark_check_run_handled(self, repo: str, check_run_id: int) -> None:
        with self._lock:
            self._repo(repo)["handled_check_runs"].append(check_run_id)
            self._save()

    def fix_attempts(self, repo: str, pr_number: int) -> int:
        return self._pr(repo, pr_number)["fix_attempts"]

    def increment_fix_attempts(self, repo: str, pr_number: int) -> int:
        with self._lock:
            pr = self._pr(repo, pr_number)
            pr["fix_attempts"] += 1
            self._save()
            return pr["fix_attempts"]

    def reset_fix_attempts(self, repo: str, pr_number: int) -> None:
        with self._lock:
            self._pr(repo, pr_number)["fix_attempts"] = 0
            self._save()

    # -- Post-merge fixes (flow #3) --------------------------------------

    def is_workflow_run_handled(self, repo: str, run_id: int) -> bool:
        return run_id in self._repo(repo)["handled_workflow_runs"]

    def mark_workflow_run_handled(self, repo: str, run_id: int) -> None:
        with self._lock:
            self._repo(repo)["handled_workflow_runs"].append(run_id)
            self._save()
