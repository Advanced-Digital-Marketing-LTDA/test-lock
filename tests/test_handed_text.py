"""R-read-1 and R-lock-3: text counts as a run or a check when something runs it, not when it is sent or printed."""
from hypothesis import given
from hypothesis import strategies as st
from strategies import names, numbers
from testlock.change import Change, check
from testlock.command import check_command, starts_tests

WORDS = st.sampled_from(["test", "pytest", "jest", "vitest", "nextest", "mutants", "mutmut"])
# Commands that start a program, or an alias of the user's own, named after a test.
STARTS = st.sampled_from(["gh {w}", "gh {n}-{w} --all", "gh extension exec {w}", "git {w}", "git difftool -y --extcmd=./{w}.sh",
                          "git difftool -x ./{w}.sh {n}", "git filter-branch --tree-filter {w}", "git --no-pager {w}"])
TALKS = st.sampled_from(["git --no-pager log {w}-{n}", "git -P -C ../{n} show {n}-{w}", "gh run view {k} -R {n}/{w}",
                         "gh issue list --repo {n}/{w}-{n}", "git worktree add ../{w}-{n}"])
# Each takes typed-in text where {t} stands.
TAKES = st.sampled_from(["cat {t}", "gh pr comment {k} -F - {t}", "git commit -F - {t}", "cat {t} > {n}.md", "cd {n} && cat {t}"])
RUNS = st.sampled_from(["bash {t}", "sh -s {n} {t}", "cat {t} | bash", "python3 - {t}", "ssh {n} {t}", "cat {t} > {n}.sh; sh {n}.sh"])


@given(start=STARTS, talk=TALKS, word=WORDS, name=names, k=numbers)
def test_a_command_that_can_start_a_program_counts_and_one_that_cannot_does_not(start, talk, word, name, k):
    # rule: R-read-1
    for form, runs in ((start, True), (talk, False)):
        command = form.format(w=word, n=name, k=k)
        assert starts_tests(command) == runs
        assert (13 in {v.rule for v in check_command(f"{command} | cat")}) == runs


@given(take=TAKES, run=RUNS, word=WORDS, name=names, k=numbers, quote=st.sampled_from(["", "'"]))
def test_typed_in_text_counts_when_something_runs_it(take, run, word, name, k, quote):
    # rule: R-lock-3
    def typed(form, body):
        return f"{form.format(n=name, k=k, t=f'<<{quote}END{quote}')}\n{body}\nEND"
    assert not starts_tests(typed(take, f"{word} {name}"))
    assert starts_tests(typed(run, f"{word} {name}"))
    assert starts_tests(typed(take, f"$({word} {name})"))


LOOKS = st.sampled_from(["expect({n})", "assert({n})", "assert_equal({n}, {k})"])
SAYS = st.sampled_from(['echo "Use {t} here"', "printf '%s' '{t}'", "echo -n '{t}' >&2", "ls {n} # {t}", "echo '{n}' && echo '{t}'",
                        "asserts {n}", "assertions --limit {k}"])
CHECKS = st.sampled_from(['node -e "{t}"', "echo '{t}' | node", "echo \"$(node -e '{t}')\"", "echo '{t}' > {n}.js", "asserteq {n} {k}",
                          "assert_equal {n} '{k} # {n}'", "echo '# {n}'; node -e '{t}'", "node -e '{n} # {t}'"])


@given(says=SAYS, checks=CHECKS, look=LOOKS, name=names, k=numbers)
def test_a_shell_script_that_only_prints_a_check_makes_none(says, checks, look, name, k):
    # rule: R-lock-3
    path = f"scripts/test-{name}.sh"
    for form, locked in ((says, False), (checks, True)):
        text = form.replace("{t}", look).format(n=name, k=k) + "\n"
        assert bool(check([Change(path, text, f"{text}ls\n")])) == locked
