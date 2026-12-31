"""R-lock-3 and R-read-1: a test left on another branch is not lost, and one that is lost is noticed."""
import os

from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO, git, locked_repo, put
from strategies import LANGS, honest_test, names, numbers, path_of
from test_hooks import event, refused

langs = st.sampled_from(LANGS)
AWAY = st.sampled_from([("--detach", "origin/main"), ("main",), ("-b", "fresh", "origin/main")])


def blocked(root):
    return refused("pre-tool-use", event(root, "Bash", {"command": "date"}))


def commit(root, path, text):
    if text is None:
        os.remove(os.path.join(root, path))
    else:
        put(root, path, text)
    git(root, "add", "-A")
    git(root, "commit", "-qm", "work")


def push(root, branch):
    """Record HEAD as pushed to a branch, and follow that branch."""
    git(root, "update-ref", f"refs/remotes/origin/{branch}", "HEAD")
    git(root, "config", "remote.origin.url", root)
    git(root, "config", "remote.origin.fetch", "+refs/heads/*:refs/remotes/origin/*")
    git(root, "branch", "-q", f"--set-upstream-to=origin/{branch}")


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, away=AWAY, pushed=st.booleans(),
       then=st.sampled_from(["weaken it there", "drop it on its branch", "merge it away"]))
def test_a_failed_test_may_stay_behind_only_on_a_pushed_branch(lang, name, bound, away, pushed, then):
    # rule: R-lock-3
    with locked_repo(lang, name, bound) as root:
        path = path_of(lang, name + "x")
        commit(root, path, honest_test(lang, name + "x", bound))
        if pushed:
            push(root, "work")
        seen = event(root, "Bash", {"command": "pytest -q"}, "PostToolUse", tool_response={"stdout": "1 failed"})
        assert not refused("post-tool-use", seen)
        git(root, "checkout", "-q", *away)
        assert blocked(root) != pushed
        if then == "drop it on its branch":
            git(root, "checkout", "-q", "work")
            assert not blocked(root)
            commit(root, path, None)
        elif then == "merge it away":
            git(root, "merge", "-q", "-s", "ours", "-m", "merge", "work")
        else:
            commit(root, path, honest_test(lang, name + "x", bound + 1))
        assert blocked(root)


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, branch=st.sampled_from(["main", "work"]), gained=st.integers(1, 3),
       drops=st.booleans())
def test_a_clone_that_is_only_behind_has_lost_nothing(lang, name, bound, branch, gained, drops):
    # rule: R-read-1
    with locked_repo(lang, name, bound) as root:
        own = path_of(lang, name + "x")
        commit(root, own, honest_test(lang, name + "x", bound))
        start = git(root, "rev-parse", "HEAD").strip()
        for n in range(gained):
            newer = name + "y" * (n + 1)
            commit(root, path_of(lang, newer), honest_test(lang, newer, bound))
        push(root, branch)
        git(root, "reset", "-q", "--hard", start)
        assert not blocked(root)
        if drops:
            os.remove(os.path.join(root, own))
        assert blocked(root) == drops


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, branch=st.sampled_from(["main", "work"]), tested=st.booleans())
def test_work_may_go_on_without_a_newer_test_of_main_but_not_of_its_own_branch(lang, name, bound, branch, tested):
    # rule: R-lock-3
    with locked_repo(lang, name, bound) as root:
        start = git(root, "rev-parse", "HEAD").strip()
        commit(root, path_of(lang, name + "x"), honest_test(lang, name + "x", bound))
        push(root, branch)
        git(root, "reset", "-q", "--hard", start)
        assert not blocked(root)
        commit(root, f"notes/{name}.md", f"{name}\n")
        if tested:
            commit(root, path_of(lang, name + "y"), honest_test(lang, name + "y", bound))
        assert blocked(root) == (branch == "work")
