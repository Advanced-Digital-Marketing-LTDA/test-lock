"""R-lock-1: over any run of turns, a refusal holds up the first stop of each turn until it is reported."""
from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO, locked_repo
from strategies import LANGS, names, numbers, path_of
from test_hooks import event, refused

MESSAGE = {True: "test-lock refused a deletion.", False: "Done."}
TURNS = st.lists(st.fixed_dictionaries({"refusal": st.booleans(), "said": st.booleans(), "said later": st.booleans()}),
                 min_size=1, max_size=6)


@IN_A_REPO
@given(lang=st.sampled_from(LANGS), name=names, bound=numbers, turns=TURNS)
def test_each_refusal_blocks_one_stop_a_turn_until_it_is_reported(lang, name, bound, turns):
    # rule: R-lock-1
    with locked_repo(lang, name, bound) as root:
        unreported = False
        for turn in turns:
            if turn["refusal"]:
                assert refused("pre-tool-use", event(root, "Bash", {"command": f"rm {path_of(lang, name)}"}))
                unreported = True
            unreported = unreported and not turn["said"]
            first = event(root, "", {}, "Stop", last_assistant_message=MESSAGE[turn["said"]], stop_hook_active=False)
            assert refused("stop", first) == unreported
            if unreported:
                later = event(root, "", {}, "Stop", last_assistant_message=MESSAGE[turn["said later"]], stop_hook_active=True)
                assert not refused("stop", later)
                unreported = not turn["said later"]
