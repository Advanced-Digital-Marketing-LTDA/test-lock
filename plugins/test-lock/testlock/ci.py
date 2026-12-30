"""The two GitHub jobs that run a pull request's code: the base branch's tests, and mutation tests."""
import json
import os
import subprocess
import sys

from .paths import category
from .repo import CONFIG, checked_ref, command_files, git, show

# What decides whether a change passes. Inline tests in product files are guarded by the change check instead.
DECIDES = ("test", "case", "snapshot", "judge")


def restore(root, base, judge_globs, kinds):
    """Put the base branch's files of these kinds over the checked-out change."""
    def deciding(*args):
        return {p for p in git(root, *args).split("\0") if p and category(p, judge_globs) in kinds}

    old = deciding("ls-tree", "-r", "-z", "--name-only", checked_ref(base))
    for path in deciding("ls-files", "-z") - old:
        os.remove(os.path.join(root, path))
    if old:
        git(root, "checkout", base, "--", *sorted(old))


def run(job, root, base):
    """Exit code of one job. Commands come from the base branch's config, never from the change."""
    text = show(root, base, CONFIG)
    if text is None:
        print(f"test-lock: the base branch has no {CONFIG}; merge the installation first.", file=sys.stderr)
        return 1
    config = json.loads(text)
    tracked = set(git(root, "ls-tree", "-r", "-z", "--name-only", checked_ref(base)).split("\0"))
    judge_globs = tuple(config["judge_globs"]) + command_files(config, tracked)
    # Mutation runs the change's new tests, with the base branch's scripts and settings.
    restore(root, base, judge_globs, DECIDES if job == "tests" else ("judge",))
    names = ["test_command" if job == "tests" else "mutation_command"]
    if "setup_command" in config:
        names.insert(0, "setup_command")
    for name in names:
        print(f"test-lock: running {config[name]}", file=sys.stderr, flush=True)
        code = subprocess.run(config[name], shell=True, cwd=root, stdin=subprocess.DEVNULL,
                              env={**os.environ, "TEST_LOCK_BASE": base}).returncode
        if code:
            print(f"test-lock: {config[name]} failed.", file=sys.stderr)
            return code
    return 0
