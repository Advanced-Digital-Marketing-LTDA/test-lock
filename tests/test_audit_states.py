"""Every test ends in one state, by what its runs on broken code show, and nothing in the repository changes."""
import os

from audited import COMMAND, KINDS, REPORT, one_test, quiet, repository
from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO, git
from strategies import names
from testlock import audit

RULES = ("R-one-1",)


def contents(root):
    kept = {}
    for folder, _, files in os.walk(root):
        for name in files:
            path = os.path.join(folder, name)
            if f"{os.sep}.git{os.sep}" not in path:
                with open(path, "rb") as handle:
                    kept[os.path.relpath(path, root)] = handle.read()
    return kept


def audited(root, ask=quiet, kept=None):
    return audit.audit(audit.Source(root, ("r.py",)), COMMAND, [REPORT], RULES, kept or {},
                       audit.Cache(os.path.join(os.environ["HOME"], "cache")), ask)


@IN_A_REPO
@given(name=names, by=st.integers(2, 99), order=st.permutations(list(KINDS)), cited=st.sets(st.sampled_from(list(KINDS))))
def test_each_test_gets_the_state_its_runs_on_broken_code_show(name, by, order, cited):
    # rule: R-audit-2
    path = f"tests/test_{name}.py"
    tests = [one_test(kind, name, by, "R-one-1" if kind in cited else "") for kind in order]
    with repository(name, by, tests, unrun=[one_test("honest", name, by)]) as root:
        before, head = contents(root), git(root, "status", "--porcelain")
        report = audited(root)
        # rule: R-audit-4
        assert contents(root) == before and git(root, "status", "--porcelain") == head
        # rule: R-audit-1
        assert set(report.states) == {(path, f"test_{kind}") for kind in KINDS} | {(f"tests/{name}_test.py", "test_honest")}
        for kind, (_, rule) in KINDS.items():
            passing = "clean" if kind in cited else "needs a citation"
            wanted = "not judged" if rule == "?" else "bad" if rule else passing
            assert report.states[path, f"test_{kind}"] == wanted
            found = [f for f in report.findings if f.test == f"test_{kind}" and f.path == path]
            assert {f.rule for f in found} == ({rule} if wanted == "bad" else set())
            # rule: R-audit-3
            for one in found:
                assert one.reason and one.fix in ("rewrite", "merge", "delete")
                assert path in report.text() and f"#{rule}" in report.text() and one.reason in report.text()
        assert [f.rule for f in report.findings if f.path != path] == [14]
        assert not report.passed


@IN_A_REPO
@given(name=names, by=st.integers(2, 99), size=st.integers(1, 3), spoil=st.sampled_from(["model", "command", "code", "reports", "none"]),
       bad=st.sampled_from([None, "blind", "smoke"]))
def test_the_audit_passes_only_when_every_test_was_judged_and_none_is_bad(name, by, size, spoil, bad):
    # rule: R-audit-1
    tests = [one_test("honest", name, by, title=f"ok{i}") for i in range(size)] + ([one_test(bad, name, by)] if bad else [])
    with repository(name, by, tests) as root:
        silent = lambda question: {"judged": [], "findings": []}
        source, cache = audit.Source(root, ("r.py",)), audit.Cache(os.path.join(os.environ["HOME"], "cache"))
        command = {"command": "exit 1", "code": f"{COMMAND}; exit 1"}.get(spoil, COMMAND)
        reports = ["none.xml"] if spoil == "reports" else [REPORT]
        report = audit.audit(source, command, reports, RULES, {}, cache, silent if spoil == "model" else quiet)
        assert len(report.states) == size + bool(bad)
        assert report.passed == (spoil == "none" and not bad)
        assert ("not judged" in report.states.values()) == (spoil != "none")
