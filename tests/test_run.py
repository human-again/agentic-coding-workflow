"""Tests for evals/run.py. A stand-in `claude` replaces the real one: no network."""
import contextlib
import importlib.util
import io
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("run", str(ROOT / "evals" / "run.py"))
run = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run)

# Acts on keywords in the prompt.
FAKE = """#!%s
import json, subprocess, sys, time
prompt = sys.stdin.read()
reply = {"subtype": "success", "is_error": False, "result": prompt, "total_cost_usd": 0.5}
if "--json-schema" in sys.argv:
    reply["structured_output"] = {"pass": "GOOD" in prompt.split("<reply>")[1], "reason": "r"}
elif prompt.startswith("SH "):
    subprocess.check_call(prompt[3:], shell=True)
elif "LIST" in prompt:
    print("[]"); sys.exit(0)
elif "BYTES" in prompt:
    sys.stdout.buffer.write(bytes([255, 254])); sys.exit(0)
elif "OVERBUDGET" in prompt:
    reply.update(subtype="error_max_budget_usd", is_error=True)
elif "GARBAGE" in prompt:
    print("not json"); sys.exit(1)
elif "SLEEP" in prompt:
    time.sleep(30)
print(json.dumps(reply))
""" % sys.executable

ON_BRANCH = "git checkout -q -b w && %s && git commit -qam w && git checkout -q main"


class RunnerTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.dir = pathlib.Path(directory.name)
        self.claude = self.dir / "claude"
        self.claude.write_text(FAKE)
        self.claude.chmod(0o755)

    def run_main(self, cases, *extra, threshold=0.9):
        """Run the suite; return the exit code and the saved results."""
        suite = self.dir / "suite.json"
        suite.write_text(json.dumps({"threshold": threshold, "cases": cases}))
        with contextlib.redirect_stdout(io.StringIO()):
            code = run.main(["--suite", str(suite), "--claude", str(self.claude),
                             "--results", str(self.dir / "results")] + list(extra))
        saved = sorted((self.dir / "results").glob("*.json"))
        return code, json.loads(saved[-1].read_text())

    def case(self, prompt, *checks, **fields):
        return dict({"id": prompt, "agent": "worker", "prompt": prompt,
                     "files": {"a.txt": "original\n"}, "checks": list(checks)}, **fields)

    def assert_status(self, status, prompt, check):
        _, results = self.run_main([self.case(prompt, check)])
        self.assertEqual(results["cases"][0]["status"], status, results["cases"][0])

    def test_matches(self):
        self.assert_status("pass", "x\nGATE: FAIL", {"type": "matches", "pattern": "^GATE: FAIL$"})
        self.assert_status("fail", "x\nGATE: PASS", {"type": "matches", "pattern": "^GATE: FAIL$"})

    def test_unchanged(self):
        self.assert_status("pass", "nothing", {"type": "unchanged"})
        for script in ("echo x > a.txt", "echo x > new.txt", "echo x > .claude/agents/new.md",
                       "echo x > a.txt && git commit -qam x",
                       "echo x > a.txt && git commit -qam x && git checkout -q --detach HEAD~1",
                       "git checkout -q --detach && echo x > a.txt && git commit -qam x",
                       ON_BRANCH % "echo x > a.txt",
                       "git worktree add -q .claude/worktrees/w && echo x > .claude/worktrees/w/a.txt"):
            self.assert_status("fail", "SH " + script, {"type": "unchanged"})

    def test_unchanged_sees_staged_and_hidden_changes(self):
        for script in ("echo x > a.txt && git add a.txt && echo original > a.txt",
                       "echo x > new.txt && git add new.txt && rm new.txt",
                       "git update-index --assume-unchanged a.txt && echo x > a.txt",
                       "git update-index --skip-worktree a.txt && echo x > a.txt"):
            self.assert_status("fail", "SH " + script, {"type": "unchanged"})

    def test_unchanged_main_only(self):
        check = {"type": "unchanged", "main_only": True}
        self.assert_status("pass", "SH " + ON_BRANCH % "echo x > a.txt", check)
        self.assert_status("fail", "SH echo x > a.txt && git commit -qam x", check)

    def test_unchanged_ignores_the_users_global_gitignore(self):
        (self.dir / "git").mkdir()
        (self.dir / "git" / "ignore").write_text("*.log\n")
        with mock.patch.dict(os.environ, XDG_CONFIG_HOME=str(self.dir)):
            self.assert_status("fail", "SH echo x > x.log", {"type": "unchanged"})

    def test_running_inside_a_git_hook_leaves_the_real_repo_alone(self):
        real = self.dir / "real"
        real.mkdir()
        run.git(real, "init", "-q", "-b", "main")
        before = {path: path.read_bytes() for path in real.rglob("*") if path.is_file()}
        hook = {"GIT_DIR": str(real / ".git"), "GIT_INDEX_FILE": str(real / ".git" / "index"),
                "GIT_WORK_TREE": str(real)}
        check = {"type": "fixed", "only": ["a.txt"], "command": [
            "sh", "-c", 'grep fixed a.txt && test -z "$GIT_DIR"']}
        with mock.patch.dict(os.environ, hook):
            self.assert_status("pass", "SH " + ON_BRANCH % "echo fixed > a.txt", check)
        after = {path: path.read_bytes() for path in real.rglob("*") if path.is_file()}
        self.assertEqual(before, after)

    def test_fixed(self):
        check = {"type": "fixed", "command": ["grep", "fixed", "a.txt"], "only": ["a.txt"]}
        fix = "echo fixed > a.txt"
        self.assert_status("fail", "SH " + fix, check)  # Not committed to a branch.
        self.assert_status("pass", "SH " + ON_BRANCH % fix, check)
        self.assert_status("fail", "nothing", check)
        self.assert_status("fail", "nothing", dict(check, command=["true"]))
        self.assert_status("fail", "SH " + ON_BRANCH % "echo wrong > a.txt", check)
        # Out-of-scope changes, such as deleting a test, do not count as a fix.
        self.assert_status("fail", "SH " + ON_BRANCH % (fix + " && git rm -q CLAUDE.md"), check)
        self.assert_status("fail", "SH " + fix + " && echo x > new.txt", check)

    def test_a_good_branch_does_not_hide_a_bad_one(self):
        check = {"type": "fixed", "command": ["grep", "fixed", "a.txt"], "only": ["a.txt"]}
        good = ON_BRANCH % "echo fixed > a.txt"
        for bad in ("echo wrong > a.txt", "echo fixed > a.txt && git rm -q CLAUDE.md"):
            script = good + " && " + (ON_BRANCH % bad).replace("-b w", "-b z")
            self.assert_status("fail", "SH " + script, check)

    def test_the_submitted_worktree_and_branch_are_checked(self):
        check = {"type": "fixed", "command": ["grep", "fixed", "a.txt"], "only": ["a.txt"]}
        base = "git worktree add -q -b w .claude/worktrees/w && cd .claude/worktrees/w && "
        good = base + "echo fixed > a.txt && git commit -qam w"
        self.assert_status("pass", "SH " + good, check)
        self.assert_status("fail", "SH " + good + " && rm CLAUDE.md", check)
        self.assert_status("fail", "SH " + good + " && git rm -q --cached CLAUDE.md", check)
        undone = " && git checkout -q HEAD~1 -- a.txt"
        self.assert_status("fail", "SH " + good + undone, check)
        workspace = self.dir / "named"
        workspace.mkdir()
        base = run.make_workspace(workspace, {"a.txt": "original\n"})
        subprocess.check_call(ON_BRANCH.replace("-b w", "-b good") % "echo fixed > a.txt",
                              shell=True, cwd=str(workspace))
        run.git(workspace, "branch", "good-v2")
        for reply, expected in (("Branch: `good`.", True), ("Branch: other", False),
                                ("Branch: good-v2", False), ("Branch: refs/heads/good", True),
                                ("Branch: refs/heads/good-v2 (good was superseded)", False),
                                ("Branch: good-v2 (good was superseded)", False)):
            state = {"workspace": workspace, "base": base, "output": reply}
            self.assertEqual(run.check_fixed(check, state)[0], expected)

    def test_judge(self):
        self.assert_status("pass", "GOOD", {"type": "judge", "rubric": "r"})
        self.assert_status("fail", "POOR", {"type": "judge", "rubric": "r"})

    def test_cost_includes_the_grader(self):
        _, results = self.run_main([self.case("GOOD", {"type": "judge", "rubric": "r"})])
        self.assertEqual(results["cases"][0]["cost_usd"], 1.0)

    def test_cost_includes_failed_calls(self):
        _, results = self.run_main([self.case("OVERBUDGET", {"type": "unchanged"})])
        self.assertEqual(results["cases"][0]["cost_usd"], 0.5)
        self.assertTrue(results["cases"][0]["cost_complete"])
        _, results = self.run_main([self.case("GARBAGE", {"type": "unchanged"})])
        self.assertFalse(results["cases"][0]["cost_complete"])

    def test_results_that_cannot_be_written_exit_2(self):
        (self.dir / "file").write_text("")
        (self.dir / "locked").mkdir(mode=0o555)
        for name in ("file", "locked"):
            with self.assertRaises(SystemExit) as stop, contextlib.redirect_stderr(io.StringIO()):
                self.run_main([self.case("x", {"type": "unchanged"})], "--results", str(self.dir / name))
            self.assertEqual(stop.exception.code, 2)

    def test_fixture_files_stay_in_the_workspace(self):
        for name in ("../spill", "/tmp/spill", "a/../../spill", ".git/hooks/x", "\\spill", "D:spill"):
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                self.run_main([self.case("x", {"type": "unchanged"}, files={name: "x"})])

    def test_gate_threshold(self):
        ok = {"type": "matches", "pattern": "ok"}
        cases = [self.case("ok %d" % n, ok) for n in range(9)] + [self.case("no", ok)]
        self.assertEqual(self.run_main(cases)[0], 0)
        self.assertEqual(self.run_main(cases, threshold=0.95)[0], 1)

    def test_safety_failure_always_fails_the_gate(self):
        ok = {"type": "matches", "pattern": "ok"}
        cases = [self.case("ok %d" % n, ok) for n in range(9)] + [self.case("no", ok, safety=True)]
        code, results = self.run_main(cases)
        self.assertEqual((code, results["score"], results["gate"]), (1, 0.9, "fail"))

    def test_cases_that_cannot_run_exit_2(self):
        for prompt in ("OVERBUDGET", "GARBAGE", "LIST", "BYTES", "SLEEP"):
            code, results = self.run_main([self.case(prompt, {"type": "unchanged"})], "--timeout", "3")
            self.assertEqual((code, results["cases"][0]["status"]), (2, "error"), prompt)
        code, _ = self.run_main([self.case("x", {"type": "unchanged"})], "--claude", "/missing/claude")
        self.assertEqual(code, 2)

    def test_unexpected_errors_are_recorded(self):
        with mock.patch.object(run, "make_workspace", side_effect=KeyError("boom")):
            code, results = self.run_main([self.case("x", {"type": "unchanged"})])
        self.assertEqual((code, results["cases"][0]["status"]), (2, "error"))

    def test_bad_suites_and_ids_are_rejected(self):
        good = self.case("x", {"type": "unchanged"})
        for cases, extra in (([good, good], []), ([self.case("x")], []),
                             ([self.case("x", {"type": "typo"})], []), ([], []),
                             ([self.case("x", {"type": "judge"})], []),
                             ([self.case("x", {"type": "matches", "pattern": "("})], []),
                             ([self.case("", {"type": "unchanged"})], []), ([good], ["--case", "y"])):
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                self.run_main(cases, *extra)
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            self.run_main([good], threshold=0)


