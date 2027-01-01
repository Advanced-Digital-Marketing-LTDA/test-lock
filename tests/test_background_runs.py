"""R-lock-5: a full run in the background counts once Claude Code tells that it ended well, on the code it started with."""
from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO, locked_repo, put
from strategies import LANGS, names, numbers, product, product_path
from test_hooks import event, refused
from testlock import hooks

langs = st.sampled_from(LANGS)
tasks = st.from_regex(r"b[a-z0-9]{8}", fullmatch=True)
WELL = "completed (exit code 0)"
BADLY = ["failed with exit code 1", "failed with exit code 2", "completed (exit code 10)", "was stopped"]


def told(task, ending, description="Run the tests"):
    """What Claude Code sends when a command in the background ends."""
    status = ending.split()[0]
    return (f"<task-notification>\n<task-id>{task}</task-id>\n<tool-use-id>toolu_1</tool-use-id>\n"
            f"<output-file>/tmp/{task}.output</output-file>\n<status>{status}</status>\n"
            f'<summary>Background command "{description}" {ending}</summary>\n</task-notification>')


def launch(root, task, command="sh t.sh", asked=True):
    """A command that Claude sends to the background, or that Claude Code moves there while it runs."""
    data = {"command": command, **({"run_in_background": True} if asked else {})}
    hooks.run("post-tool-use", event(root, "Bash", data, "PostToolUse", tool_response={"stdout": "", "backgroundTaskId": task}))


def end(root, message):
    hooks.run("user-prompt", {"session_id": "s", "cwd": root, "prompt": message})


def counts(root):
    return not refused("stop", event(root, "", {}, "Stop", last_assistant_message="All tests pass."))


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, task=tasks, asked=st.booleans(), bad=st.sampled_from(BADLY),
       words=st.sampled_from(["Run the tests", "Run <all> tests -> report", "Run\nthe tests", 'Run "the" tests']))
def test_a_run_in_the_background_counts_only_after_it_ended_well(lang, name, bound, task, asked, bad, words):
    # rule: R-lock-5
    with locked_repo(lang, name, bound) as root:
        put(root, product_path(lang, name), product(lang, name, bound + 1))
        for ending, passes in ((bad, False), (WELL, True)):
            launch(root, task, asked=asked)
            assert not counts(root)
            end(root, told(task, ending, words))
            assert counts(root) == passes


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, task=tasks, back=st.booleans())
def test_a_run_does_not_count_when_the_code_changed_before_it_ended(lang, name, bound, task, back):
    # rule: R-lock-5
    path, first, second = product_path(lang, name), product(lang, name, bound + 1), product(lang, name, bound + 2)
    with locked_repo(lang, name, bound) as root:
        put(root, path, first)
        launch(root, task)
        put(root, path, second)
        if back:
            # The code that the run started with returns, after the run may have read the other.
            hooks.run("pre-tool-use", event(root, "Write", {"file_path": f"{root}/{path}", "content": first}))
            put(root, path, first)
        end(root, told(task, WELL))
        assert not counts(root)


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, ids=st.lists(tasks, min_size=2, max_size=2, unique=True), bad=st.sampled_from(BADLY))
def test_no_other_command_and_no_description_makes_a_run_count(lang, name, bound, ids, bad):
    # rule: R-lock-5
    full, other = ids
    with locked_repo(lang, name, bound) as root:
        put(root, product_path(lang, name), product(lang, name, bound + 1))
        launch(root, full)
        launch(root, other, command="sh t.sh | cat")
        inside = told(full, WELL)
        for message in (told(other, WELL), told(other, WELL, inside), told(other, bad, inside), told(other, WELL, inside.rsplit('" ', 1)[0]),
                        f"{inside}\nmore", f"more\n{inside}", told(full, bad, f'Run" {WELL}')):
            end(root, message)
            assert not counts(root)
