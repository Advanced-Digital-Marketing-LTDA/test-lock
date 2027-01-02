"""R-read-1: only a loop's own files and runs count for it, and only what xargs fills in counts as a file."""
import re

import pytest
from hypothesis import given
from hypothesis import strategies as st
from strategies import names
from testlock.command import check_command, starts_tests

files = st.builds("{}/{}.test.{}".format, names, names, st.sampled_from(["ts", "js", "sh"]))
# {r} is a program that reads what the variable v names, unless v gives it an option that starts something.
READERS = ["find {n} $v", "rg {n} \"$v\"", "sed -n p $v", "awk 1 ${{v}}", "find {n} \\( -name $v \\)"]
GIVEN = ["for v in {f}\ndo\n{r}\ndone", "ls {f} | while read v\ndo\n{r}\ndone",
         "ls {f} | while IFS= read -d , -r v; do {r}; done",
         "ls {f} | while read -rd '' -p {n} v; do {r}; done", "for g in {n}; do for v in {f}; do {r}; done; done", "for v ({f}) {r}"]
NOT_GIVEN = ["read v; ls {f} | xargs {r}", "for v in {n}\ndo\nls {f} | xargs {r}\ndone", "echo {n} | while read v\ndo\nls {f} | xargs {r}\ndone",
             "for g in {f}; do for v in $v; do {r}; done; done",
             *(f"ls {{f}} | while read -r{option} v g; do {{r}}; done" for option in "diNnptu"),
             "for g in {f} v\ndo\n{r}\ndone", "for g in {f}\ndo\nread v\n{r}\ndone",
             "for g in {f}; do for v; do {r}; done; done", "for g in {f}\ndo\nselect v\ndo\n{r}\ndone\ndone"]
# The list of the loop that sets v, inside a loop over a test file g.
FILES = ["{f}", "$g", "\"${{g}}\" {n}", "$d/{f}", "${{d}}/*.test.ts", "{n}/{{a,b}}.test.ts", "$(ls {f})", "\"$(ls {f})\"",
         "$(ls {f}) {n} {f}", "$(ls $(echo {f})) {n}", "$(for w in {f}; do echo $w; done) {f}"]
OPTIONS = ["$words", "{f} ${{words}}", "\"$@\"", "-delete", "{f} -delete", "{{-delete,{n}}}", "$g$words", "$(ls {f}) cat $words", "$(ls {f}) $(ls {f}) cat -delete",
           "$(for w in {f}; do echo $w; done) cat $words"]


def refused(command):
    return 13 in {v.rule for v in check_command(command)}


def hidden(command):
    return refused(f"{command} | tail")


@pytest.mark.parametrize("reader", READERS)
@given(path=files, name=names)
def test_a_variable_is_a_file_only_where_a_loop_sets_it_to_one(reader, path, name):
    # rule: R-read-1
    for shapes, runs in ((GIVEN, False), (NOT_GIVEN, True)):
        for shape in shapes:
            command = shape.format(f=path, n=name, r=reader.format(n=name))
            assert hidden(command) == runs, command


@pytest.mark.parametrize("reader", READERS)
@given(path=files, name=names)
def test_a_loop_variable_is_no_file_when_its_list_can_hold_an_option(reader, path, name):
    # rule: R-read-1
    for lists, runs in ((FILES, False), (OPTIONS, True)):
        for words in lists:
            # v held a file before, which says nothing about what it holds now.
            inner = f"for v in $g; do stat $v; done; for v in {words.format(f=path, n=name)}; do {reader.format(n=name)}; done"
            command = f"for g in {path}; do {inner}; done"
            assert hidden(command) == runs, command


