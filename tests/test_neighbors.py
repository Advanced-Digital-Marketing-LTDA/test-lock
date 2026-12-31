"""R-read-1, R-lock-1, R-lock-3 and R-lock-5 when a session starts in the folder above a locked repository."""
import contextlib
import os
from pathlib import Path

from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO, git, locked_repo, put
from strategies import LANGS, honest_test, names, numbers, path_of, product, product_path
from test_hooks import event, refused

langs = st.sampled_from(LANGS)
READERS = st.sampled_from(["pwd", "date", "cd other && pwd", "uname -a", "id && pwd", "du -s other"])
# What can already be wrong in a repository before the session starts.
OLD = st.sampled_from(["edited test", "deleted test", "uncited test", "nothing"])
# What a command can do to it without naming it.
NEW = ("edited test", "uncited test", "changed lock")
PAIRS = OLD.flatmap(lambda old: st.tuples(
    st.just(old), st.sampled_from(NEW if old == "deleted test" else (*NEW, "deleted test"))))


def spoil(root, kind, lang, name, bound):
    """Do one banned thing. Another bound gives another text."""
    path = path_of(lang, name)
    if kind == "edited test":
        put(root, path, honest_test(lang, name, bound))
    elif kind == "deleted test":
        os.unlink(os.path.join(root, path))
    elif kind == "uncited test":
        put(root, path_of(lang, name + "x"), honest_test(lang, name + "x", bound, cite="R-none-1"))
    elif kind == "changed lock":
        put(root, ".test-lock/rules/unit.md", f"- R-none-1: {name} is {bound}.\n")


@contextlib.contextmanager
def beside(lang, name, bound, old):
    """The folder above a locked repository that already has a problem, with an unlocked one next to it."""
    with locked_repo(lang, name, bound) as root:
        above = os.path.dirname(root)
        git(above, "init", "-q", os.path.join(above, "other"))
        spoil(root, old, lang, name, bound + 1)
        yield root, above


def bash(place, command, name="PreToolUse"):
    return event(place, "Bash", {"command": command}, name, **({"tool_response": {"stdout": "ok"}} if name != "PreToolUse" else {}))


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, old=OLD, commands=st.lists(READERS, min_size=1, max_size=3))
def test_an_old_problem_next_door_refuses_no_read(lang, name, bound, old, commands):
    # rule: R-read-1
    with beside(lang, name, bound, old) as (root, above):
        for command in commands:
            assert not refused("pre-tool-use", bash(above, command))
            assert not refused("post-tool-use", bash(above, command, "PostToolUse"))
        assert not refused("stop", event(above, "", {}, "Stop", last_assistant_message="Read it."))


def files(root):
    """Every file of the repository, tracked or not, with its text."""
    return {p: Path(root, p).read_text() for p in git(root, "ls-files", "-co").split() if Path(root, p).exists()}


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, tool=st.sampled_from(["Bash", "Write"]),
       problems=PAIRS)
def test_a_new_problem_next_door_is_refused_until_it_is_undone(lang, name, bound, tool, problems):
    # rule: R-lock-3
    old, new = problems
    with beside(lang, name, bound, old) as (root, above):
        data = {"Bash": {"command": "make -C other"},
                "Write": {"file_path": os.path.join(above, "other", "notes.txt"), "content": name}}[tool]
        assert not refused("pre-tool-use", event(above, tool, data))
        before = files(root)
        spoil(root, new, lang, name, bound + 2)
        assert refused("post-tool-use", event(above, tool, data, "PostToolUse", tool_response={"stdout": "ok"}))
        assert refused("pre-tool-use", bash(above, "pwd"))
        assert refused("stop", event(above, "", {}, "Stop", last_assistant_message="Done."))
        for path in files(root).keys() - before.keys():
            os.unlink(os.path.join(root, path))
        for path, text in before.items():
            put(root, path, text)
        assert not refused("pre-tool-use", bash(above, "pwd"))


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, old=OLD, enter=st.sampled_from(["cd repo && pwd", "date > repo/notes.txt", "inside"]))
def test_work_inside_a_repository_answers_for_its_old_problems(lang, name, bound, old, enter):
    # rule: R-lock-1
    with beside(lang, name, bound, old) as (root, above):
        call = (root, "pwd") if enter == "inside" else (above, enter)
        assert not refused("pre-tool-use", bash(above, "pwd"))
        assert refused("pre-tool-use", bash(*call)) == (old != "nothing")
        assert refused("post-tool-use", bash(*call, "PostToolUse")) == (old != "nothing")
        message = event(call[0], "", {}, "Stop", last_assistant_message="test-lock refused a command.")
        assert refused("stop", message) == (old != "nothing" and enter == "inside")


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, earlier=st.booleans(), changed=st.booleans(), ran=st.booleans())
def test_a_claim_answers_only_for_the_code_this_session_changed(lang, name, bound, earlier, changed, ran):
    # rule: R-lock-5
    with beside(lang, name, bound, "nothing") as (root, above):
        if earlier:
            put(root, product_path(lang, name), product(lang, name, bound + 1))
        assert not refused("pre-tool-use", bash(above, "pwd"))
        if changed:
            put(root, product_path(lang, name), product(lang, name, bound + 2))
        if ran:
            refused("post-tool-use", bash(above, "cd repo && sh t.sh", "PostToolUse"))
        claim = event(above, "", {}, "Stop", last_assistant_message="All tests pass.")
        assert refused("stop", claim) == (changed and not ran)
