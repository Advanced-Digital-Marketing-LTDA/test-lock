"""R-trust-1: wherever a test stands and however it is written, only its own row of the report counts for it."""
import os

import pytest
from hypothesis import given
from hypothesis import strategies as st
from reports import junit
from strategies import names
from testlock import inventory

two = st.lists(names, min_size=2, max_size=2, unique=True)
folders = st.lists(names.map("{}q".format), max_size=2).map(lambda parts: "".join(f"{p}/" for p in parts))
STATUS = ("passed", "failed", "error", "skipped")


def outcome(files, rows, root="/r"):
    """({test: statuses}, {kind: ids}, unread files) of report rows, given as attributes or (attributes, status)."""
    listed = inventory.listing(files, ())
    rows = [row if isinstance(row, tuple) else (row, "passed") for row in rows]
    found, problems = inventory.compare(listed, inventory.cases(junit(rows)), root)
    assert {row["test"] for row in found} <= set(listed.tests)
    kinds = {}
    for problem in problems:
        kinds.setdefault(problem["kind"], []).append(problem["id"])
    return {row["test"]: row["statuses"] for row in found}, kinds, listed.unread


def only(files, test, row, *strangers, root="/r"):
    """The row counts for this test and no other. The strangers' rows count for nothing."""
    counted, kinds, unread = outcome(files, [row], root)
    assert counted == {test: ["passed"]} and not kinds and not unread
    for stranger in strangers:
        assert outcome(files, [stranger], root)[:2] == ({}, {})


def row(place, name, **more):
    return {"classname": place, "name": name, **more}


# Where a Rust file stands: its path, the binary nextest names, and the modules above it. {m} and {n} are names.
RUST = [("src/lib.rs", "", ""), ("src/main.rs", "::bin/crate", ""), ("src/{m}.rs", "", "{m}::"), ("src/{m}/mod.rs", "", "{m}::"),
        ("src/{m}/{n}.rs", "", "{m}::{n}::"), ("src/{m}.rs", "::bin/crate", "{m}::"), ("src/bin/{m}.rs", "::bin/{m}", ""),
        ("src/bin/{m}/main.rs", "::bin/{m}", ""), ("src/bin/{m}/{n}.rs", "::bin/{m}", "{n}::"), ("tests/{m}.rs", "::{m}", ""),
        ("tests/{m}/main.rs", "::{m}", ""), ("tests/{m}/{n}.rs", "::{m}", "{n}::"), ("tests/{m}/mod.rs", "::{n}", "{m}::")]


@pytest.mark.parametrize("where", RUST)
@given(folder=folders, modules=two, tests=two, mark=st.sampled_from(["test", "tokio::test", "rstest", "test_case(1)"]),
       case=st.sampled_from(["", "::case_1", "::case_1::v_2"]), inline=st.booleans())
def test_a_rust_test_is_found_by_its_binary_and_modules(where, folder, modules, tests, mark, case, inline):
    # rule: R-trust-1
    path, binary, above = (part.format(m=modules[0], n=modules[1]) for part in where)
    body = "".join(f"#[{mark}]\n#[ignore]\npub async fn {t}() {{ assert!(run()); }}\n" for t in tests)
    body = f"// #[test]\n// fn {tests[1]}x() {{}}\n{body}"
    text = f"mod early {{ fn run() {{}} }}\n#[cfg(test)]\nmod checks {{\n{body}}}\n" if inline else body
    inner = "checks::" if inline else ""
    # The workspace above the crate names no package.
    files = {"Cargo.toml": '[workspace]\nmembers = []\n[dependencies]\nname = "no"\n',
             f"{folder}Cargo.toml": '[package]\nedition = "2021"\nname = "crate"\n', f"{folder}{path}": text}
    if path.startswith("tests/") and path.endswith(f"/{modules[1]}.rs"):
        files[f"{folder}tests/{modules[0]}/main.rs"] = "fn run() {}\n"
    full = f"{above}{inner}{tests[0]}{case}"
    only(files, f"{folder}{path} :: {inner}{tests[0]}", row(f"crate{binary}", full), row(f"crates{binary}", full),
         row(f"crate{binary}", f"other::{full}"), row("other", full))
    unknown = {**files, f"{folder}{path}": text.replace(f"#[{mark}]", "#[my_test]")}
    assert inventory.listing(unknown, ()).unread == [f"{folder}{path}"]