@given(path=files, name=names)
def test_a_command_gets_the_files_of_the_loops_around_it_only(path, name):
    # rule: R-read-1
    given_files, plain = f"for f in {path}; do {{}}; done", f"for i in {name}; do {{}}; done"
    look, run = "cat $f", "make $x"
    for outer, runs in ((given_files, True), (plain, False)):
        for inner in (given_files, plain):
            body = inner.format(look)
            for command in (outer.format(f"{body}; {run}"), outer.format(f"{body}; {plain.format(run)}"), outer.format(f"{plain.format(body)}; {run}")):
                assert hidden(command) == runs, command
    for inner, runs in ((given_files, True), (plain, False)):
        # A loop in another one's list hands its files on.
        command = f"for g in $({inner.format('echo $f')}); do bash $g; done"
        assert hidden(command) == runs, command


@given(path=files, name=names)
def test_a_loops_result_holds_the_runs_in_it_and_no_earlier_ones(path, name):
    # rule: R-read-1
    look, run = f"cat {name}", f"bash {path}"
    for before, inside in ((look, look), (run, look), (look, run), (run, run)):
        inner = f"for j in {name}; do {inside}; done"
        assert refused(f"for i in {name}; do {before}; {inner} | tail; done") == (inside == run), (before, inside)
        assert hidden(f"for i in {name}; do {before}; {inner}; done") == (run in (before, inside)), (before, inside)


# What the shell does itself, and what it writes around other commands.
BUILTINS = ["case {} in x) echo;; esac", "declare v={}", "exit {}", "export v={}", "let v={}", "local v={}", "readonly v={}", "return {}",
            "set -- {}", "shift {}", "test -f {}", "typeset v={}", "break {}", "continue {}", "v=({} x)", "v+=({})",
            ": {}", "false {}", "true {}", "unset {}", "wait {}", "[ -f {} ]", "[[ -f {} ]]"]


@pytest.mark.parametrize("end", ["", " < /dev/null", " < $f", " <<< $f", " 2>&1"])
@given(path=files, name=names)
def test_a_command_in_a_loop_over_test_files_counts_when_it_can_start_one(end, path, name):
    # rule: R-read-1
    harmless = [b.format(word) for b in BUILTINS for word in (name, "$f")] + [f"make {name}", f"cat $f || {name}"]
    # Only a loop that is piped the names shares them with a command that reads its input.
    for body in ("bash", f"bash -c 'echo {name}'", "xargs make", f"for i in {name}; do echo; done; bash"):
        for loop, runs in ((f"for f in {path}", False), (f"ls {path} | while read f", True), (f"ls {path} | for i in {name}", True)):
            assert hidden(f"{loop}; do {body}; done{end}") == runs, (loop, body, end)
    for body, runs in [(b, False) for b in harmless] + [(f"make {name} $f", True), ("v=; bash $f", True), ("eval 'bash $f'", True), ("echo 'bash $f' | bash", True), ("test -n \"$(./$f.test.sh)\"", True)]:
        assert hidden(f"for f in {path}; do {body}; done{end}") == runs, (body, end)
    for body in harmless:
        assert hidden(f"for f in {path}; do {body}; bash $f; done{end}"), (body, end)
    for check in ("test -f {}", "[ -f {} ]", "[[ -f {} ]]"):
        assert not hidden(f"for i in {name}; do {check.format(path)}; done{end}"), (check, end)


# Each runs what the loop over {f} is given, from outside of it or inside a word.
LEAVING = ["for f in {f}; do echo; done; bash $f", "for f in {f}; do t=$f; done; bash $t", "for f in {f}; do v+=($f); done; bash ${{v[@]}}",
           "for f in {f}; do cat $f > x.sh; done; bash x.sh", "for f in {f}; do cat $f; done > x.sh; bash x.sh", "for f in {f}; do echo \"$(bash $f)\"; done",
           "select f in {f}; do echo \"`bash $f`\"; done", "{{ for f in {f}; do cat $f; done; }} | bash", "bash <(for f in {f}; do cat $f; done)",
           "while cat x; do bash $f; for f in {f}; do echo; done; done"]


