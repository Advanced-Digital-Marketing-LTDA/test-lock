"""R-suite: every job leaves a record, the run gets one summary, and a missing or failing run raises one alert."""
import contextlib
import hashlib
import json
import os
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from hypothesis import given
from hypothesis import strategies as st
from repos import CONFIG, IN_A_REPO, git, locked_repo, put
from strategies import LANGS, names, numbers
from test_cli import call
from testlock import evidence, watch

langs = st.sampled_from(LANGS)
tokens = st.text("ABCDEFGHJKLMNPQRSTUVWXYZ23456789", min_size=20, max_size=30).map("ghp_{}".format)


@contextlib.contextmanager
def github_run(root, base):
    """What a GitHub runner sets for a pull request job."""
    with tempfile.TemporaryDirectory() as box:
        head = git(root, "rev-parse", "HEAD").strip()
        updated = (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat()
        event = os.path.join(box, "event.json")
        Path(event).write_text(json.dumps(
            {"pull_request": {"base": {"sha": base}, "head": {"sha": head}, "updated_at": updated}}))
        values = {"GITHUB_EVENT_PATH": event, "GITHUB_REPOSITORY": "o/r", "GITHUB_SHA": head,
                  "GITHUB_STEP_SUMMARY": os.path.join(box, "summary.md")}
        before = {key: os.environ.get(key) for key in values}
        os.environ.update(values)
        try:
            yield os.path.join(box, "evidence")
        finally:
            for key, value in before.items():
                if value is None:
                    del os.environ[key]
                else:
                    os.environ[key] = value


def committed(root, files):
    for path, text in files.items():
        put(root, path, text)
    git(root, "add", "-A")
    git(root, "commit", "-qm", "setup")
    return git(root, "rev-parse", "HEAD").strip()


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, token=tokens, fails=st.booleans(), lock=st.text("abc", max_size=20),
       job=st.sampled_from(evidence.JOBS))
def test_a_job_records_its_verdict_and_files_whether_it_passes_or_not(lang, name, bound, token, fails, lock, job):
    # rule: R-suite-1
    with locked_repo(lang, name, bound) as root:
        command = (f'echo {token}; mkdir -p "$TEST_LOCK_EVIDENCE/../other" && echo x > "$TEST_LOCK_EVIDENCE/../other/report.json"; '
                   f"exit {int(fails)}")
        config = {**CONFIG, "test_command": command, "mutation_command": command}
        base = committed(root, {".test-lock/config.json": json.dumps(config), "Cargo.lock": lock})
        with github_run(root, base) as folder:
            code = call(root, "ci", job, "--base", base, "--evidence", folder)[0]
            assert (code != 0) == fails
            report = json.loads(Path(folder, job, "report.json").read_text())
            assert report["job"] == job and report["tools"]["git"]
            assert report["results"][0]["attempts"][-1]["status"] == ("failed" if fails else "passed")
            assert report["files"]["Cargo.lock"] == hashlib.sha256(lock.encode()).hexdigest()
            assert os.listdir(folder) == [job]
            trace = Path(folder, job, "trace.txt")
            assert trace.exists() == fails
            assert not fails or token not in trace.read_text()


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers,
       outcomes=st.fixed_dictionaries({job: st.sampled_from(["passed", "failed", "held back"]) for job in evidence.JOBS}))
def test_the_summary_passes_only_when_every_job_reported_a_pass(lang, name, bound, outcomes):
    # rule: R-suite-2
    with locked_repo(lang, name, bound) as root:
        base = git(root, "rev-parse", "HEAD").strip()
        with github_run(root, base) as folder:
            run_identity = evidence.identity(root)
            for job, outcome in outcomes.items():
                if outcome != "held back":
                    with tempfile.TemporaryDirectory() as own:
                        evidence.record(own, root, job, run_identity, CONFIG, evidence.environment(root, CONFIG),
                                        evidence.now(), int(outcome == "failed"), "")
                        os.renames(os.path.join(own, job), os.path.join(folder, job))
            code = call(root, "summary", "--evidence", folder)[0]
            verdict = json.loads(Path(folder, "summary.json").read_text())["verdict"]
            wanted = ("INCOMPLETE" if "held back" in outcomes.values()
                      else "FAIL" if "failed" in outcomes.values() else "PASS")
            assert verdict == wanted and code == int(wanted != "PASS")
            assert wanted in Path(os.environ["GITHUB_STEP_SUMMARY"]).read_text()


