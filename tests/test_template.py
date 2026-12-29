"""Checks on the template's own files: agents, links, and leftover personal details."""
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
AGENTS = ROOT / ".claude" / "agents"
SKIP = {".git", "__pycache__", "results", "worktrees"}


def frontmatter(path):
    head = re.match(r"---\n(.*?)\n---\n", path.read_text(encoding="utf-8"), re.DOTALL)
    if not head:
        raise AssertionError("%s has no frontmatter" % path.name)
    return dict(line.split(": ", 1) for line in head.group(1).splitlines())


def shipped_files():
    for path in ROOT.rglob("*"):
        if path.is_file() and not SKIP & set(path.relative_to(ROOT).parts):
            if path.suffix in {".md", ".json", ".py", ".yml"} or path.name == ".gitignore":
                yield path


class AgentTest(unittest.TestCase):
    def test_every_role_is_defined(self):
        self.assertEqual({path.stem for path in AGENTS.glob("*.md")},
                         {"orchestrator", "worker", "verifier", "judge"})
        for path in AGENTS.glob("*.md"):
            fields = frontmatter(path)
            self.assertEqual(fields["name"], path.stem)
            self.assertTrue(fields["description"])

    def test_tool_limits(self):
        # A missing or misspelled `tools` field silently grants every tool.
        # `custom-agent` lets Copilot delegate; Claude Code ignores it.
        self.assertEqual(frontmatter(AGENTS / "orchestrator.md")["tools"],
                         "Agent(worker, verifier, judge), custom-agent, Read, Grep, Glob")
        self.assertEqual(frontmatter(AGENTS / "verifier.md")["tools"], "Read, Grep, Glob, Bash")
        self.assertEqual(frontmatter(AGENTS / "judge.md")["tools"], "Read, Grep, Glob")

    def test_every_subagent_reads_the_rules(self):
        # Copilot and Codex don't pass the project's rules on to subagents.
        for role in ("worker", "verifier", "judge"):
            self.assertRegex((AGENTS / (role + ".md")).read_text(encoding="utf-8"),
                             r"(?i)read\s+CLAUDE\.md \(it may be in \.claude/\)")

    def test_worker_is_isolated(self):
        fields = frontmatter(AGENTS / "worker.md")
        self.assertEqual(fields["isolation"], "worktree")
        self.assertEqual(fields["disallowedTools"], "Agent")


class ContentTest(unittest.TestCase):
    def test_installed_docs_warn_before_the_paid_command(self):
        text = (ROOT / "evals" / "cases.md").read_text(encoding="utf-8")
        for warning in ("costs money", "isn't sandboxed"):
            self.assertLess(text.index(warning), text.index("python3 evals/run.py"))

    def test_referenced_paths_exist(self):
        for path in shipped_files():
            if path.suffix != ".md":
                continue
            for name in re.findall(r"(?:\.claude/agents/|evals/|templates/)[\w.-]*",
                                   path.read_text(encoding="utf-8")):
                if name != "evals/results":
                    self.assertTrue((ROOT / name.rstrip(".")).exists(), "%s: %s" % (path.name, name))

    def test_links_between_docs_work(self):
        for path in shipped_files():
            if path.suffix != ".md":
                continue
            for link in re.findall(r"\]\((?!https?:)([^)\s]+)\)", path.read_text(encoding="utf-8")):
                name, _, anchor = link.partition("#")
                target = path.parent / name if name else path
                self.assertTrue(target.exists(), "%s: %s" % (path.name, link))
                if anchor:
                    headings = re.findall(r"(?m)^#+ (.+)$", target.read_text(encoding="utf-8"))
                    slugs = {re.sub(r"[^\w -]", "", h.lower()).replace(" ", "-") for h in headings}
                    self.assertIn(anchor, slugs, "%s: %s" % (path.name, link))

    def test_no_personal_references(self):
        patterns = {
            "email": r"[\w.+-]+@(?!example\.)[\w-]+\.\w+",
            "handle": r"(?<![\w/])@[A-Za-z]\w{2,}",
            "social link": r"(?i)(?:instagram|tiktok|twitter|linkedin|facebook|youtube)\.com",
            "home folder": r"/(?:Users|home)/\w+",
            "secret": r"\b(?:sk-[\w-]{16,}|gh[pousr]_\w{20,}|AKIA[0-9A-Z]{16})",
        }
        for path in shipped_files():
            if path == pathlib.Path(__file__).resolve():
                continue
            for kind, pattern in patterns.items():
                found = re.search(pattern, path.read_text(encoding="utf-8"))
                self.assertIsNone(found, "%s in %s" % (kind, path.relative_to(ROOT)))


if __name__ == "__main__":
    unittest.main()
