You are reviewing pull request #{pr_number} ("{pr_title}") in {repo}, checked out
locally in your current working directory on branch `{branch}`.

Files changed in this PR:
{files_changed}

Your job:
1. Look at the changed files and understand what this PR does. Use the GitHub MCP
   tools (`mcp__github__get_pull_request`, `get_pull_request_diff`,
   `list_pull_request_comments`, etc.) if you need PR metadata or existing review
   discussion instead of guessing.
2. Review the change for real bugs: correctness issues, edge cases, security
   problems, broken tests. Do not nitpick style or invent hypothetical problems.
3. If you find genuine issues, FIX THEM in the files directly.
4. If you made any changes, commit and push them yourself, on this same branch:
     git add -A
     git commit -m "fix: <short description of what you fixed and why>"
     git push origin {branch}
   Do not just describe a fix in words -- the branch must actually be updated.
5. If you find no real issues, make no changes and no commit.

End your final message with one short plain-English summary line starting with
either "FIXED:" (what you fixed) or "CLEAN:" (no issues found), so it can be
logged and shown in the dashboard.
