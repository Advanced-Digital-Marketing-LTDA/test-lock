"""R-lock-8: without a pin, the GitHub jobs judge with the latest release of the lock, and fail when they find none."""
import os
import subprocess
import sys
import tempfile
import textwrap

from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO, locked_repo, put
from strategies import LANGS, names, numbers
from test_install import lock

TOOL = "repository: Advanced-Digital-Marketing-LTDA/test-lock\n"
REF = "ref: refs/tags/${{ steps.release.outputs.tag }}"
tags = st.from_regex(r"v[0-9]{1,4}(\.[0-9]{1,3}){0,2}", fullmatch=True)
# GitHub is an outside service. This stands in for its command line, with the latest release in LATEST.
GITHUB = '''#!{python}
import os, sys
asked = ["api", "repos/Advanced-Digital-Marketing-LTDA/test-lock/releases/latest", "--jq", ".tag_name"]
if sys.argv[1:] != asked or "LATEST" not in os.environ:
    sys.exit(1)
print(os.environ["LATEST"])
'''


def jobs(text):
    """The text of each job of one workflow."""
    found = []
    for line in text.split("\njobs:\n", 1)[1].splitlines(keepends=True):
        if line.startswith("  ") and not line.startswith("   "):
            found.append("")
        found[-1] += line
    return found


def lookup(job):
    """The shell script of the step that finds the release, which comes before the checkout that uses it."""
    before = job[:job.index(TOOL)]
    step = before[before.index("- id: release\n"):]
    body = step.split("run: |\n", 1)[1].split("      - ", 1)[0]
    return textwrap.dedent(body)


def looked_up(script, latest):
    """(exit code, what the step hands to the checkout) when the latest release is this one, or there is none."""
    with tempfile.TemporaryDirectory() as box:
        put(box, "bin/gh", GITHUB.format(python=sys.executable))
        os.chmod(os.path.join(box, "bin/gh"), 0o755)
        output = os.path.join(box, "output")
        env = {"PATH": f"{box}/bin:{os.environ['PATH']}", "GITHUB_OUTPUT": output}
        if latest is not None:
            env["LATEST"] = latest
        # GitHub runs a step's script with "bash -e".
        done = subprocess.run(["bash", "-e", "-c", script], env=env, capture_output=True, text=True)
        written = open(output).read() if os.path.exists(output) else ""
        return done.returncode, written


@IN_A_REPO
@given(lang=st.sampled_from(LANGS), name=names, bound=numbers, owner=names, cases=st.booleans(), watch=st.booleans(),
       latest=tags, later=tags)
def test_without_a_pin_every_github_job_runs_the_latest_release(lang, name, bound, owner, cases, watch, latest, later):
    # rule: R-lock-8
    with locked_repo(lang, name, bound) as root:
        extra = ["--cases", f"{owner}/{name}@{'0' * 40}", "--cases-command", "sh c.sh"] if cases else []
        extra += ["--watch", "nightly.yml=36"] if watch else []
        done = lock(root, "install", root, "--base", "main", "--test", "sh t.sh", "--mutation", "sh m.sh",
                    "--owner", owner, *extra)
        assert done.returncode == 0, done.stderr
        folder = os.path.join(root, ".github/workflows")
        scripts = set()
        for file in os.listdir(folder):
            using = [job for job in jobs(open(os.path.join(folder, file)).read()) if TOOL in job]
            assert using
            for job in using:
                assert job.count(TOOL) == 1 and job.split(TOOL)[1].split("\n")[0].strip() == REF
                scripts.add(lookup(job))
        for script in scripts:
            for release in (latest, later):
                assert looked_up(script, release) == (0, f"tag={release}\n")
            for nothing in (None, ""):
                code, written = looked_up(script, nothing)
                assert code != 0 and written == ""
