"""In Python the indentation of a line is part of the code around the tests."""
from audited import HEAD, one_test, repository
from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO
from strategies import names
from test_opened_files import RULE, lock
from testlock.repo import Repo


@IN_A_REPO
@given(name=names, by=st.integers(2, 99), steps=st.lists(st.integers(1, 99), min_size=1, max_size=5), data=st.data(), space=st.integers(1, 4))
def test_a_line_around_the_tests_that_moves_into_another_block_is_a_change(name, by, steps, data, space):
    # rule: R-audit-6
    path = f"tests/test_{name}.py"
    lines = ["def shift(value):", "    if value > 3:", "        value = 0", *(f"    value += {n}" for n in steps), "    return value"]
    moved = data.draw(st.integers(3, len(lines) - 1))
    text = lambda rows, second: HEAD.format(name=name) + one_test("honest", name, by) + "\n\n" + "\n".join(rows) + "\n" + second
    bad, better = one_test("smoke", name, by), one_test("honest", name, by, cite=RULE, title="smoke")
    with repository(name, by, [text(lines, bad).removeprefix(HEAD.format(name=name))]) as root:
        lock(root, path, ["smoke"])
        deeper = [f"    {line}" if 3 <= i <= moved else line for i, line in enumerate(lines)]
        for second in (bad, better):
            assert 3 in {v.rule for v in Repo(root).violations(overrides={path: text(deeper, second)})}
        # Space at the end of a line means nothing.
        assert Repo(root).violations(overrides={path: text([line + " " * space for line in lines], better)}) == []
