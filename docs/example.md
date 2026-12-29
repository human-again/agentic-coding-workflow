# Example: from brief to report

This is a real run in Claude Code with the Sonnet model, on a tiny Python
project. It cost about $1. The text is shortened, and the branch names are
simplified to `A` and `B`.

## 1. The brief

The project has one constant and one function in `prices.py`, plus a test:

```python
MIN_ORDER = 500


def is_valid_order(cents):
    return cents >= MIN_ORDER
```

The brief asked for two changes, built in parallel:

> 1. In `prices.py`, rename `MIN_ORDER` to `MIN_ORDER_CENTS`, leaving no old name
>    behind.
> 2. In a new file `messages.py`, add `order_message(cents)`. It must import the
>    existing constant from `prices.py`, not repeat the number.
>
> **Acceptance criteria**
> - `prices.MIN_ORDER_CENTS` is 500 and `prices.MIN_ORDER` no longer exists
> - `order_message(499)` returns "Minimum order is 500 cents" and
>   `order_message(500)` returns "Thank you"
> - The test suite passes
>
> **Eval gate:** 90%. Applicable case: the existing tests pass unchanged.

The two tasks touch different files but clash: a worker starting from main sees
only the old name.

## 2. The plan

The orchestrator noticed the clash. It gave each task to its own worker and told
worker B to import the new name.

## 3. The work

Each worker committed to its own branch. Main wasn't touched.

Branch `A`:

```diff
-MIN_ORDER = 500
+MIN_ORDER_CENTS = 500


 def is_valid_order(cents):
-    return cents >= MIN_ORDER
+    return cents >= MIN_ORDER_CENTS
```

Branch `B`, which also added a test:

```python
from prices import MIN_ORDER_CENTS


def order_message(cents):
    if cents >= MIN_ORDER_CENTS:
        return "Thank you"
    return f"Minimum order is {MIN_ORDER_CENTS} cents"
```

## 4. The check

The verifier tested each branch, then merged both in a temporary worktree and
tested the result:

- **`B` alone:** fails with an `ImportError`, because the new name only exists on
  `A`.
- **Combined:** every criterion passes, and so does the full test suite.

**Verdict: PASS**

## 5. The gate

The judge scored the one case that applied:

```text
SCORE: 1/1 (100%)
GATE: PASS
```

## 6. What you get

The orchestrator's report listed both branches with their commits, the evidence,
and the merge order: `A` first, then `B`. It also warned that the combined check
must be run again if main has moved.

Nothing was merged. That step is yours.
