"""R-read-1: joining or closing output streams, as 2>&1 does, writes no file, and never hides one that is written."""
from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO, locked_repo
from strategies import LANGS, names, numbers, path_of
from test_hooks import event, refused
from testlock.command import writes

descriptors = st.integers(0, 99).map(str)
joins = st.builds("{}{}{}{}".format, st.just("") | descriptors, st.sampled_from([">&", "<&", ">& "]), descriptors,
                  st.sampled_from(["", "-"])) | st.builds("{}>&-".format, st.just("") | descriptors)
# {j} is where the streams are joined and {t} is the file that is written.
NO_WRITE = ("find {t} -type d {j}", "find {j} {t}", "ls {t} {j}", "ls {t} {j}; ls", "(find {t} {j})", "find {t} {j} | cat",
            "find {t} {j}&& ls", "cat $(find {t} {j})", "cat `find {t} {j}`")
WRITE = ("rm {t} {j}", "rm {j} {t}", "cp a {t} {j}", "cp a {t} {j}; ls", "tee {t} {j}", "cat x > {t} {j}", "cat x {j} > {t}",
         "(cp a {t} {j})", "mv a {t} {j} | cat", "sed -i s/a/b/ {t} {j}", "rm 'x {j}' {t}")


@given(st.sampled_from(NO_WRITE), joins, names)
def test_joined_streams_are_never_a_file(shape, join, name):
    # rule: R-read-1
    assert writes(shape.format(j=join, t=name), "/r") == []


@given(st.sampled_from(WRITE), joins, names)
def test_joined_streams_never_change_which_files_are_written(shape, join, name):
    # rule: R-read-1
    alone = writes(shape.replace("'x {j}'", "x").format(j="", t=name), "/r")
    joined = writes(shape.format(j=join, t=name), "/r")
    assert f"/r/{name}" in joined
    assert len(joined) == len(alone)


@given(st.sampled_from(["cp a {t} {n}>{o}", "cp a {t} {n}>>{o}", "cp a {t} {n}> {o}", "cp a {t} {n}<{o}"]), descriptors, names,
       st.sampled_from(["/dev/null", "log"]))
def test_the_number_of_a_stream_never_hides_the_file_that_is_written(shape, number, name, other):
    # rule: R-read-1
    assert f"/r/{name}" in writes(shape.format(t=name, n=number, o=other), "/r")


@given(st.sampled_from([">&{t}", ">& {t}", "&>{t}", ">{t}", "> {t}", ">&{n}{t}", "&>{n}{t}", ">{n}{t}"]), descriptors, names)
def test_a_redirect_to_a_file_is_still_a_write(shape, number, name):
    # rule: R-read-1
    target = shape.format(n=number, t=name)
    assert f"/r/{target.lstrip('>& ')}" in writes(f"cat x {target}", "/r")


@given(st.sampled_from(["&>", ">", ">>"]), descriptors)
def test_a_file_whose_name_is_a_number_is_still_a_write(arrow, number):
    # rule: R-read-1
    assert f"/r/{number}" in writes(f"cat x {arrow}{number}", "/r")


@IN_A_REPO
@given(st.sampled_from(LANGS), names, numbers, joins)
def test_a_search_with_joined_streams_is_open_and_a_write_is_refused(lang, name, bound, join):
    # rule: R-read-1
    with locked_repo(lang, name, bound) as root:
        bash = lambda command: refused("pre-tool-use", event(root, "Bash", {"command": command}))
        assert not bash(f"find ~/.claude/plugins -name {name} {join}")
        assert bash(f"cp x {path_of(lang, name)} {join}")
