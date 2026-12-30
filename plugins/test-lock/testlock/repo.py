"""The repository the lock is protecting."""
import hashlib
import json
import os
import re
import subprocess
from fnmatch import fnmatch
from functools import cached_property

from .change import Change, check, product_blocks
from .command import segments
from .code import language
from .paths import category

CONFIG = ".test-lock/config.json"
RULE_ID = re.compile(r"^\s*[-*]\s*(R-[\w.-]+)\s*:", re.M)
INSTALLED = ("lock", "judge", "rules")


def checked_root(root):
    """An absolute directory, so it can never be read as a git option."""
    real = os.path.realpath(root)
    if not os.path.isdir(real):
        raise ValueError(f"not a directory: {root}")
    return real


def checked_ref(ref):
    """A commit or branch name, never an option."""
    if ref is not None and not re.fullmatch(r"[\w./@{}^~][\w./@{}^~+-]*", ref):
        raise ValueError(f"not a ref: {ref}")
    return ref


def git(root, *args):
    return subprocess.run(["git", "-C", checked_root(root), *args], capture_output=True, check=True).stdout.decode(errors="replace")


def root_of(path):
    """The git root holding path, or None."""
    while path and not os.path.isdir(path):
        path = os.path.dirname(path)
    run = subprocess.run(["git", "-C", path or ".", "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    return run.stdout.strip() if run.returncode == 0 else None


def locked_near(cwd):
    """Locked repositories at cwd or directly below it."""
    found = {root_of(cwd)}
    if os.path.isdir(cwd):
        found |= {os.path.join(cwd, n) for n in os.listdir(cwd) if os.path.isdir(os.path.join(cwd, n, ".git"))}
    return sorted(r for r in found if r and is_locked(r))


def is_locked(root):
    if os.path.isfile(os.path.join(root, CONFIG)):
        return True
    heads = subprocess.run(["git", "-C", root, "cat-file", "-e", f"HEAD:{CONFIG}"], capture_output=True)
    return heads.returncode == 0


COMMANDS = ("setup_command", "test_command", "mutation_command", "cases_command")
# Files a script reads, which a flag may name before the script itself.
SETTINGS = (".cfg", ".conf", ".ini", ".json", ".toml", ".txt", ".yaml", ".yml")
# Options whose value the program runs or reads ahead of the script, so it decides what passes too.
LOADERS = ("-r", "--require", "--import", "--loader", "--experimental-loader", "--preload", "--rcfile",
           "--init-file", "--config", "BASH_ENV")
# Options that take no value, with every --no one. After any other, the next word may be its value or the script.
SWITCHES = ("--", "--posix", "--login", "--verbose", "--quiet", "--strict", "--expose-gc", "--enable-source-maps",
            "--trace-warnings", "--allow-all")
# Short options that run no value of their own, trusted only after the program that reads them so.
SHORT_SWITCHES = {**dict.fromkeys(("sh", "bash", "dash", "zsh"), ("-e", "-u", "-x")),
                  **dict.fromkeys(("python", "python3"), ("-m", "-u"))}


def _named(command, folder=""):
    """For each simple command, one (word, path patterns) for each word, seen from the folder it runs in.
    A `sh -c` string is its own commands, and stands in its outer command as a script already found."""
    outer = []
    for words, _, separator in segments(command):
        if words[:1] == ["cd"] and len(words) > 1:
            folder = os.path.join(folder, words[1])
        else:
            named = []
            for word in words:
                if " " in word:
                    yield from _named(word, folder)
                    named.append((word, None))
                    continue
                module = word.replace(".", "/")
                forms = (word, word.split("=", 1)[-1], f"{module}.py", f"{module}/__main__.py")
                named.append((word, [os.path.normpath(os.path.join(folder, form)) for form in forms]))
            yield named
        if separator == "(":
            outer.append(folder)
        elif separator == ")" and outer:
            folder = outer.pop()


def command_files(config, tracked):
    """The scripts the commands call, named as a path, a glob or a Python module.

    In each simple command the first tracked file that cannot be a flag's value is the script. What follows it
    is its input, which the change is free to edit. Ahead of the script, the values of LOADERS, settings files
    and any word that may be a flag's value or the script are locked too. A value joined to its flag, as in
    `--input=src/a.py`, is locked only when no script follows."""
    found = set()
    for name in COMMANDS:
        for named in _named(config.get(name, "")):
            found |= _scripts(named, tracked)
    return tuple(sorted(found))


def _scripts(named, tracked):
    found, held, loading, valued, short = set(), set(), False, False, ()
    for word, patterns in named:
        short = short or SHORT_SWITCHES.get(os.path.basename(word), ())
        if patterns is None:
            return found
        matched = {f for f in tracked if any(f == p or fnmatch(f, p) for p in patterns)}
        option, joined, _ = word.partition("=")
        loads = loading or bool(joined) and option in LOADERS
        loading = word in LOADERS
        unsure = valued
        valued = word.startswith("-") and not (joined or word.startswith("--no") or word in SWITCHES + short)
        if loads or unsure:
            found |= matched
        elif joined or word.startswith("-"):
            found |= {f for f in matched if f.endswith(SETTINGS)}
            held |= matched
        else:
            found |= matched
            if any(not f.endswith(SETTINGS) for f in matched):
                return found
    return found | held


def show(root, ref, path):
    """The file at a commit, or None if it is not there."""
    run = subprocess.run(["git", "-C", checked_root(root), "show", "--end-of-options", f"{checked_ref(ref)}:{path}"], capture_output=True)
    return run.stdout.decode(errors="replace") if run.returncode == 0 else None


def read(root, path):
    """The file as git would store it: a symlink is its target's name."""
    base = checked_root(root)
    full = os.path.normpath(os.path.join(base, path))
    if not full.startswith(base + os.sep):
        raise ValueError(f"outside the repository: {path}")
    if os.path.islink(full):
        return os.readlink(full)
    if not os.path.isfile(full):
        return None
    with open(full, encoding="utf-8", errors="replace", newline="") as handle:
        return handle.read()


class Repo:
    """A locked repository, seen as the change from its base to the working tree or to a commit."""

    def __init__(self, root, base=None, head=None):
        base, head = checked_ref(base), checked_ref(head)
        self.root, self.head = root, head
        config_text = show(root, base, CONFIG) if base else read(root, CONFIG) or show(root, "HEAD", CONFIG)
        self.installing = config_text is None
        self.config = json.loads(config_text or show(root, head, CONFIG))
        self.base = base or git(root, "merge-base", "HEAD", f"origin/{self.config['base_branch']}").strip()
        if not base:
            self.installing = show(root, self.base, CONFIG) is None

    @cached_property
    def judge_globs(self):
        """The config's globs, and every file of the base branch that its commands name."""
        return tuple(self.config.get("judge_globs", ())) + command_files(self.config, self.tracked(self.base))

    def category(self, path):
        return category(path, self.judge_globs)

    def tracked(self, ref):
        return set(filter(None, git(self.root, "ls-tree", "-r", "-z", "--name-only", ref).split("\0")))

    def changed_paths(self, since):
        args = ["diff", "--name-only", "-z", "--no-renames", since] + ([self.head] if self.head else [])
        paths = set(filter(None, git(self.root, *args).split("\0")))
        if not self.head:
            paths |= set(filter(None, git(self.root, "ls-files", "--others", "--exclude-standard", "-z").split("\0")))
        return paths

    def now(self, path):
        return show(self.root, self.head, path) if self.head else read(self.root, path)

    def changes(self, overrides=None, pinned=None):
        """Changes since the base, plus edits to tests that were already pushed or have already failed."""
        overrides = overrides or {}
        current = lambda p: overrides[p] if p in overrides else self.now(p)
        paths = self.changed_paths(self.base) | set(overrides)
        found = [Change(p, show(self.root, self.base, p), current(p)) for p in sorted(paths)]
        frozen = dict(pinned or {})
        upstream = subprocess.run(["git", "-C", self.root, "rev-parse", "--verify", "-q", "@{upstream}"],
                                  capture_output=True)
        if upstream.returncode == 0 and not self.head:
            for p in self.changed_paths("@{upstream}") | set(overrides):
                old = show(self.root, "@{upstream}", p)
                if old is None or self.category(p) not in ("test", "case"):
                    continue
                # A file that matches the base again came from there, unless the base never had it.
                base = show(self.root, self.base, p)
                if base is None or current(p) != base:
                    frozen.setdefault(p, old)
        found += [Change(p, old, current(p)) for p, old in sorted(frozen.items()) if current(p) != old]
        return found

    def rule_ids(self):
        ids = set()
        for path in self.tracked(self.base):
            if category(path) == "rules":
                ids |= set(RULE_ID.findall(show(self.root, self.base, path)))
        return ids

    def own_packages(self):
        names = set()
        for path in self.tracked(self.base):
            parts = path.split("/")
            if parts[0] in ("src", "lib") and len(parts) > 1:
                parts = parts[1:]
            if path.endswith(".py"):
                names.add(parts[0].removesuffix(".py"))
        return names

    def blocks(self, changes):
        """Blocks of product code in the languages of the new tests."""
        wanted = {language(c.path) for c in changes if c.new is not None} - {"other"}
        if not wanted:
            return set()
        paths = [p for p in self.tracked(self.base) | {c.path for c in changes}
                 if language(p) in wanted and self.category(p) == "source"]
        sources = {p: self.now(p) for p in paths}
        return product_blocks({p: t for p, t in sources.items() if t})

    def violations(self, overrides=None, pinned=None, approved=(), tests_only=False):
        changes = self.changes(overrides, pinned)
        if self.installing:
            changes = [c for c in changes if self.category(c.path) not in INSTALLED]
        return check(changes, rule_ids=self.rule_ids(), judge_globs=self.judge_globs, blocks=self.blocks(changes),
                     own_packages=self.own_packages(), approved=approved, tests_only=tests_only)

    def fingerprint(self):
        digest = hashlib.sha256()
        for c in self.changes():
            digest.update(f"{c.path}\0{c.new}\0".encode())
        return digest.hexdigest()
