"""Tiny local `git` wrapper for preparing a scratch clone before handing a
directory to Claude. Actual commits/pushes are done by Claude itself (per the
prompt templates) since that's the "fix" step -- this file only ever clones.
"""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


def prepare_clone(clone_url: str, branch: str, dest: Path) -> Path:
    if dest.exists():
        shutil.rmtree(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)

    subprocess.run(
        ["git", "clone", "--branch", branch, "--single-branch", "--depth", "20", clone_url, str(dest)],
        check=True,
        capture_output=True,
        text=True,
    )
    return dest
