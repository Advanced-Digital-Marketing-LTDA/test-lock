"""R-lock-1 and R-lock-3: a refusal holds up the end of a turn once, and nothing else gets looser for it."""
import os

from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO, locked_repo, put
from strategies import LANGS, honest_test, names, numbers, path_of, product, product_path
from test_hooks import event, refused
from test_neighbors import spoil

langs = st.sampled_from(LANGS)
# What can be wrong when a turn ends: the change itself, a claim nobody checked, or a refusal nobody reported.
TROUBLES = st.lists(st.sampled_from(["uncited test", "deleted test", "uncited test", "changed lock", "claim", "refusal"]),
                    min_size=1, unique=True)


def stop(root, message, active):
    return event(root, "", {}, "Stop", last_assistant_message=message, stop_hook_active=active)


def removal(root, lang, name):
    return event(root, "Bash", {"command": f"rm {path_of(lang, name)}"})


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, troubles=TROUBLES, again=st.integers(1, 3))
def test_any_trouble_blocks_the_first_stop_of_a_turn_and_no_later_one(lang, name, bound, troubles, again):
    # rule: R-lock-1
    with locked_repo(lang, name, bound) as root:
        for trouble in troubles:
            spoil(root, trouble, lang, name, bound + 1)
        if "claim" in troubles:
            put(root, product_path(lang, name), product(lang, name, bound + 1))
        if "refusal" in troubles:
            assert refused("pre-tool-use", removal(root, lang, name))
        message = "All tests pass." if "claim" in troubles else "Done."
        for _ in range(2):  # each turn
            assert refused("stop", stop(root, message, False))
            for _ in range(again):
                assert not refused("stop", stop(root, message, True))


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, active=st.booleans())
def test_commands_and_edits_are_refused_the_same_after_any_stop(lang, name, bound, active):
    # rule: R-lock-3
    with locked_repo(lang, name, bound) as root:
        spoil(root, "uncited test", lang, name, bound + 1)
        assert refused("stop", stop(root, "Done.", active)) != active
        assert refused("pre-tool-use", event(root, "Bash", {"command": "git commit -am x"}))
        assert refused("pre-tool-use", removal(root, lang, name))
        assert refused("pre-tool-use", event(root, "Write", {
            "file_path": os.path.join(root, path_of(lang, name)), "content": honest_test(lang, name, bound + 2)}))


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, said=st.booleans())
def test_a_refusal_reported_after_the_block_is_not_raised_in_the_next_turn(lang, name, bound, said):
    # rule: R-lock-1
    with locked_repo(lang, name, bound) as root:
        assert refused("pre-tool-use", removal(root, lang, name))
        assert refused("stop", stop(root, "Done.", False))
        assert not refused("stop", stop(root, "Test-Lock refused a deletion." if said else "Done.", True))
        assert refused("stop", stop(root, "Done.", False)) != said
