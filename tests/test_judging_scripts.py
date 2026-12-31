"""A test of the script that breaks the code is judged like any other. One of the script that runs the tests is not judged."""
import os
from argparse import Namespace

from audited import COMMAND, REPORT, one_test, quiet, repository
from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO, git, put
from strategies import names
from testlock import audit

LOAD = '''import importlib.util

from gen import given


def load(path):
    spec = importlib.util.spec_from_file_location("loaded", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@given(range(5))
def test_script(value):
    assert {check}
'''


@IN_A_REPO
@given(name=names, by=st.integers(2, 99), score=st.integers(0, 99), notices=st.booleans(), chained=st.booleans())
def test_a_test_of_a_judging_script_is_never_called_bad_for_what_was_not_broken(name, by, score, notices, chained):
    # rule: R-audit-2
    path, runner = f"tests/test_{name}_script.py", f"tests/test_{name}_runner.py"
    with repository(name, by, [one_test("honest", name, by)]) as root:
        put(root, "prove.py", f"def score_{name}(caught):\n    return caught + {score}\n")
        call = f"load('prove.py').score_{name}"
        put(root, path, LOAD.replace("{check}", f"{call}(value + 1) - {call}(value) == 1 and {call}(0) == {score}" if notices else f"callable({call}) and value + 1 > value"))
        # It reads the runner, which the audit cannot break without losing every result.
        put(root, runner, "from gen import given\n\n\n@given(range(5))\ndef test_script(value):\n    assert open('r.py').read().count('testcase') > value - 5\n")
        git(root, "add", "-A")
        mutation = f"{COMMAND} && python3 prove.py" if chained else "python3 prove.py"
        args = Namespace(test=COMMAND, junit=[REPORT], judge=["prove.py"], mutation=mutation)
        report = audit.judge(args, root, os.path.join(os.environ["HOME"], "state"), {}, quiet)
        assert report.states[path, "test_script"] == ("needs a citation" if notices else "bad")
        assert [f.rule for f in report.findings] == ([] if notices else [20])
        assert report.states[runner, "test_script"] == "not judged" and "r.py" in report.reasons[runner, "test_script"]
