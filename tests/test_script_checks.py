"""R-lock-3, R-lock-8 and R-trust-1: a scripts/test-* file is a test when it makes checks, and only then."""
import json
from pathlib import Path

from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO, git, locked_repo, put
from strategies import names, numbers
from test_cli import call
from test_hooks import event, refused
from testlock import ci, inventory
from testlock.change import Change, check

# For each language: a line that checks something, and lines that only look like it.
CHECKS = {
    "mjs": ("assert.equal(run('{n}'), {k});", ["import assert from 'node:assert';", "// assert(run('{n}'))", "run('expect({n})');"]),
    "py": ("assert run('{n}') == {k}", ["from {n} import assert_that", "# assert run('{n}')", "print('assert ({n})')"]),
    "sh": ("assert_equal \"$({n})\" {k}", ["# assert_equal {n} {k}", "echo {n}", "{n} --limit {k}"]),
}
FOLDERS = ("scripts/", "web/scripts/", "scripts/ci/", "src/scripts/", "web/src/scripts/", "scripts/src/", "tools/")
ends = st.sampled_from(sorted(CHECKS))


@st.composite
def scripts(draw, end, checks):
    """A script's text, with or without a line that checks something."""
    line, others = CHECKS[end]
    lines = draw(st.lists(st.sampled_from(others), min_size=1, max_size=3))
    if checks:
        lines.insert(draw(st.integers(0, len(lines))), line)
    return "".join(f"{one}\n" for one in lines).replace("{n}", draw(names)).replace("{k}", str(draw(numbers)))


def saved(root, files):
    """The commit that adds these files."""
    for path, text in files.items():
        put(root, path, text)
    git(root, "add", "-A")
    git(root, "commit", "-qm", "scripts")
    return git(root, "rev-parse", "HEAD").strip()


@IN_A_REPO
@given(data=st.data(), end=ends, name=names, bound=numbers, checks=st.booleans(), folder=st.sampled_from(FOLDERS))
def test_a_script_is_locked_when_it_makes_checks_in_a_scripts_folder(data, end, name, bound, checks, folder):
    # rule: R-lock-3
    path = f"{folder}test-{name}.{end}"
    old, new = data.draw(scripts(end, checks)), data.draw(scripts(end, False))
    locked = checks and "scripts/" in folder and "src/" not in folder
    assert bool(check([Change(path, old, new + "\n")])) == locked
    with locked_repo("python", name, bound) as root:
        git(root, "update-ref", "refs/remotes/origin/main", saved(root, {path: old}))
        assert refused("pre-tool-use", event(root, "Bash", {"command": f"rm {path}"})) == locked


@given(data=st.data(), end=ends, name=names, checks=st.booleans(), called=st.booleans())
def test_a_script_that_checks_is_listed_or_named_as_unread(data, end, name, checks, called):
    # rule: R-trust-1
    path = f"scripts/test-{name}.{end}"
    text = data.draw(scripts(end, checks))
    titled = {"mjs": f"test('{name}', () => {{ assert({name}); }});\n", "py": f"def test_{name}():\n    assert {name}\n"}
    assert len(inventory.listing({path: text + titled.get(end, "")}, ()).tests) == (end in titled)
    bare = inventory.listing({path: text}, (path,) if called else ())
    # A shell script named as a test has always had to be judged, whatever it holds.
    assert bare.unread == [path] * (not called and (checks or end == "sh"))


@IN_A_REPO
@given(data=st.data(), end=ends, name=names, bound=numbers, checks=st.booleans(), later=st.booleans())
def test_the_base_branch_brings_its_own_checking_scripts(data, end, name, bound, checks, later):
    # rule: R-lock-8
    path, added = f"scripts/test-{name}.{end}", f"scripts/test-{name}x.{end}"
    old, new = data.draw(scripts(end, checks)), data.draw(scripts(end, later)) + "\n"
    with locked_repo("python", name, bound) as root:
        base = saved(root, {path: old})
        saved(root, {path: new, added: new})
        ci.restore(root, base, (), ci.DECIDES)
        assert Path(root, path).read_text() == (old if checks else new)
        assert Path(root, added).exists() != later


@IN_A_REPO
@given(data=st.data(), end=ends, name=names, bound=numbers, checks=st.booleans())
def test_setup_denies_edits_to_the_scripts_that_check(data, end, name, bound, checks):
    # rule: R-lock-3
    path = f"scripts/test-{name}.{end}"
    with locked_repo("python", name, bound) as root:
        saved(root, {path: data.draw(scripts(end, checks))})
        assert call(root, "install", root, "--base", "main", "--test", "sh t.sh", "--mutation", "sh m.sh", "--owner", name,
                    "--pin", "0" * 40)[0] == 0
        denied = json.loads(Path(root, ".claude/settings.json").read_text())["permissions"]["deny"]
        assert any(path in rule for rule in denied) == checks
