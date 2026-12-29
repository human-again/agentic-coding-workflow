# GitHub Copilot

## Copilot CLI

Use [Copilot CLI](https://docs.github.com/en/copilot/how-tos/copilot-cli). It
reads the same files, so there is nothing to convert:

```bash
copilot --agent orchestrator
```

Then give it the brief:

```text
Run the brief in task.md through the whole workflow.
```

Copilot asks before it runs commands or edits files.

## VS Code

VS Code also loads the roles from `.claude/agents/`, but don't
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

## GitHub.com

Copy the four role files to `.github/agents/`. This is
untested. If the orchestrator can't start the other agents, run the roles
yourself, one at a time.
