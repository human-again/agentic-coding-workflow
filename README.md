# Agentic Coding Workflow

[![Tests](https://github.com/human-again/agentic-coding-workflow/actions/workflows/test.yml/badge.svg)](https://github.com/human-again/agentic-coding-workflow/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**AI agents write the code. Separate agents check it. You review the evidence.**

A small template that adds a multi-agent coding workflow to your repo, for
Claude Code, GitHub Copilot, and Codex. One agent plans, two or three build in
parallel, and others test and score the result before it reaches you.

```mermaid
flowchart LR
    brief([Task brief]) --> orchestrator[Orchestrator<br/>plans]
    orchestrator --> a[Worker A<br/>own branch]
    orchestrator --> b[Worker B<br/>own branch]
    a --> verifier[Verifier<br/>tests each branch,<br/>then all combined]
    b --> verifier
    verifier --> judge{Judge<br/>eval gate}
    judge -- pass --> human([You review<br/>and merge])
    judge -- fail --> orchestrator
```

See a [real run from brief to report](docs/example.md).

## How it works

1. **Orchestrator** — breaks the ask into small, independent tasks with clear
   acceptance criteria. It does not write code.
2. **Workers (2–3)** — implement tasks in parallel, each in its own branch /
   worktree.
3. **Verifier (defined first, kept separate)** — runs end-to-end checks against
   the acceptance criteria, on each branch and then on all of them combined. It
   never edits the code it checks.
4. **Evals & judge (quality gate)** — scores the result against a fixed eval
   suite: correctness, edge cases, regressions. Below the threshold = not done.
5. **Human review** — you review only verified output: the diff, the verifier
   report, and the eval score.
6. **Memory** — every failure becomes a proposed rule in `CLAUDE.md`.
   A human approves the rule before it lands. Rules are reviewed in PRs,
   like code.

## Quick start

You need a git repository with at least one commit, because workers use git
worktrees.

1. From this folder, preview what would change in your repo (needs Python 3.9+):

   ```bash
   python3 install.py /path/to/your/repo
   ```

2. Run it again with `--apply` to write the changes. If you use Codex and have no
   `AGENTS.md`, also add `--codex`.
3. In `CLAUDE.md`, fill in every `TODO` and replace any `[example]` memory rules.
4. Replace the examples in `evals/cases.md` with 5–10 real cases from your
   codebase (start with bugs you've actually shipped).
5. Commit the result.
6. For each task, copy `templates/TASK.md` and fill it in, for example as
   `task.md`.
7. In Claude Code, start the orchestrator from your repo root:

   ```bash
   claude --agent orchestrator
   ```

   Then give it the brief:

   ```text
   Run the brief in task.md through the whole workflow.
   ```

Already have a `CLAUDE.md` or `AGENTS.md`? The installer keeps your text and adds
to it. See [installing and updating](docs/installing.md).

## Tool support

| | Claude Code | Copilot CLI | Codex |
|---|---|---|---|
| Reads `CLAUDE.md` | Yes | Yes | Through `AGENTS.md` |
| Loads `.claude/agents/` | Yes | Yes | No, you point it at the files |
| Limits each role's tools | Yes | Yes | No |
| Full workflow tested | Yes | One run, with earlier role prompts | In the CLI, with earlier role prompts |
| Setup | [Quick start](#quick-start) | [Copilot guide](docs/copilot.md), including VS Code | [Codex guide](docs/codex.md) |

## What is enforced, and what is only instructed

In Claude Code and Copilot CLI, the role files limit each agent's tools:

| Role | Enforced | Only instructed |
|---|---|---|
| Orchestrator | No file edits, no shell | Never declares its own work done |
| Worker | In Claude Code only: own worktree, can't start other agents | Stays in scope, never merges or pushes |
| Verifier | No edit tools | Doesn't change files through the shell |
| Judge | No file edits, no shell | Applies the threshold strictly |

Nothing here blocks a merge. Use branch protection for that.

## Ground rules that make it work

- The verifier's checklist is written **before** workers start, from the
  acceptance criteria — not after, from the code.
- A worker never verifies its own output. Separation is the point.
- If the eval gate fails twice on the same task, stop and shrink the task.
  Parallelism won't fix a vague ask.
- Memory rules must be specific and testable ("always run X before merge"),
  never vibes ("write clean code").
- Track three numbers per task: eval score, verifier retries, and human
  review time. If review time isn't dropping, the setup isn't working yet.

## Share it with teammates

Commit `CLAUDE.md`, `.claude/agents/`, `evals/`, and `templates/` to your team
repo, so improvements land through normal PR review. If you send a zip instead, check
that it includes the hidden `.claude/` folder. Agree on two things first:
the eval pass threshold, and who approves new `CLAUDE.md` memory rules.

## Test this template

Unit tests are free, offline, and run in CI. They need Python 3.9+ and git:

```bash
python3 -m unittest discover -s tests
```

Agent evals run the real role prompts in throwaway repos, including one full
orchestrator → worker → verifier → judge run. They need Claude Code and don't
test Copilot or Codex. They use your Claude account and cost money or plan
usage. Run them after changing a role prompt.

**They aren't sandboxed.** The agents, and the code they write, run as you, with
your files and environment variables in reach, and `python3` and `git` commands
are pre-approved. Only run suites you trust, or run them in a container.

```bash
python3 evals/run.py
```

Useful options: `--list`, `--case ID`, `--model NAME`, `--budget USD` (cap per
agent call). The exit code is 0 when the gate passes, 1 when it fails, and 2
when a case could not be run. Results are saved in `evals/results/`.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE)
