# Installing and updating

For the basic steps, see the [quick start](../README.md#quick-start).

## If you already have these files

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

## Update later

Get the new version of this template and run the same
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

## Install by hand

Copy `CLAUDE.md`, `.claude/agents/`, `evals/`, and
`templates/` to your repo root, and add `.claude/worktrees/` and `evals/results/`
to your `.gitignore`.
