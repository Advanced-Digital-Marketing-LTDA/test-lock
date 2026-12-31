"""R-read-1 when a repository next door with an old problem gets a harmless change."""
from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO, put
from strategies import honest_test, names, numbers, path_of
from test_neighbors import OLD, READERS, bash, beside, langs, refused, spoil


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, old=OLD, command=READERS, harmful=st.booleans(),
       harmless=st.sampled_from(["honest test", "notes"]))
def test_a_harmless_change_next_door_does_not_bring_back_its_old_problem(lang, name, bound, old, command, harmful, harmless):
    # rule: R-read-1
    with beside(lang, name, bound, old) as (root, above):
        assert not refused("pre-tool-use", bash(above, command))
        path, text = {"honest test": (path_of(lang, name + "y"), honest_test(lang, name + "y", bound)),
                      "notes": ("notes.txt", name)}[harmless]
        put(root, path, text)
        if harmful:
            spoil(root, "uncited test", lang, name, bound + 2)
        assert refused("post-tool-use", bash(above, command, "PostToolUse")) == harmful
        assert refused("pre-tool-use", bash(above, command)) == harmful
