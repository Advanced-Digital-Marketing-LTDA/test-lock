"""R-read-1 and R-lock-3: a test run is told by what a command starts, not by a name in an address."""
import os

from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO, locked_repo, put
from strategies import honest_test, names, numbers, path_of
from test_hooks import event, refused
from testlock.command import check_command

WORDS = st.sampled_from(["test", "pytest", "jest", "vitest", "nextest", "mutants", "mutmut"])
RUNS = st.sampled_from(["pytest -q {n}", "npm test", "npx jest {n}", "cargo nextest run", "python3 -m pytest", "./test/{n}.sh",
                        "/opt/{n}-test/bin/pytest", "X={n} go test ./...", "scripts/{n}/test.sh"])
TALKS = st.sampled_from(["gh pr checks {k} --repo {n}/{p}", "gh pr view {k} -R {n}/{p}", "gh run list --repo {n}/{p}",
                         "curl -s https://{n}.dev/{p}/pulls/{k}", "wget -qO- https://{n}.dev/{p}", "/usr/bin/curl {n}.dev/{p}",
                         "git clone -q https://{n}.dev/{p}", "git -C ../{p} push origin {n}", "git commit -m 'add a {p}'",
                         "GH_PAGER= gh pr view {k} -R {n}/{p}", "git rebase origin/{p}"])
HIDES = st.sampled_from(["{} | cat", "{} | head -3", "{} |& tail", "{}; echo {n}", "{} || true", "({}) | cat", "{}; exit"])
# Programs that are handed a command to run.
HANDS = st.sampled_from(["git bisect run {r}", "git rebase main --exec '{r}'", "git rebase -x '{r}' main",
                         "git submodule foreach '{r}'", "git -c alias.go='!{r}' go", "gh pr comment 3 -b \"$({r})\"",
                         "gh codespace ssh -- {r}", "curl {n}.dev -d \"`{r}`\"", "bash -c '{r}'", "sh -c 'cd ../{n}-test && {r}'"])
near = st.builds(lambda name, word, form: form.format(n=name, w=word), names, WORDS,
                 st.sampled_from(["{w}-{n}", "{n}-{w}", "{w}.{n}", "{w}"]))


def hides_a_result(command):
    return 13 in {v.rule for v in check_command(command)}


@given(talk=TALKS, hide=HIDES, run=RUNS, place=near, name=names, k=numbers)
def test_an_address_is_no_test_run_whatever_it_is_called(talk, hide, run, place, name, k):
    # rule: R-read-1
    assert not hides_a_result(hide.format(talk.format(n=name, p=place, k=k), n=name))
    assert hides_a_result(hide.format(run.format(n=name), n=name))


@given(hand=HANDS, hide=HIDES, run=RUNS, name=names)
def test_a_run_handed_to_another_program_still_counts(hand, hide, run, name):
    # rule: R-read-1
    assert hides_a_result(hide.format(hand.format(r=run.format(n=name), n=name), n=name))


@given(word=WORDS, name=names, hide=HIDES, before=st.booleans())
def test_a_folder_counts_only_when_its_whole_name_is_a_test_word(word, name, hide, before):
    # rule: R-read-1
    folder = f"{word}-{name}" if before else f"{name}-{word}"
    assert hides_a_result(hide.format(f"./{word}/{name}.sh", n=name))
    assert not hides_a_result(hide.format(f"./{folder}/{name}.sh", n=name))


@IN_A_REPO
@given(talk=TALKS, run=RUNS | st.just("bash <<E\npytest\nE"), place=near, name=names, bound=numbers, k=st.integers(1, 99),
       ran=st.booleans())
def test_only_a_failed_run_freezes_a_new_test(talk, run, place, name, bound, k, ran):
    # rule: R-lock-3
    with locked_repo("python", name, bound) as root:
        path = path_of("python", name + "x")
        put(root, path, honest_test("python", name + "x", bound))
        command = {"command": run.format(n=name) if ran else talk.format(n=name, p=place, k=k)}
        seen = event(root, "Bash", command, "PostToolUse", tool_response={"stdout": f"{k} failed"})
        assert not refused("post-tool-use", seen)
        os.remove(os.path.join(root, path))
        assert refused("pre-tool-use", event(root, "Bash", {"command": "date"})) == ran