@given(folders, folders, two, st.sampled_from(["T", "F"]), st.booleans())
def test_a_go_test_is_found_by_its_package(top, inner, tests, kind, quoted):
    # rule: R-trust-1
    module = "example.com/m"
    path = f"{top}{inner}x_test.go"
    starts = {"T": "Test", "F": "Fuzz"}[kind]
    text = "package x\n\n/*\nfunc TestOld(t *testing.T) {}\n*/\nfunc TestMain(m *testing.M) {}\n\nfunc TestHelper(s string) {}\n" + "".join(
        f"\nfunc {starts}_{t}(x *testing.{kind}) {{\n}}\n" for t in tests)
    files = {path: text, f"{top}go.mod": f'// a module\nmodule "{module}"\n' if quoted else f"module {module}\n\ngo 1.21\n"}
    package = f"{module}/{inner}".rstrip("/")
    first = f"{starts}_{tests[0]}"
    assert set(inventory.listing(files, ()).tests) == {f"{path} :: {starts}_{t}" for t in tests}
    for shown in (first, f"{first}/a case/b"):
        only(files, f"{path} :: {first}", row(package, shown), row(f"{package}/more", shown), row("example.com", shown),
             row(package, f"{first}_"))
    assert inventory.listing({path: text}, ()).unread == [path]
    assert inventory.listing({path: "package x\n"}, ()).unread == []


@given(folders, two, two, st.sampled_from(["[1]", "[a[b]-2]", ""]), st.data())
def test_a_python_test_is_found_by_its_module_and_classes(folder, modules, tests, case, data):
    # rule: R-trust-1
    first, second = tests
    path = f"top/{folder}test_{modules[0]}.py"
    module = path[:-3].replace("/", ".")
    text = f"""
@pytest.fixture
def test_data(): pass

@fixture(scope="module")
def test_more(): pass

class Helper:
    def test_{first}(self): pass

class Shared:
    def test_{first}(self): pass
    def test_{second}(self): pass
    test_value = 1

class Middle(Shared): pass

class Test{first}(Middle, mixins.Other):
    def test_{second}(self): pass
    class TestInner:
        async def test_{first}(self): pass

try:
    import thing
except ImportError:
    def test_{second}(): pass
else:
    if thing:
        def test_{first}(): pass
    Machine{first} = thing.Machine.TestCase
finally:
    def test_last(): pass
"""
    places = {("Middle", f"test_{first}"), ("Middle", f"test_{second}"), ("", "test_last"),
              (f"Test{first}", f"test_{first}"), (f"Test{first}", f"test_{second}"), (f"Test{first}.TestInner", f"test_{first}"),
              ("", f"test_{first}"), ("", f"test_{second}"), (f"Machine{first}", "runTest")}
    assert set(inventory.listing({path: text}, ()).tests) == {f"{path} :: {f'{p}.{n}'.strip('.')}" for p, n in places}
    group, name = data.draw(st.sampled_from(sorted(places)))
    place = f"{module}.{group}".strip(".")
    test = f"{path} :: {f'{group}.{name}'.strip('.')}"
    # pytest started in the folder below names the module without the folder above.
    for shown in (place, place.removeprefix("top.")):
        only({path: text}, test, row(shown, name + case), row(f"{shown}x", name + case), row(shown, f"{name}x"),
             row(f"x{shown}", name), row(shown.split(".")[-1] if group else "", name))
    # The same file in a second folder: the full place decides, and the short one cannot.
    twin = f"other/{path.removeprefix('top/')}"
    files = {path: text, twin: text}
    only(files, test, row(place, name))
    counted, kinds, _ = outcome(files, [row(place.removeprefix("top."), name)])
    assert not counted and set(kinds) == {"ambiguous test"} and test in kinds["ambiguous test"][0]


