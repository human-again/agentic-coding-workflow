# Project agent rules

Put this file at the root of your repo. Every agent (and teammate) reads it
before starting work. Keep it short, specific, and reviewed like code.

## Commands
<!-- TODO: fill these in for your stack, delete what doesn't apply -->
- Install: `TODO`
- Test: `TODO`
- Lint / typecheck: `TODO`
- Build: `TODO`
- Run locally: `TODO`

<!-- verified-agent-workflow:start (install.py updates this part; put your own rules outside it) -->
## Workflow: Build & Verify
1. Orchestrator breaks the ask into tasks with acceptance criteria. No code.
2. Workers implement in parallel, one branch/worktree per task.
3. Verifier (separate agent, built first) runs end-to-end checks on each
   branch, then on all of them combined.
4. Evals & judge score the result. Below threshold = not done.
5. Human reviews only verified output: diff + verifier report + eval score.
6. Failures become proposed rules in "Memory rules", human-approved.

## Hard rules
- Never merge without the verifier passing and the eval gate meeting threshold.
  (The verifier may merge branches in a temporary worktree to test them together.)
- A worker never verifies its own output.
- Never skip edge-case evals to save time.
- If a task fails the eval gate twice, stop and shrink the task — don't
  re-prompt harder.
- Ask before: schema/data migrations, deleting files, changing public APIs,
  adding dependencies, anything that sends data outside the repo.
- Small diffs. One task = one PR. No drive-by refactors.
<!-- verified-agent-workflow:end -->

## Code conventions
<!-- TODO: your stack, patterns, naming, where things live -->
- Language / framework: `TODO`
- Tests live in: `TODO`
- Follow existing patterns in neighbouring files before inventing new ones.

## Memory rules (learned from failures — human-approved only)
<!-- Format: - [YYYY-MM-DD] Rule. (Why: the failure it prevents.) -->
- [example] Always run the verifier before requesting review.
  (Why: unverified PRs wasted reviewer time.)
- [example] Never mock the database in integration tests.
  (Why: a mocked test passed while the real migration failed.)
