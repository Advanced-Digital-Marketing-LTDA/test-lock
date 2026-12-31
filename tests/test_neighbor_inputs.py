"""R-lock-1: a folder given to a program, and a problem that names a whole folder."""
from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO, git, put
from strategies import honest_test, names, numbers, path_of
from test_neighbors import OLD, bash, beside, langs, refused

RUNS = st.sampled_from(["git -C {} add -A", "git -C ./other -C ../{} add -A", "make -C {} all", "env git -C {} add -A"])


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, old=OLD, run=RUNS, place=st.sampled_from(["repo", "other"]))
def test_a_program_told_to_run_in_a_folder_works_there(lang, name, bound, old, run, place):
    # rule: R-lock-1
    with beside(lang, name, bound, old) as (root, above):
        command = run.format(place)
        wrong = place == "repo" and old != "nothing"
        assert refused("pre-tool-use", bash(above, command)) == wrong
        assert refused("post-tool-use", bash(above, command, "PostToolUse")) == wrong


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, more=st.sampled_from(["rule", "rule file", "notes", "nothing"]))
def test_a_change_inside_a_folder_with_an_old_problem_is_new(lang, name, bound, more):
    # rule: R-lock-1
    with beside(lang, name, bound, "nothing") as (root, above):
        put(root, ".test-lock/rules/more.md", f"- R-more-1: {name} is {bound}.\n")
        put(root, path_of(lang, name + "y"), honest_test(lang, name + "y", bound))
        assert not refused("pre-tool-use", bash(above, "pwd"))
        if more == "rule":
            put(root, ".test-lock/rules/more.md", f"- R-more-1: {name} is {bound}.\n- R-more-2: {name} is {bound + 1}.\n")
        elif more == "rule file":
            put(root, ".test-lock/rules/other.md", f"- R-more-2: {name} is {bound}.\n")
        elif more == "notes":
            put(root, "notes.txt", name)
        assert refused("post-tool-use", bash(above, "make -C other", "PostToolUse")) == more.startswith("rule")
