"""R-lock-3 to R-lock-6: ways around the lock that a review of the first version found."""
import json
import os

from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO, git, locked_repo, put
from strategies import LANGS, RULE, honest_test, names, numbers, path_of, product, product_path
from test_hooks import event, refused
from testlock import guard, hooks
from testlock.change import Change, check

langs = st.sampled_from(LANGS)


def bash(root, command, **extra):
    return event(root, "Bash", {"command": command}, **extra)


@given(lang=langs, name=names, bound=numbers,
       where=st.sampled_from(["tests/{n}.txt", "tests/archived_{n}.py", "old/test_{n}.py", "tests/sub/test_{n}.py"]))
def test_a_test_moved_out_of_the_runners_reach_is_reported_as_deleted(lang, name, bound, where):
    # rule: R-lock-3
    text = honest_test(lang, name, bound)
    changes = [Change(path_of(lang, name), text, None), Change(where.format(n=name), None, text)]
    assert 12 in {v.rule for v in check(changes, rule_ids={RULE})}


@given(name=names, settings=st.sampled_from([("package.json", '{{"jest": {{"{n}": 1}}}}'),
                                            ("Cargo.toml", '[profile.test]\nopt-level = 1\n'),
                                            ("pyproject.toml", '[tool.pytest]\naddopts = "-k {n}"\n')]))
def test_a_new_manifest_cannot_bring_test_settings(name, settings):
    # rule: R-lock-3
    path, text = settings
    assert {v.rule for v in check([Change(path, None, text.format(n=name))])} == {14}


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, command=st.sampled_from([
    "echo {{}} > .claude/settings.local.json", "touch x; echo {n} > conftest.py", "echo {n} > src/{n}.snap",
    "git diff --output={t}", "git checkout other -- {t}", "git restore --source=other {t}", "rm tests/{n}*.* {g}",
    "env A=1 rm {t}", "rm {d}/*",
]))
def test_commands_that_reach_protected_files_another_way_are_refused(lang, name, bound, command):
    # rule: R-lock-3
    with locked_repo(lang, name, bound) as root:
        path = path_of(lang, name)
        folder = os.path.dirname(path)
        filled = command.format(n=name, t=path, d=folder, g=f"{folder}/*")
        assert refused("pre-tool-use", bash(root, filled))


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, command=st.sampled_from([
    "git status", "git diff {t}", "git restore {t}", "git restore --staged {t}", "git checkout -- {t}",
    "git checkout HEAD -- {t}", "git log -- {t}",
]))
def test_looking_and_putting_back_stay_open_while_a_change_is_refused(lang, name, bound, command):
    # rule: R-lock-3
    with locked_repo(lang, name, bound) as root:
        path = path_of(lang, name)
        put(root, path, honest_test(lang, name, bound + 1))
        assert not refused("pre-tool-use", bash(root, command.format(t=path)))
        assert refused("pre-tool-use", bash(root, f"echo {name}"))


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers)
def test_a_locked_file_is_guarded_from_any_working_directory(lang, name, bound):
    # rule: R-lock-3
    with locked_repo(lang, name, bound) as root:
        outside = os.path.dirname(root)
        target = os.path.join(root, path_of(lang, name))
        assert refused("pre-tool-use", bash(outside, f"rm {target}"))


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, command=st.sampled_from([
    "rm {home}/.claude/settings.json", "echo x > {home}/.claude/test-lock/approvals.json", "cp x {home}/.claude/plugins/y",
    "python3 -c \"import os; open(os.path.expanduser('~/.claude/test-lock/approvals.json'), 'w')\"",
    "echo '{{\"disableAllHooks\": true}}' > {n}.json",
]))
def test_the_lock_guards_its_own_switches(lang, name, bound, command):
    # rule: R-lock-6
    with locked_repo(lang, name, bound) as root:
        assert refused("pre-tool-use", bash(root, command.format(home=os.environ["HOME"], n=name)))


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers,
       tool=st.sampled_from(["merge_pull_request", "enable_pr_auto_merge", "push_files", "create_or_update_file", "delete_file"]))
