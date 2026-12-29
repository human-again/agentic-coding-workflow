"""Tests for install.py: it must never lose what a repo already has."""
import contextlib
import importlib.util
import io
import os
import pathlib
import subprocess
import tempfile
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("install", str(ROOT / "install.py"))
install = importlib.util.module_from_spec(spec)
spec.loader.exec_module(install)

WORKER = ".claude/agents/worker.md"
POINTER = "Before any work, read CLAUDE.md and follow it."


class InstallTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.outside = pathlib.Path(temp.name).resolve()
        self.repo = self.outside / "repo"
        self.repo.mkdir()
        self.git("init", "-q")

    def git(self, *args):
        return install.git(self.repo, "-c", "user.name=t", "-c", "user.email=t@example.com",
                           "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null",
                           "-c", "core.autocrlf=false", *args)

    def commit(self, files=None):
        for name, text in (files or {}).items():
            path = self.repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(text.encode("utf-8"))
        self.git("add", "-A")
        self.git("commit", "-qm", "x", "--allow-empty")

    def run_it(self, *args, code=0):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            self.assertEqual(install.main([str(self.repo)] + list(args)), code, out.getvalue())
        return out.getvalue()

    def text(self, name):
        return (self.repo / name).read_bytes().decode("utf-8")

    def test_empty_repo_gets_everything_but_agents_md(self):
        self.run_it("--apply")
        for name in install.COPIED + ["CLAUDE.md"]:
            self.assertEqual(self.text(name), (ROOT / name).read_text(encoding="utf-8"))
        self.assertFalse((self.repo / "AGENTS.md").exists())
        self.assertEqual(self.text(".gitignore").splitlines(), install.IGNORED)

    def test_preview_writes_nothing(self):
        self.commit({"CLAUDE.md": "# Mine\n"})
        self.assertIn("+## Hard rules", self.run_it())
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_existing_files_are_added_to(self):
        self.commit({"CLAUDE.md": "# Mine\n\nUse tabs.", "AGENTS.md": "# Codex\n",
                     ".gitignore": "node_modules\n.claude/worktrees\n"})
        self.run_it("--apply")
        rules = self.text("CLAUDE.md")
        self.assertTrue(rules.startswith("# Mine\n\nUse tabs.\n\n" + install.START))
        self.assertEqual(rules.count("## Memory rules"), 1)
        self.assertNotIn("[example]", rules)
        self.assertEqual(self.text("AGENTS.md"), "# Codex\n\n%s\n" % POINTER)
        self.assertEqual(self.text(".gitignore"),
                         "node_modules\n.claude/worktrees\n\nevals/results/\n")

    def test_second_run_changes_nothing(self):
        self.commit({"CLAUDE.md": "# Mine\n", "AGENTS.md": "# Codex\n"})
        self.run_it("--apply")
        self.assertIn("Nothing to change.", self.run_it("--apply"))

    def test_update_replaces_only_the_marked_part(self):
        self.commit({"CLAUDE.md": "# Top \\1\n%s -->\nold rule\n%s\n## Memory rules\n- keep\n"
                                  % (install.START, install.END)})
        self.run_it("--apply")
        rules = self.text("CLAUDE.md")
        self.assertTrue(rules.startswith("# Top \\1\n" + install.START))
        self.assertTrue(rules.endswith(install.END + "\n## Memory rules\n- keep\n"))
        self.assertNotIn("old rule", rules)
        self.assertIn("## Hard rules", rules)

    def test_unmarked_copy_is_not_duplicated(self):
        old = "# Mine\n\n## Workflow: Build & Verify\nmy version\n"
        self.commit({"CLAUDE.md": old})
        self.assertIn("without the update markers", self.run_it("--apply"))
        self.assertEqual(self.text("CLAUDE.md"), old)

    def test_damaged_markers_stop_everything(self):
        for bad in (install.START + " -->\n", install.END + "\n" + install.START + " -->\n",
                    (install.START + " -->\n" + install.END + "\n") * 2):
            self.commit({"CLAUDE.md": bad})
            self.assertIn("damaged", self.run_it("--apply", code=2))
            self.assertEqual(self.git("status", "--porcelain"), "")

    def test_customised_role_is_kept_unless_replaced(self):
        self.commit({WORKER: "my worker\n"})
        self.assertIn("--replace " + WORKER, self.run_it("--apply"))
        self.assertEqual(self.text(WORKER), "my worker\n")
        self.run_it("--apply", "--replace", WORKER)
        self.assertEqual(self.text(WORKER), (ROOT / WORKER).read_text(encoding="utf-8"))

    def test_unsaved_or_ignored_files_are_not_touched(self):
        self.commit({"CLAUDE.md": "# Mine\n"})
        (self.repo / "CLAUDE.md").write_text("# Unsaved\n")
        self.assertIn("commit these files first", self.run_it("--apply", code=2))
        self.assertEqual(self.text("CLAUDE.md"), "# Unsaved\n")
        self.assertFalse((self.repo / WORKER).exists())
        self.git("rm", "-q", "--cached", "CLAUDE.md")
        self.commit({".gitignore": "CLAUDE.md\n"})
        self.assertIn("commit these files first", self.run_it("--apply", code=2))

    def test_windows_line_endings_are_kept(self):
        self.commit({"CLAUDE.md": "# Mine\r\n\r\nRule\r\n"})
        self.run_it("--apply")
        self.assertNotIn("\n", self.text("CLAUDE.md").replace("\r\n", ""))
        self.commit()
        self.assertIn("Nothing to change.", self.run_it())

    def test_codex_option_creates_agents_md(self):
        self.run_it("--apply", "--codex")
        self.assertEqual(self.text("AGENTS.md"), POINTER + "\n")

    def test_shared_rules_file_is_updated_once(self):
        os.symlink("AGENTS.md", str(self.repo / "CLAUDE.md"))
        self.commit({"AGENTS.md": "# Shared\n"})
        self.run_it("--apply", "--codex")
        self.assertTrue((self.repo / "CLAUDE.md").is_symlink())
        self.assertEqual(self.text("AGENTS.md").count(install.START), 1)
        self.assertNotIn(POINTER, self.text("AGENTS.md"))

    def test_rules_in_the_claude_folder_are_found(self):
        self.commit({".claude/CLAUDE.md": "# Mine\n"})
        self.run_it("--apply", "--codex")
        self.assertIn(install.START, self.text(".claude/CLAUDE.md"))
        self.assertFalse((self.repo / "CLAUDE.md").exists())
        self.assertIn("read .claude/CLAUDE.md", self.text("AGENTS.md"))

    def test_links_out_of_the_repo_are_refused(self):
        (self.outside / "personal.md").write_text("private\n")
        os.symlink("../personal.md", str(self.repo / "CLAUDE.md"))
        self.commit()
        self.assertIn("outside the repo", self.run_it("--apply", code=2))
        self.assertEqual((self.outside / "personal.md").read_text(), "private\n")

    def test_wrong_targets_are_refused(self):
        self.commit({"sub/file": "x"})
        with contextlib.redirect_stderr(io.StringIO()):
            for target in (self.repo / "sub", self.repo / "missing", self.outside, ROOT):
                self.assertEqual(install.main([str(target), "--apply"]), 2)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_files_git_could_not_restore_are_refused(self):
        def untracked():
            self.git("config", "status.showUntrackedFiles", "no")
            (self.repo / WORKER).parent.mkdir(parents=True)

        def flagged(flag):
            self.commit({WORKER: "committed\n"})
            self.git("update-index", flag, WORKER)

        def nested():
            (self.repo / WORKER).parent.mkdir(parents=True)
            install.git(self.repo / ".claude", "init", "-q")

        def filtered():
            self.git("config", "filter.hide.clean", "grep -v precious || true")
            self.commit({WORKER: "committed\n", ".gitattributes": "*.md filter=hide\n"})

        for prepare in (untracked, nested, filtered, lambda: flagged("--assume-unchanged"),
                        lambda: flagged("--skip-worktree")):
            self.setUp()
            self.commit()
            prepare()
            (self.repo / WORKER).write_text("committed\nprecious\n")
            self.run_it("--apply", "--replace", WORKER, code=2)
            self.assertEqual(self.text(WORKER), "committed\nprecious\n")

    def test_tracked_files_missing_from_disk_are_not_replaced(self):
        def sparse():
            self.git("sparse-checkout", "set", "--no-cone", "/src/")

        def deleted():
            (self.repo / WORKER).unlink()

        def staged():
            self.git("rm", "-q", WORKER)

        for prepare in (sparse, deleted, staged):
            self.setUp()
            self.commit({WORKER: "my worker\n", "src/x": "x"})
            prepare()
            for args in ([], ["--apply"], ["--apply", "--replace", WORKER]):
                self.assertIn("missing from this folder", self.run_it(*args, code=2))
            self.assertFalse((self.repo / WORKER).exists())
        self.commit()
        self.run_it("--apply")  # Fine once the deletion is committed.

    def test_missing_files_are_noticed_whatever_their_case(self):
        self.git("config", "core.ignorecase", "true")
        self.commit({".claude/agents/Worker.md": "my worker\n", "src/x": "x"})
        self.git("sparse-checkout", "set", "--no-cone", "/src/")
        self.assertIn("git has " + WORKER, self.run_it("--apply", code=2))

    def test_submodules_are_refused_before_anything_is_written(self):
        module = self.outside / "module"
        module.mkdir()
        install.git(module, "init", "-q")
        install.git(module, "-c", "user.name=t", "-c", "user.email=t@example.com", "-c",
                    "commit.gpgsign=false", "commit", "-q", "--allow-empty", "-m", "x")
        for path in ("templates", "Evals", "evals/results", ".claude/worktrees"):
            self.setUp()
            self.git("config", "core.ignorecase", "true")
            self.git("-c", "protocol.file.allow=always", "submodule", "--quiet", "add",
                     str(module), path)
            self.commit()
            for args in ([], ["--apply"]):
                self.assertIn(path + " is a git submodule", self.run_it(*args, code=2))
            self.assertEqual(self.git("status", "--porcelain"), "")

    def test_other_repos_on_disk_are_refused(self):
        for path in ("templates", "evals/results", ".claude"):
            self.setUp()
            (self.repo / path).mkdir(parents=True)
            install.git(self.repo / path, "init", "-q")
            before = sorted(self.repo.rglob("*"))
            self.assertIn("separate git repo", self.run_it("--apply", code=2))
            self.assertEqual(sorted(self.repo.rglob("*")), before)

    def test_unrelated_submodule_is_fine(self):
        module = self.outside / "module"
        module.mkdir()
        install.git(module, "init", "-q")
        install.git(module, "-c", "user.name=t", "-c", "user.email=t@example.com", "-c",
                    "commit.gpgsign=false", "commit", "-q", "--allow-empty", "-m", "x")
        self.git("-c", "protocol.file.allow=always", "submodule", "--quiet", "add",
                 str(module), "vendor")
        self.commit()
        self.assertNotIn("WARNING", self.run_it("--apply"))

    def test_missing_rules_file_is_noticed_even_if_another_is_used(self):
        self.commit({".claude/CLAUDE.md": "# Mine\n", "AGENTS.md": "# Codex\n"})
        (self.repo / "AGENTS.md").unlink()
        self.assertIn("git has AGENTS.md", self.run_it("--apply", code=2))

    def test_warns_when_git_would_not_share_the_files(self):
        self.commit({".gitignore": ".claude/\nAGENTS.md\n"})
        for args in (["--codex"], ["--codex", "--apply"], []):  # The last run changes nothing.
            out = self.run_it(*args)
            self.assertIn("git ignores " + WORKER, out)
            self.assertIn("git ignores AGENTS.md", out)
            self.assertNotIn("git ignores evals/run.py", out)
        self.git("add", "-f", ".claude/agents", "AGENTS.md")
        self.assertNotIn("WARNING", self.run_it())

    def test_warns_when_private_files_could_be_committed(self):
        for exception in ("!evals/results/\n",
                          "!evals/results/\nevals/results/*\n!evals/results/*.json\n"):
            self.setUp()
            self.commit({".gitignore": ".claude/worktrees/\nevals/results/\n" + exception})
            out = self.run_it("--apply")
            self.assertIn("doesn't ignore evals/results/", out)
            self.assertNotIn("doesn't ignore .claude/worktrees/", out)

    def test_ordinary_install_has_no_warnings(self):
        self.commit({"CLAUDE.md": "# Mine\n"})
        for args in ([], ["--apply"], []):
            self.assertNotIn("WARNING", self.run_it(*args))

    def test_hard_links_are_refused(self):
        self.commit({WORKER: "shared\n"})
        os.link(str(self.repo / WORKER), str(self.outside / "personal.md"))
        self.run_it("--apply", "--replace", WORKER, code=2)
        self.assertEqual((self.outside / "personal.md").read_text(), "shared\n")

    def test_links_into_git_or_onto_another_target_are_refused(self):
        os.symlink(".git", str(self.repo / "evals"))
        self.commit()
        self.run_it("--apply", code=2)
        self.assertFalse((self.repo / ".git" / "run.py").exists())
        (self.repo / "evals").unlink()
        os.symlink("CLAUDE.md", str(self.repo / ".gitignore"))
        self.commit({"CLAUDE.md": "# Mine\n"})
        self.run_it("--apply", code=2)
        self.assertEqual(self.text("CLAUDE.md"), "# Mine\n")

    def test_linked_role_file_is_refused(self):
        (self.repo / WORKER).parent.mkdir(parents=True)
        os.symlink("../../README.md", str(self.repo / WORKER))
        self.commit({"README.md": "mine\n"})
        self.run_it("--apply", "--replace", WORKER, code=2)
        self.assertEqual(self.text("README.md"), "mine\n")

    def test_rules_file_linked_to_something_else_is_refused(self):
        for name, target in (("CLAUDE.md", "README.md"), ("AGENTS.md", "README.md"),
                             ("CLAUDE.md", WORKER)):
            self.setUp()
            os.symlink(target, str(self.repo / name))
            self.commit({target: "mine\n"})
            self.run_it("--apply", code=2)
            self.assertEqual(self.text(target), "mine\n")

    def test_lookalike_markers_are_refused(self):
        for start in (install.START + "er notes -->", install.START + " never closed",
                      install.START + " notes -->", install.START + " --> mine <!-- x -->",
                      "text " + install.START + " -->"):
            old = "%s\nmy rules\n%s\n" % (start, install.END)
            self.commit({"CLAUDE.md": old})
            self.run_it("--apply", code=2)
            self.assertEqual(self.text("CLAUDE.md"), old)

    def test_template_with_windows_line_endings(self):
        source = self.outside / "template"
        for name in install.COPIED + ["CLAUDE.md"]:
            (source / name).parent.mkdir(parents=True, exist_ok=True)
            text = (ROOT / name).read_text(encoding="utf-8")
            (source / name).write_bytes(text.replace("\n", "\r\n").encode("utf-8"))
        self.commit({"CLAUDE.md": "# Mine\r\n"})
        with mock.patch.object(install, "SOURCE", source):
            self.run_it("--apply")
            self.assertNotIn("\r\r", self.text("CLAUDE.md"))
            self.assertNotIn("differs", self.run_it())

    def test_installed_evals_run_with_rules_in_the_claude_folder(self):
        self.commit({".claude/CLAUDE.md": "# Mine\n"})
        self.run_it("--apply")
        spec = importlib.util.spec_from_file_location("installed", str(self.repo / "evals/run.py"))
        run = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(run)
        workspace = self.outside / "workspace"
        workspace.mkdir()
        run.make_workspace(workspace, {})
        self.assertTrue((workspace / ".claude" / "CLAUDE.md").exists())

    def test_ignores_the_git_repo_of_a_calling_hook(self):
        self.commit({"CLAUDE.md": "# Mine\n"})
        with mock.patch.dict(os.environ, {"GIT_DIR": str(self.outside / "other")}):
            self.run_it("--apply")
        self.assertIn(install.START, self.text("CLAUDE.md"))


if __name__ == "__main__":
    unittest.main()
