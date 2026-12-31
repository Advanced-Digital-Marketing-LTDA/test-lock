"""The audit also runs the tests again when an empty folder has come or gone."""
import os

from audited import COMMAND, REPORT, quiet, repository
from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO
from strategies import names
from testlock import audit


@IN_A_REPO
@given(name=names, by=st.integers(2, 99), before=st.booleans(), after=st.booleans())
def test_results_are_kept_only_while_empty_folders_stay_the_same(name, by, before, after):
    # rule: R-audit-1
    body = (f"\n\n@given(range({by}, {by} + 9))\ndef test_step(value):\n"
            f"    assert run_{name}(value + 1) - run_{name}(value) == {by} + __import__('os').path.isdir('empty')\n")
    with repository(name, by, [body]) as root:
        log = os.path.join(os.environ["HOME"], "runs")
        os.makedirs(os.environ["HOME"], exist_ok=True)

        def states(cache, there):
            place = os.path.join(root, "empty")
            if there != os.path.isdir(place):
                (os.mkdir if there else os.rmdir)(place)
            report = audit.audit(audit.Source(root, ("r.py",)), f"echo >> {log}; {COMMAND}", [REPORT], (), {},
                                 audit.Cache(os.path.join(os.environ["HOME"], cache)), quiet)
            with open(log) as handle:
                return report.states, len(handle.read())

        first, runs = states("kept", before)
        second, total = states("kept", after)
        assert (total > runs) == (before != after)
        assert (first == second) == (before == after)
        assert second == states("fresh", after)[0]
