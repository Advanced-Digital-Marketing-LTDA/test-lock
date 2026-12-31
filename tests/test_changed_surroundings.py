"""The audit runs the tests again when anything they can see has changed, and only then."""
import os

from audited import COMMAND, REPORT, quiet, repository
from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO, git, put
from strategies import names
from testlock import audit

# Where a file lies that git does not track in this repository.
PLACES = ("untracked", "ignored", "submodule")


@IN_A_REPO
@given(name=names, by=st.integers(2, 99), place=st.sampled_from(PLACES), more=st.integers(-1, 1))
def test_results_are_kept_only_while_every_file_stays_the_same(name, by, place, more):
    # rule: R-audit-1
    path = f"{place}/part.txt"
    body = (f"\n\n@given(range({by}, {by} + 9))\ndef test_step(value):\n"
            f"    assert run_{name}(value + 1) - run_{name}(value) == int(open('{path}').read())\n")
    with repository(name, by, [body]) as root:
        put(root, path, str(by))
        if place == "ignored":
            put(root, ".gitignore", "ignored/\n")
        if place == "submodule":
            inner = os.path.join(root, place)
            git(inner, "init", "-q")
            git(inner, "add", "-A")
            git(inner, "commit", "-qm", "part")
            git(root, "add", place)
            git(root, "commit", "-qm", "submodule")
        log = os.path.join(os.environ["HOME"], "runs")
        os.makedirs(os.environ["HOME"], exist_ok=True)

        def states(cache):
            report = audit.audit(audit.Source(root, ("r.py",)), f"echo >> {log}; {COMMAND}", [REPORT], (), {},
                                 audit.Cache(os.path.join(os.environ["HOME"], cache)), quiet)
            with open(log) as handle:
                return report.states, len(handle.read())

        before, runs = states("kept")
        assert set(before.values()) == {"needs a citation"}
        put(root, path, str(by + more))
        after, total = states("kept")
        assert (total > runs) == (more != 0)
        assert after == states("fresh")[0]
