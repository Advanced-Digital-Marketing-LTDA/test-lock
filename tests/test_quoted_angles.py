"""R-read-1: quoted, << and <( open nothing, and a file can have a sign of the shell for a name."""
from hypothesis import given
from hypothesis import strategies as st
from strategies import names
from testlock.command import check_command, reads_only, starts_tests, writes

QUOTES = st.sampled_from(["'{}'".format, '"{}"'.format, lambda sign: "".join("\\" + c for c in sign)])


@given(opener=st.sampled_from(["<<", "<(", ">(", "<<<"]), quote=QUOTES, name=names)
def test_looking_for_a_sign_that_opens_something_is_a_read(opener, quote, name):
    # rule: R-read-1
    for search in (f"rg {quote(opener)} {name}.test.ts", f"ls {name}.test.ts | xargs rg {quote(opener)}"):
        assert check_command(f"{search} | head") == []
        assert not starts_tests(search)
    assert reads_only(f"rg {quote(opener)} {name}.test.ts")
    for opened in (f"cat <(bash {name}.test.sh)", f"bash << {name}\nnpx vitest run\n{name}"):
        assert not reads_only(opened)
        assert 13 in [v.rule for v in check_command(f"npx vitest run {quote(opener)} | tail; {opened}")]


@given(sign=st.sampled_from(["|", "||", ";", "&&", ">"]), quote=QUOTES, name=names)
def test_behind_a_program_that_starts_a_shell_a_quoted_sign_is_judged_like_a_bare_one(sign, quote, name):
    # rule: R-read-1
    for again in ("eval", "ssh host", "watch -n 2", "parallel", "sem", "tmux new", "sudo eval", "/usr/bin/watch"):
        quoted, bare = (f"{again} npx vitest run {s} tee {name}.test.ts" for s in (quote(sign), sign))
        assert writes(quoted, "/") == writes(bare, "/") != []
        assert [v.rule for v in check_command(quoted)] == [v.rule for v in check_command(bare)]


@given(more=st.text("();<>|&", max_size=2), quote=QUOTES, name=names)
def test_only_a_sign_that_is_not_quoted_says_what_gets_written(more, quote, name):
    # rule: R-read-1
    for sign in "();<>|&":
        assert writes(f"cat {name} > {quote(sign + more)}", "/") == [f"/{sign}{more}"]
        assert writes(f"cat {quote(sign + more)} {name}", "/") == []
