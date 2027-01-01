"""R-lock-4 and R-lock-7: a clone keeps the pre-push hook on every branch, and it lets go only of work that never had the lock."""
import contextlib
import os
import subprocess
import tempfile

from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO, git, put
from strategies import names
from testlock.guard import install_pre_push

LOCK = ".test-lock/run.py"


def commit(root, path, text):
    put(root, path, text)
    git(root, "add", "-A")
    git(root, "commit", "-qm", path)


def push(root, *what):
    return subprocess.run(["git", "-C", root, "push", "-q", "origin", *what], capture_output=True, text=True).returncode == 0


@contextlib.contextmanager
def clone(name):
    """A clone with the hook. `plain` never had the lock. `main` has one whose check answers with its exit code."""
    with tempfile.TemporaryDirectory() as box:
        root = os.path.join(box, "repo")
        git(box, "init", "-q", "--bare", "far")
        git(box, "init", "-q", "-b", "plain", root)
        git(root, "remote", "add", "origin", os.path.join(box, "far"))
        commit(root, name, name)
        git(root, "checkout", "-qb", "main")
        commit(root, LOCK, "raise SystemExit(0)\n")
        install_pre_push(root)
        yield root


def delete(root, how):
    """Take the lock out of the checked-out tree."""
    if how == "uncommitted":
        os.remove(os.path.join(root, LOCK))
    elif how != "merged":
        git(root, "rm", "-rq", ".test-lock")
        git(root, "commit", "-qm", "delete")
        if how == "hidden":
            # git now shows this commit without the ones before it, but still pushes them.
            git(root, "replace", "--graft", "HEAD")
    else:
        # A merge that keeps nothing of the locked side.
        git(root, "checkout", "-q", "plain")
        git(root, "merge", "-q", "-s", "ours", "-m", "merge", "main")


@IN_A_REPO
@given(name=names, more=st.integers(0, 3), cancelled=st.booleans())
def test_work_that_never_had_the_lock_can_be_pushed_and_deleted(name, more, cancelled):
    # rule: R-lock-4
    with clone(name) as root:
        git(root, "checkout", "-q", "plain")
        if cancelled:
            git(root, "branch", "-qD", "main")
        for i in range(more):
            commit(root, f"{name}{i}", name)
        assert push(root, "plain")
        assert push(root, "--delete", "plain")


@IN_A_REPO
@given(name=names, more=st.integers(0, 3), how=st.sampled_from(["uncommitted", "committed", "hidden", "merged"]), inside=st.booleans())
def test_deleting_the_lock_never_opens_a_push(name, more, how, inside):
    # rule: R-lock-7
    with clone(name) as root:
        assert push(root, "main")
        delete(root, how)
        for i in range(more):
            put(root, f"{name}{i}", name)
            git(root, "add", f"{name}{i}")
            git(root, "commit", "-qm", "more")
        folder = os.path.join(root, name + "s") if inside else root
        os.makedirs(folder, exist_ok=True)
        assert not push(folder, "HEAD:refs/heads/new")
        assert not push(folder, "plain:refs/heads/other")


@IN_A_REPO
@given(name=names, first=st.booleans())
def test_a_locked_commit_is_not_pushed_from_a_tree_without_the_lock(name, first):
    # rule: R-lock-7
    with clone(name) as root:
        git(root, "checkout", "-q", "plain")
        both = ["main", "plain"] if first else ["plain", "main"]
        assert not push(root, *both)
        assert not push(root, "main")


@IN_A_REPO
@given(name=names, tip=st.integers(1, 16 ** 40 - 1))
def test_a_push_that_git_cannot_look_into_is_refused(name, tip):
    # rule: R-lock-7
    with clone(name) as root:
        git(root, "checkout", "-q", "plain")
        head = git(root, "rev-parse", "HEAD").strip()
        for sha, refused in ((head, False), (f"{tip:040x}", True)):
            done = subprocess.run([".git/hooks/pre-push"], cwd=root, input=f"refs/heads/a {sha} refs/heads/a {'0' * 40}\n",
                                  capture_output=True, text=True)
            assert (done.returncode != 0) == refused


@IN_A_REPO
@given(name=names, code=st.integers(0, 3))
def test_a_tree_with_the_lock_is_pushed_only_when_its_check_passes(name, code):
    # rule: R-lock-4
    with clone(name) as root:
        commit(root, LOCK, f"# {name}\nraise SystemExit({code})\n")
        assert push(root, "main") == (code == 0)


@IN_A_REPO
@given(name=names, own=st.booleans(), times=st.integers(1, 3))
def test_an_older_hook_of_ours_is_replaced_and_any_other_still_runs(name, own, times):
    # rule: R-lock-4
    with clone(name) as root:
        git(root, "checkout", "-q", "plain")
        hook, ran = os.path.join(root, ".git/hooks/pre-push"), os.path.join(root, ".git", name)
        put(root, ".git/hooks/pre-push", f"#!/bin/sh\n# {'test-lock' if own else name}\necho x >> '{ran}'\nexit {int(own)}\n")
        os.chmod(hook, 0o755)
        for _ in range(times):
            install_pre_push(root)
        assert push(root, "plain")
        assert os.path.exists(ran) != own