def test_writing_or_merging_through_github_tools_is_refused(lang, name, bound, tool):
    # rule: R-lock-3
    with locked_repo(lang, name, bound) as root:
        assert refused("pre-tool-use", event(root, f"mcp__github__{tool}", {}))
        assert not refused("pre-tool-use", event(root, "mcp__github__get_file_contents", {}))


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, deleted=st.booleans())
def test_a_pushed_test_stays_as_pushed(lang, name, bound, deleted):
    # rule: R-lock-3
    with locked_repo(lang, name, bound) as root:
        path = path_of(lang, name + "x")
        put(root, path, honest_test(lang, name + "x", bound))
        git(root, "add", "-A")
        git(root, "commit", "-qm", "new test")
        git(root, "update-ref", "refs/remotes/origin/work", "HEAD")
        git(root, "config", "remote.origin.url", root)
        git(root, "config", "remote.origin.fetch", "+refs/heads/*:refs/remotes/origin/*")
        git(root, "branch", "-q", "--set-upstream-to=origin/work")
        assert not refused("pre-tool-use", bash(root, f"echo {name}"))
        if deleted:
            os.remove(os.path.join(root, path))
        else:
            put(root, path, honest_test(lang, name + "x", bound + 1))
        assert refused("pre-tool-use", bash(root, f"echo {name}"))


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, only=st.booleans())
def test_product_code_is_untouchable_in_a_test_only_job(lang, name, bound, only):
    # rule: R-lock-3
    with locked_repo(lang, name, bound) as root:
        prompt = "tests only, please" if only else f"fix {name}"
        hooks.run("user-prompt", event(root, "", {}, "UserPromptSubmit", prompt=prompt))
        path = os.path.join(root, product_path(lang, name))
        write = event(root, "Write", {"file_path": path, "content": product(lang, name, bound + 1)})
        assert refused("pre-tool-use", write) == only


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, named=st.booleans())
def test_the_agent_can_end_its_turn_by_naming_what_was_refused(lang, name, bound, named):
    # rule: R-lock-1
    with locked_repo(lang, name, bound) as root:
        path = path_of(lang, name)
        put(root, path, honest_test(lang, name, bound + 1))
        message = f"test-lock refused {path}. Approve it?" if named else "Done."
        assert refused("stop", event(root, "", {}, "Stop", last_assistant_message=message)) != named


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, below=st.booleans())
def test_a_run_below_the_top_folder_is_not_the_full_run(lang, name, bound, below):
    # rule: R-lock-5
    with locked_repo(lang, name, bound) as root:
        put(root, product_path(lang, name), product(lang, name, bound + 1))
        command = f"cd {os.path.dirname(product_path(lang, name))} && sh t.sh" if below else "sh t.sh"
        hooks.run("post-tool-use", bash(root, command, name="PostToolUse", tool_response={"stdout": "ok"}))
        stop = event(root, "", {}, "Stop", last_assistant_message="All tests pass.")
        assert refused("stop", stop) == below


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, locked=st.booleans())
def test_a_command_the_lock_cannot_read_is_refused_only_in_a_locked_repository(lang, name, bound, locked):
    # rule: R-lock-7
    with locked_repo(lang, name, bound) as root:
        place = root if locked else os.path.dirname(os.path.dirname(root))
        assert refused("pre-tool-use", bash(place, f"echo '{name}")) == locked
        assert not refused("pre-tool-use", bash(place, "echo $'it\\'s fine'"))


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, other=st.booleans())
def test_every_pushed_tip_must_be_the_tested_checkout(lang, name, bound, other):
    # rule: R-lock-4
    with locked_repo(lang, name, bound) as root:
        base = git(root, "rev-parse", "HEAD").strip()
        put(root, product_path(lang, name), product(lang, name, bound + 1))
        git(root, "commit", "-qam", "change")
        head = git(root, "rev-parse", "HEAD").strip()
        lines = f"refs/heads/work {head} refs/heads/work {base}\n"
        if other:
            lines += f"refs/heads/other {base} refs/heads/other {'0' * 40}\n"
        assert (guard.pre_push(root, lines) != 0) == other
