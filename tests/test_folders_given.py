"""R-lock-1 and R-read-1: a program told which folder to run in, judged by running it."""
import tempfile

from hypothesis import given, settings
from hypothesis import strategies as st
from test_moves import entered, tree
from testlock.hooks import places

FOLDERS = st.sampled_from(["a", "b", "./a/b", "b/..", "a/../b"])
WRAPPERS = st.sampled_from(["env -C {}", "env -C{}", "env --chdir={}", "env --chdir {}", "env -u X -C {}"])
MOVES = st.lists(st.sampled_from(["cd a", "cd b", "cd a/..", "pushd ./b"]), max_size=3)


@settings(deadline=None, max_examples=200)
@given(st.lists(st.tuples(WRAPPERS, FOLDERS), min_size=1, max_size=2), MOVES)
def test_a_script_starts_in_the_folder_its_wrapper_moves_to(wrappers, moves):
    # rule: R-lock-1
    with tempfile.TemporaryDirectory() as place:
        top = tree(place)
        script = "; ".join(["pwd >&2", *moves])
        command = " ".join([*(form.format(folder) for form, folder in wrappers), f"bash -c '{script}'"])
        assert entered(command, top) <= places(command, top)
        # Two wrappers can add up or the last can win, so only one leaves no doubt.
        assert len(wrappers) > 1 or places(command, top) == entered(command, top)


@settings(deadline=None, max_examples=200)
@given(st.sampled_from(["git -C {} add -A", "make -C{} all", "make --directory={} all", "make --directory {} all", "env --chdir={} make"]),
       FOLDERS)
def test_a_program_runs_in_the_folder_it_is_given(form, folder):
    # rule: R-read-1
    with tempfile.TemporaryDirectory() as place:
        top = tree(place)
        assert places(form.format(folder), top) == entered(f"cd {folder}", top)
