"""A switch before a script takes no value. After any other option the script is still locked."""
from string import ascii_lowercase

from hypothesis import assume, given
from hypothesis import strategies as st
from strategies import names
from testlock.repo import SWITCHES, command_files


@given(a=names, b=names, switch=st.sampled_from(["--", "--norc", "--noprofile", "--posix", "--no-warnings", "-x", "-e"]))
def test_the_script_after_a_switch_is_locked_and_its_input_is_not(a, b, switch):
    # rule: R-lock-3
    assume(a != b)
    script, source = f"ci/{a}.sh", f"src/{b}.sh"
    assert command_files({"test_command": f"bash {switch} {script} {source}"}, {script, source}) == (script,)


@given(a=names, b=names, python=st.sampled_from(["python", "python3"]))
def test_the_module_python_runs_is_locked_and_its_input_is_not(a, b, python):
    # rule: R-lock-3
    script, source = f"ci/{a}.py", f"src/{b}.py"
    assert command_files({"test_command": f"{python} -m ci.{a} {source}"}, {script, source}) == (script,)


OPTIONS = (st.sampled_from(["--input", "--trace-uncaught", "-e", "-m", "-u", "-x"]) | names.map("--{}".format)
           | st.sampled_from(ascii_lowercase).map("-{}".format))


@given(a=names, b=names, option=OPTIONS, takes_value=st.booleans())
def test_the_script_is_locked_whether_or_not_the_option_before_it_takes_a_value(a, b, option, takes_value):
    # rule: R-lock-3
    assume(option not in SWITCHES and not option.startswith("--no"))
    script, source = f"ci/{a}.js", f"src/{b}.js"
    words = [source, script] if takes_value else [script, source]
    assert script in command_files({"test_command": " ".join(["runner", option, *words])}, {script, source})
