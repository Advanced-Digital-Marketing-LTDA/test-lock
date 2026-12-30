"""A switch before a script takes no value. Any other long option takes the word after it as its value."""
from hypothesis import assume, given
from hypothesis import strategies as st
from strategies import names
from testlock.repo import LOADERS, SWITCHES, command_files


@given(a=names, b=names, switch=st.sampled_from(["--", "--norc", "--noprofile", "--posix", "--no-warnings", "-x", "-e"]))
def test_the_script_after_a_switch_is_locked_and_its_input_is_not(a, b, switch):
    # rule: R-lock-3
    assume(a != b)
    script, source = f"ci/{a}.sh", f"src/{b}.sh"
    assert command_files({"test_command": f"bash {switch} {script} {source}"}, {script, source}) == (script,)


@given(a=names, b=names, option=st.sampled_from(["--input", "--target", "--source"]) | names.map("--{}".format))
def test_a_value_given_apart_from_its_option_stays_editable(a, b, option):
    # rule: R-lock-3
    assume(a != b and option not in LOADERS + SWITCHES and not option.startswith("--no"))
    script, source = f"ci/{b}.py", f"src/{a}.py"
    assert command_files({"test_command": f"runner {option} {source} {script}"}, {script, source}) == (script,)