class Hub:
    """The parts of GitHub the watch uses."""

    def __init__(self, runs, moment):
        self.runs, self.moment, self.issues = runs, moment, []

    def __call__(self, method, path, body=None):
        if method == "POST":
            issue = {**body, "number": len(self.issues) + 1, "state": "open", "created_at": self.moment.isoformat()}
            self.issues.append(issue)
            return issue
        if method == "PATCH":
            self.issues[int(path.rsplit("/", 1)[1]) - 1].update(body)
            return None
        if "/issues?" in path:
            return [i for i in self.issues if i["state"] == "open"]
        if "/jobs?" in path:
            found = int(path.split("/runs/")[1].split("/")[0])
            return {"jobs": [{"name": "job", "conclusion": r["conclusion"], "html_url": "u"}
                             for runs in self.runs.values() for r in runs if r["id"] == found]}
        workflow = path.split("/workflows/")[1].split("/")[0]
        return {"workflow_runs": self.runs.get(workflow, [])}

    def open(self):
        return sorted(i["title"] for i in self.issues if i["state"] == "open")


START = datetime(2030, 1, 1, tzinfo=timezone.utc)
conclusions = st.sampled_from(["success", "failure", "timed_out"])


def a_run(number, age, conclusion, moment=START):
    return {"id": number, "conclusion": conclusion, "updated_at": (moment - timedelta(hours=age)).isoformat()}


def look(hub, limits, moment):
    hub.moment = moment
    watch.watch(hub, "o/r", "main", limits, moment)


@given(hours=st.integers(1, 200), ages=st.lists(st.integers(0, 400), max_size=5), conclusion=conclusions,
       repeats=st.integers(1, 4))
def test_a_silent_or_failing_workflow_raises_one_issue_each_however_often_it_is_seen(hours, ages, conclusion, repeats):
    # rule: R-suite-3
    runs = [a_run(n, age, conclusion) for n, age in enumerate(sorted(ages))]
    hub = Hub({"w.yml": runs}, START)
    for _ in range(repeats):
        look(hub, {"w.yml": hours}, START)
    silent = not ages or min(ages) > hours
    failing = bool(ages) and conclusion != "success"
    assert len(hub.open()) == silent + failing
    assert sum("has not run" in title for title in hub.open()) == silent


@given(hours=st.integers(2, 200), later=st.integers(1, 100), first=st.sampled_from(["failure", "timed_out"]),
       second=conclusions, newer=st.booleans())
def test_only_a_newer_pass_closes_a_failure(hours, later, first, second, newer):
    # rule: R-suite-4
    hub = Hub({"w.yml": [a_run(1, 1, first)]}, START)
    look(hub, {"w.yml": hours}, START)
    assert len(hub.open()) == 1
    moment = START + timedelta(hours=later)
    # The second run finishes after the issue was opened, or it is an old pass that shows up late.
    finished = moment if newer else START - timedelta(minutes=30)
    hub.runs["w.yml"] = [a_run(2, 0, second, finished)]
    look(hub, {"w.yml": hours + later + 1}, moment)
    assert (not hub.open()) == (newer and second == "success")


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, hours=st.integers(1, 500), pin=st.text("0123456789abcdef", min_size=40, max_size=40))
def test_setup_writes_the_daily_watch_only_when_asked(lang, name, bound, hours, pin):
    # rule: R-suite-5
    with locked_repo(lang, name, bound) as root:
        install = ["install", root, "--base", "main", "--test", "sh t.sh", "--mutation", "sh m.sh", "--owner", name,
                   "--pin", pin]
        written = Path(root, ".github/workflows/test-lock-watch.yml")
        assert call(root, *install)[0] == 0 and not written.exists()
        assert call(root, *install, "--watch", f"{name}.yml={hours}")[0] == 0
        assert pin in written.read_text()
        config = json.loads(Path(root, ".test-lock/config.json").read_text())
        assert config["watch"] == {f"{name}.yml": hours}
