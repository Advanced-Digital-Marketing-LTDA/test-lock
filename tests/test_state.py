"""R-trust-4, R-trust-5 and R-lock-5: what counts as a kill, what is recorded at once and what counts as a finished run."""
import importlib.util
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO, locked_repo, put
from strategies import LANGS, names, numbers, path_of, product, product_path
from test_hooks import event, refused
from testlock import hooks

langs = st.sampled_from(LANGS)
SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "mutation.py"
STATUSES = ("killed", "survived", "timeout", "segfault", "suspicious", "no tests", "skipped", "not checked")


def at_once(calls):
    """The results of hook calls made at the same moment, in order."""
    with ThreadPoolExecutor(len(calls)) as pool:
        return [job.result() for job in [pool.submit(hooks.run, *call) for call in calls]]


@given(st.dictionaries(names, st.sampled_from(STATUSES), min_size=1))
def test_only_a_failing_test_counts_as_a_kill(statuses):
    # rule: R-trust-4
    spec = importlib.util.spec_from_file_location("repo_mutation", SCRIPT)
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    assert set(statuses) - set(script.not_caught(statuses)) == {n for n, status in statuses.items() if status == "killed"}


@IN_A_REPO
@given(langs, names, numbers, st.lists(names, min_size=2, max_size=6, unique=True))
def test_hook_calls_made_at_once_each_keep_what_they_recorded(lang, name, bound, targets):
    # rule: R-trust-5
    with locked_repo(lang, name, bound) as root:
        path = path_of(lang, name)
        bash = [("pre-tool-use", event(root, "Bash", {"command": f"cp {t} {path} && rm .test-lock/{t}.json"})) for t in targets]
        assert all(code == 2 for code, _ in at_once(bash))
        kept = json.dumps(hooks.load("session-s"))
        assert all(f".test-lock/{t}.json" in kept for t in targets)
        # Approvals are shared by every session.
        at_once([("user-prompt", {"session_id": t, "cwd": root, "prompt": f"approve test-lock: {t}.py"}) for t in targets])
        assert hooks.approved_for(root) == {f"{t}.py" for t in targets}


@IN_A_REPO
@given(langs, names, numbers, st.sampled_from([
    ({}, {}, "sh t.sh", True), ({"run_in_background": False}, {}, "sh t.sh", True),
    ({"run_in_background": True}, {}, "sh t.sh", False), ({}, {"backgroundTaskId": "b1"}, "sh t.sh", False),
    ({}, {"interrupted": True}, "sh t.sh", False), ({}, {}, "sh t.sh &", False), ({}, {}, "true & sh t.sh", False)]))
def test_a_run_counts_as_a_pass_only_once_it_has_finished(lang, name, bound, run):
    # rule: R-lock-5
    asked, answered, command, finished = run
    with locked_repo(lang, name, bound) as root:
        put(root, product_path(lang, name), product(lang, name, bound + 1))
        hooks.run("post-tool-use", event(root, "Bash", {"command": command, **asked}, "PostToolUse",
                                         tool_response={"stdout": "", **answered}))
        stop = event(root, "", {}, "Stop", last_assistant_message="All tests pass.")
        assert refused("stop", stop) != finished
