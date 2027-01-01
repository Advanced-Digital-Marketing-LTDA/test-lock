"""R-read-1: what a search looks for can read like a command, and nothing in it is run or written."""
from hypothesis import given
from hypothesis import strategies as st
from strategies import names
from testlock.command import check_command, writes


@given(name=names, search=st.sampled_from(["grep -e", "rg -e", "echo"]), sign=st.sampled_from(["'{}'", '"{}"']))
def test_a_pattern_that_reads_like_a_command_is_not_one(name, search, sign):
    # rule: R-read-1
    for program in ("eval", "ssh", "sem", "tmux", "watch", "parallel"):
        for shell in ("|", "||", ";", "&&", ">"):
            command = f"{search} {program} {name}.test.sh -e {sign.format(shell)} tee {name}.test.ts"
            assert check_command(f"{command} | head") == check_command(f"{search} {name} | head")
            assert writes(command, "/") == []
