#!/usr/bin/env python3
"""Add this workflow to a repo, or update it there, keeping what the repo already has.

Shows what would change. Add --apply to write it.
"""
import argparse
import difflib
import os
import pathlib
import re
import subprocess
import sys

SOURCE = pathlib.Path(__file__).resolve().parent
START, END = "<!-- agentic-coding-workflow:start", "<!-- agentic-coding-workflow:end -->"
NAME = "agentic-coding-workflow:"
# Both markers must be whole lines. The start may hold a note in parentheses.
BLOCK = re.compile(r"^" + re.escape(START) + r"(?: \([^()\r\n]*\))? -->\r?\n.*?^" + re.escape(END)
                   + r"(?=\s*$)", re.DOTALL | re.MULTILINE)
COPIED = [".claude/agents/orchestrator.md", ".claude/agents/worker.md",
          ".claude/agents/verifier.md", ".claude/agents/judge.md",
          "evals/cases.md", "evals/agents.json", "evals/run.py", "templates/TASK.md"]
RULES = ["CLAUDE.md", ".claude/CLAUDE.md", "AGENTS.md"]
IGNORED = [".claude/worktrees/", "evals/results/"]
PRIVATE = [folder + "example.json" for folder in IGNORED]  # Files git should ignore.
MEMORY = """## Memory rules (learned from failures — human-approved only)
<!-- Format: - [YYYY-MM-DD] Rule. (Why: the failure it prevents.) -->
"""


class InstallError(Exception):
    """The install can't go ahead. Nothing has been written."""


def read(path):
    """Return the text with its line endings untouched, or None if there is no file."""
    if not path.exists():
        return None
    try:
        return path.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        raise InstallError("%s is not UTF-8 text" % path)


def template(name):
    """Return a template file's text with \\n line endings, however it was checked out."""
    return read(SOURCE / name).replace("\r\n", "\n")


