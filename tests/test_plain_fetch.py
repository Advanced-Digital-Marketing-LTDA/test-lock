"""A clone whose copy of the base branch is old can be brought up to date, and by nothing but a plain fetch from origin."""
import os

from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO, git, locked_repo
from strategies import LANGS, names, numbers, path_of, product_path
from test_hooks import event, refused

langs = st.sampled_from(LANGS)
gaps = st.sampled_from([" ", "  ", "\t"])
PLAIN = ["git fetch", "git fetch origin", "git fetch origin main", "git fetch origin {n}/{n}-1.x", " git fetch origin {n} "]
# A fetch that can move the base, take it from elsewhere, start a program or change settings, or that is not alone.
OTHER = ["git fetch origin {n}:refs/remotes/origin/main", "git fetch origin +{n}", "git fetch origin main {n}", "git fetch {n}",
         "git fetch ../{n}", "git fetch https://{n}.com/a main", "git fetch --upload-pack={n} origin", "git fetch origin --upload-pack={n}",
         "git fetch origin main --force", "git fetch --all", "git fetch origin -f", "git -c remote.origin.url={n} fetch origin main",
         "git -C {n} fetch", "GIT_SSH_COMMAND={n} git fetch", "git fetch && make {n}", "git fetch; make {n}", "git fetch\norigin {n}",
         "git fetch origin | {n}", "git fetch origin $({n})", "git fetch origin > {n}", "git fetch origin main & {n}", "git {n}"]


def asks(root, command):
    return refused("pre-tool-use", event(root, "Bash", {"command": command}))


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, gap=gaps)
def test_a_plain_fetch_is_open_while_old_work_is_refused_and_any_other_fetch_is_not(lang, name, bound, gap):
    with locked_repo(lang, name, bound) as root:
        os.remove(os.path.join(root, path_of(lang, name)))
        for shape in PLAIN:
            assert not asks(root, shape.format(n=name).replace(" ", gap))
        for shape in OTHER:
            assert asks(root, shape.format(n=name))


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, which=st.sampled_from(PLAIN[:3]))
def test_a_fetch_ends_the_refusals_for_merged_work_and_for_no_other(lang, name, bound, which):
    with locked_repo(lang, name, bound) as root:
        old = git(root, "rev-parse", "HEAD").strip()
        git(root, "rm", "-q", path_of(lang, name))
        git(root, "commit", "-qm", "merged")
        far = os.path.join(os.path.dirname(root), "far")
        git(root, "clone", "-q", "--bare", root, far)
        git(far, "update-ref", "refs/heads/main", "work")
        git(root, "config", "remote.origin.url", far)
        git(root, "config", "remote.origin.fetch", "+refs/heads/*:refs/remotes/origin/*")
        git(root, "update-ref", "refs/remotes/origin/main", old)
        work = f"echo {bound} > {product_path(lang, name)}"
        assert asks(root, work)
        assert not asks(root, which)
        git(root, *which.split()[1:])
        assert not asks(root, work)
        git(root, "rm", "-rq", ".test-lock/rules")
        assert asks(root, work)
        assert not asks(root, which)
