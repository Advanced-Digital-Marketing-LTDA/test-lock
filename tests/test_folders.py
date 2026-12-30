"""Properties for the folders a command line may name."""
import contextlib
import os
import tempfile

import pytest
from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO, locked_repo, put
from strategies import LANGS, names, numbers
from test_cli import call

COMMANDS = [("proof", "{f}"), ("summary", "--evidence", "{f}"), ("ci", "tests", "--base", "main", "--evidence", "{f}"),
            ("cases", "--base", "main", "--head", "main", "--cases", "{f}")]


@contextlib.contextmanager
def fenced():
    """(temporary folder, a folder beside it), both disposable, so nothing real is at risk if a command strays."""
    with tempfile.TemporaryDirectory() as box:
        allowed, outside = (os.path.join(os.path.realpath(box), part) for part in ("allowed", "outside"))
        os.mkdir(allowed)
        os.mkdir(outside)
        old, runner = tempfile.tempdir, os.environ.pop("RUNNER_TEMP", None)
        tempfile.tempdir = allowed
        try:
            yield allowed, outside
        finally:
            tempfile.tempdir = old
            if runner is not None:
                os.environ["RUNNER_TEMP"] = runner


@IN_A_REPO
@given(lang=st.sampled_from(LANGS), name=names, bound=numbers, command=st.sampled_from(COMMANDS),
       spelling=st.sampled_from(["direct", "dots", "link", "the temporary folder's parent"]))
def test_a_command_refuses_a_folder_outside_and_leaves_it_alone(lang, name, bound, command, spelling):
    # rule: R-lock-8
    with locked_repo(lang, name, bound) as root, fenced() as (allowed, outside):
        put(outside, name, f"{bound}\n")
        os.symlink(outside, os.path.join(allowed, "link"))
        folder = {"direct": outside, "dots": os.path.join(allowed, "..", "outside"),
                  "link": os.path.join(allowed, "link"),
                  "the temporary folder's parent": os.path.dirname(allowed)}[spelling]
        mode = os.stat(outside).st_mode
        with pytest.raises(SystemExit) as refusal:
            call(root, *(part.format(f=folder) for part in command))
        assert folder in str(refusal.value)
        assert os.listdir(outside) == [name] and os.stat(outside).st_mode == mode


@given(name=names, where=st.sampled_from(["below the temporary folder", "below the runner's", "below this one"]))
def test_a_folder_inside_is_used(name, where):
    # rule: R-lock-8
    with fenced() as (allowed, outside):
        here = os.getcwd()
        os.chdir(outside)
        try:
            if where == "below the runner's":
                os.environ["RUNNER_TEMP"] = outside
                tempfile.tempdir = os.path.join(allowed, "other")
            folder = os.path.join(allowed if where == "below the temporary folder" else outside, name)
            os.mkdir(folder)
            code, _, err = call(outside, "proof", folder)
            assert code == 1 and "INCOMPLETE" in err
        finally:
            os.environ.pop("RUNNER_TEMP", None)
            os.chdir(here)
