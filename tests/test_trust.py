"""R-trust-1 to R-trust-3: what a run has to show before its summary says PASS."""
import json
import os
from pathlib import Path

from hypothesis import given
from hypothesis import strategies as st
from reports import RUNNERS, junit, suite
from repos import CONFIG, IN_A_REPO, git, locked_repo, put
from strategies import LANGS, names, numbers
from test_cli import call
from test_summary import committed, github_run
from testlock import evidence, inventory

several = st.lists(names, min_size=2, max_size=4, unique=True)
runners = st.sampled_from(RUNNERS)
folders = names.map("{}zz".format)
LATER = {"started": "2099-01-01T00:00:00+00:00", "ended": "2099-01-01T00:00:00+00:00"}


def compared(files, rows, root="/r"):
    """({test id: its last status}, [problem kinds]) of a report held against these files."""
    found, problems = inventory.compare(inventory.listing(files, ()), inventory.cases(junit(rows)), root)
    return {row["test"]: row["statuses"][-1] for row in found}, [p["kind"] for p in problems]


@given(runners, folders, several, st.data())
def test_each_listed_test_is_matched_to_its_own_row_of_the_report(runner, folder, tests, data):
    # rule: R-trust-1
    files, expected = suite(runner, folder, tests)
    wanted = [test for test, _ in expected]
    assert set(inventory.listing(files, ()).tests) == set(wanted)
    rows = [(attributes, data.draw(st.sampled_from(["passed", "failed", "error", "skipped"]))) for _, attributes in expected]
    mixed = data.draw(st.permutations(rows))
    assert compared(files, mixed) == (dict(zip(wanted, (status for _, status in rows))), [])
    # Taking one row away takes away exactly its own test.
    at = data.draw(st.integers(0, len(rows) - 1))
    assert set(compared(files, rows[:at] + rows[at + 1:])[0]) == set(wanted) - {wanted[at]}


@given(folders, several, st.data())
def test_a_test_with_several_rows_passes_only_when_all_of_them_do(folder, tests, data):
    # rule: R-trust-1
    files, expected = suite("pytest", folder, tests)
    test, attributes = expected[0]
    statuses = data.draw(st.lists(st.sampled_from(["passed", "failed", "skipped"]), min_size=1, max_size=5))
    rows = [({**attributes, "name": f"{attributes['name']}{n}"}, status) for n, status in enumerate(statuses)]
    assert (compared(files, rows)[0][test] == "passed") == (set(statuses) == {"passed"})


@given(runners, folders, names, several)
def test_the_same_test_name_in_two_files_needs_both_rows(runner, folder, other, tests):
    # rule: R-trust-1
    files, expected = suite(runner, folder, tests)
    more, twins = suite(runner, f"{other}yy", tests)
    rows = [(attributes, "passed") for _, attributes in expected]
    assert set(compared({**files, **more}, rows)[0]) == {test for test, _ in expected}
    every = rows + [(attributes, "passed") for _, attributes in twins]
    assert set(compared({**files, **more}, every)[0]) == {test for test, _ in expected + twins}


@given(folders, st.sampled_from([
    "{}_spec.rb", "{}Test.java", "{}_test.cc", "test_{}.sh", "{}Tests.cs", "{}_test.exs", "{}.test.php"]), names)
def test_a_test_that_cannot_be_named_is_reported(folder, pattern, name):
    # rule: R-trust-1
    path = f"{folder}/{pattern.format(name)}"
    assert inventory.listing({path: "x\n"}, ()).unread == [path]
    for text in (f"it({name}, () => {{ expect(run()).toBe(1); }});\n", f"it('{name}' + run(), () => {{}});\n"):
        assert len(inventory.listing({f"{folder}/{name}.test.ts": text}, ()).unread) == 1
    assert len(inventory.listing({f"{folder}/test_{name}.py": f"def test_{name}(:\n"}, ()).unread) == 1


def breaks(caught, survived):
    """What a mutation command leaves. The goal it sets itself has to count for nothing."""
    rows = [{"id": f"b{n}", "outcome": "caught" if n < caught else "survived", **LATER} for n in range(caught + survived)]
    return {"breaks": {"ids": [r["id"] for r in rows], "min_score": 0.0, "may_be_empty": True}, "faults": {"results": rows}}


