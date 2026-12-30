"""R-read-1, checked for every form of hiding or writing in every example."""
from hypothesis import given
from hypothesis import strategies as st
from strategies import names
from test_reads import HIDDEN, READ, RUNS_SOMETHING, WRITE, joints, places, reads, runs
from testlock.command import check_command, reads_only, writes

MORE_READS = ("grep '' {p}", "git log --until=now {p}", "(cat {p})", "cat {p} & ls", "gh api --jq=.a.b=1 {p}", "grep 'a # b' \"{p}\"")
MORE_HIDDEN = ("({r}) || true", "{r} |& cat", "cat x; {r} | head")
MORE_WRITES = ("(cat x)> {t}", "cat x &> {t}", "cat x >(tee {t})", "cat x # note\nrm {t}", "cat x#y; rm {t}",
               "cat \\# x; rm {t}", "cat <<E # it's\nx\nE\nrm {t}", "cat x & rm {t}", "rm '{t}'", "rm \"{t}\"",
               "cat <<E | tee {t}\nx\nE", "cat <<E > {t} # y\nx\nE")
MORE_RUNS = ("git push", "git", "gh pr list", "gh api x --field=a={n}", "cat x 2>&1 > {n}")


@st.composite
def around(draw):
    """What builds one line of read commands with the given command somewhere among them."""
    parts = draw(st.lists(reads, max_size=4))
    at = draw(st.integers(0, len(parts)))
    before = "".join(part + draw(joints) for part in parts[:at])
    after = "".join(draw(joints) + part for part in parts[at:])
    return lambda command: before + command + after


@given(around(), places)
def test_every_form_of_reading_is_open(place, path):
    # rule: R-read-1
    for shape in READ + MORE_READS:
        command = place(shape.format(p=path))
        assert reads_only(command)
        assert check_command(command) == []


@given(around(), runs)
def test_every_way_to_hide_a_test_result_is_refused(place, run):
    # rule: R-read-1
    for shape in HIDDEN + MORE_HIDDEN:
        command = place(shape.format(r=run))
        assert not reads_only(command)
        assert 13 in {v.rule for v in check_command(command)}


@given(around(), names)
def test_nothing_that_can_write_or_run_a_program_counts_as_reading(place, name):
    # rule: R-read-1
    for shape in WRITE + MORE_WRITES + RUNS_SOMETHING + MORE_RUNS:
        assert not reads_only(place(shape.format(t=name, n=name)))


@given(names, names)
def test_every_write_is_seen_however_a_read_hides_it(folder, name):
    # rule: R-read-1
    for shape in WRITE + MORE_WRITES:
        assert f"/r/{folder}/{name}" in writes(shape.format(t=f"{folder}/{name}"), "/r")