def git(repo, *args, raw=False, ok=(0,)):
    # Inside a git hook, GIT_DIR and friends would point at another repo.
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    done = subprocess.run(["git", "-C", str(repo)] + list(args), env=env,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if done.returncode not in ok:
        raise InstallError("git: " + done.stderr.decode("utf-8", "replace").strip())
    return done.stdout if raw else done.stdout.decode("utf-8", "surrogateescape").rstrip("\n")


def append(old, text):
    """Add text at the end of old, after a blank line, using old's line endings."""
    if not old.strip():
        return old + text
    newline = "\r\n" if "\r\n" in old else "\n"
    return old.rstrip("\r\n") + newline * 2 + text.replace("\n", newline)


def merge_rules(old, new):
    """Return CLAUDE.md with the workflow added or updated, and a note if it can't be."""
    if old is None:
        return new, None
    block = BLOCK.search(new).group(0)
    if NAME in old:
        if old.count(NAME) != 2 or not BLOCK.search(old):
            raise InstallError("CLAUDE.md has damaged agentic-coding-workflow markers. It needs one "
                               "start line and one end line, in that order, each on its own line")
        if "\r\n" in old:
            block = block.replace("\n", "\r\n")
        return BLOCK.sub(lambda _: block, old), None
    if re.search(r"^## Workflow: Build & Verify\s*$", old, re.MULTILINE):
        return old, ("has this workflow without the update markers. To allow updates, delete its "
                     "Workflow and Hard rules sections and run this again")
    new = append(old, block + "\n")
    if not re.search(r"^#+ Memory rules", old, re.MULTILINE):
        new = append(new, MEMORY)
    return new, None


def merge_ignore(old):
    present = {line.strip().strip("/") for line in (old or "").splitlines()}
    missing = [line for line in IGNORED if line.strip("/") not in present]
    return append(old or "", "\n".join(missing) + "\n") if missing else old


def plan(repo, codex=False, replace=()):
    """Return ({path: (old, new)}, [(path, note)]) without writing anything."""
    changes, notes = {}, []

    def add(name, old, new):
        if new != old:
            changes[name] = (old, new)

    rules = "CLAUDE.md"
    if not (repo / rules).exists() and (repo / ".claude/CLAUDE.md").exists():
        rules = ".claude/CLAUDE.md"
    old = read(repo / rules)
    new, note = merge_rules(old, template("CLAUDE.md"))
    add(rules, old, new)
    if note:
        notes.append((rules, note))

    # Codex reads AGENTS.md, which in some repos is the same file as CLAUDE.md.
    agents = repo / "AGENTS.md"
    pointer = "Before any work, read %s and follow it." % rules
    same_file = agents.exists() and (repo / rules).exists() and agents.samefile(repo / rules)
    if (agents.exists() or codex) and not same_file:
        old = read(agents)
        if pointer not in (old or ""):
            add("AGENTS.md", old, append(old or "", pointer + "\n"))

    for name in COPIED:
        old, new = read(repo / name), template(name)
        if old is not None and old.replace("\r\n", "\n") == new:
            continue
        if old is None or name in replace:
            add(name, old, new)
        else:
            notes.append((name, "differs from the template, so it was kept. "
                                "To take the template's version: --replace " + name))

    old = read(repo / ".gitignore")
    add(".gitignore", old, merge_ignore(old))
    return changes, notes


def committed(repo, path):
    """Whether the last commit holds this content, give or take line endings.

    `git status` can't tell: its settings, index flags, and filters can hide changes.
    """
    name = path.relative_to(repo).as_posix()
    try:
        saved = git(repo, "cat-file", "blob", "HEAD:" + name, raw=True)
    except InstallError:
        return False
    return saved.replace(b"\r\n", b"\n") == path.read_bytes().replace(b"\r\n", b"\n")


def tracked_files(repo):
    """Every path git has, staged or in the last commit, as `key` would write it."""
    paths = git(repo, "ls-files", "-z").split("\0")
    if git(repo, "rev-parse", "-q", "--verify", "HEAD", ok=(0, 1)):
        paths += git(repo, "ls-tree", "-r", "-z", "--name-only", "HEAD").split("\0")
    key = path_key(repo)
    return {key(path) for path in paths}


def path_key(repo):
    """How to compare paths: macOS and Windows usually ignore upper and lower case."""
    setting = git(repo, "config", "--type=bool", "--default=false", "core.ignorecase")
    return str.lower if setting == "true" else str


def ignored(repo, paths):
    # Exit code 1 means none of them. Files git already tracks don't count.
    return git(repo, "check-ignore", "--", *paths, ok=(0, 1)).splitlines()


def check(repo, changes):
    """Refuse unsafe destinations, and return the files git couldn't restore."""
    known, key = tracked_files(repo), path_key(repo)
    for name in dict.fromkeys(RULES + list(changes)):
        if not os.path.lexists(str(repo / name)) and key(name) in known:
            raise InstallError("git has %s, but it's missing from this folder (deleted, or left out "
                               "by a sparse checkout). Restore it, or commit its deletion" % name)
    # Submodules are other repos. Git lists them with mode 160000.
    for entry in git(repo, "ls-files", "--stage", "-z").split("\0"):
        if entry.startswith("160000 "):
            module = entry.split("\t", 1)[1]
            for name in COPIED + RULES + PRIVATE:
                if key(name).startswith(key(module) + "/"):
                    raise InstallError("%s is a git submodule, so %s would go into another repo"
                                       % (module, name))
    for name in COPIED + RULES + PRIVATE:
        for folder in list((repo / name).parents)[:name.count("/")]:
            if (folder / ".git").exists():
                raise InstallError("%s is a separate git repo" % folder)
    unsaved, seen = [], {}
    for name, (old, _) in changes.items():
        path = repo / name
        real = path.resolve()
        if repo not in real.parents:
            raise InstallError("%s is a link to a file outside the repo" % name)
        if ".git" in [part.lower() for part in real.relative_to(repo).parts]:
            raise InstallError("%s is a link into git's own folder" % name)
        rules = [repo / rule for rule in RULES]
        if real != path and not (path in rules and real in rules):
            raise InstallError("%s is a link to %s" % (name, real.relative_to(repo)))
        if real in seen:
            raise InstallError("%s and %s are the same file" % (seen[real], name))
        seen[real] = name
        if path.is_symlink() and old is None:
            raise InstallError("%s is a broken link" % name)
        for parent in real.parents:
            if parent.exists() and not parent.is_dir():
                raise InstallError("%s is a file, not a folder" % parent)
        if old is not None and real.stat().st_nlink > 1:
            raise InstallError("%s is hard-linked to another file, which would change too" % name)
        if old is not None and not committed(repo, real):
            unsaved.append(name)
    return unsaved


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("repo", type=pathlib.Path, help="top folder of your git repo")
    parser.add_argument("--apply", action="store_true", help="write the changes")
    parser.add_argument("--codex", action="store_true",
                        help="create AGENTS.md if there is none (an existing one is always updated)")
    parser.add_argument("--replace", action="append", default=[], metavar="PATH", choices=COPIED,
                        help="replace your version of this file with the template's; repeatable. "
                             "One of: " + ", ".join(COPIED))
    args = parser.parse_args(argv)
    try:
        repo = args.repo.resolve()
        if not repo.is_dir():
            raise InstallError("%s is not a folder" % args.repo)
        if repo == SOURCE:
            raise InstallError("this is the template itself; give the path of your own repo")
        if pathlib.Path(git(repo, "rev-parse", "--show-toplevel")).resolve() != repo:
            raise InstallError("%s is not the top folder of its git repo" % args.repo)
        changes, notes = plan(repo, args.codex, args.replace)
        unsaved = check(repo, changes)
        installed = [name for name in dict.fromkeys(COPIED + RULES + list(changes))
                     if name in changes or (repo / name).exists()]
        warnings = ["git ignores %s, so your teammates won't get it" % name
                    for name in ignored(repo, installed)]
        if args.apply and unsaved:
            raise InstallError("commit these files first, so you can undo the changes: "
                               + ", ".join(unsaved))
    except (InstallError, OSError) as error:
        print("Nothing was changed: %s" % error, file=sys.stderr)
        return 2

    for name, (old, new) in changes.items():
        if old is not None and not args.apply:
            print("\n".join(difflib.unified_diff(old.splitlines(), new.splitlines(),
                                                 name, name + " (new)", lineterm="")) + "\n")
    for name, (old, new) in changes.items():
        if args.apply:
            path = repo / name
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(new.encode("utf-8"))
            except OSError as error:
                print("Stopped partway, at %s: %s" % (name, error), file=sys.stderr)
                return 2
        print("%-7s %s" % ("create" if old is None else "update", name))
    for name, note in notes:
        print("%-7s %s: %s" % ("keep", name, note))
    if args.apply or ".gitignore" not in changes:
        warnings += ["git doesn't ignore %s, so files there could be committed" % name
                     for name in PRIVATE if name not in ignored(repo, PRIVATE)]
    for warning in warnings:
        print("WARNING %s" % warning)
    if warnings:
        print("        To see the rule behind each one: git check-ignore -v PATH")
    if not changes:
        print("Nothing to change.")
    elif args.apply:
        print("\nDone. Review with `git status` and `git diff`, then fill in any TODOs.")
    else:
        print("\nPreview only. Add --apply to write this.")
        if unsaved:
            print("Commit these first: " + ", ".join(unsaved))
    return 0


if __name__ == "__main__":
    sys.exit(main())
