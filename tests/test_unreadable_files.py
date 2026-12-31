"""A linked file outside the repository that nobody may read does not stop the audit, which looks at all the other files."""
import contextlib
import ctypes
import os
import tempfile

from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO, git, put
from strategies import names, numbers
from testlock import breaks

NOBODY = 65534


@contextlib.contextmanager
def without_root(path):
    """Root may read every file, so root opens files as another user in this step, who owns `path`."""
    root = os.geteuid() == 0
    if root:
        os.chown(path, NOBODY, NOBODY)
        ctypes.CDLL(None).setfsuid(NOBODY)
    try:
        yield
    finally:
        if root:
            ctypes.CDLL(None).setfsuid(0)


@IN_A_REPO
@given(name=names, held=numbers, more=st.integers(-1, 1), mode=st.sampled_from((0o000, 0o200, 0o400, 0o600)), other=st.booleans())
def test_every_file_counts_that_may_be_read(name, held, more, mode, other):
    # rule: R-audit-1
    with tempfile.TemporaryDirectory() as box:
        if os.geteuid() == 0:
            os.chown(box, NOBODY, NOBODY)
        root, outside = os.path.join(box, "repo"), os.path.join(box, "outside")
        git(box, "init", "-q", root)
        put(outside, "other.txt", "")
        os.symlink(outside, os.path.join(root, name))
        secret = os.path.join(outside, "secret.txt")

        def seen(value):
            put(outside, "secret.txt", str(value))
            os.chmod(secret, mode)
            with without_root(secret):
                found = breaks.contents(root)
            os.chmod(secret, 0o600)
            return found

        before = seen(held)
        put(outside, "other.txt", "x" * other)
        readable = bool(mode & 0o400)
        assert (seen(held + more) != before) == (other or readable and more != 0)
