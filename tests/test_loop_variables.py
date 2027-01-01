"""R-read-1: only a loop's own files and runs count for it, and only what xargs fills in counts as a file."""
from hypothesis import given
from hypothesis import strategies as st
from strategies import names
from testlock.command import check_command, starts_tests

files = st.builds("{}/{}.test.{}".format, names, names, st.sampled_from(["ts", "js", "sh"]))
# {r} is a program that reads what the variable v names, unless v gives it an option that starts something.
READERS = ["find {n} $v", "rg {n} \"$v\"", "sed -n p $v", "awk 1 ${{v}}", "find {n} \\( -name $v \\)"]
GIVEN = ["for v in {f}\ndo\n{r}\ndone", "ls {f} | while read v\ndo\n{r}\ndone",
         "ls {f} | while IFS= read -d , -r v; do {r}; done", "for g in {n}; do for v in {f}; do {r}; done; done"]
NOT_GIVEN = ["read v; ls {f} | xargs {r}", "for v in {n}\ndo\nls {f} | xargs {r}\ndone", "echo {n} | while read v\ndo\nls {f} | xargs {r}\ndone",
             "for g in {f} v\ndo\n{r}\ndone", "for g in {f}\ndo\nread v\n{r}\ndone"]
# The list of the loop that sets v, inside a loop over a test file g.
FILES = ["{f}", "$g", "\"${{g}}\" {n}", "$d/{f}", "${{d}}/*.test.ts", "{n}/{{a,b}}.test.ts", "$(ls {f})", "\"$(ls {f})\""]
OPTIONS = ["$words", "{f} ${{words}}", "\"$@\"", "-delete", "{f} -delete", "{{-delete,{n}}}", "$g$words"]


def hidden(command):
    return 13 in {v.rule for v in check_command(f"{command} | tail")}


@given(path=files, name=names)
def test_a_variable_is_a_file_only_where_a_loop_sets_it_to_one(path, name):
    # rule: R-read-1
    for reader in READERS:
        for shapes, runs in ((GIVEN, False), (NOT_GIVEN, True)):
            for shape in shapes:
                command = shape.format(f=path, n=name, r=reader.format(n=name))
                assert hidden(command) == runs, command


@given(path=files, name=names)
def test_a_loop_variable_is_no_file_when_its_list_can_hold_an_option(path, name):
    # rule: R-read-1
    for reader in READERS:
        for lists, runs in ((FILES, False), (OPTIONS, True)):
            for words in lists:
                # v held a file before, which says nothing about what it holds now.
                inner = f"for v in $g; do stat $v; done; for v in {words.format(f=path, n=name)}; do {reader.format(n=name)}; done"
                command = f"for g in {path}; do {inner}; done"
                assert hidden(command) == runs, command


@given(path=files, name=names)
def test_what_stands_next_to_a_run_or_a_list_of_files_is_no_run(path, name):
    # rule: R-read-1
    for apart in (f"for i in {name}\ndo\nls {path} | sort\nmake {name}\ndone", f"for f in {path}; do bash $f; done; for i in {name}; do make $i; done",
                  f"for f in {path}; do bash $f && echo $f"):
        assert not hidden(apart), apart


@given(path=files, name=names)
def test_a_run_that_makes_a_loops_list_counts_and_a_plain_list_does_not(path, name):
    # rule: R-read-1
    for lists, runs in (("\"$(./{f})\"", True), ("`./{f}`", True), ("{n} \"$(bash {f} {n})\"", True), ("$(bash {f})", True), ("{f}", False), ("./{f} {n}", False)):
        for loop in ("for f in {}; do echo $f; done", "select f in {}; do echo $f; done"):
            command = loop.format(lists.format(f=path, n=name))
            assert starts_tests(command) == runs, command


@given(path=files, name=names)
def test_xargs_fills_in_a_file_and_starts_the_program_after_its_options(path, name):
    # rule: R-read-1
    for program, runs in (("bash", True), ("sed -n p", False), ("find", False)):
        for command in (f"xargs -- {program}", f"xargs -I{{}} {program} {{}}", f"parallel {program} {{}}"):
            assert hidden(f"ls {path} | {command}") == runs, command
