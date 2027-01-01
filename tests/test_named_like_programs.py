"""R-read-1: a word is a program only where the command can start it. A file, a user or a pattern can have the same name."""
from hypothesis import given
from hypothesis import strategies as st
from strategies import names, numbers
from testlock.command import check_command

# Each runs what it is piped, or reads its words as shell again.
PROGRAMS = ["bash", "zsh", "php", "node", "eval", "ssh", "sem", "tmux", "watch", "parallel"]
HIDES = st.sampled_from(["{} | tail", "{} || true", "({}) | sort"])


def hidden(hide, command):
    return 13 in [v.rule for v in check_command(hide.format(command))]


@given(name=names, k=numbers, hide=HIDES, sign=st.sampled_from(["'|'", "\\;", '"&&"']))
def test_a_file_named_like_a_program_is_not_started(name, k, hide, sign):
    # rule: R-read-1
    tests = f"{name}.test.sh"
    for program in PROGRAMS:
        for look in (f"grep {sign} {program} {tests}", f"find . \\( -name {program} -o -name {tests} \\)",
                     f"cat {tests} | sudo tee {program}", f"cat {tests} | sudo tee {program} -a",
                     f"cat {tests} | timeout {k} grep {name} {program}"):
            assert not hidden(hide, look)
        assert hidden(hide, f"find . -name {program} -o -name {tests} -exec bash {{}} \\;")
        assert hidden(hide, f"'{{' {tests} {sign} {program}")


@given(name=names, k=numbers, hide=HIDES)
def test_a_program_behind_an_option_named_like_a_reader_is_still_seen(name, k, hide):
    # rule: R-read-1
    for reader in ("cat", "echo", "sort", "tee"):
        assert hidden(hide, f"cat {name}.test.sh | sudo -u {reader} bash")
        assert hidden(hide, f"find . -name {name}.test.sh -exec {reader} {{}} + -exec watch -n {k} bash {{}} \\;")
