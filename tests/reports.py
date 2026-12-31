"""Test files and the JUnit reports their runners write, in the shapes pytest, vitest, jest-junit, gotestsum and nextest use."""
from xml.sax.saxutils import quoteattr

RUNNERS = ("pytest", "vitest", "jest", "gotestsum", "nextest")
RESULTS = {"passed": "", "failed": "<failure/>", "error": "<error/>", "skipped": "<skipped/>"}
MANIFESTS = {"go.mod": "module example.com/m\n", "Cargo.toml": '[package]\nname = "krate"\n'}


def suite(runner, folder, names):
    """({path: text} of a file holding these tests, [(test id, attributes of its report row)])."""
    first, rest = names[0], names[1:]
    group = f"Test{folder}"
    if runner == "pytest":
        path, place = f"{folder}/test_{folder}.py", f"{folder}.test_{folder}"
        text = "import pytest\n" + "".join(f"\n\ndef test_{n}():\n    assert run_{n}()\n" for n in rest)
        text += f"\n\nclass {group}:\n    @pytest.mark.parametrize('v', [1])\n    def test_{first}(self, v):\n        assert v\n"
        rows = [(f"{group}.test_{first}", f"{place}.{group}", f"test_{first}[a[1]]")]
        rows += [(f"test_{n}", place, f"test_{n}") for n in rest]
    elif runner in ("vitest", "jest"):
        path = f"{folder}/{folder}.test.ts"
        text = f"describe('{group}', () => {{\n  it.each([[1, 2]])('{first} %i', () => {{ expect(run()).toBe(1); }});\n"
        text += "".join(f"  it('{n}', () => {{ expect(run()).toBe(1); }});\n" for n in rest) + "});\n"
        shown = [(f"{first} %i", f"{first} 7")] + [(n, n) for n in rest]
        rows = [(f"{group} > {title}", path, f"{group} > {name}") if runner == "vitest" else (f"{group} > {title}", f"{group} {name}", f"{group} {name}")
                for title, name in shown]
    elif runner == "gotestsum":
        path = f"{folder}/{folder}_test.go"
        text = f"package {folder}\n\nfunc TestMain(m *testing.M) {{ m.Run() }}\n"
        text += "".join(f"\nfunc Test_{n}(t *testing.T) {{\n\tt.Fail()\n}}\n" for n in names)
        rows = [(f"Test_{n}", f"example.com/m/{folder}", f"Test_{n}") for n in names]
    else:
        path = f"src/{folder}.rs"
        text = "pub fn run() {}\n\n#[cfg(test)]\nmod checks {\n" + "".join(
            f"    #[test]\n    fn {n}() {{ assert!(run()); }}\n" for n in names) + "}\n"
        rows = [(f"checks::{n}", "krate", f"{folder}::checks::{n}") for n in names]
    # jest-junit names the file only in an attribute of its own.
    extra = {"file": path} if runner == "jest" else {}
    return {path: text, **MANIFESTS}, [(f"{path} :: {test}", {"classname": place, "name": name, **extra})
                                       for test, place, name in rows]


def junit(rows):
    """The report for [(attributes, status)]."""
    cases = "".join("<testcase {}>{}</testcase>".format(
        " ".join(f"{k}={quoteattr(v)}" for k, v in attributes.items()), RESULTS[status]) for attributes, status in rows)
    return f'<?xml version="1.0"?><testsuites><testsuite name="s">{cases}</testsuite></testsuites>'
