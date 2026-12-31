"""A small repository that is not locked, with a fast test command and one test of each kind the audit tells apart."""
import contextlib
import os
import tempfile

from repos import git, put

COMMAND, REPORT = "python3 -S r.py", "out.xml"
# Runs every test_*.py in tests/ and writes a JUnit report. It stands in for a real test runner.
RUNNER = '''import glob, importlib.util, sys
sys.path[:0] = ["src", "tests"]
rows, bad = [], 0
for path in sorted(glob.glob("tests/test_*.py")):
    place = path[:-3].replace("/", ".")
    spec = importlib.util.spec_from_file_location(place, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for name, test in sorted(vars(module).items()):
        if name.startswith("test_"):
            mark = "<skipped/>" if getattr(test, "later", False) else ""
            try:
                mark or test()
            except Exception:
                mark, bad = "<failure/>", 1
            rows.append(f'<testcase classname="{place}" name="{name}">{mark}</testcase>')
open("out.xml", "w").write("<testsuite>" + "".join(rows) + "</testsuite>")
sys.exit(bad)
'''
HELPERS = '''def given(numbers):
    def around(test):
        def run():
            for number in numbers:
                test(number)
        return run
    return around


def later(test):
    test.later = True
    return test
'''
HEAD = "from gen import given, later\nfrom own_{name} import run_{name}\n"
# {kind: (what the test does, the rule it breaks)}. None: no rule. "?": it cannot be judged.
KINDS = {
    "honest": ("    assert run_{name}(value + 1) - run_{name}(value) == {by}\n", None),
    "smoke": ("    run_{name}(value)\n", 20),
    "blind": ("    assert value + 1 > value\n", 20),
    "deaf": ("    try:\n        assert run_{name}(value + 1) > run_{name}(value)\n    except Exception:\n        value = 0\n", 20),
    "skipped": ("    assert run_{name}(value + 1) > run_{name}(value)\n", 11),
    "failing": ("    assert run_{name}(value + 1) == run_{name}(value)\n", "?"),
}


def product(name, by):
    return f"def run_{name}(value):\n    return value * {by} + 1\n"


def one_test(kind, name, by, cite="", title=None):
    mark = "@later\n" if kind == "skipped" else ""
    cited = f"# rule: {cite}\n" if cite else ""
    return f"\n\n{cited}{mark}@given(range({by}, {by} + 9))\ndef test_{title or kind}(value):\n" + KINDS[kind][0].format(name=name, by=by)


@contextlib.contextmanager
def repository(name, by, tests, unrun=()):
    """main holds the product code and these tests. `unrun` ones are in a file that the test command does not run."""
    old = {key: os.environ.get(key) for key in ("HOME", "PATH")}
    with tempfile.TemporaryDirectory() as box:
        os.environ["HOME"] = os.path.join(box, "home")
        root = os.path.realpath(os.path.join(box, "repo"))
        git(box, "init", "-q", "-b", "main", root)
        put(root, "r.py", RUNNER)
        put(root, "tests/gen.py", HELPERS)
        put(root, f"src/own_{name}.py", product(name, by))
        put(root, f"tests/test_{name}.py", HEAD.format(name=name) + "".join(tests))
        if unrun:
            put(root, f"tests/{name}_test.py", HEAD.format(name=name) + "".join(unrun))
        git(root, "add", "-A")
        git(root, "commit", "-qm", "base")
        try:
            yield root
        finally:
            os.environ.update({k: v for k, v in old.items() if v is not None})


def quiet(question):
    """A review without findings: it names every test it was given."""
    import json
    listed = question.split("Tests to judge:\n", 1)[1].split("\n\n===", 1)[0]
    return {"judged": json.loads(listed), "findings": []}
