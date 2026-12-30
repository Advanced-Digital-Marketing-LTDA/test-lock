"""R-lock-8: the change's code runs with no network and no privileges, and cannot reach the private cases."""
import json
import os
import socket
import sys

from hypothesis import given
from hypothesis import strategies as st
from repos import CONFIG, IN_A_REPO, git, locked_repo, put
from strategies import LANGS, names, numbers
from test_cli import call
from test_install import lock

langs = st.sampled_from(LANGS)
commits = st.text("0123456789abcdef", min_size=40, max_size=40)


def committed(root, config, files):
    put(root, ".test-lock/config.json", json.dumps({**CONFIG, **config}))
    for path, text in files.items():
        put(root, path, text)
    git(root, "add", "-A")
    git(root, "commit", "-qm", "setup")
    return git(root, "rev-parse", "HEAD").strip()


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, job=st.sampled_from(["tests", "mutation"]),
       reach=st.sampled_from(["network", "process", "privileges", "nothing"]))
def test_the_tests_reach_no_network_process_or_privilege_outside_the_job(lang, name, bound, job, reach):
    # rule: R-lock-8
    with locked_repo(lang, name, bound) as root, socket.create_server(("127.0.0.1", 0)) as server:
        port = server.getsockname()[1]
        python = sys.executable
        attempt = {
            "network": f"{python} -c \"import socket; socket.create_connection(('127.0.0.1', {port}), 2)\"",
            "process": f"kill -0 {os.getpid()}",
            "privileges": "grep -q 'NoNewPrivs:.0' /proc/self/status",
            "nothing": f"{python} -c \"import socket; s = socket.create_server(('127.0.0.1', {port})); "
                       f"socket.create_connection(('127.0.0.1', {port}), 2)\"",
        }[reach]
        base = committed(root, {f"{'test' if job == 'tests' else 'mutation'}_command": attempt}, {})
        assert (call(root, "ci", job, "--base", base)[0] == 0) == (reach == "nothing")


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, fails=st.booleans(), setup=st.booleans())
def test_private_cases_judge_the_change_without_showing_or_leaking_them(lang, name, bound, fails, setup):
    # rule: R-lock-8
    with locked_repo(lang, name, bound) as root, locked_repo(lang, name, bound) as vault:
        secret = f"case-{name}-{bound}"
        put(vault, "private.sh", f'echo {secret}; test "$(cat value)" = {bound}\n')
        config = {"cases_command": 'sh "$TEST_LOCK_CASES/private.sh"'}
        if setup:
            # Setup has a network, so it must not be able to read the cases.
            config["setup_command"] = f"! cat {vault}/private.sh && ! cat \"$TEST_LOCK_CASES/private.sh\""
        base = committed(root, config, {"value": f"{bound}\n"})
        head = committed(root, config, {"value": f"{bound + 1 if fails else bound}\n", "note": name})
        code, out, err = call(root, "cases", "--base", base, "--head", head, "--cases", vault)
        assert (code != 0) == fails
        assert secret not in out + err


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, fails=st.booleans())
def test_private_cases_see_a_file_the_change_leaves_out_of_archives(lang, name, bound, fails):
    # rule: R-lock-8
    with locked_repo(lang, name, bound) as root, locked_repo(lang, name, bound) as vault:
        # A file the command itself names is a script, so the private case is what reads the value.
        put(vault, "private.sh", f'test "$(cat {name}.value)" = {bound}\n')
        config = {"cases_command": 'sh "$TEST_LOCK_CASES/private.sh"'}
        base = committed(root, config, {f"{name}.value": f"{bound}\n"})
        head = committed(root, config, {f"{name}.value": f"{bound + 1 if fails else bound}\n",
                                        ".gitattributes": f"{name}.value export-ignore\n"})
        assert (call(root, "cases", "--base", base, "--head", head, "--cases", vault)[0] != 0) == fails


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, target=st.sampled_from(["repository", "lock"]))
def test_private_cases_run_as_a_user_that_cannot_write_the_repository_or_the_lock(lang, name, bound, target):
    # rule: R-lock-8
    with locked_repo(lang, name, bound) as root, locked_repo(lang, name, bound) as vault:
        path = os.path.join(root, "value") if target == "repository" else os.path.abspath(sys.modules["testlock.ci"].__file__)
        base = committed(root, {"cases_command": f"test -w '{path}'"}, {"value": f"{bound}\n"})
        assert call(root, "cases", "--base", base, "--head", base, "--cases", vault)[0] != 0


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, pin=commits, cases=st.booleans(), owner=names)
def test_every_github_job_runs_the_pinned_commit_of_the_lock(lang, name, bound, pin, cases, owner):
    # rule: R-lock-8
    with locked_repo(lang, name, bound) as root:
        extra = ["--cases", f"{owner}/{name}@{pin[::-1]}", "--cases-command", "sh c.sh"] if cases else []
        done = lock(root, "install", root, "--base", "main", "--test", "sh t.sh", "--mutation", "sh m.sh",
                    "--owner", owner, "--pin", pin, *extra)
        assert done.returncode == 0
        folder = os.path.join(root, ".github/workflows")
        written = {f: open(os.path.join(folder, f)).read() for f in os.listdir(folder)}
        assert ("test-lock-cases.yml" in written) == cases
        for text in written.values():
            judges = text.split("repository: Advanced-Digital-Marketing-LTDA/test-lock\n")[1:]
            assert judges and all(j.split("\n")[0].strip() == f"ref: {pin}" for j in judges)
        if cases:
            assert f"https://github.com/{owner}/{name} {pin[::-1]}\n" in written["test-lock-cases.yml"]


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, pin=st.sampled_from(["main", "v1", "abc123", "g" * 40, ""]))
def test_setup_refuses_a_pin_that_can_move(lang, name, bound, pin):
    # rule: R-lock-8
    with locked_repo(lang, name, bound) as root:
        done = lock(root, "install", root, "--base", "main", "--test", "sh t.sh", "--mutation", "sh m.sh",
                    "--owner", name, "--pin", pin)
        assert done.returncode != 0 and not os.path.exists(os.path.join(root, ".github"))
