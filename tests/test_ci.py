"""R-lock-8: GitHub runs the base branch's tests, so weakening them in a pull request changes nothing."""
import json
import os

from hypothesis import given
from hypothesis import strategies as st
from repos import CONFIG, IN_A_REPO, git, locked_repo, put
from strategies import LANGS, RULE, names, numbers, path_of
from test_cli import call
from testlock.change import Change, check

langs = st.sampled_from(LANGS)


def pull_request(root, name, bound, fails, passes_on_base="true"):
    """main's test passes exactly when value holds `bound`; the change under test rewrites value and the test."""
    put(root, ".test-lock/config.json", json.dumps(
        {**CONFIG, "test_command": f"sh tests/{name}.sh", "mutation_command": f"sh tests/{name}.sh",
         "setup_command": passes_on_base}))
    put(root, "value", f"{bound}\n")
    put(root, f"tests/{name}.sh", f'test "$(cat value)" = {bound}\n')
    git(root, "add", "-A")
    git(root, "commit", "-qm", "rules of the game")
    base = git(root, "rev-parse", "HEAD").strip()
    put(root, "value", f"{bound + 1 if fails else bound}\n")
    put(root, f"tests/{name}.sh", "exit 0\n")
    put(root, f"tests/{name}_new.sh", "exit 0\n")
    put(root, "conftest.py", "raise SystemExit(0)\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "change")
    return base


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, fails=st.booleans())
def test_the_base_branch_tests_judge_the_change(lang, name, bound, fails):
    # rule: R-lock-8
    with locked_repo(lang, name, bound) as root:
        base = pull_request(root, name, bound, fails)
        assert (call(root, "ci", "tests", "--base", base)[0] != 0) == fails
        assert not os.path.exists(os.path.join(root, f"tests/{name}_new.sh"))
        assert not os.path.exists(os.path.join(root, "conftest.py"))


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, fails=st.booleans(), broken=st.booleans())
def test_mutation_runs_the_base_command_on_the_change_after_setup(lang, name, bound, fails, broken):
    # rule: R-lock-8
    with locked_repo(lang, name, bound) as root:
        base = pull_request(root, name, bound, fails, passes_on_base="false" if broken else "true")
        put(root, f"tests/{name}.sh", f'test "$TEST_LOCK_BASE" = {base} && test "$(cat value)" = {bound}\n')
        assert (call(root, "ci", "mutation", "--base", base)[0] != 0) == (fails or broken)


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers)
def test_a_base_without_the_lock_fails_the_job(lang, name, bound):
    # rule: R-lock-8
    with locked_repo(lang, name, bound) as root:
        git(root, "rm", "-q", ".test-lock/config.json")
        git(root, "commit", "-qm", "gone")
        assert call(root, "ci", "tests", "--base", "HEAD")[0] == 1


@given(name=names, workflow=st.sampled_from(["test-lock.yml", "test-lock-run.yml"]))
def test_a_pull_request_cannot_edit_the_workflows_that_judge_it(name, workflow):
    # rule: R-lock-8
    path = f".github/workflows/{workflow}"
    for old, new in ((f"run: {name}\n", "run: true\n"), (f"run: {name}\n", None), (None, f"run: {name}\n")):
        assert {v.rule for v in check([Change(path, old, new)], rule_ids={RULE})} == {14}


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, setup=st.booleans())
def test_install_writes_both_workflows_and_the_setup_command(lang, name, bound, setup):
    # rule: R-lock-8
    with locked_repo(lang, name, bound) as root:
        extra = ["--setup", f"echo {name}"] if setup else []
        assert call(root, "install", root, "--base", "main", "--test", "sh t.sh", "--mutation", "sh m.sh",
                    "--owner", name, "--pin", "0" * 40, *extra)[0] == 0
        for workflow in ("test-lock.yml", "test-lock-run.yml"):
            assert os.path.isfile(os.path.join(root, ".github/workflows", workflow))
        config = json.load(open(os.path.join(root, ".test-lock/config.json")))
        assert config.get("setup_command") == (f"echo {name}" if setup else None)
        assert path_of(lang, name) in open(os.path.join(root, ".claude/settings.json")).read()
