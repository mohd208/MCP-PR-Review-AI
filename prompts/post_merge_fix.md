The `{default_branch}` branch of {repo} started failing CI after a merge.

Failing workflow run: {workflow_name} (run #{run_id})
Conclusion: {conclusion}

Relevant tail of the failure log:
```
{log_tail}
```

You are checked out on a NEW branch `{branch}`, created from `{default_branch}` at
the failing commit, specifically so you can fix this safely.

Your job:
1. If the log tail above isn't enough context, use the GitHub MCP tools
   (`mcp__github__get_job_logs`, `get_workflow_run`, `list_workflow_jobs`, etc.)
   to pull the full logs for this run yourself.
2. Find the ROOT CAUSE of the failure and fix it in the code.
3. Commit and push the fix yourself, on this branch:
     git add -A
     git commit -m "fix: <short description of the root cause and fix>"
     git push origin {branch}
   Do NOT push to `{default_branch}` directly -- a PR will be opened from this
   branch automatically after you're done.

End your final message with one short plain-English summary line starting with
either "FIXED:" or "UNRESOLVED:".