@given(folders, two, st.sampled_from("'\"`"), st.sampled_from(["it", "test", "it.only", "test.concurrent.skip"]),
       st.sampled_from(["describe", "test.describe", "suite", "describe.each([[1, 2], [3, 4]])"]),
       st.sampled_from([" > ", " › ", " "]), st.booleans())
def test_a_javascript_test_is_found_by_its_file_and_titles(folder, tests, quote, call, group, between, split):
    # rule: R-trust-1
    first, second = tests
    path = f"top/{folder}{first}.test.tsx"
    text = f"""import {{ it, test }} from "vitest";
test.beforeEach(async () => {{ await run(second); }});
{group}({quote}The \\{quote}{first}\\{quote}{quote}, () => {{
  // it("was here", run);
  {call}({quote}does\\n  {second}{quote}, async () => {{ test.skip(run(), 'later'); expect(run()).toBe(1); }}, 500);
}});
it("alone", () => {{}});
"""
    shown = f"The {quote}{first}{quote}"
    assert inventory.listing({path: text}, ()).tests == [f"{path} :: {shown} > does {second}", f"{path} :: alone"]
    title = f"{shown}{between}does   {second}"
    file = path if split else path.removeprefix("top/")
    test = f"{path} :: {shown} > does {second}"
    only({path: text}, test, row(file, title), row(file, f"{title}x"), row(f"x{file}", title), row(file, f"does {second}"))
    only({path: text}, test, row(f"/r/{path}", title), row(f"/elsewhere/{path}", title))
    # jest-junit gives the file on its own, and can leave the groups to the class name.
    only({path: text}, test, row(shown, f"does {second}", file=file), row(shown, f"does {second}", file=f"x{file}"))
    # Two files that the short path cannot tell apart.
    twin = f"other/{path.removeprefix('top/')}"
    counted, kinds, _ = outcome({path: text, twin: text}, [row(path.removeprefix("top/"), title)])
    assert not counted and set(kinds) == {"ambiguous test"}
    for unnamed in (f"const run = {call.split('.')[0]};\n", "it(title, () => {});\n", "test('a' + b, () => {});\n"):
        assert inventory.listing({path: text + unnamed}, ()).unread == [path]


@given(two, st.sampled_from([
    ("describe({b}, () => {{ it('does {a}', run); }});", "* > does {a}", "Group {b} > does {a}", "Group > does not {a}"),
    ("for (const x of xs) it(`does ${{x}} {a}`, run);", "does ${{x}} {a}", "does 1 {a}", "does 1 {a} too"),
    ("it.each([[1, 2]])('{a} + %i = $sum (now)', run);", "{a} + %i = $sum (now)", "{a} + 1 = 3 (now)", "{a} + 1 = 3 now"),
    ("it.each`x\n${{1}}`('{a} is $x', run);", "{a} is $x", "{a} is 1", "{b} is 1"),
    ("it('{a} costs $five', run);", "{a} costs $five", "{a} costs $five", "{a} costs 5")]))
def test_a_title_with_parts_filled_in_is_found_by_what_is_written_out(words, case):
    # rule: R-trust-1
    text, name, shown, other = (part.format(a=words[0], b=words[1]) for part in case)
    path = "a/b.test.js"
    literal = "it('{} {}', run);\n".format(*words)
    only({path: literal + text + "\n"}, f"{path} :: {name}", row(path, shown), row(path, other), row("a/c.test.js", shown))
    # One title fits two patterns, unless one of them is written out in full.
    both = f"it.each([1])('{words[0]} %s', run);\nit.each([2])('%s {words[1]}', run);\n"
    title = " ".join(words)
    assert set(outcome({path: both}, [row(path, title)])[1]) == {"ambiguous test"}
    only({path: both + literal}, f"{path} :: {title}", row(path, title))


