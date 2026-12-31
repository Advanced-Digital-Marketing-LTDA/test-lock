"""R-lock-3 and R-read-1: a test run in an assignment ahead of a command counts, whatever the command is."""
from hypothesis import given
from hypothesis import strategies as st
from strategies import names, numbers
from testlock.command import check_command, starts_tests

WORDS = st.sampled_from(["test", "pytest", "jest", "vitest", "nextest", "mutants", "mutmut"])
CALLS = ["git status", "gh pr view {k}", "curl -s https://{n}.dev", "/usr/bin/git -C ../{n} log", "git commit -F - <<E\n{n}\nE"]
# {r} is run, or named as a program to run.
AHEAD = ['OUT="$({r} -q >&2)"', "OUT=\"`{r}`\"", 'A={n} B="{k}$({r})"', "GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.pager GIT_CONFIG_VALUE_0={r}"]


@given(word=WORDS, name=names, k=numbers)
def test_an_assignment_that_runs_a_test_counts_and_one_that_only_names_it_does_not(word, name, k):
    # rule: R-lock-3
    for call in CALLS:
        call = call.format(n=name, k=k)
        for ahead in AHEAD:
            for program, runs in ((word, True), (name, False)):
                command = f"{ahead.format(r=program, n=name, k=k)} {call}"
                assert starts_tests(command) == runs
                assert (13 in {v.rule for v in check_command(command.replace(" <<E", " | cat <<E") if "<<E" in command
                                                             else f"{command} | cat")}) == runs
        assert not starts_tests(f"NOTE={word}-{name} {call}")
