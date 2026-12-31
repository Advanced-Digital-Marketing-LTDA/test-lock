"""R-read-1: text handed to a command with <<< never hides a file that it writes."""
from hypothesis import given
from hypothesis import strategies as st
from strategies import names
from testlock.command import writes


@given(names, names, st.sampled_from(["", " "]))
def test_text_given_as_input_never_hides_the_file_that_is_written(name, text, space):
    # rule: R-read-1
    for shape in ("cp x {t} <<<{i}", "cp x <<<{i} {t}", "cp x {t} <<<'{i} {i}'", "cp x {t} <<<{i} 2>&1", "cp x {t} <<<{i} <{i}"):
        shape = shape.replace("<<<", "<<<" + space)
        assert f"/r/{name}" in writes(shape.format(t=name, i=text), "/r")


@given(names, names)
def test_a_file_named_in_the_text_for_xargs_is_still_written(name, other):
    # rule: R-read-1
    for shape in ("xargs rm <<<{t}", "xargs rm <<< {t} 2>&1", "xargs rm <<<{t} <{o}", "cd {o} && xargs rm <<<../{t}"):
        assert f"/r/{name}" in writes(shape.format(t=name, o=other), "/r")


@given(names, names)
def test_a_file_that_is_only_read_is_not_a_write(name, other):
    # rule: R-read-1
    for shape in ("rm {o}0 <{t}", "cp x {o}0 <{t}", "rm {o}0 < {t} <<<x"):
        assert f"/r/{name}" not in writes(shape.format(t=name, o=other), "/r")
