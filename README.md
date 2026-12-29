# Verified Agent Workflow

A small, team-shareable multi-agent coding workflow for Claude Code, GitHub
Copilot, and Codex. It uses one orchestrator, two or three workers, a verifier, and a judge. The aim is reliable
verification, not a high agent count.

## The workflow (6 steps)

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

## Set it up in your repo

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
5. Commit the result, then follow the section for your tool below.

### If you already have these files

| Your file | What the installer does |
|---|---|
| `CLAUDE.md` (or `.claude/CLAUDE.md`) | Keeps your text and adds the workflow and hard rules between two marker comments, plus a "Memory rules" heading if you have none |
| `AGENTS.md` | Keeps your text and adds one line pointing to `CLAUDE.md` |
| `.gitignore` | Adds the missing lines |
| Agents, evals, and task template | Adds the missing ones. Keeps yours and tells you if they differ |

It doesn't look for contradictions, so check that your own rules agree with the
new ones. It won't change a file unless your last commit has that exact version,
so you can always undo it with git. It also refuses files that are links,
except a `CLAUDE.md` and `AGENTS.md` that share one file.

It stops if git has a file that's missing from your folder, for example in a
sparse checkout, and warns you if git ignores a file your teammates need.

**To update later,** get the new version of this template and run the same
commands. Only the part of `CLAUDE.md` between the markers is replaced, so keep
your own rules outside it. The other files are kept and listed as different,
because the installer can't tell your edits from an older version.

The rules, the four role files, `evals/run.py`, and `evals/agents.json` are made
to work together, so update them as a set. For each one listed, add `--replace`
and its path, check the preview for edits of yours you want to put back, then
apply:

```bash
python3 install.py /path/to/your/repo --replace .claude/agents/worker.md --replace .claude/agents/verifier.md
```

**To do it by hand,** copy `CLAUDE.md`, `.claude/agents/`, `evals/`, and
`templates/` to your repo root, and add `.claude/worktrees/` and `evals/results/`
to your `.gitignore`.

### Tool support

| | Claude Code | Copilot CLI | Codex |
|---|---|---|---|
| Reads `CLAUDE.md` | Yes | Yes | Through `AGENTS.md` |
| Loads `.claude/agents/` | Yes | Yes | No, you point it at the files |
| Limits each role's tools | Yes | Yes | No |
| Full workflow tested | Yes | Yes, one run | Yes, in the CLI |

For each task, copy `templates/TASK.md` and fill it in, for example as `task.md`.

### Claude Code

Start the orchestrator from your repo root:

```bash
claude --agent orchestrator
```

Then give it the brief:

```text
Run the brief in task.md through the whole workflow.
```

### GitHub Copilot

Use [Copilot CLI](https://docs.github.com/en/copilot/how-tos/copilot-cli). It
reads the same files, so there is nothing to convert:

```bash
copilot --agent orchestrator
```

Give it the same prompt as above. Copilot asks before it runs commands or edits
files.

**In VS Code:** VS Code also loads the roles from `.claude/agents/`, but don't
select **orchestrator** in the agent menu. The selected agent's tool limits also
apply to the agents it starts, so the worker couldn't edit anything.

1. Open your repo folder and trust it when asked. The agents aren't listed in
   Restricted Mode.
2. In the Chat view, choose Copilot, start a new chat, and keep the default
   **Agent** selected. The roles can take a few seconds to load.
3. Give it the brief:

   ```text
   Act as the orchestrator described in .claude/agents/orchestrator.md and run
   the brief in task.md. Use the worker, verifier, and judge agents as
   subagents, one step at a time. Don't edit code yourself.
   ```

The full workflow passed one run this way. Here the orchestrator's own limits
are only instructions, so check that main is unchanged afterwards.

**On GitHub.com:** copy the four role files to `.github/agents/`. This is
untested. If the orchestrator can't start the other agents, run the roles
yourself, one at a time.

### Codex

Codex reads `AGENTS.md` and doesn't load `.claude/agents/`. Your `AGENTS.md`
needs this line, which the installer adds:

```text
Before any work, read CLAUDE.md and follow it.
```

Start `codex` from your repo root and give it the brief:

```text
Act as the orchestrator described in .claude/agents/orchestrator.md and run the
brief in task.md. Start a separate subagent for each worker, for the verifier,
and for the judge. Tell each one to read and follow its own file in
.claude/agents/ first. Wait for each step to finish before starting the next.
```

Approve Codex's requests to run `git worktree` and `git commit`, and `git merge`
in the verifier's temporary worktree. Its sandbox makes
`.git` read-only, so without approval the worker stops and the gate fails. For
the same reason, `codex exec` needs a way to approve, such as
`--approve-for-me`, which lets an automatic reviewer decide.

The Codex extension for VS Code uses the same `AGENTS.md` and prompt, but hasn't
been tested.

Codex subagents share the main session's permissions, so "never edits code" is
only an instruction there. Check the diff after the verifier and judge run.

## What is enforced, and what is only instructed

In Claude Code and Copilot CLI, the role files limit each agent's tools:

| Role | Enforced | Only instructed |
|---|---|---|
| Orchestrator | No file edits, no shell | Never declares its own work done |
| Worker | In Claude Code only: own worktree, can't start other agents | Stays in scope, never merges or pushes |
| Verifier | No edit tools | Doesn't change files through the shell |
| Judge | No file edits, no shell | Applies the threshold strictly |

Nothing here blocks a merge. Use branch protection for that.

## Share it with teammates

Commit `CLAUDE.md`, `.claude/agents/`, `evals/`, and `templates/` to your team
repo, so improvements land through normal PR review. If you send a zip instead, check
that it includes the hidden `.claude/` folder. Agree on two things first:
the eval pass threshold, and who approves new `CLAUDE.md` memory rules.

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
