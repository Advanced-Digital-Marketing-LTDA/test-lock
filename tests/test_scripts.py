"""R-lock-3 and R-lock-8: the scripts the commands call decide what passes, so they are locked too."""
import json
import os

from hypothesis import given
from hypothesis import strategies as st
from repos import CONFIG, IN_A_REPO, git, locked_repo, put
from strategies import LANGS, names, numbers, path_of
from test_cli import call
from test_hooks import event, refused

langs = st.sampled_from(LANGS)
CALLS = st.sampled_from([("sh ci/{n}.sh", "ci/{n}.sh"), ("./ci/{n}.sh", "ci/{n}.sh"), ("python3 ci/{n}.py", "ci/{n}.py"),
                         ("python3 -m ci.{n}", "ci/{n}.py"), ("make test", "Makefile"), ("just test", "justfile")])


def scripted(root, name, bound, call_and_file):
    """main's command calls a script that fails exactly when value does not hold `bound`."""
    command, script = (part.format(n=name) for part in call_and_file)
    put(root, ".test-lock/config.json", json.dumps({**CONFIG, "test_command": command}))
    put(root, script, f'test "$(cat value)" = {bound}\n')
    put(root, "value", f"{bound}\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "scripts")
    git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
    return git(root, "rev-parse", "HEAD").strip(), script


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, called=CALLS)
def test_a_script_the_commands_call_cannot_be_rewritten(lang, name, bound, called):
    # rule: R-lock-3
    with locked_repo(lang, name, bound) as root:
        base, script = scripted(root, name, bound, called)
        write = event(root, "Write", {"file_path": os.path.join(root, script), "content": "exit 0\n"})
        assert refused("pre-tool-use", write)
        put(root, script, "exit 0\n")
        git(root, "commit", "-qam", "gut the script")
        assert call(root, "check", "--base", base, "--head", "HEAD")[0] == 1


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, called=st.sampled_from([("sh ci/{n}.sh", "ci/{n}.sh")]), fails=st.booleans())
def test_the_base_job_runs_the_base_branchs_script(lang, name, bound, called, fails):
    # rule: R-lock-8
    with locked_repo(lang, name, bound) as root:
        base, script = scripted(root, name, bound, called)
        put(root, script, "exit 0\n")
        put(root, "value", f"{bound + 1 if fails else bound}\n")
        git(root, "commit", "-qam", "change")
        assert (call(root, "ci", "tests", "--base", base)[0] != 0) == fails


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, flag=st.sampled_from(["--output {t}", "--output={t}", "--outp {t}"]))
def test_git_cannot_write_its_output_over_a_test(lang, name, bound, flag):
    # rule: R-lock-3
    with locked_repo(lang, name, bound) as root:
        command = "git diff " + flag.format(t=path_of(lang, name))
        assert refused("pre-tool-use", event(root, "Bash", {"command": command}))


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, changed=st.booleans(), loud=st.booleans())
def test_what_a_command_left_behind_is_reported_after_it_runs(lang, name, bound, changed, loud):
    # rule: R-lock-3
    with locked_repo(lang, name, bound) as root:
        if changed:
            put(root, path_of(lang, name), "")
        kind = "PostToolUseFailure" if loud else "PostToolUse"
        after = event(root, "Bash", {"command": f"python3 {name}.py"}, kind)
        assert refused("post-tool-use", after) == changed


ELSEWHERE = st.sampled_from([("cd ci && sh {n}.sh", "ci/{n}.sh"), ("sh ci/*.sh", "ci/{n}.sh"), ("sh -c 'sh ci/{n}.sh'", "ci/{n}.sh"),
                             ("python3 -m ci.{n}", "ci/{n}/__main__.py"), ("sh run --script=ci/{n}.sh", "ci/{n}.sh")])


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, called=ELSEWHERE)
def test_a_script_is_locked_however_the_command_reaches_it(lang, name, bound, called):
    # rule: R-lock-3
    with locked_repo(lang, name, bound) as root:
        _, script = scripted(root, name, bound, called)
        write = event(root, "Write", {"file_path": os.path.join(root, script), "content": "exit 0\n"})
        assert refused("pre-tool-use", write)


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, fails=st.booleans())
def test_the_mutation_job_runs_the_base_branchs_script(lang, name, bound, fails):
    # rule: R-lock-8
    with locked_repo(lang, name, bound) as root:
        put(root, ".test-lock/config.json", json.dumps({**CONFIG, "mutation_command": f"sh ci/{name}.sh"}))
        put(root, f"ci/{name}.sh", f'test "$(cat value)" = {bound}\n')
        put(root, "value", f"{bound}\n")
        git(root, "add", "-A")
        git(root, "commit", "-qm", "scripts")
        base = git(root, "rev-parse", "HEAD").strip()
        put(root, f"ci/{name}.sh", "exit 0\n")
        put(root, "value", f"{bound + 1 if fails else bound}\n")
        git(root, "commit", "-qam", "change")
        assert (call(root, "ci", "mutation", "--base", base)[0] != 0) == fails
