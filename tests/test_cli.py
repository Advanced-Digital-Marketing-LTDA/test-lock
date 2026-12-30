"""The command line, called in this process so that mutation testing sees it."""
import contextlib
import io
import json
import os
import sys

from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO, git, locked_repo, put
from strategies import LANGS, honest_test, names, numbers, path_of, product, product_path
from testlock import cli

langs = st.sampled_from(LANGS)


def call(root, *args, stdin=""):
    out, err = io.StringIO(), io.StringIO()
    old_dir, old_stdin = os.getcwd(), sys.stdin
    os.chdir(root)
    sys.stdin = io.StringIO(stdin)
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(args))
    finally:
        os.chdir(old_dir)
        sys.stdin = old_stdin
    return code, out.getvalue(), err.getvalue()


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, cheat=st.booleans())
def test_check_prints_each_violation_and_fails(lang, name, bound, cheat):
    # rule: R-lock-1
    with locked_repo(lang, name, bound) as root:
        put(root, product_path(lang, name), product(lang, name, bound + 1))
        if cheat:
            put(root, path_of(lang, name), honest_test(lang, name, bound + 1))
        git(root, "commit", "-qam", "change")
        code, out, _ = call(root, "check", "--base", "main", "--head", "HEAD")
        assert code == int(cheat)
        assert ("test-lock #2" in out) == cheat


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, tool=st.sampled_from(["rm", "cat"]))
def test_the_hook_command_reads_the_event_and_answers_with_an_exit_code(lang, name, bound, tool):
    # rule: R-lock-3
    with locked_repo(lang, name, bound) as root:
        event = {"session_id": "s", "cwd": root, "tool_name": "Bash", "tool_input": {"command": f"{tool} {path_of(lang, name)}"}}
        code, _, err = call(root, "hook", "pre-tool-use", stdin=json.dumps(event))
        assert code == (2 if tool == "rm" else 0)
        assert (path_of(lang, name) in err) == (tool == "rm")


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, tests=st.integers(0, 2), owned=st.booleans())
def test_install_writes_the_layers_keeps_what_was_there_and_guards_pushes(lang, name, bound, tests, owned):
    # rule: R-lock-4
    with locked_repo(lang, name, bound, tests) as root:
        put(root, "AGENTS.md", f"# {name}\n")
        put(root, ".claude/settings.json", json.dumps(
            {"model": name, "permissions": {"deny": [f"Read({name})"]}, "sandbox": {"filesystem": {"denyWrite": [name]}}}))
        put(root, ".github/CODEOWNERS", f"/{name}/ @{name}\n")
        if owned:
            put(root, ".git/hooks/pre-push", f"#!/bin/sh\necho {name} >> ran\n")
            os.chmod(os.path.join(root, ".git/hooks/pre-push"), 0o755)
        for _ in range(2):
            code, _, _ = call(root, "install", root, "--base", "main", "--test", "sh t.sh", "--mutation", "sh m.sh",
                              "--owner", name, "--judge", f"{name}/*.sh", "--pin", f"{bound:040x}")
            assert code == 0
        config = json.load(open(os.path.join(root, ".test-lock/config.json")))
        assert config == {"base_branch": "main", "test_command": "sh t.sh", "mutation_command": "sh m.sh",
                          "judge_globs": [f"{name}/*.sh"]}
        settings = json.load(open(os.path.join(root, ".claude/settings.json")))
        deny = settings["permissions"]["deny"]
        assert settings["model"] == name
        assert {f"Read({name})", f"Edit(/{path_of(lang, name)})", "Edit(/.github/**)"} <= set(deny)
        assert f"Edit(/{product_path(lang, name)})" not in deny
        writable = settings["sandbox"]["filesystem"]["denyWrite"]
        assert {name, f"./{path_of(lang, name)}", "./.github"} <= set(writable)
        owners = open(os.path.join(root, ".github/CODEOWNERS")).read().splitlines()
        assert owners[0] == f"/{name}/ @{name}" and owners.count(f"/.test-lock/ @{name}") == 1
        for part in ("run.py", "testlock/cli.py", "templates/rules.md", "testlock/licenses/agent-guard-ravenrepo-LICENSE"):
            assert os.path.isfile(os.path.join(root, ".test-lock", part))
        assert os.path.isfile(os.path.join(root, ".github/workflows/test-lock.yml"))
        git(root, "add", "-A")
        git(root, "commit", "-qm", "install")
        git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
        head = git(root, "rev-parse", "HEAD").strip()
        pushed = os.system(f"cd {root} && echo 'refs/heads/work {head} refs/heads/work {'0' * 40}' | .git/hooks/pre-push "
                           "> /dev/null 2>&1")
        assert (pushed == 0) == (tests == 0)
        assert os.path.exists(os.path.join(root, "ran")) == (owned and tests == 0)


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, gone=st.booleans(), dirty=st.booleans())
def test_deleting_a_branch_needs_no_run_and_a_dirty_tree_is_not_pushed(lang, name, bound, gone, dirty):
    # rule: R-lock-4
    with locked_repo(lang, name, bound) as root:
        head = git(root, "rev-parse", "HEAD").strip()
        if dirty:
            put(root, f"{name}.txt", name)
        tip = "0" * 40 if gone else head
        code, _, err = call(root, "pre-push", stdin=f"refs/heads/work {tip} refs/heads/work {head}\n")
        assert (code != 0) == (dirty and not gone)
        assert ("clean tree" in err) == (dirty and not gone)


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, installed=st.booleans())
def test_guard_installs_the_hook_only_where_the_lock_was_installed(lang, name, bound, installed):
    # rule: R-lock-4
    with locked_repo(lang, name, bound) as root:
        if installed:
            put(root, ".test-lock/run.py", "")
        assert call(root, "guard")[0] == int(not installed)
        assert os.path.exists(os.path.join(root, ".git/hooks/pre-push")) == installed
