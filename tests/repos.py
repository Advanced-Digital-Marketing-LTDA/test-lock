"""A throwaway locked repository with its own HOME."""
import contextlib
import json
import os
import subprocess
import tempfile

from hypothesis import settings
from strategies import RULE, honest_test, path_of, product, product_path

CONFIG = {"base_branch": "main", "test_command": "sh t.sh", "mutation_command": "sh m.sh", "judge_globs": []}


# Each example builds a real git repository, so no time limit per example.
IN_A_REPO = settings(deadline=None)


def git(root, *args):
    return subprocess.run(["git", "-C", root, "-c", "commit.gpgsign=false", "-c", "user.name=t", "-c", "user.email=t@t", *args],
                          capture_output=True, text=True, check=True).stdout


def put(root, path, text):
    full = os.path.join(root, path)
    os.makedirs(os.path.dirname(full), exist_ok=True)
    with open(full, "w") as handle:
        handle.write(text)


@contextlib.contextmanager
def locked_repo(lang, name, bound, tests=0, mutants=0):
    """main holds the config, an approved rule, product code and one honest test."""
    old_home = os.environ.get("HOME")
    with tempfile.TemporaryDirectory() as box:
        os.environ["HOME"] = os.path.join(box, "home")
        root = os.path.realpath(os.path.join(box, "repo"))
        git(box, "init", "-q", "-b", "main", root)
        put(root, ".test-lock/config.json", json.dumps(CONFIG))
        put(root, ".test-lock/rules/unit.md", f"- {RULE}: {name} stays under {bound}.\n")
        put(root, "t.sh", f"exit {tests}\n")
        put(root, "m.sh", f"exit {mutants}\n")
        put(root, product_path(lang, name), product(lang, name, bound))
        put(root, path_of(lang, name), honest_test(lang, name, bound))
        git(root, "add", "-A")
        git(root, "commit", "-qm", "base")
        git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
        git(root, "checkout", "-qb", "work")
        try:
            yield root
        finally:
            os.environ["HOME"] = old_home
