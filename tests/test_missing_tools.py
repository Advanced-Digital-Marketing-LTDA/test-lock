"""A job whose config lists a tool that is not installed fails, and its record names that tool."""
import json
import os
from pathlib import Path

from hypothesis import given
from hypothesis import strategies as st
from repos import CONFIG, IN_A_REPO, locked_repo
from strategies import names
from test_cli import call
from test_summary import committed, github_run
from testlock import evidence

absent = st.lists(names.map("absent-{}".format), max_size=3, unique=True)
present = st.lists(st.sampled_from(["git", "python3", "env"]), max_size=3, unique=True)


@IN_A_REPO
@given(name=names, gone=absent, here=present, setup=st.integers(0, 3), job=st.sampled_from(evidence.JOBS), data=st.data())
def test_a_missing_tool_fails_the_job_and_is_named_in_its_record(name, gone, here, setup, job, data):
    with locked_repo("python", name, 1000) as root:
        ran = f"{name}.ran"
        config = {**CONFIG, "setup_command": f"exit {setup}", "test_command": f"touch {ran}", "mutation_command": f"touch {ran}",
                  "tools": data.draw(st.permutations(gone + here))}
        base = committed(root, {".test-lock/config.json": json.dumps(config)})
        with github_run(root, base) as folder:
            code = call(root, "ci", job, "--base", base, "--evidence", folder)[0]
            report = json.loads(Path(folder, job, "report.json").read_text())
            trace = Path(folder, job, "trace.txt")
            told = trace.read_text() if trace.exists() else ""
        reached = os.path.exists(os.path.join(root, ran))
    fails = bool(setup or gone)
    assert (code != 0) == fails
    assert report["results"][0]["attempts"][-1]["status"] == ("failed" if fails else "passed")
    # Nothing is run with a tool missing, and a setup that fails keeps its own exit code.
    assert reached != fails
    assert not setup or code == setup
    assert {tool for tool, version in report["tools"].items() if version == evidence.MISSING} == set(gone)
    assert set(here) <= set(report["tools"])
    assert setup or all(tool in told for tool in gone)
