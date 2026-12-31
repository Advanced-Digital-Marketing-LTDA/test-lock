"""JavaScript tests that share a title cannot be told apart in a report, so none of them is said to never run."""
import os

from audited import COMMAND, REPORT, one_test, quiet, repository
from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO, git, put
from strategies import names
from testlock import audit


@IN_A_REPO
@given(name=names, titles=st.lists(names, min_size=1, max_size=3, unique=True), data=st.data(), size=st.integers(1, 3))
def test_only_a_test_without_a_row_is_reported_as_never_run(name, titles, data, size):
    # rule: R-audit-3
    kinds = [data.draw(st.tuples(st.booleans(), st.integers(1, 3), st.booleans()), label=title) for title in titles]
    path, text, rows = f"src/{name}.test.js", "", []
    for title, (table, copies, runs) in zip(titles, kinds):
        head = f"it.each([{', '.join(map(str, range(size)))}])('{title} %i'" if table else f"it('{title}'"
        text += f"{head}, () => {{ fc.assert(fc.property(fc.nat(), (n) => expect(run(n)).toBe(n))); }});\n" * copies
        shown = [f"{title} {n}" for n in range(size)] if table else [title]
        rows += [f'<testcase classname="{path}" name="{one}" file="{path}"/>' for one in shown * copies] if runs else []
    with repository(name, 2, [one_test("honest", name, 2)]) as root:
        put(root, path, text)
        put(root, "rows.txt", f"<testsuite>{''.join(rows)}</testsuite>")
        git(root, "add", "-A")
        git(root, "commit", "-qm", "titles")
        report = audit.audit(audit.Source(root, ("r.py",)), f"cp rows.txt js.xml && {COMMAND}", [REPORT, "js.xml"], (), {},
                             audit.Cache(os.path.join(os.environ["HOME"], "cache")), quiet)
    for title, (_, copies, runs) in zip(titles, kinds):
        mine = {test: state for (file, test), state in report.states.items() if file == path and test.split()[0] == title}
        assert len(mine) == copies
        unseen = {f.test for f in report.findings if f.rule == 14 and f.test in mine}
        assert unseen == (set() if runs else set(mine))
        if runs and copies > 1:
            assert set(mine.values()) == {"not judged"} and not report.passed
