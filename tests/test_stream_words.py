"""R-read-1 and R-lock-3: what stands next to a redirect keeps its own meaning."""
from hypothesis import given
from hypothesis import strategies as st
from strategies import names
from testlock.command import writes
from testlock.repo import command_files

digits = st.integers(0, 99).map(str)


@given(names, digits, st.sampled_from([">", ">>", "<", ">&", "&>"]))
def test_a_number_that_ends_a_file_name_belongs_to_the_name(name, number, arrow):
    # rule: R-read-1
    assert f"/r/{name}{number}" in writes(f"cp a {name}{number}{arrow}/dev/null", "/r")


@given(names, digits, names)
def test_a_file_after_an_input_is_still_written(name, number, other):
    # rule: R-read-1
    for shape in ("cp a <{o} {t}", "cp a {n}<{o} {t}", "cp <{o} a {t}"):
        assert f"/r/{name}" in writes(shape.format(t=name, n=number, o=other), "/r")


@given(names, digits)
def test_a_script_read_as_input_still_decides_what_passes(name, number):
    # rule: R-lock-3
    script = f"scripts/{name}.sh"
    for shape in ("bash < {s}", "bash {n}<{s}", "bash -s x < {s} 2>&1"):
        assert script in command_files({"test_command": shape.format(s=script, n=number)}, {script})
