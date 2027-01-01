"""R-lock-3: a quoted word never hides the script that follows it, unless it is the code that a shell or python is handed."""
from hypothesis import given
from hypothesis import strategies as st
from strategies import names
from testlock.repo import command_files

phrases = st.lists(names, min_size=2, max_size=4).map(" ".join)
quotes = st.sampled_from(["'{}'", '"{}"'])
# {q} is an argument and {s} the script that the command runs.
ARGUMENTS = ["pytest -k {q} {s}", "pytest {q} {s}", "pytest --deselect={q} {s}", "FLAGS={q} pytest {s}", "sh -x {q} {s}",
             "python3 -m pytest -c {q} {s}", "python3 -umpytest -c {q} {s}", "python3 tool -c {q} {s}", "pytest -k {q} -m {q} {s}", "make {q} && pytest {s}"]
SHELLS = ["sh -c", "bash -lc", "bash -e -c", "bash -o pipefail -c", "zsh -c -e", "env A=1 dash -c", "timeout 5 /bin/sh -c"]
PYTHONS = ["python -c", "python3 -u -c", "python3 -W error -c", "env python3 -Bc"]


@given(words=phrases, quote=quotes, script=names.map("ci/{}.py".format))
def test_an_argument_with_spaces_locks_what_the_same_one_without_them_does(words, quote, script):
    # rule: R-lock-3
    for shape in ARGUMENTS:
        spaced, joined = (shape.format(q=quote.format(text), s=script) for text in (words, words.replace(" ", "-")))
        assert command_files({"test_command": spaced}, {script}) == (script,)
        assert command_files({"test_command": joined}, {script}) == (script,)


@given(words=phrases, script=names.map("ci/{}.py".format), source=names.map("src/{}.py".format))
def test_code_in_quotes_locks_its_own_scripts_and_not_its_input(words, script, source):
    # rule: R-lock-3
    for shell in SHELLS:
        for code in (f"pytest {script}", f'pytest -k "{words}" {script}'):
            assert command_files({"test_command": f"{shell} '{code}' {source}"}, {script, source}) == (script,)
        # Code of one word is a script itself.
        assert command_files({"test_command": f"{shell} {script} '{words}' {source}"}, {script, source}) == (script,)
    for python in PYTHONS:
        assert command_files({"test_command": f"{python} '{words}' {source}"}, {source}) == ()


@given(words=phrases, quote=quotes, source=names.map("src/{}.py".format))
def test_a_script_with_spaces_in_its_name_is_locked_and_its_input_is_not(words, quote, source):
    # rule: R-lock-3
    script = f"ci/{words}.py"
    assert command_files({"test_command": f"python3 {quote.format(script)} {source}"}, {script, source}) == (script,)
