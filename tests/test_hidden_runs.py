"""R-read-1: a test file run in a loop, through a pipe or by a lookalike script counts, and one that is only looked at does not."""
from hypothesis import given
from hypothesis import strategies as st
from strategies import names, numbers
from testlock.command import check_command

WORDS = st.sampled_from(["test", "pytest", "jest", "vitest", "nextest", "mutants", "mutmut"])
files = st.builds("{}/{}.{}.{}".format, names, names, WORDS, st.sampled_from(["ts", "js", "py", "sh"]))
ENDS = st.sampled_from(["{} | tail", "{} || true", "{}; echo {k}", "({}) | sort | cat"])
# {f} is a file named after a test, {n} a plain name, {k} a number and {b} what the loop does with each file.
LOOPS = ["for f in {f}; do {b}; done", "for f in {n} {f}\ndo\n{b}\ndone", "select f in {f}; do {b}; done",
         "for f in $(ls {f}); do {b}; done", "for f in `ls {f}`; do {b}; done", "for f in {f}; do echo {n}; {b}; echo {k}; done",
         "for f in {f}; do for g in {n}; do {b}; done; done", "for g in {n}; do for f in {f}; do {b}; done; done",
         "ls {f} | while read -r f; do {b}; done", "find {n} -name '{f}' | while IFS= read -r g f; do {b}; done"]
STARTS = ["bash \"$f\"", "node $f", "npx tsx ${{f}}", "./{n}.sh \"$f\"", "$f", "if python3 \"$f\"; then echo {n}; fi"]
# Programs that start nothing, each with words that keep it to that.
LOOKS = ["echo \"$f\"", "cat $f", "sed -n {k}p \"$f\"", "awk '{{print $1}}' \"${{f}}\"", "find \"$f\" -newer {n}", "stat $f", "rg {n} $f",
         "git log -- \"$f\"", "basename ${{f%.*}}"]
# Readers that become something else when a variable holds the right option.
OPEN = ["find \"$f\" ${v}", "find \"$f\" \"${v}\"", "rg ${v} {n} $f", "sed ${{{v}}} {k}p $f", "awk \"${v}\" $f", "find \"$f\" {{-delete,{n}}}"]


def hides(end, command, k):
    return 13 in {v.rule for v in check_command(end.format(command, k=k))}


@given(end=ENDS, path=files, name=names, k=numbers)
def test_a_loop_over_test_files_counts_by_what_it_does_with_them(end, path, name, k):
    # rule: R-read-1
    for loop in LOOPS:
        for bodies, runs in ((STARTS, True), (LOOKS, False)):
            for body in bodies:
                command = loop.format(f=path, n=name, k=k, b=body.format(n=name, k=k))
                assert hides(end, command, k) == runs, command


@given(end=ENDS, path=files, name=names, k=numbers)
def test_a_run_inside_any_loop_counts_as_the_loops_result(end, path, name, k):
    # rule: R-read-1
    for head in ("for i in {k} {n}", "while {n}", "until {n}"):
        for body, runs in ((f"./{path}", True), (f"cat \"$(./{path})\"", True), (f"grep -c {name} {path}", False), (f"make {name}", False)):
            command = f"{head.format(k=k, n=name)}; do {body}; make {name}; done"
            assert hides(end, command, k) == runs, command


@given(end=ENDS, path=files, name=names, k=numbers, variable=names)
def test_only_the_loops_own_variable_is_taken_for_a_file(end, path, name, k, variable):
    # rule: R-read-1
    for loop in LOOPS:
        for reader in OPEN:
            command = loop.format(f=path, n=name, k=k, b=reader.format(n=name, k=k, v=f"{variable}x"))
            assert hides(end, command, k), command


@given(end=ENDS, path=files, name=names, k=numbers)
def test_every_name_of_the_piped_input_counts_like_a_lone_dash(end, path, name, k):
    # rule: R-read-1
    for program in ("python", "python3", "node", "ruby", "perl", "php"):
        for options in ("", "-u ", "-W error "):
            for source in ("-", "/dev/stdin", "/dev/fd/0", "/proc/self/fd/0"):
                assert hides(end, f"cat {path} | {program} {options}{source}", k)
        assert not hides(end, f"cat {path} | {program} {name}.x", k)


HARMLESS = ["echo", "basename", "cat", "wc", "realpath", "printf"]
# Options of xargs that take a value, in full. Any shorter form that fits no other option is the same one.
VALUED = {"--arg-file": 3, "--delimiter": 3, "--max-args": 7, "--max-chars": 7, "--max-procs": 7, "--process-slot-var": 3}
cut = st.sampled_from(sorted(VALUED)).flatmap(lambda o: st.integers(VALUED[o], len(o)).map(lambda n: o[:n]))
short = st.builds("-{}{}".format, st.text("0oprtx", max_size=3), st.sampled_from("adEILnPs"))


@given(end=ENDS, path=files, long=cut, short=short, value=st.sampled_from(HARMLESS + ["bash"]) | names, name=names, k=numbers)
def test_the_value_of_an_option_is_never_taken_for_the_program(end, path, long, short, value, name, k):
    # rule: R-read-1
    for option in (f"{long} {value}", f"{long}={value}", f"{short} {value}", f"{short}{value}", f"--null {long} {value} -t"):
        for program, runs in [("bash", True), (f"./{name}.sh", True)] + [(program, False) for program in HARMLESS]:
            command = f"ls {path} | xargs {option} {program}"
            assert hides(end, command, k) == runs, command


@given(end=ENDS, path=files, folder=names, k=numbers)
def test_a_script_named_like_a_harmless_program_counts_as_a_script(end, path, folder, k):
    # rule: R-read-1
    for program in HARMLESS + ["git add", "gh pr view"]:
        for place, runs in (("", False), ("/bin/", False), ("/usr/bin/", False), ("/usr/local/bin/", False), ("./", True),
                            (f"{folder}/", True), (f"./{folder}/bin/", True), (f"/{folder}/usr/bin/", True), (f"/usr/bin/../../{folder}/", True)):
            for command in (f"ls {path} | xargs {place}{program}", f"for f in {path}; do {place}{program} $f; done"):
                assert hides(end, command, k) == runs, command
