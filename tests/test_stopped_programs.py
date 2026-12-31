"""Nothing that a test command starts outlives its run."""
import os
import subprocess
import tempfile
import time

from audited import repository
from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO
from strategies import names
from testlock import breaks, inventory


def alive(pid):
    state = subprocess.run(["ps", "-o", "stat=", "-p", pid], capture_output=True, text=True).stdout.strip()
    return bool(state) and not state.startswith("Z")


@IN_A_REPO
@given(name=names, count=st.integers(1, 3), code=st.integers(0, 3), runs=st.integers(1, 2), start=st.sampled_from(["sleep", "nohup sleep"]))
def test_a_run_leaves_no_program_behind(name, count, code, runs, start):
    # rule: R-audit-4
    with repository(name, 2, []) as root, tempfile.TemporaryDirectory() as box:
        log = os.path.join(box, "pids")
        command = f"for i in {' '.join('x' * count)}; do {start} 300 & echo $! >> {log}; done; exit {code}"
        copy = breaks.Copy(root, command, ["out.xml"], {}, inventory.listing({}, ()))
        try:
            for turn in range(1, runs + 1):
                assert copy.run()[2] == code
                with open(log) as handle:
                    started = handle.read().split()
                assert len(started) == count * turn
                until = time.monotonic() + 3
                while any(map(alive, started)) and time.monotonic() < until:
                    time.sleep(0.01)
                assert not any(map(alive, started))
        finally:
            copy.close()
