# Codex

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
