"""The audit also runs the tests again when a file outside the repository, which a link in it leads to, has changed."""
import os

from audited import COMMAND, REPORT, quiet, repository
from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO, put
from strategies import names
from testlock import audit

# What the link in the repository leads to: the file, its folder, or a folder with a second link to the file's folder.
WAYS = {"file": "held/part.txt", "folder": "held", "link": "more"}


@IN_A_REPO
@given(name=names, by=st.integers(2, 99), way=st.sampled_from(sorted(WAYS)), more=st.integers(-1, 1))
def test_results_are_kept_only_while_linked_files_stay_the_same(name, by, way, more):
    # rule: R-audit-1
    path = {"file": "part", "folder": "part/part.txt", "link": "part/next/part.txt"}[way]
    body = (f"\n\n@given(range({by}, {by} + 9))\ndef test_step(value):\n"
            f"    assert run_{name}(value + 1) - run_{name}(value) == int(open('{path}').read())\n")
    with repository(name, by, [body]) as root:
        outside = os.path.join(os.environ["HOME"], "outside")
        put(outside, "held/part.txt", str(by))
        os.makedirs(os.path.join(outside, "more"))
        os.symlink(os.path.join(outside, "held"), os.path.join(outside, "more/next"))
        # A link back to where it lies.
        os.symlink(outside, os.path.join(outside, "held/back"))
        os.symlink(os.path.join(outside, WAYS[way]), os.path.join(root, "part"))
        log = os.path.join(os.environ["HOME"], "runs")

        def states(cache):
            report = audit.audit(audit.Source(root, ("r.py",)), f"echo >> {log}; {COMMAND}", [REPORT], (), {},
                                 audit.Cache(os.path.join(os.environ["HOME"], cache)), quiet)
            with open(log) as handle:
                return report.states, len(handle.read())

        before, runs = states("kept")
        assert set(before.values()) == {"needs a citation"}
        put(outside, "held/part.txt", str(by + more))
        after, total = states("kept")
        assert (total > runs) == (more != 0)
        assert after == states("fresh")[0]
