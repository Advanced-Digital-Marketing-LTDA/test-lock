"""The audit reads repositories with submodules, and a run that fails is never lost for want of a test to report it on."""
import os

from audited import COMMAND, REPORT, one_test, quiet, repository
from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO, git, put
from strategies import names
from testlock import audit


def audited(root, command):
    return audit.audit(audit.Source(root, ("r.py",)), command, [REPORT], (), {},
                       audit.Cache(os.path.join(os.environ["HOME"], "cache")), quiet)


@IN_A_REPO
@given(name=names, by=st.integers(2, 99), folder=st.lists(names, min_size=1, max_size=3).map("/".join), bad=st.booleans())
def test_a_submodule_is_copied_without_its_link_to_the_original(name, by, folder, bad):
    # rule: R-audit-1
    link = f"vendor/{folder}"
    with repository(name, by, [one_test("honest", name, by), one_test("blind", name, by) if bad else ""]) as root:
        inner = os.path.join(root, link)
        os.makedirs(inner)
        git(inner, "init", "-q")
        put(inner, "part.txt", name)
        git(inner, "add", "-A")
        git(inner, "commit", "-qm", "part")
        git(root, "add", link)
        git(root, "commit", "-qm", "submodule")
        seen = f"grep -q {name} {link}/part.txt && test ! -e {link}/.git"
        # rule: R-audit-4
        before = git(root, "status", "--porcelain"), git(inner, "log", "--format=%H")
        report = audited(root, f"{seen} && {COMMAND}")
        assert (git(root, "status", "--porcelain"), git(inner, "log", "--format=%H")) == before
        assert set(report.states.values()) == {"needs a citation", *["bad"] * bad} and report.passed != bad


@IN_A_REPO
@given(name=names, by=st.integers(2, 99), size=st.integers(0, 2), code=st.integers(0, 3))
def test_a_failed_run_fails_the_audit_even_when_no_test_is_found(name, by, size, code):
    # rule: R-audit-1
    with repository(name, by, [one_test("honest", name, by, title=f"ok{i}") for i in range(size)]) as root:
        command = f"{COMMAND}; exit {code}" if code else COMMAND
        report = audited(root, command)
        assert report.passed == (size > 0 and code == 0)
        assert ("NOT JUDGED" in report.text()) != report.passed
