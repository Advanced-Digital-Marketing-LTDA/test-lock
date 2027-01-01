"""R-lock-3: the name of a shell or python hides a script only where that program is the one that runs."""
from hypothesis import given
from hypothesis import strategies as st
from strategies import names
from testlock.repo import command_files

phrases = st.lists(names, min_size=2, max_size=4).map(" ".join)
INTERPRETERS = ["sh", "bash", "dash", "zsh", "python", "python3", "/bin/sh"]
# What can stand ahead of the program that runs, and programs that take a name as an argument.
AHEAD = ["", "A=1 ", "env A=1 ", "timeout 600 ", "sudo -u ci ", "nice -n 5 timeout 5m ", "xargs -0 "]
PROGRAMS = ["pytest -k", "tox -e", "python3 -m pytest -k", "make"]


@given(words=phrases, script=names.map("ci/{}.py".format))
def test_a_shells_name_hides_a_script_only_where_the_shell_runs(words, script):
    # rule: R-lock-3
    for name in INTERPRETERS:
        code = f"{name} -c '{words}' {script}"
        for ahead in AHEAD:
            assert command_files({"test_command": ahead + code}, {script}) == ()
            for program in PROGRAMS:
                assert command_files({"test_command": f"{ahead}{program} {code}"}, {script}) == (script,)
