"""R-lock-1: folders entered through a symbolic link, judged by running the command in bash."""
import os
import shlex
import tempfile

from hypothesis import given, settings
from hypothesis import strategies as st
from test_moves import entered, tree
from testlock.hooks import places

TARGETS = st.sampled_from(["link", "link/..", "link/../b", "a", "a/link/..", ".."])
MOVES = st.lists(st.builds("{} {}".format, st.sampled_from(["cd", "cd -P", "pushd"]), TARGETS), min_size=1, max_size=3)


@settings(deadline=None, max_examples=300)
@given(leads_to=st.sampled_from(["a/b", "b/a/b", "b"]), first=MOVES, given_folder=TARGETS, then=MOVES)
def test_a_folder_entered_through_a_link_is_found(leads_to, first, given_folder, then):
    # rule: R-lock-1
    with tempfile.TemporaryDirectory() as place:
        top = tree(place)
        for folder in (top, os.path.join(top, "a")):
            os.symlink(os.path.join(top, leads_to), os.path.join(folder, "link"))
        chain = " && ".join(first)
        assert entered(chain, top) <= places(chain, top)
        # Another program starts where the link really leads.
        nested = f"{chain}; env -C {given_folder} bash -c {shlex.quote('pwd >&2; ' + '; '.join(then))}"
        assert entered(nested, top) <= places(nested, top)
