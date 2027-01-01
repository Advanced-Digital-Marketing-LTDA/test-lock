"""R-read-1: looking for or into a test file is a read, and the same words that write or start a program are not."""
from hypothesis import given
from hypothesis import strategies as st
from strategies import names, numbers
from testlock.command import check_command, reads_only, starts_tests

WORDS = st.sampled_from(["test", "pytest", "jest", "vitest", "nextest", "mutants", "mutmut"])
files = st.builds("{}/{}.{}.{}".format, names, names, WORDS, st.sampled_from(["ts", "js", "py", "sh"]))
# {f} is a file named after a test and {k} a number.
LOOKS = ["find . -name '{f}'", "find {f} -type f -newer {n} -print0", "find . -name '*.{{{n},{n}}}' -path '{f}'",
         "rg {n} {f}", "rg -n -tzig '^{n}$' {f}", "rg -ez {f}", "rg --files -g '{f}'",
         "awk {k} {f}", "awk -F: -v n={k} '$1 == n || /{n}/ {{print $2}}' {f}", "awk -F , '{{print}}' {f}",
         "stat {f}", "stat -c '%s' {f}", "sed -n {k}p {f}", "sed -n '{k},$p' {f}", "sed -ne '/{n}/,+{k}p; $!d' {f}",
         "sed -nEe {k}p {f}", "sed -E -e {k}q -e '/a\\/{n}/=' {f}", "sed --quiet '{k}p;{k},/{n}/p' {f}"]
# The same programs, writing a file or starting a program.
ACTS = ["find {f} -exec {n} ';'", "find {f} -execdir {n} +", "find {f} -ok {n} +", "find {f} -okdir {n} +", "find {f} -delete",
        "find {f} -fprint {n}", "find {f} -fprint0 {n}", "find {f} -fprintf {n} %p", "find {f} -fls {n}",
        "rg --pre {n} x {f}", "rg --pre={n} x {f}", "rg --hostname-bin={n} x {f}", "rg --hostname-bin {n} x {f}",
        "rg --search-zip x {f}", "rg -nz x {f}",
        "sed -i {k}p {f}", "sed -n -i {k}p {f}", "sed -n {k}p {f} -i", "sed --in-place=.b {k}p {f}", "sed {k}e {f}", "sed -ni {k}p {f}",
        "sed -n '{k}w {n}' {f}", "sed '{k}e {n}' {f}", "sed s/a/{n}/e {f}", "sed 's/a/b/w {n}' {f}", "sed -n -e {k}p -e 'w {n}' {f}",
        "sed -n '{k}p;e {n}' {f}", "sed -f {n} {f}", "sed -n -- {k}p {f}", "sed",
        "awk 'BEGIN {{system(\"{n}\")}}' {f}", "awk '{{print | \"{n}\"}}' {f}", "awk '{{\"{n}\" | getline}}' {f}",
        "awk '{{print > \"{n}\"}}' {f}", "awk '{{print >> \"{n}\"}}' {f}", "awk -f {n} {f}", "awk -F: -f {n} {f}", "awk -F , 'BEGIN {{system(\"{n}\")}}' {f}",
        "awk -i inplace {k} {f}", "awk '@load \"{n}\"; {k}' {f}", "awk 'BEGIN {{extension(\"{n}\")}}' {f}", "awk -F:"]
# Words the shell may turn into other options.
OPEN = ["find {f} ${n}", "find {f} {{-delete,{n}}}", "rg \"${n}\" {f}", "awk \"${n}\" {f}", "sed -n \"{k}${n}\" {f}",
        "stat {f} > {n}", "stat {f} $({n})"]
HIDES = st.sampled_from(["{} | head -3", "{} | wc -l", "{}; echo {k}", "{} || true", "({}) | sort | cat", "{}; exit"])


def hides_a_result(command):
    return 13 in {v.rule for v in check_command(command)}


@given(path=files, name=names, k=numbers, hide=HIDES)
def test_looking_into_a_test_file_is_open_and_hides_nothing(path, name, k, hide):
    # rule: R-read-1
    for look in LOOKS:
        command = look.format(f=path, n=name, k=k)
        assert reads_only(command)
        assert not starts_tests(command)
        assert check_command(hide.format(command, k=k)) == []


@given(path=files, name=names, k=numbers)
def test_the_same_programs_are_no_read_when_they_write_or_start_something(path, name, k):
    # rule: R-read-1
    for act in ACTS + OPEN:
        assert not reads_only(act.format(f=path, n=name, k=k))


# Each looks up a test file and prints its text or its name.
FINDS = st.sampled_from(["find . -name '{f}'", "rg -l {n} {f}", "ls {f}", "sed -n {k}p {f}", "awk {k} {f}", "cat {f} | sort"])
# What the text or the name is piped to. {s} is the program that gets the name.
RUNS = ["xargs {s}", "xargs -0 {s}", "xargs -n 1 {s}", "xargs -I % {s} %", "sort | xargs -0 -P {k} {s}", "parallel {s}", "xargs sh -c '{s} $0'",
        "while read f; do {s} \"$f\"; done", "while read f; do echo {n}; {s} $f; done",
        "while read f; do for g in {n}; do {s} $f; done; done",
        "while read f; do until {s} $f; do echo {n}; done; done"]
STARTERS = ["bash", "node", "npx tsx", "python3", "./{n}.sh"]
TAKES = ["python3 -", "python3 - {n}", "python3 -u", "python", "node", "bash", "ruby", "perl", "php", "xargs bash"]
# What can stand in front of the program that is piped to.
WRAPS = ["env", "env -i A={n}", "sudo -u {n}", "nohup", "timeout {k}", "nice -n {k}", "stdbuf -oL", "setsid", "exec", "sudo env"]
SHOWS = ["xargs", "xargs -n 1 basename", "xargs rg {n}", "xargs -I % awk '{{print $1}}' %", "xargs sed -n {k}p", "sort | uniq",
         "while read f; do echo \"$f\"; done", "while read f; do sed -n {k}p \"$f\"; done", "python3 -c 'print({k})'",
         "while read f; do echo $f; done; make {n}", "while read f; do for g in {n}; do echo $f; done; done",
         "env LC_ALL=C sort", "sudo tee {n}", "timeout {k} cat", "nice -n {k} wc -l"]
ENDS = st.sampled_from(["{} | tail", "{} || true", "{}; echo {k}"])


@given(find=FINDS, end=ENDS, path=files, name=names, k=numbers)
def test_a_test_file_that_is_piped_on_counts_only_when_something_runs_it(find, end, path, name, k):
    # rule: R-read-1
    def hidden(piped):
        command = f"{find} | {piped}".format(f=path, n=name, k=k)
        return hides_a_result(end.format(command, k=k))
    for starter in STARTERS:
        for run in RUNS:
            assert hidden(run.replace("{s}", starter))
    for take in TAKES:
        assert hidden(take)
        for wrap in WRAPS:
            assert hidden(f"{wrap} {take}")
    for show in SHOWS:
        assert not hidden(show)
