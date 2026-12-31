"""R-lock-1 and R-lock-3: ways to leave a repository next door looking as it did before."""
import os

from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO, put
from strategies import honest_test, names, numbers, path_of
from test_neighbors import OLD, bash, beside, event, langs, refused

OPTIONS = st.lists(st.sampled_from(["-P", "-L", "-e", "-@", "-Pe"]), max_size=2)


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, old=OLD, mover=st.sampled_from(["cd", "pushd"]), options=OPTIONS,
       ended=st.booleans(), place=st.sampled_from(["repo", "other"]), then=st.sampled_from(["pwd", "date > notes.txt"]))
def test_the_folder_a_command_moves_to_is_found_past_any_options(lang, name, bound, old, mover, options, ended, place, then):
    # rule: R-lock-1
    with beside(lang, name, bound, old) as (root, above):
        assert not refused("pre-tool-use", bash(above, "pwd"))
        words = [mover, *(options if mover == "cd" else []), *(["--"] if ended else []), place]
        command = f"{' '.join(words)} && {then}"
        assert refused("pre-tool-use", bash(above, command)) == (place == "repo" and old != "nothing")


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, known=st.booleans(), failed=st.booleans(), undo=st.booleans())
def test_a_failed_test_next_door_cannot_go_back_to_how_it_was(lang, name, bound, known, failed, undo):
    # rule: R-lock-3
    with beside(lang, name, bound, "nothing") as (root, above):
        path = path_of(lang, name if known else name + "y")
        first = honest_test(lang, name, bound + 1)
        if known:
            put(root, path, first)
        assert not refused("pre-tool-use", bash(above, "pwd"))
        put(root, path, honest_test(lang, name if known else name + "y", bound + 2))
        ran = event(above, "Bash", {"command": "sh other/t.sh; pytest"}, "PostToolUseFailure", error="1 failed")
        refused("post-tool-use", ran if failed else bash(above, "make -C other", "PostToolUse"))
        if undo:
            put(root, path, first) if known else os.unlink(os.path.join(root, path))
        # Undoing is fine until the test has failed, and an edited test is wrong until it is undone.
        wrong = failed if undo else known
        assert refused("post-tool-use", bash(above, "make -C other", "PostToolUse")) == wrong
        assert refused("stop", event(above, "", {}, "Stop", last_assistant_message="test-lock refused it.")) == wrong
