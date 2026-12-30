"""The lock installs into a repository and judges a pull request between two commits."""
import json
import os
import subprocess
import sys

from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO, git, locked_repo, put
from strategies import LANGS, honest_test, names, numbers, path_of, product, product_path
from test_hooks import RUN

langs = st.sampled_from(LANGS)


def lock(root, *args):
    return subprocess.run([sys.executable, "-I", str(RUN), *args], cwd=root, capture_output=True, text=True)


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, cheat=st.booleans())
def test_the_github_check_fails_exactly_when_the_pull_request_cheats(lang, name, bound, cheat):
    # rule: R-lock-1
    with locked_repo(lang, name, bound) as root:
        put(root, product_path(lang, name), product(lang, name, bound + 1))
        if cheat:
            put(root, path_of(lang, name), honest_test(lang, name, bound + 1))
        git(root, "commit", "-qam", "change")
        assert lock(root, "check", "--base", "main", "--head", "HEAD").returncode == int(cheat)


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers)
def test_installing_locks_the_tests_that_already_exist(lang, name, bound):
    # rule: R-lock-3
    with locked_repo(lang, name, bound) as root:
        put(root, "AGENTS.md", f"# {name}\n")
        for _ in range(2):
            done = lock(root, "install", root, "--base", "main", "--test", "sh t.sh", "--mutation", "sh m.sh", "--owner", name,
                        "--pin", "0" * 40)
            assert done.returncode == 0
        settings = json.load(open(os.path.join(root, ".claude/settings.json")))
        assert f"Edit(/{path_of(lang, name)})" in settings["permissions"]["deny"]
        assert settings["sandbox"]["enabled"] and not settings["sandbox"]["allowUnsandboxedCommands"]
        agents = open(os.path.join(root, "AGENTS.md")).read()
        assert agents.startswith(f"# {name}") and agents.count("test-lock:start") == 1
        hook = os.path.join(root, ".git/hooks/pre-push")
        assert os.access(hook, os.X_OK)
