"""R-lock-1 and R-read-1: the folders a command enters, judged by running it in bash."""
import itertools
import os
import shlex
import subprocess
import tempfile

from hypothesis import given, settings
from hypothesis import strategies as st
from testlock.hooks import places

# c is never there, so entering it fails.
TARGETS = st.sampled_from(["a", "b", "..", "a/b", "../a", "./b/..", "c"])
MOVES = st.builds("{} {}".format, st.sampled_from(["cd", "cd -P", "cd --", "pushd", "X=1 cd"]), TARGETS)
# Reports each folder the shell enters, in shells it starts too.
REPORT = ('cd() { builtin cd "$@" && builtin pwd >&2; }; pushd() { builtin pushd "$@" >/dev/null && builtin pwd >&2; }; '
          'export -f cd pushd\n')


def compound(parts):
    joined = st.builds("{}{}{}".format, parts, st.sampled_from([" && ", " || ", "; ", " | ", " & wait; ", "\n"]), parts)
    wrapped = st.builds(lambda form, part: form.format(part), st.sampled_from(
        ["({})", "{{ {}; }}", "if true; then {}; fi", "if {}; then true; else false; fi", "! {}"]), parts)
    inner = st.builds("{} {}".format, st.sampled_from(["bash -c", "bash -ec", "X=1 bash -c"]), parts.map(shlex.quote))
    return joined | wrapped | inner


SCRIPTS = st.recursive(MOVES | st.sampled_from(["true", "false"]), compound, max_leaves=6)


def tree(place):
    """Folders with the same names at every level, so a wrong turn still finds one."""
    top = os.path.join(os.path.realpath(place), "top")
    for path in itertools.product("ab", repeat=4):
        os.makedirs(os.path.join(top, *path))
    return top


def entered(script, top):
    """The folder bash starts in and every one it moves to."""
    run = subprocess.run(["bash", "-c", REPORT + script], cwd=top, capture_output=True, text=True)
    return {top} | {line for line in run.stderr.splitlines() if line.startswith(os.sep)}


@settings(deadline=None, max_examples=300)
@given(SCRIPTS)
def test_every_folder_that_bash_enters_is_found(script):
    # rule: R-lock-1
    with tempfile.TemporaryDirectory() as place:
        top = tree(place)
        assert entered(script, top) <= places(script, top)


@settings(deadline=None, max_examples=100)
@given(st.lists(st.sampled_from(["cd a", "cd b", "cd a/..", "pushd ./a", "cd -P b"]), min_size=1, max_size=4),
       st.sampled_from([" && ", "; ", "\n"]), st.sampled_from(["pwd", "date", "du -s a"]))
def test_a_plain_chain_of_moves_finds_no_other_folder(moves, join, last):
    # rule: R-read-1
    with tempfile.TemporaryDirectory() as place:
        top = tree(place)
        script = join.join([*moves, last])
        assert places(script, top) == entered(script, top)