@given(path=files, name=names)
def test_a_test_file_that_can_leave_its_loop_counts(path, name):
    # rule: R-read-1
    for given_file, runs in ((path, True), (name, False)):
        for shape in LEAVING:
            assert starts_tests(shape.format(f=given_file)) == runs, shape.format(f=given_file)
        for loop in ("for f in {f}", "ls {f} | while read f"):
            for look in ("cat $f", "echo $f"):
                for reader in ("bash", "xargs bash", "sort | python3 -"):
                    for body in (f"{look}; done | {reader}", f"{look} | {reader}; done"):
                        command = f"{loop.format(f=given_file)}; do {body}"
                        assert starts_tests(command) == hidden(command) == runs, command
    for look in ("cat $f", "sed -n 1p $f", "test -f $f", "find $f | wc -l"):
        assert not starts_tests(f"for f in {path}; do {look}; done | head; wc {name}"), look
    assert not starts_tests(f"cat {path}; for f in {name}; do make $f; done")
    assert not starts_tests(f"make {name}; for f in {path}; do cat $f; done")


# What can stand in a loop over v without, and with, v losing the file it holds.
KEEPS = ["v={n}", "v=${{v%.*}}", "v=$(ls \"$v\")", "w=-delete", "read w", "printf '%s\n' $v", "declare w=-delete", "printf '%s: ' v", "grep -v v $v",
         "printf %s v", "read -p v w", "read -rd v w", "read w < v", "echo v=-delete", "grep v=-delete {n}", "w=(-delete)", "getopts v w", "getopts {n} w v"]
LOSES = ["printf -vv %s -delete", "v=-delete", "v=$w", "v={{-delete,{n}}}", "declare v=-delete", "export v=-delete", "readonly v=-delete", "typeset v=-delete", "local v=-delete", "let v=-1", "eval 'v=-delete'",
         "{n}= v=-delete", "v=(-delete)", "read v", "read -r w v", "printf -v v -- -delete", "mapfile v", "readarray v", "getopts {n} v",
         "mapfile -t v < w", "readarray -tn 1 v < w"]


@pytest.mark.parametrize("reader", READERS)
@given(path=files, name=names)
def test_a_variable_that_is_filled_again_holds_what_it_is_given(reader, path, name):
    # rule: R-read-1
    for shapes, runs in ((KEEPS, False), (LOSES, True)):
        for shape in shapes:
            command = f"for v in {path}; do {shape.format(n=name)}; {reader.format(n=name)}; done"
            assert hidden(command) == starts_tests(command) == runs, command
    for shape in ("mapfile -O v w", "readarray -ts v w", "read w <<< v", "v+=(-delete)"):
        # mapfile can start a program itself, with -C, any text after <<< can hold a command, and += can collect files.
        command = f"for v in {path}; do {shape}; {reader.format(n=name)}; done"
        assert starts_tests(command) and not hidden(command), command
    for fill, unnamed in (("read", "REPLY"), ("read -r < w", "REPLY"), ("mapfile -t", "MAPFILE"), ("readarray < w", "MAPFILE")):
        look = re.sub(r"\bv\b", unnamed, reader).format(n=name)
        for before, runs in (("", False), (f"{fill}; ", True), (f"{fill.replace(' < w', '')} w; ", False)):
            command = f"for {unnamed} in {path}; do {before}{look}; done"
            assert hidden(command) == runs, command
    command = re.sub(r"\bv\b", "REPLY", reader).format(n=name)
    assert not hidden(f"ls {path} | while read -r; do {command}; done"), command
    assert hidden(f"ls {path} | while read -r w; do {command}; done"), command


