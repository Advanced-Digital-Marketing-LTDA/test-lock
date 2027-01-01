"""R-read-1: a sign of the shell, such as | or (, that is quoted or escaped is a word like any other."""
from hypothesis import given
from hypothesis import strategies as st
from strategies import names
from testlock.command import check_command, reads_only, segments, starts_tests, writes

SIGNS = st.text("();<>|&", min_size=1, max_size=3)
# The ways to write a sign as a plain word.
QUOTES = st.sampled_from(["'{}'".format, '"{}"'.format, lambda sign: "".join("\\" + c for c in sign)])
# {q} is the word with the sign, {f} a file named after a test and {n} a name.
COMMANDS = ["grep {q} {f}", "rg -c {q} {f}", "awk -F {q} '{{print $2}}' {f}", "find . {q} -name {f} {q}", "stat {q} {f}",
            "bash {f} {q}", "npx vitest run {q} {f}", "find . -name {f} -exec bash {{}} {q}", "ls {f} | xargs rg {q}",
            "echo {q} {f} && cat {f} | bash {q}", "cat {f} > {n} {q}", "rm {n} {q}", "while read f; do rg {q} $f; done < {f}"]
ENDS = st.sampled_from(["{}", "{} | tail", "{} || true", "{}; echo done", "({}) | sort", "{} 2>&1 | wc -l"])
# Programs that hand their words to a shell, which reads the signs in them once more.
AGAIN = st.sampled_from(["eval", "ssh {n}", "watch -n 2", "parallel", "tmux new", "sudo eval", "/usr/bin/watch"])


def rules(command):
    return [v.rule for v in check_command(command)]


@given(sign=SIGNS, quote=QUOTES, end=ENDS, name=names, word=names, ext=st.sampled_from(["ts", "sh"]))
def test_a_quoted_sign_changes_nothing_that_another_word_would_not(sign, quote, end, name, word, ext):
    # rule: R-read-1
    word = f"{word}-{name}-word"
    for command in COMMANDS:
        quoted, plain = (end.format(command.format(q=q, n=name, f=f"{name}.test.{ext}")) for q in (quote(sign), word))
        assert [([word if w == sign else w for w in words], *rest) for words, *rest in segments(quoted)] == \
               [(words, *rest) for words, *rest in segments(plain)]
        assert rules(quoted) == rules(plain)
        assert (reads_only(quoted), starts_tests(quoted)) == (reads_only(plain), starts_tests(plain))


@given(sign=st.sampled_from(["|", "||", ";", "&&"]), quote=QUOTES, again=AGAIN, name=names)
def test_a_quoted_sign_still_counts_where_a_shell_reads_it_again(sign, quote, again, name):
    # rule: R-read-1
    start = again.format(n=name)
    assert 13 in rules(f"{start} npx vitest run {quote('|')} tail")
    assert f"/{name}.test.ts" in writes(f"{start} echo {name} {quote(sign)} rm {name}.test.ts", "/")
    assert f"/{name}.test.ts" in writes(f"{start} echo {name} {quote('>')} {name}.test.ts", "/")


@given(quote=QUOTES, name=names, hide=st.sampled_from(["{} | tail", "{} || true"]))
def test_a_search_in_brackets_is_open_and_a_run_it_starts_is_not_hidden(quote, name, hide):
    # rule: R-read-1
    search = f"find . {quote('(')} -name '*.test.ts' -o -name '{name}' {quote(')')}"
    assert rules(hide.format(search)) == []
    assert 13 in rules(hide.format(f"{search} -exec bash {{}} {quote(';')}"))
