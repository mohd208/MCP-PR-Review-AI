Pull request #{pr_number} ("{pr_title}") in {repo} has a failing check on branch
`{branch}`, checked out in your current working directory.

Failing check: {check_name}
Conclusion: {conclusion}

Relevant tail of the failure log:
```
{log_tail}
```

Your job:
1. If the log tail above isn't enough context, use the GitHub MCP tools
   (`mcp__github__get_job_logs`, `get_workflow_run`, `list_workflow_jobs`, etc.)
   to pull the full logs for this run yourself.
2. Find the ROOT CAUSE of the failure -- do not just silence the symptom (e.g.
   don't disable a failing test unless the test itself is provably wrong).
3. Fix it in the code.
4. Commit and push the fix yourself, on this same branch:
     git add -A
     git commit -m "fix: <short description of the root cause and fix>"
     git push origin {branch}

This is attempt {attempt_number} of {max_fix_attempts} for this PR. If you cannot
find or fix the root cause, say so plainly in your final message instead of
guessing randomly -- do not make unrelated speculative changes.

End your final message with one short plain-English summary line starting with
either "FIXED:" or "UNRESOLVED:".