@pytest.mark.parametrize("reader", ["find {n} {v}", "rg {n} {v}", "sed -n p {v}", "awk 1 {v}"])
@given(path=files, name=names)
def test_only_what_is_left_of_a_files_name_counts_as_a_file(reader, path, name):
    # rule: R-read-1
    for expansions, runs in ((["$v", "${v}", "${v%.*}", "${v%%.*}", "${v##*/}", "${v#*/}", "${v^^}", "${v,,}", "${v[@]}", "${v[*]}", "${v[0]}", "${v[@]%.*}"], False),
                             (["${v:+-delete}", "${v:-$w}", "${v:=$w}", "${v+-delete}", "${v/*/-delete}", "${v:0:7}", "${!v}", "${v@P}", "${v[@]:+-delete}", "${v[0]/*/-delete}"], True)):
        for expansion in expansions:
            for word in (expansion, f'"{expansion}"'):
                command = f"for v in {path}; do {reader.format(n=name, v=word)}; done"
                assert hidden(command) == starts_tests(command) == runs, command


# Options of each interpreter that hold the program itself.
CODE = {"python": ["-c", "-uc"], "python3": ["-c", "-Bc"], "node": ["-e", "-p", "-pe", "--eval", "--print"], "ruby": ["-e", "-ne"], "perl": ["-e", "-lane", "-E"], "php": ["-r"]}


@given(path=files, name=names, source=st.sampled_from(["-", "/dev/stdin", "/dev/fd/0"]))
def test_an_interpreter_that_is_given_its_program_runs_no_piped_one(path, name, source):
    # rule: R-read-1
    for program, options in CODE.items():
        for option in options:
            assert not hidden(f"cat {path} | {program} {option} {name} {source}"), (program, option)
            assert not hidden(f"cat {path} | {program} -w {option} {name}"), (program, option)
            assert hidden(f"cat {path} | {program} {source} {option} {name}"), (program, option)
            if program != "node" or option.startswith("--"):
                attached = f"{option}{'=' * (program == 'node')}'{name}'"
                assert not hidden(f"cat {path} | {program} {attached} {source}"), (program, attached)
                assert not hidden(f"cat {path} | {program} {attached}"), (program, attached)
    for program, option in (("node", "-r"), ("ruby", "-rdate"), ("perl", "-c"), ("php", "-c"), ("python3", "-m"),
                            ("python3", "-Xtracemalloc"), ("ruby", "-Eutf-8"), ("node", "--experimental-eval")):
        assert hidden(f"cat {path} | {program} {option} {name} {source}"), (program, option)


@given(path=files, name=names)
def test_what_stands_next_to_a_run_or_a_list_of_files_is_no_run(path, name):
    # rule: R-read-1
    for apart in (f"for i in {name}\ndo\nls {path} | sort\nmake {name}\ndone", f"for f in {path}; do bash $f; done; for i in {name}; do make $i; done",
                  f"for f in {path}; do bash $f && echo $f", f"ls {path} | cat; bash"):
        assert not hidden(apart), apart


@given(path=files, name=names)
def test_a_run_that_makes_a_loops_list_counts_and_a_plain_list_does_not(path, name):
    # rule: R-read-1
    for lists, runs in (("\"$(./{f})\"", True), ("`./{f}`", True), ("{n} \"$(bash {f} {n})\"", True), ("$(bash {f})", True), ("$(bash $(echo {n}) {f})", True), ("{f}", False), ("./{f} {n}", False)):
        for loop in ("for f in {}; do echo $f; done", "select f in {}; do echo $f; done"):
            command = loop.format(lists.format(f=path, n=name))
            assert starts_tests(command) == runs, command
    # What follows brackets is a command's where there is no list, or where the brackets are all of it, as zsh has it.
    for command in (f"bash $(echo {name}) {path}", f"for f ({path}) bash $f"):
        assert hidden(command), command


@given(path=files, name=names)
def test_xargs_fills_in_a_file_and_starts_the_program_after_its_options(path, name):
    # rule: R-read-1
    for program, runs in (("bash", True), ("sed -n p", False), ("find", False)):
        for command in (f"xargs -- {program}", f"xargs -I{{}} {program} {{}}", f"parallel {program} {{}}"):
            assert hidden(f"ls {path} | {command}") == runs, command
