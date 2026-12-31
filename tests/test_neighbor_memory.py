"""R-lock-1 and R-read-1: which problems next door count as old."""
import os

from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO, put
from strategies import names, numbers, path_of
from test_neighbors import OLD, READERS, bash, beside, event, langs, refused, spoil


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, old=OLD, new=st.booleans(), looked=st.booleans(), command=READERS)
def test_a_session_ends_over_a_new_problem_next_door_and_not_an_old_one(lang, name, bound, old, new, looked, command):
    # rule: R-lock-1
    with beside(lang, name, bound, old) as (root, above):
        stop = event(above, "", {}, "Stop", last_assistant_message="Read it.")
        if looked:
            assert not refused("pre-tool-use", bash(above, command))
        assert not refused("stop", stop)
        if new:
            spoil(root, "uncited test", lang, name, bound + 2)
        assert refused("stop", stop) == new


@IN_A_REPO
@given(lang=st.sampled_from(["python", "rust"]), name=names, bound=numbers, command=READERS, cut=st.integers(1, 3), itself=st.booleans())
def test_only_a_change_to_the_file_itself_brings_its_old_problem_back(lang, name, bound, command, cut, itself):
    # rule: R-read-1
    with beside(lang, name, bound, "uncited test") as (root, above):
        assert not refused("pre-tool-use", bash(above, command))
        # The end of a file's name is a name of its own.
        put(root, os.path.basename(path_of(lang, name + "x"))[cut:], "\n")
        if itself:
            spoil(root, "uncited test", lang, name, bound + 2)
        assert refused("pre-tool-use", bash(above, command)) == itself
