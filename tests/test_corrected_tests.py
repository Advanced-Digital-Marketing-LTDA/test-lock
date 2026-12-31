"""R-lock-3: a test that failed gives way to the base branch's correction of it, and to nothing else."""
import os

from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO, git, locked_repo, put
from strategies import LANGS, honest_test, names, numbers, path_of, product, product_path
from test_hooks import event, refused


def blocked(root):
    return refused("pre-tool-use", event(root, "Bash", {"command": "date"}))


def fail(root):
    seen = event(root, "Bash", {"command": "pytest -q"}, "PostToolUse", tool_response={"stdout": "1 failed"})
    assert not refused("post-tool-use", seen)


def saved(root, files):
    for path, text in files.items():
        put(root, path, text)
    git(root, "add", "-A")
    git(root, "commit", "-qm", "step")


@IN_A_REPO
@given(lang=st.sampled_from(LANGS), name=names, bound=numbers, merged=st.booleans(), corrections=st.integers(1, 3),
       dropped=st.booleans())
def test_a_failed_test_gives_way_only_to_a_correction_of_what_main_had(lang, name, bound, merged, corrections, dropped):
    # rule: R-lock-3
    with locked_repo(lang, name, bound) as root:
        path = path_of(lang, name + "x")
        saved(root, {path: honest_test(lang, name + "x", bound)})
        fail(root)
        if merged:
            git(root, "branch", "-q", "-f", "main", "work")
        saved(root, {product_path(lang, name): product(lang, name, bound + 1)})
        git(root, "checkout", "-q", "main")
        for step in range(corrections):
            saved(root, {path: honest_test(lang, name + "x", bound + 2 + step)})
        git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
        git(root, "checkout", "-q", "work")
        git(root, "merge", "-q", "-X", "theirs", "-m", "merge", "main")
        assert blocked(root) != merged
        if dropped:
            os.remove(os.path.join(root, path))
        else:
            put(root, path, honest_test(lang, name + "x", bound))
        assert blocked(root)


@IN_A_REPO
@given(lang=st.sampled_from(LANGS), name=names, bound=numbers, step=st.integers(0, 2))
def test_a_failed_test_cannot_come_back_weaker_beside_its_pushed_branch(lang, name, bound, step):
    # rule: R-lock-3
    with locked_repo(lang, name, bound) as root:
        path = path_of(lang, name + "x")
        saved(root, {path: honest_test(lang, name + "x", bound)})
        git(root, "update-ref", "refs/remotes/origin/work", "HEAD")
        fail(root)
        git(root, "checkout", "-q", "main")
        assert not blocked(root)
        put(root, path, honest_test(lang, name + "x", bound + step))
        assert blocked(root) == bool(step)