CODE = {"app.py": "def run():\n    return 2\n"}
# What differs from an honest run, the verdict that gives, and the kinds of problem it names.
SITUATIONS = {
    "honest": ({}, "PASS", set()),
    "one row missing": ({"rows": lambda rows: rows[1:]}, "INCOMPLETE", {"missing test"}),
    "one test skipped": ({"rows": lambda rows: [(rows[0][0], "skipped"), *rows[1:]]}, "FAIL", {"skipped"}),
    "one test failed": ({"rows": lambda rows: [(rows[0][0], "failed"), *rows[1:]]}, "FAIL", {"failed"}),
    "one row twice": ({"rows": lambda rows: rows + rows[-1:]}, "INCOMPLETE", {"repeated test"}),
    "no report": ({"config": {"test_command": "true"}}, "INCOMPLETE", {"no test report"}),
    "a report from before the tests": ({"config": {"test_command": "true"}, "setup": "cp ../report.xml out/r.xml"},
                                       "INCOMPLETE", {"no test report"}),
    "a broken report": ({"config": {"test_command": "echo '<testsuite>' > out/r.xml"}}, "INCOMPLETE", {"unreadable test report"}),
    "no report asked for": ({"config": {"junit": None}}, "INCOMPLETE", {"not set"}),
    "a test nobody can list": ({"files": {"ruby_spec.rb": "it 'x'\n"}}, "INCOMPLETE", {"unlisted test"}),
    "code changed, breaks caught": ({"change": CODE, "breaks": breaks(9, 1)}, "PASS", set()),
    "code changed, too few caught": ({"change": CODE, "breaks": breaks(1, 1)}, "FAIL", {"mutation score"}),
    "code changed, no breaks": ({"change": CODE}, "INCOMPLETE", {"nothing planned"}),
    "code changed, breaks left empty": ({"change": CODE, "breaks": breaks(0, 0)}, "INCOMPLETE", {"nothing planned"}),
    "code changed, no goal": ({"change": CODE, "breaks": breaks(9, 0), "config": {"min_score": None}}, "INCOMPLETE", {"not set"}),
    "notes changed": ({"change": {"NOTES.md": "y\n"}, "config": {"min_score": None}}, "PASS", set()),
    "lockfile changed by the commit": ({"change": {"Cargo.lock": "y\n"}}, "PASS", set()),
    "lockfile changed by setup": ({"setup": "echo x >> Cargo.lock"}, "INCOMPLETE", {"mismatched digests"}),
    "built file changed": ({"during": "echo x >> dist/app"}, "INCOMPLETE", {"changed built file"}),
    "built file removed": ({"during": "rm dist/app"}, "INCOMPLETE", {"changed built file"}),
    "built file added": ({"during": "echo x > dist/more$PPID"}, "INCOMPLETE", {"changed built file"}),
    "built file never made": ({"config": {"artifacts": ["dist/*", "gone/*"]}}, "INCOMPLETE", {"missing built file"}),
}


@IN_A_REPO
@given(runners, folders, several, st.sampled_from(sorted(SITUATIONS)))
def test_a_run_passes_only_when_its_evidence_is_whole(runner, folder, tests, situation):
    # rule: R-trust-1
    # rule: R-trust-2
    # rule: R-trust-3
    parts, verdict, kinds = SITUATIONS[situation]
    files, expected = suite(runner, folder, tests)
    rows = [(attributes, "passed") for _, attributes in expected]
    with locked_repo("python", folder, 1000) as root:
        git(root, "rm", "-qr", "tests", "src")
        put(root, "../report.xml", junit(parts.get("rows", list)(rows)))
        for name, data in parts.get("breaks", {}).items():
            put(root, f"../{name}.json", json.dumps(data))
        config = {**CONFIG, "junit": ["out/*.xml"], "min_score": 0.8, "artifacts": ["dist/*"],
                  "setup_command": f"mkdir -p dist out; echo {folder} > dist/app; {parts.get('setup', 'true')}",
                  "test_command": f"{parts.get('during', 'true')}; cp ../report.xml out/r.xml",
                  "mutation_command": 'cp ../breaks.json ../faults.json "$TEST_LOCK_EVIDENCE"' if "breaks" in parts else "true",
                  **parts.get("config", {})}
        base = committed(root, {
            **files, "app.py": "def run():\n    return 1\n", "NOTES.md": "x\n", "Cargo.lock": "x\n", ".gitignore": "dist\nout\n",
            ".test-lock/config.json": json.dumps({k: v for k, v in config.items() if v is not None}), **parts.get("files", {})})
        if "change" in parts:
            committed(root, parts["change"])
        with github_run(root, base) as folder_of_evidence:
            for job in evidence.JOBS:
                # Each job runs on a machine of its own, and their records are brought together afterwards.
                own = f"{folder_of_evidence}-{job}"
                assert call(root, "ci", job, "--base", base, "--evidence", own)[0] == 0
                os.renames(os.path.join(own, job), os.path.join(folder_of_evidence, job))
                git(root, "reset", "-q", "--hard", "HEAD")
            code = call(root, "summary", "--evidence", folder_of_evidence)[0]
            summary = json.loads(Path(folder_of_evidence, "summary.json").read_text())
    assert summary["verdict"] == verdict
    assert {p["kind"] for p in summary["problems"]} == kinds
    assert (code == 0) == (verdict == "PASS")


@IN_A_REPO
@given(st.sampled_from(LANGS), names, numbers, st.floats(0.01, 1), st.sampled_from(["0", "1.01", "-1", "nan", "x"]))
def test_setup_keeps_the_report_and_goal_it_is_given_and_refuses_an_impossible_goal(lang, name, bound, goal, wrong):
    # rule: R-trust-2
    with locked_repo(lang, name, bound) as root:
        install = ["install", root, "--base", "main", "--test", "sh t.sh", "--mutation", "sh m.sh", "--owner", name,
                   "--pin", "0" * 40, "--junit", f"{name}/*.xml", "--min-score"]
        assert call(root, *install, str(goal))[0] == 0
        written = Path(root, ".test-lock/config.json").read_text()
        config = json.loads(written)
        assert config["junit"] == [f"{name}/*.xml"] and config["min_score"] == goal
        try:
            code = call(root, *install, wrong)[0]
        except SystemExit as stopped:
            code = stopped.code
        assert code != 0
        assert Path(root, ".test-lock/config.json").read_text() == written
