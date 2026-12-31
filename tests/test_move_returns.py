"""R-lock-1: moves whose folder the command does not spell out, judged by running them in bash."""
import os
import shlex
import subprocess
import tempfile
from unittest import mock

from hypothesis import given, settings
from hypothesis import strategies as st
from test_moves import MOVES, REPORT, tree
from testlock.hooks import places

RETURNS = st.sampled_from(["cd", "cd -", "popd", "pushd", "cd ~", "cd ~/a"])
POPD = 'popd() { builtin popd "$@" >/dev/null && builtin pwd >&2; }; export -f popd\n'


def compound(parts):
    joined = st.builds("{}{}{}".format, parts, st.sampled_from([" && ", "; ", " || "]), parts)
    handed = st.builds("{} {}".format, st.sampled_from(
        ["eval", "bash -c", "env bash -c", "env X=1 bash -c", "timeout 5 bash -c", "true && nice -n 1 bash -c"]), parts.map(shlex.quote))
    return joined | handed


@settings(deadline=None, max_examples=300)
@given(st.recursive(MOVES | RETURNS, compound, max_leaves=6))
def test_a_move_back_or_through_another_program_is_found(script):
    # rule: R-lock-1
    with tempfile.TemporaryDirectory() as place:
        top = tree(place)
        env = {k: v for k, v in os.environ.items() if k != "OLDPWD"} | {"HOME": os.path.join(top, "b")}
        run = subprocess.run(["bash", "-c", REPORT + POPD + script], cwd=top, env=env, capture_output=True, text=True)
        entered = {line for line in run.stderr.splitlines() if line.startswith(os.sep)}
        with mock.patch.dict(os.environ, env):
            assert entered <= places(script, top)
