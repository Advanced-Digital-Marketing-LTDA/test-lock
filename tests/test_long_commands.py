"""R-read-1: a command is judged in good time however long its words are."""
from datetime import timedelta

from hypothesis import given, settings
from hypothesis import strategies as st
from strategies import names
from testlock.command import check_command

LONGEST = 40000


@settings(deadline=timedelta(seconds=2))
@given(name=names, size=st.integers(LONGEST // 2, LONGEST), runs=st.booleans())
def test_a_long_word_neither_slows_nor_changes_the_answer(name, size, runs):
    # rule: R-read-1
    word = (name * size)[:size]
    command = f"printf {word} | base64 -d > {name}.bin" + ("; pytest | cat" if runs else "")
    assert (13 in {v.rule for v in check_command(command)}) == runs
