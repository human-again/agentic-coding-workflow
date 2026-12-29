# Contributing

Bug reports and small, focused pull requests are welcome.

## Before you open a pull request

1. Run the tests. They're free, offline, and need only Python 3.9+ and git:

   ```bash
   python3 -m unittest discover -s tests
   ```

2. If you changed a role in `.claude/agents/`, also run the agent evals and put
   the score in your pull request. They cost money and aren't sandboxed, so read
   the [warning](README.md#test-this-template) first:

   ```bash
   python3 evals/run.py
   ```

3. Keep to one change per pull request, and add a test or eval case for any bug
   you fix.

If an eval fails, fix the prompt rather than loosening the eval. Please ask in an
issue before adding a dependency: the scripts use only Python's standard library.

## Reporting a bug

Say which tool and version you used, what you asked for, and what happened.
Remove anything private from logs first.
