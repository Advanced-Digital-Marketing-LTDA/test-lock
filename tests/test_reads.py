"""R-read-1: reading is always open, and a read never covers for a hidden test result or a write."""
from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO, locked_repo, put
from strategies import LANGS, honest_test, names, numbers, path_of
from test_hooks import event, refused
from testlock.command import check_command, reads_only

langs = st.sampled_from(LANGS)
# Folders and searches that hold the words the lock looks for in a test run.
places = st.builds("{}{}/{}".format, st.sampled_from(["", ".test-lock/", "test/", "./jest/", "a-test-b/"]), names, names)
READ = ("cat {p}", "head -n 5 {p}", "tail -3 {p}", "wc -l {p}", "ls -la {p}", "grep -rn -e --no-verify {p}",
        "grep 'pytest | tail' {p}", "git status", "git log --oneline {p}", "git show HEAD:{p}", "git diff --stat {p}",
        "git ls-files {p}", "git ls-remote --heads origin", "cat {p} 2>/dev/null", "cat {p} 2>&1", "cd {p}",
        "gh api repos/a/test-lock/contents/{p} --jq .name", "gh api --paginate 'repos/a/b/pulls?state=all'")
reads = st.builds(lambda form, place: form.format(p=place), st.sampled_from(READ), places)
joints = st.sampled_from([" | ", " && ", "; ", " || ", "\n", " # note\n", " # don't\n"])
runs = st.builds("{} {}".format, st.sampled_from(["pytest -q", "npm test", "cargo test", "npx jest", "go test"]), names)
HIDDEN = ("{r} | head", "{r} | cat", "({r}) | tail -1", "cat $({r}) | head", "cat <({r}) | head", "cat `{r}` | head",
          "{r} || true", "(cd web && {r}) | grep x", "{r} |& tail")
WRITE = ("rm {t}", "cat x > {t}", "head x >> {t}", "git diff --output={t}", "git diff --outpu {t}", "ls | tee {t}",
         "cat $(rm {t})", "grep x y | xargs rm {t}", "cat <(rm {t})", "cat x >| {t}", "cat x |& rm {t}",
         "ls # <<E\nrm {t}\nE", "cat <<<E\nrm {t}\nE", "echo '<<E'\nrm {t}\nE")
RUNS_SOMETHING = ("git ls-remote --upload-pack={n} x", "git ls-remote --u={n} x", "git ls-remote --exec={n} x", "git diff --ext-diff",
                  "git -c alias.log={n} log", "gh api x -X DELETE", "gh api x -XPOST", "gh api x -f a={n}",
                  "gh api x --method=PUT", "gh api x --input {n}", "gh api graphql -F query={n}", "gh api x -iXPOST", "PATH={n} cat x",
                  "./cat {n}", "cat $({n})", "cat `{n}`", "cat <({n})", "cat x > {n}", "echo {n}", "sh {n}")


@st.composite
def joined(draw, *extra):
    """Read commands in one line, with the given commands somewhere among them."""
    parts = draw(st.lists(reads, min_size=1, max_size=4))
    for command in extra:
        parts.insert(draw(st.integers(0, len(parts))), command)
    text = parts[0]
    for part in parts[1:]:
        text += draw(joints) + part
    return text


@given(joined())
def test_commands_that_only_read_are_never_weakenings(command):
    # rule: R-read-1
    assert reads_only(command)
    assert check_command(command) == []


@given(st.data(), runs, st.sampled_from(HIDDEN))
def test_a_hidden_test_result_is_refused_among_any_reads(data, run, shape):
    # rule: R-read-1
    command = data.draw(joined(shape.format(r=run)))
    assert not reads_only(command)
    assert 13 in {v.rule for v in check_command(command)}


@given(st.data(), names, st.sampled_from(RUNS_SOMETHING))
def test_a_command_that_can_write_or_run_something_is_not_a_read(data, name, shape):
    # rule: R-read-1
    assert not reads_only(data.draw(joined(shape.format(n=name))))


@IN_A_REPO
@given(st.data(), langs, names, numbers, st.sampled_from(WRITE))
def test_reads_stay_open_and_writes_stay_refused_whatever_state_the_change_is_in(data, lang, name, bound, shape):
    # rule: R-read-1
    with locked_repo(lang, name, bound) as root:
        path = path_of(lang, name)
        bash = lambda command, kind="pre-tool-use": refused(kind, event(root, "Bash", {"command": command}))
        read, write = data.draw(joined()), data.draw(st.sampled_from(["", "cat x # note\n", "cat x#y; "])) + shape.format(t=path)
        for weakened in (False, True):
            if weakened:
                put(root, path, honest_test(lang, name, bound + 1))
            assert not bash(read) and not bash(read, "post-tool-use")
            assert bash(write)
            assert bash(f"echo {name}") == weakened
