"""R-read-1: a test that a shell, a clone or an address starts counts, and a mention of one does not."""
from hypothesis import given
from hypothesis import strategies as st
from strategies import names, numbers
from testlock.command import check_command, starts_tests

WORDS = st.sampled_from(["test", "pytest", "jest", "vitest", "nextest", "mutants", "mutmut"])
# {r} is the script that gets run.
RUNS = ["curl -s https://{n}.dev/{r} | bash", "wget -qO- {n}.dev/{r} | tee {n}.log | sh", "(curl {n}.dev/{r}) | (bash -s {k})",
        "cat {r} | /bin/bash", "gh api repos/{n}/a/contents/{r} | X={k} zsh", "git log > \"$({r})\"", "git show 2> \"`{r}`\"",
        "gh repo clone {n}/a -- -u {r}", "gh repo clone {n}/a -- --depth 1 -c core.sshCommand={r}", "git clone 'ext::{r}' {n}",
        "git fetch 'ext::sh -c {r}'", "git clone --template={r} ../{n}", "git init --template {r}", "git config core.pager {r}"]
MENTIONS = ["curl -s https://{n}.dev/{r} | jq .", "curl {n}.dev/{r} > {n}.txt; bash {n}.sh", "git log > {n}.txt -- {r}",
            "gh repo clone {n}/{r} -- --depth {k}", "gh pr view {k} --template {r}", "git diff main -- {r} | tee {n}.txt",
            "curl {n}.dev/{r} -o {n} && bash {n}.sh", "make {n} > {r}"]


def hides(command):
    return 13 in {v.rule for v in check_command(f"{command} | cat")}


@given(word=WORDS, name=names, k=numbers)
def test_a_script_counts_when_something_starts_it_and_not_when_it_is_only_named(word, name, k):
    # rule: R-read-1
    for forms, script, runs in ((RUNS, f"{word}.sh", True), (RUNS, f"{name}.sh", False), (MENTIONS, f"{word}.sh", False)):
        for form in forms:
            command = form.format(r=script, n=name, k=k)
            assert starts_tests(command) == runs
            assert hides(command) == runs
