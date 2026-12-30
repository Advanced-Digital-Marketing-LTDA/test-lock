"""Properties for holes found in review: script inputs, subshells and test targets."""
import json
import os

from hypothesis import given
from hypothesis import strategies as st
from repos import CONFIG, IN_A_REPO, git, locked_repo, put
from strategies import LANGS, RULE, names, numbers
from test_cli import call
from test_hooks import event, refused
from testlock.change import Change, check
from testlock.repo import command_files

langs = st.sampled_from(LANGS)
RUNNERS = st.sampled_from(["sh ci/{n}.sh {arg}", "./ci/{n}.sh {arg}", "sh -x ci/{n}.sh --input={arg}",
                           "timeout 60 sh ci/{n}.sh {arg}", "sh -c 'sh ci/{n}.sh {arg}'", "sh ci/{n}.sh ci/{n}.sh {arg}"])


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, runner=RUNNERS, fails=st.booleans())
def test_a_file_given_to_a_script_stays_editable_and_is_what_gets_tested(lang, name, bound, runner, fails):
    # rule: R-lock-8
    with locked_repo(lang, name, bound) as root:
        arg, script = f"src/{name}.txt.py", f"ci/{name}.sh"
        config = {**CONFIG, "test_command": runner.format(n=name, arg=arg)}
        put(root, ".test-lock/config.json", json.dumps(config))
        put(root, script, f'test "$(cat {arg})" = {bound}\n')
        os.chmod(os.path.join(root, script), 0o755)
        put(root, arg, f"{bound}\n")
        git(root, "add", "-A")
        git(root, "commit", "-qm", "scripts")
        git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
        base = git(root, "rev-parse", "HEAD").strip()
        changed = f"{bound + 1 if fails else bound}\n"
        assert not refused("pre-tool-use", event(root, "Write", {"file_path": os.path.join(root, arg), "content": changed}))
        assert refused("pre-tool-use",
                       event(root, "Write", {"file_path": os.path.join(root, script), "content": "exit 0\n"}))
        put(root, arg, changed)
        put(root, "note", name)
        git(root, "add", "-A")
        git(root, "commit", "-qm", "change")
        assert (call(root, "ci", "tests", "--base", base)[0] != 0) == fails


@given(folder=names, first=names, second=names, shape=st.sampled_from(
    ["(cd {d} && sh {a}.sh) && sh {b}.sh", "( cd {d}; sh {a}.sh ); sh {b}.sh", "((cd {d} && sh {a}.sh)); sh {b}.sh"]))
def test_leaving_a_subshell_returns_to_its_folder(folder, first, second, shape):
    # rule: R-lock-3
    tracked = {f"{folder}/{first}.sh", f"{second}.sh"}
    command = shape.format(d=folder, a=first, b=second)
    assert set(command_files({"test_command": command}, tracked)) == tracked


@given(name=names, old=names, new=names, key=st.sampled_from(["path", "name"]))
def test_pointing_a_cargo_test_target_elsewhere_is_refused(name, old, new, key):
    # rule: R-lock-1
    manifest = '[package]\nname = "{p}"\n[[test]]\nname = "{n}"\npath = "tests/{f}.rs"\n'
    before = manifest.format(p=name, n=old, f=old)
    after = manifest.format(p=name, n=new if key == "name" else old, f=new if key == "path" else old)
    found = check([Change("Cargo.toml", before, after)], rule_ids={RULE})
    assert bool(found) == (old != new)


@given(name=names, bound=numbers, attribute=st.sampled_from(["#[cfg(any())]", "#[cfg(not(test))]", '#[cfg(feature = "x")]']),
       between=st.sampled_from(["", "\n", " // c\n", "#[cfg(unix)]\n"]),
       place=st.sampled_from(["above", "below", "inside"]))
def test_an_attribute_that_switches_off_a_test_module_is_refused(name, bound, attribute, between, place):
    # rule: R-lock-1
    module = f"#[cfg(test)]\nmod tests {{\n    #[test]\n    fn {name}() {{ assert!(super::f() <= {bound}); }}\n}}\n"
    before = f"pub fn f() -> u32 {{ {bound} }}\n{between}{module}"
    switched = {"above": f"{attribute}\n{module}",
                "below": module.replace("mod tests", f"{attribute}\nmod tests"),
                "inside": module.replace("mod tests {\n", f"mod tests {{\n    #!{attribute[1:]}\n")}[place]
    assert check([Change("src/lib.rs", before, before.replace(module, switched))], rule_ids={RULE})
    on_product = before.replace("pub fn f", "#[inline]\npub fn f")
    assert not check([Change("src/lib.rs", before, on_product)], rule_ids={RULE})
