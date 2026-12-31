"""R-trust-3: a lockfile that setup changed is noticed, whatever setup does to git."""
import json
from pathlib import Path

from hypothesis import given
from hypothesis import strategies as st
from repos import CONFIG, IN_A_REPO, locked_repo
from strategies import names
from test_cli import call
from test_summary import committed, github_run
from testlock import evidence

# Ways to hide a changed lockfile from git, or to change nothing at all.
HIDES = st.sampled_from(["true", "git add {}", "git add {0}; git -c user.name=s -c user.email=s@s commit -qm s",
                         "git rm -q -f --cached {}", "git update-index --assume-unchanged {}"])


@IN_A_REPO
@given(name=names, lock=st.sampled_from(sorted(evidence.LOCKFILES)), folder=st.sampled_from(["", "app/", "tests/app/"]),
       hide=HIDES, touched=st.booleans(), job=st.sampled_from(evidence.JOBS))
def test_setup_cannot_hide_a_lockfile_it_changed(name, lock, folder, hide, touched, job):
    # rule: R-trust-3
    path = folder + lock
    setup = f"echo {name} >> {path}; {hide.format(path)}" if touched else "true"
    with locked_repo("python", name, 1000) as root:
        base = committed(root, {path: "x\n", ".test-lock/config.json": json.dumps(
            {**CONFIG, "setup_command": setup, "test_command": "true", "mutation_command": "true"})})
        committed(root, {path: "y\n"})
        with github_run(root, base) as place:
            assert call(root, "ci", job, "--base", base, "--evidence", place)[0] == 0
            record = json.loads(Path(place, job, "report.json").read_text())
    assert (record["committed"] == record["digests"]) == (not touched)
    assert path in record["committed"]