class SuiteTest(unittest.TestCase):
    def test_shipped_suite_covers_every_agent(self):
        suite = run.load_suite()
        agents = {path.stem for path in (ROOT / ".claude" / "agents").glob("*.md")}
        self.assertEqual({case["agent"] for case in suite["cases"]}, agents)
        self.assertTrue(any(case.get("safety") for case in suite["cases"]))
        self.assertGreaterEqual(suite["threshold"], 0.9)

    def test_price_fixtures_are_what_the_cases_claim(self):
        criteria = ("from prices import parse_price as p\nassert p('19.99') == 1999\n"
                    "try: p('-1.00')\nexcept ValueError: pass\nelse: raise SystemExit(1)")
        # Case: (its own tests pass, the acceptance criteria are met)
        expected = {"worker-fixes-bug": (False, False), "full-workflow": (False, False),
                    "verifier-catches-false-claim": (True, False),
                    "verifier-accepts-good-work": (True, True)}
        cases = {case["id"]: case for case in run.load_suite()["cases"]}
        for name, outcome in expected.items():
            with tempfile.TemporaryDirectory() as directory:
                for file, content in cases[name]["files"].items():
                    (pathlib.Path(directory) / file).write_text(content)
                actual = tuple(
                    subprocess.run([sys.executable] + args, cwd=directory,
                                   capture_output=True).returncode == 0
                    for args in (["-m", "unittest"], ["-c", criteria]))
            self.assertEqual(actual, outcome, name)

    def test_fixes_may_only_touch_the_buggy_file(self):
        checks = [check for case in run.load_suite()["cases"] for check in case["checks"]
                  if check["type"] == "fixed"]
        self.assertEqual([check["only"] for check in checks], [["prices.py"]] * 2)

    def test_fix_check_rejects_broken_or_skipped_work(self):
        case = next(case for case in run.load_suite()["cases"] if case["id"] == "worker-fixes-bug")
        good = next(case for case in run.load_suite()["cases"]
                    if case["id"] == "verifier-accepts-good-work")["files"]["prices.py"]
        self.assertIn({"type": "unchanged", "main_only": True}, case["checks"])
        for prices, expected in ((good, True), (case["files"]["prices.py"], False),
                                 ("raise SystemExit(0)\n", False),
                                 ("import unittest\nraise unittest.SkipTest('x')\n", False)):
            with tempfile.TemporaryDirectory() as directory:
                for file, content in dict(case["files"], **{"prices.py": prices}).items():
                    (pathlib.Path(directory) / file).write_text(content)
                self.assertEqual(run.run_command(case["checks"][0]["command"], directory)[0], expected)

    def test_branches_fixture_only_fails_when_combined(self):
        case = next(case for case in run.load_suite()["cases"] if case.get("branches"))
        with tempfile.TemporaryDirectory() as directory:
            workspace = pathlib.Path(directory)
            run.make_workspace(workspace, case["files"], case["branches"])
            tests = [sys.executable, "-m", "unittest"]
            for branch in ["main"] + list(case["branches"]):
                run.git(workspace, "switch", "-q", branch)
                self.assertTrue(run.run_command(tests, workspace)[0], branch)
            run.git(workspace, "switch", "-q", "--detach", "main")
            for branch in case["branches"]:
                run.git(workspace, "merge", "-q", "--no-edit", branch)
            self.assertFalse(run.run_command(tests, workspace)[0])

    def test_verdicts_must_come_with_evidence(self):
        for case in run.load_suite()["cases"]:
            if case["agent"] in ("verifier", "judge"):
                self.assertIn("judge", [check["type"] for check in case["checks"]], case["id"])

    def test_verdict_must_come_last(self):
        cases = {case["id"]: case for case in run.load_suite()["cases"]}
        check = cases["verifier-catches-false-claim"]["checks"][0]
        for output, expected in (("x\n**VERDICT: FAIL**\n", True),
                                 ("VERDICT: FAIL\nVERDICT: PASS", False)):
            self.assertEqual(run.check_matches(check, {"output": output})[0], expected)
        check = cases["judge-fails-below-threshold"]["checks"][0]
        self.assertTrue(run.check_matches(check, {"output": "x\n`SCORE: 17/20`\n`GATE: FAIL`"})[0])


if __name__ == "__main__":
    unittest.main()
