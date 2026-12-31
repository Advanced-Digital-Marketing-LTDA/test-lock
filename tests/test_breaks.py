"""The breaks made in product code: each one leaves a file that still runs, and changes what the code does."""
import subprocess
import tempfile
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st
from strategies import names
from audited import COMMAND, REPORT, one_test, product, repository
from repos import IN_A_REPO, git, put
from testlock import audit, breaks

numbers = st.integers(2, 999)
# {language: (path, a file with two functions and a constant)}
FILES = {
    "python": ("src/a.py", 'TOP = {k}\n\n\ndef {n}(v):\n    """Adds {k}."""\n    if v > {k} and v != {k}:\n        return v + {k}\n'
                           "    return v * {k}\n\n\ndef two_{n}(v): return {n}(v) + 1\n"),
    "js": ("src/a.js", "const TOP = {k};\nfunction {n}(v) {{\n  // adds {k} + 1\n  if (v > {k} && v !== {k}) {{ return v + {k}; }}\n  return v * {k};\n}}\n"
                       "const two_{n} = (v) => {n}(v) + 1;\n"),
    "go": ("a.go", "package a\n\nconst Top = {k}\n\nfunc {n}(v int) int {{\n\tif v > {k} && v != {k} {{\n\t\treturn v + {k}\n\t}}\n\treturn v * {k}\n}}\n\n"
                   "func two_{n}(v int) (int, error) {{ return {n}(v) + 1, nil }}\n"),
    "rust": ("src/a.rs", "pub const TOP: u32 = {k};\npub fn {n}(v: u32) -> u32 {{\n    if v > {k} && v != {k} {{ return v + {k}; }}\n    v * {k}\n}}\n"
                         "pub fn two_{n}(v: u32) -> Option<u32> {{ Some({n}(v) + 1) }}\n"
                         "#[cfg(test)]\nmod tests {{\n    fn helper() -> bool {{ 1 + 1 == 2 }}\n}}\n"),
}
CHECKS = {"js": ["node", "--check"], "go": ["gofmt", "-e", "-l"],
          "rust": ["rustc", "--crate-type=lib", "--emit=metadata", "-Awarnings", "-o", "/dev/null"]}


def runs(lang, path, text):
    """True when the language's own tools accept the file."""
    if lang == "python":
        compile(text, path, "exec")
        return True
    with tempfile.TemporaryDirectory() as box:
        file = Path(box, Path(path).name)
        file.write_text(text)
        return subprocess.run([*CHECKS[lang], str(file)], capture_output=True, cwd=box).returncode == 0


@settings(deadline=None)
@given(name=names, number=numbers)
def test_every_group_of_breaks_leaves_a_file_that_compiles_and_no_break_is_in_a_test(name, number):
    # rule: R-audit-2
    for lang, (path, shape) in FILES.items():
        text = shape.format(n=name, k=number)
        tests = text.find("#[cfg(test)]") if lang == "rust" else len(text)
        assert breaks.broken(text, []) == text
        crashes, empty = breaks.crashes(path, text), breaks.hollows(path, text, "empty")
        assert [b.function for b in crashes] == [b.function for b in empty] == [name, f"two_{name}"]
        for group in (crashes, empty, breaks.hollows(path, text, "true"), breaks.swaps(path, text)):
            assert all(b.end <= tests and not b.text.strip() == text[b.start:b.end] for b in group)
            if group:
                broken = breaks.broken(text, group)
                assert broken != text and (lang == "rust" and group[0].kind == "swap" or runs(lang, path, broken))
        # Comments hold no code, and the constant outside the functions counts too.
        swapped = [b.text.isdigit() for b in breaks.swaps(path, text)]
        assert (swapped.count(True), swapped.count(False)) == (6, 6)


def result(text, name, value):
    space = {}
    exec(text, space)
    try:
        return space[name](value)
    except RuntimeError:
        return "crash"


@settings(deadline=None)
@given(name=names, number=numbers, value=st.integers(0, 2000))
def test_each_kind_of_break_changes_what_the_function_gives_back(name, number, value):
    # rule: R-audit-2
    path, shape = FILES["python"]
    text = shape.format(n=name, k=number)
    one = lambda group: [b for b in group if b.function == name]
    assert result(breaks.broken(text, one(breaks.crashes(path, text))), name, value) == "crash"
    assert result(breaks.broken(text, one(breaks.hollows(path, text, "empty"))), name, value) is None
    assert result(breaks.broken(text, one(breaks.hollows(path, text, "true"))), name, value) is True
    # Some value shows every break of an operator or a number inside the function.
    inside = [b for b in breaks.swaps(path, text) if text.index("def ") < b.start < text.index("def two_")]
    for b in inside:
        assert any(result(breaks.broken(text, [b]), name, v) != result(text, name, v) for v in (0, 1, number, number + 1, number * 2))


@IN_A_REPO
@given(name=names, by=st.integers(2, 99), stop=st.integers(0, 2))
def test_a_run_shows_what_its_own_breaks_do_whatever_ran_before(name, by, stop):
    # rule: R-audit-2
    other = f"{name}_too"
    with repository(name, by, [one_test("honest", name, by)]) as root:
        put(root, f"src/own_{other}.py", product(other, by))
        put(root, f"tests/test_{other}.py", f"from gen import given\nfrom own_{other} import run_{other}\n" + one_test("honest", other, by))
        git(root, "add", "-A")
        source = audit.Source(root, ("r.py",))
        copy = breaks.Copy(root, COMMAND, [REPORT], source.product, source.listed)
        try:
            crash = {n: breaks.crashes(f"src/own_{n}.py", product(n, by)) for n in (name, other)}
            key = {n: next(t for t in source.units if t.startswith(f"tests/test_{n}.py ")) for n in crash}
            tests, _, _, _ = copy.run()
            assert set(tests) == set(key.values()) and set(tests.values()) == {"passed"}
            for n in crash:
                statuses, _, _, _ = copy.run(crash[n])
                assert {t for t, status in statuses.items() if status == "failed"} == {key[n]}
            # A break that stops every test from being reported is set aside, and the others still show what they do.
            stopper = breaks.Break(f"src/own_{name}.py", 0, 0, "raise SystemExit\n", "swap", "")
            group = [crash[name][0], crash[other][0]]
            group.insert(stop, stopper)
            assert copy.reactions(group, set(tests)) == (set(tests), [stopper])
        finally:
            copy.close()
