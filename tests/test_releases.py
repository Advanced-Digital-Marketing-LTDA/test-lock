"""R-release-1: a repository that follows releases is judged by the newest one, in every job of the lock."""
import os
import re
import subprocess
from pathlib import Path

from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO, locked_repo, put
from strategies import LANGS, names, numbers
from test_cli import call

tags = st.from_regex(r"v[0-9]{1,3}(\.[0-9]{1,3}){0,2}", fullmatch=True)
commits = st.from_regex(r"[0-9a-f]{40}", fullmatch=True)
LOCK = "Advanced-Digital-Marketing-LTDA/test-lock"
# GitHub's answer to `gh api`. Without a release it prints the error where the answer would be, and fails.
GH = f"""#!/bin/sh
[ -n "$GH_TOKEN" ] && [ "$1 $2" = "api repos/{LOCK}/releases/latest" ] || exit 4
[ -s "$LATEST" ] && exec cat "$LATEST"
echo '{{"message":"Not Found"}}'
exit 1
"""


def install(root, name, pin, extras):
    more = {"cases": ["--cases", f"{name}/{name}@{'0' * 40}", "--cases-command", "true"], "watch": ["--watch", f"{name}.yml=36"]}
    assert call(root, "install", root, "--base", "main", "--test", "sh t.sh", "--mutation", "sh m.sh", "--owner", name,
                "--pin", pin, *(word for extra in extras for word in more[extra]))[0] == 0


def jobs(root):
    """The steps of each job in the installed workflows, as text."""
    for path in Path(root, ".github/workflows").glob("test-lock*.yml"):
        for job in re.split(r"(?m)^  [\w-]+:\n", path.read_text().split("\njobs:\n")[1])[1:]:
            yield job.split("\n      - ")[1:]


def version(steps, box):
    """The version of test-lock that a job checks out, or None when the job fails first. Runs the steps before it."""
    outputs = {}
    for step in steps:
        if f"repository: {LOCK}\n" in step:
            ref = re.search(r"(?m)^ +ref: (.*)$", step)[1]
            return re.sub(r"\$\{\{ steps\.(\w+)\.outputs\.(\w+) \}\}", lambda m: outputs.get(m.groups(), ""), ref)
        if script := re.search(r"(?ms)^        run: \|\n(.*)", step):
            written = os.path.join(box, "written")
            put(box, "written", "")
            env = dict(re.findall(r"(?m)^          (\w+): (.*)$", step.split("        run:")[0]))
            done = subprocess.run(["bash", "-e", "-c", script[1]], capture_output=True, env={
                **env, "PATH": f"{box}/bin:{os.environ['PATH']}", "LATEST": f"{box}/latest", "GITHUB_OUTPUT": written})
            if done.returncode:
                return None
            own = re.search(r"(?m)^ *id: (\w+)$", step)[1]
            outputs |= {(own, key): value for key, value in re.findall(r"(?m)^(\w+)=(.*)$", Path(written).read_text())}
    raise AssertionError("this job never checks out test-lock")


def versions(root, latest):
    """What every job runs while this is the newest release. None stands for no release."""
    box = os.path.join(root, "..", "github")
    put(box, "latest", f"{latest}\n" if latest else "")
    put(box, "bin/gh", GH)
    os.chmod(os.path.join(box, "bin/gh"), 0o700)
    return {version(steps, box) for steps in jobs(root)}


@IN_A_REPO
@given(lang=st.sampled_from(LANGS), name=names, bound=numbers, extras=st.sets(st.sampled_from(["cases", "watch"])),
       releases=st.lists(tags | st.none(), min_size=1, max_size=3))
def test_every_job_runs_the_newest_release_and_fails_without_one(lang, name, bound, extras, releases):
    # rule: R-release-1
    with locked_repo(lang, name, bound) as root:
        install(root, name, "releases", extras)
        # Publishing a release is enough. Nothing in the repository changes in between.
        for latest in releases:
            assert versions(root, latest) == {latest and f"refs/tags/{latest}"}


@IN_A_REPO
@given(lang=st.sampled_from(LANGS), name=names, bound=numbers, extras=st.sets(st.sampled_from(["cases", "watch"])),
       pin=commits, releases=st.lists(tags | st.none(), min_size=1, max_size=3))
def test_a_repository_fixed_to_a_commit_stays_on_it_whatever_is_released(lang, name, bound, extras, pin, releases):
    # rule: R-release-1
    with locked_repo(lang, name, bound) as root:
        install(root, name, pin, extras)
        assert {v for latest in releases for v in versions(root, latest)} == {pin}
