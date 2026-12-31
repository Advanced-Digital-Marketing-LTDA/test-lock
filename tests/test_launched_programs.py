"""R-read-1: a git, gh or wget command counts as a test run when it is handed one to start."""
from hypothesis import given
from hypothesis import strategies as st
from strategies import names, numbers
from testlock.command import check_command, starts_tests

WORDS = st.sampled_from(["test", "pytest", "jest", "vitest", "nextest", "mutants", "mutmut"])
PACKS = st.integers(3, len("--upload-pack")).map(lambda n: "--upload-pack"[:n])
# {r} is the program that gets started.
OPTIONS = ["git fetch --upload-pack={r} ../{n}", "git fetch --upload-pack {r} ../{n}", "git pull --upl={r} ../{n}",
           "git clone {pack}={r} ../{n}", "git clone -qu {r} ../{n}", "git clone -c core.sshCommand={r} {n}:a",
           "git clone --config core.sshCommand={r} {n}:a", "git push --receive-pack={r} ../{n}",
           "git push --exec={r} ../{n}", "git rebase -ix {r} main", "git rebase --exec={r} main",
           "gh repo clone {n}/a -- --upload-pack={r}", "wget --use-askpass={r} https://{n}.dev"]
HELPERS = ["GIT_SSH_COMMAND", "GIT_SSH", "GIT_PAGER", "PAGER", "GIT_EDITOR", "EDITOR", "VISUAL", "GIT_ASKPASS",
           "GIT_EXTERNAL_DIFF", "GIT_PROXY_COMMAND", "GH_PAGER", "BROWSER"]
USES = st.sampled_from(["git fetch origin", "git commit", "gh pr view {k}", "git clone {n}:a"])
# The same words, with nothing to start.
PLAIN = ["git push -u origin {w}-{n}", "git clean -xn {w}-{n}", "git add --update {w}-{n}", "git fetch --update-shallow {w}-{n}",
         "GH_REPO={n}/{w}-{n} gh pr view {k}", "GH_PAGER=cat gh pr view {k} -R {n}/{w}-{n}",
         "git clone -q https://{n}.dev/{w}-{n}", "git commit -m '{w} {k}' --edit"]


def counts(command):
    """Whether it is taken for a run, which has to be the same before and after it runs."""
    hidden = 13 in {v.rule for v in check_command(f"{command} | cat")}
    assert starts_tests(command) == hidden
    return hidden


@given(pack=PACKS, word=WORDS, name=names)
def test_an_option_that_starts_a_program_counts_by_that_program(pack, word, name):
    # rule: R-read-1
    for program, runs in ((f"./{word}.sh", True), (f"./{name}.sh", False)):
        for option in OPTIONS:
            assert counts(option.format(r=program, n=name, pack=pack)) == runs


@given(use=USES, word=WORDS, name=names, k=numbers)
def test_a_variable_that_names_a_program_counts_by_that_program(use, word, name, k):
    # rule: R-read-1
    for program, runs in ((f"./{word}.sh", True), (f"./{name}.sh", False)):
        for helper in HELPERS:
            assert counts(f"{helper}={program} {use.format(n=name, k=k)}") == runs


@given(word=WORDS, name=names, k=numbers)
def test_the_same_words_with_nothing_to_start_do_not_count(word, name, k):
    # rule: R-read-1
    for plain in PLAIN:
        assert not counts(plain.format(w=word, n=name, k=k))
