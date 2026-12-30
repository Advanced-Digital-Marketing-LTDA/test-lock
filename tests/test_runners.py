"""Properties for what a command line locks, private-case runners and excepted breaks."""
import os
from datetime import datetime, timedelta

from hypothesis import assume, given
from hypothesis import strategies as st
from repos import IN_A_REPO, git, locked_repo, put
from strategies import LANGS, names, numbers
from test_boxed import committed
from test_cli import call
from test_proof import records
from testlock.proof import judge
from testlock.repo import command_files

langs = st.sampled_from(LANGS)


@given(a=names, b=names, shape=st.sampled_from(
    ["node -r ci/{a}.js ci/{b}.js", "node --require=ci/{a}.js ci/{b}.js", "node --import ci/{a}.js ci/{b}.js",
     "bash --rcfile ci/{a}.js ci/{b}.js", "BASH_ENV=ci/{a}.js sh ci/{b}.js"]))
def test_what_is_loaded_ahead_of_a_script_is_locked_with_it(a, b, shape):
    # rule: R-lock-3
    assume(a != b)
    tracked = {f"ci/{a}.js", f"ci/{b}.js"}
    assert set(command_files({"test_command": shape.format(a=a, b=b)}, tracked)) == tracked


@given(a=names, b=names, shape=st.sampled_from(
    ["python3 --input=src/{a}.py ci/{b}.py", "INPUT=src/{a}.py python3 ci/{b}.py",
     "python3 ci/{b}.py --input=src/{a}.py"]))
def test_an_input_named_by_a_flag_beside_a_script_stays_editable(a, b, shape):
    # rule: R-lock-3
    script, source = f"ci/{b}.py", f"src/{a}.py"
    assert command_files({"test_command": shape.format(a=a, b=b)}, {script, source}) == (script,)


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, fails=st.booleans())
def test_the_private_cases_run_the_base_branchs_runner(lang, name, bound, fails):
    # rule: R-lock-8
    with locked_repo(lang, name, bound) as root, locked_repo(lang, name, bound) as vault:
        runner = f"ci/{name}.sh"
        put(vault, "check.sh", f'test "$(cat value)" = {bound}\n')
        config = {"cases_command": f"sh {runner}"}
        base = committed(root, config, {runner: 'sh "$TEST_LOCK_CASES/check.sh"\n', "value": f"{bound}\n"})
        head = committed(root, config, {runner: "exit 0\n", "value": f"{bound + 1 if fails else bound}\n"})
        git(root, "update-ref", "refs/remotes/origin/main", base)
        assert call(root, "check", "--base", base, "--head", head)[0] == 1
        assert (call(root, "cases", "--base", base, "--head", head, "--cases", vault)[0] != 0) == fails
        assert os.path.exists(os.path.join(root, runner))


@given(records(), st.sampled_from(["survived", "timeout"]), st.integers(-30, 30), st.data())
def test_an_excepted_break_that_was_not_caught_is_reported_but_does_not_fail_the_score(record, outcome, days, data):
    # rule: R-proof-4
    plan, executed, faults = record
    row = data.draw(st.sampled_from(faults["results"]))
    row["outcome"] = outcome
    until = (datetime.fromisoformat(plan["planned_at"]) + timedelta(days=days)).date().isoformat()
    plan["exceptions"] = [{"id": row["id"], "reason": "r", "owner": "o", "until": until}]
    summary = judge(plan, executed, faults)
    total = len(faults["results"])
    assert summary["strict_score"] == (total - 1) / total
    assert (summary["verdict"] == "PASS") == (days >= 0)
