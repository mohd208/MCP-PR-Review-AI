# PR-Reviewer-Agent-MCP

An autonomous agent that watches your GitHub repo(s) and:

1. **Reviews open PRs** — and if it finds real bugs, fixes them and pushes a
   commit to that **same PR branch** (not just a review comment).
2. **Watches PR checks** — if a check fails, finds the root cause from the
   logs and fixes it, again on the same branch.
3. **Watches the default branch after merge** — if the post-merge CI run
   fails, creates a **new branch**, fixes it there, pushes, and opens a new PR.

It runs on your server using your existing `claude` CLI login (Claude Pro —
no separate API key/billing for the reasoning part).

## How it's built, in one paragraph

There are two layers. A **deterministic Python layer** (`src/github_client.py`)
talks to the GitHub REST API directly — listing PRs, posting the "looking into
this" comment, checking CI status, creating branches, opening PRs. None of
that spends any LLM tokens. The **reasoning layer** is a single function,
`src/claude_runner.py`, that shells out to the `claude` CLI in non-interactive
mode (`claude -p`) inside a scratch clone of the relevant branch — Claude reads
the changed files, fixes what's actually wrong, and commits/pushes itself,
exactly like a person would from a terminal. Everything in between is just
three small "workflow" modules that glue detection → prompt → Claude → done.

## Folder structure

```
config/       All tunables. config.yaml (repos, intervals, limits) + mcp.json (MCP wiring).
prompts/      Every prompt Claude is given, as plain Markdown you can read/edit directly.
src/          All the Python. No prompt text and no config values are hardcoded here.
  github_client.py   every GitHub REST call the agent can make, in one file
  claude_runner.py   the only place that invokes `claude` / spends tokens
  state_store.py     tiny JSON file: what's already been reviewed/fixed, so we don't repeat work
  logger.py          writes logs/events.jsonl + a readable console line
  workflows/         the 3 flows described above, one file each
  main.py            the polling loop -- `python -m src.main`
ui/           A tiny FastAPI dashboard that just reads logs/events.jsonl and renders it.
logs/         events.jsonl -- the append-only source of truth for everything the agent did.
workspace/    Scratch git clones, one per PR/fix, safe to delete anytime.
```

## MCP: what it's doing here and why

`config/mcp.json` points the Claude CLI at **GitHub's hosted MCP server**
(`https://api.githubcopilot.com/mcp/`) — no install, no Docker, just a URL and
your token as a bearer header. When `claude_runner.py` runs, it renders this
template into a temp file (substituting your real `GITHUB_TOKEN` in) and
passes it with `--mcp-config`.

This gives the Claude session tools like `mcp__github__get_pull_request`,
`get_pull_request_diff`, `list_pull_request_comments`, and `get_job_logs` for
**free** — Claude calls them itself, live, during the session, instead of us
writing Python code to pre-fetch every possible piece of GitHub context into
the prompt. Concretely in this project:

- In `pr_review.py`, we only pass the PR number/title/changed-file list in the
  prompt. If Claude wants to see existing review comments or richer PR
  metadata, it calls the MCP tools for that itself.
- In `ci_watch.py` / `post_merge_watch.py`, we do a best-effort log fetch in
  Python (`github_client.get_failure_log_tail`) so the prompt already has
  something to work with, but if that's not enough context, Claude pulls the
  rest via `mcp__github__get_job_logs` itself.

You'll see these calls appear live in the dashboard as
`🔧 MCP github.get_job_logs(...)` lines (see `claude_runner._describe_tool_use`).

Everything else (git clone, `git commit`, `git push`, branch creation, opening
the follow-up PR) deliberately does **not** go through MCP — those are either
plain local `git` or plain REST calls, because MCP doesn't add anything there.

## Token-usage choices

- Deterministic steps (listing PRs, posting comments, checking status,
  fetching logs, creating branches/PRs) never touch Claude.
- `state_store.py` tracks the last-reviewed commit SHA per PR — an unchanged
  PR is never re-reviewed on the next poll.
- `max_fix_attempts` (default 3, in `config.yaml`) stops the agent from
  burning tokens in an infinite fix-retry loop on a PR it genuinely can't fix;
  it posts one comment saying so and stops touching that PR.
- Prompts (`prompts/*.md`) pass a short summary (title, changed-file list, log
  tail) rather than a full diff — Claude reads whatever files it actually
  needs via its normal file tools.

## Setup (on your server, where `claude` is installed and logged in)

```bash
cd PR-Reviewer-Agent-MCP
python -m venv .venv && source .venv/bin/activate   # or your usual venv approach
pip install -r requirements.txt

cp .env.example .env
# edit .env: set GITHUB_TOKEN to a token with repo + workflow scopes

# edit config/config.yaml: set `repos:` to your "owner/repo", and default_branch
```

Sanity-check the CLI is ready:
```bash
claude --version
claude -p "say hi" --output-format json
```

Run the agent:
```bash
python -m src.main
```

Run the dashboard (separate terminal):
```bash
uvicorn ui.server:app --host 0.0.0.0 --port 8000
```
Open `http://<server>:8000` — you'll see one card per PR (or per repo, for the
post-merge flow), live-updating every 3 seconds, with a readable timeline:
the "👀 looking into this" comment, each file Claude read/edited, each MCP
call, the final commit, and the outcome.

## Safety notes

- `claude` is invoked with `--allowedTools` restricted (see `config.yaml`) to
  `Read,Grep,Glob,Edit,Bash(git *),mcp__github__*` — it can read code, edit
  files, run git commands, and call GitHub MCP tools, but not run arbitrary
  shell commands.
- Each PR/fix gets its own scratch clone under `workspace/`; nothing is ever
  run against a shared checkout.
- The agent never pushes directly to `default_branch` — post-merge fixes
  always go through a new branch + PR.
- The GitHub token needs `repo` (read/write PR contents, comments, checks) and
  `workflow` (read Actions run logs) scopes. Use a token scoped to only the
  repos you're watching if your GitHub plan supports fine-grained tokens.

## Known caveats to verify on your server

- `claude_runner.py` parses `claude -p --output-format stream-json` output.
  The exact JSON shape can vary slightly between CLI versions; the parser is
  defensive (unrecognized event shapes are skipped, not fatal) and the raw
  event is always kept in `logs/events.jsonl` either way. If you see thin
  logs, run `claude -p "..." --output-format stream-json --verbose` by hand
  once and compare against `claude_runner._handle_stream_event`.
- `github_client.get_failure_log_tail` assumes GitHub Actions is the CI
  provider (it reads via the Actions runs/jobs/logs REST endpoints). If you
  use a different CI, that function will just return `""` and Claude will
  fall back to whatever it can find via the GitHub MCP tools.