@given(names, st.lists(st.tuples(st.sampled_from(STATUS), st.booleans()), min_size=1, max_size=4))
def test_every_row_of_a_test_is_judged_and_none_is_counted_twice(name, tries):
    # rule: R-trust-1
    files = {"test_a.py": f"def test_{name}(): pass\ndef test_{name}(): pass\n"}
    test = f"test_a.py :: test_{name}"
    assert inventory.listing(files, ()).tests == [test, f"{test} (2)"]
    rows = [(row("test_a", f"test_{name}[{n}]"), status) for n, (status, _) in enumerate(tries)]
    counted, kinds, _ = outcome(files, rows)
    worst = next(s for s in ("error", "failed", "skipped", "passed") if s in {status for status, _ in tries})
    assert counted == {test: [worst]} and not kinds
    assert outcome(files, rows + rows[:1])[1] == {"repeated test": [f"test_a :: test_{name}[0]"]}
    filed = [({**attributes, "file": "x.py"}, status) for attributes, status in rows[:1] * 2]
    assert outcome(files, filed)[1] == {"repeated test": [f"x.py :: test_{name}[0]"]}
    # The same test on two machines or in two browsers has a row for each.
    one, two_hosts = (junit(rows).replace("<testsuite ", f'<testsuite hostname="{host}" ') for host in "ab")
    both = inventory.cases(one) + inventory.cases(two_hosts)
    assert inventory.compare(inventory.listing(files, ()), both, "/r")[1] == []


@given(names, st.sampled_from(["flakyFailure", "flakyError"]))
def test_a_row_says_when_it_passed_on_a_second_try(name, mark):
    # rule: R-trust-1
    files = {"test_a.py": f"def test_{name}(): pass\n"}
    attributes = [(row("test_a", f"test_{name}[{n}]"), "passed") for n in range(2)]
    report = junit(attributes).replace("></testcase>", f"><{mark}/></testcase>", 1)
    found, _ = inventory.compare(inventory.listing(files, ()), inventory.cases(report), "/r")
    assert [r["statuses"] for r in found] == [["failed", "passed"]]


@given(names, st.sampled_from([
    "", "{}", "<testsuites>", "<{}/>", "<html><testsuite/></html>", '<!DOCTYPE a [<!ENTITY b "{}">]><testsuites/>',
    "<!DOCTYPE {}><testsuites/>"]))
def test_what_is_not_a_report_is_refused(name, text):
    # rule: R-trust-1
    with pytest.raises(ValueError):
        inventory.cases(text.replace("{}", name))
    assert inventory.cases(junit([(row(name, name), "passed")]).replace("testsuites", "testsuite")) != []


@pytest.mark.parametrize("case", [
    ("tests/{}.rb", "assert run\n", True), ("tests/{}.rb", "run\n", False), ("lib/{}.rb", "assert run\n", False),
    ("tests/{}.json", "assert\n", False), ("tests/test_{}.json", "x\n", False), ("test/{}", "#!/bin/sh\nassert x\n", True),
    ("test/{}", "assert x\n", False), ("{}/test.sh", "x\n", True), ("{}_spec.lua", "x\n", True), ("ci/{}_test.sh", "x\n", False),
    ("src/{}.py", "def test_a(): pass\n", False), ("tests/conftest.py", "def test_{}(:\n", False)])
@given(name=names)
def test_a_file_that_may_hold_tests_nobody_can_list_is_named(case, name):
    # rule: R-trust-1
    path, text, unread = case
    path = path.format(name)
    listed = inventory.listing({path: text.format(name)}, ("ci/*",))
    assert listed.unread == [path] * unread and not listed.tests
    # One file does not hide the next.
    more = {path: text.format(name), "tests/zz.py": "def test_z(:\n", "tests/zzz.lua": "assert x\n",
            "tests/zzzz.py": "def test_a(): pass"}
    listed = inventory.listing(more, ("ci/*",))
    assert set(listed.unread) == {"tests/zz.py", "tests/zzz.lua", *[path] * unread}
    assert listed.tests == ["tests/zzzz.py :: test_a"]
    # Whatever the listing would name has to be read in the first place.
    assert inventory.wanted(path) or not unread
    for needed in (f"a/{name}/go.mod", f"a/b/{name}.Tests.ps1", f"{name}/go.mod", f"{name}/Cargo.toml", f"src/{name}.rs", f"{name}/test_{name}.py", f"{name}.spec.lua"):
        assert inventory.wanted(needed)
    assert not inventory.wanted(f"src/{os.path.basename(name)}.py")
