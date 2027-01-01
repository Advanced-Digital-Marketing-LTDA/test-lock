"""A stopped audit goes on from its saved runs, and narrowing the runs it makes changes nothing it finds."""
import contextlib
import io
import json
import os
import sys

from audited import COMMAND, KINDS, REPORT, product, repository
from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO, git, put
from strategies import names
from testlock import audit, breaks, cli

# Like audited.RUNNER, but a file that does not load loses only its own tests, as with real runners. It notes which
# test files each run held.
RUNNER = '''import glob, importlib.util, os, sys
sys.path[:0] = ["src", "tests"]
rows, bad = [], 0
files = sorted(glob.glob("tests/test_*.py"))
with open(os.environ["RUN_LOG"], "a") as log:
    log.write(" ".join(files) + "\\n")
for path in files:
    place = path[:-3].replace("/", ".")
    spec = importlib.util.spec_from_file_location(place, path)
    module = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(module)
    except Exception:
        bad = 1
        continue
    sys.modules[place] = module
    for name, test in sorted(vars(module).items()):
        if name.startswith("test_"):
            try:
                test()
                mark = ""
            except Exception:
                mark, bad = "<failure/>", 1
            rows.append(f'<testcase classname="{place}" name="{name}">{mark}</testcase>')
open("out.xml", "w").write("<testsuite>" + "".join(rows) + "</testsuite>")
sys.exit(bad)
'''
# The model is an outside service. This stands in for its command line and notes each question.
MODEL = '''#!{python}
import json, os, sys
question = sys.stdin.read()
with open(os.environ["MODEL_LOG"], "a") as log:
    log.write(json.dumps(question.split("=== test file: ")[1].split(" ===")[0]) + "\\n")
names = json.loads(question.split("Tests to judge:\\n", 1)[1].split("\\n\\n===", 1)[0])
print(json.dumps({{"structured_output": {{"judged": names, "findings": []}}}}))
'''
# Any limit on a job's time, in minutes. With none at all, a job stops after its first new result.
limits = st.one_of(st.just(0.0), st.floats(0.001, 0.02))


@st.composite
def modules(draw, least=1):
    """[(module name, kind of test, whether its file calls the code as it loads, whether it needs the file before it)]"""
    chosen = draw(st.lists(names, min_size=least, max_size=3, unique=True))
    return sorted((n, draw(st.sampled_from(["honest", "smoke", "blind"])), draw(st.booleans()), draw(st.booleans())) for n in chosen)


@contextlib.contextmanager
def environment(values):
    old = {key: os.environ.get(key) for key in values}
    try:
        for key, value in values.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        yield
    finally:
        for key, value in old.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


@contextlib.contextmanager
def suite(parts, by):
    """A repository with one product file and one test file for each part."""
    with repository(parts[0][0], by, []) as root, environment({"RUN_LOG": os.path.join(os.path.dirname(root), "runs"),
                                                              "MODEL_LOG": os.path.join(os.path.dirname(root), "asked")}):
        put(root, "r.py", RUNNER)
        for number, (name, kind, loads, leans) in enumerate(parts):
            put(root, f"src/own_{name}.py", product(name, by))
            # A test that leans passes only after the file before its own has loaded.
            needs = f"    assert 'tests.test_{parts[number - 1][0]}' in sys.modules\n" if leans and number else ""
            loaded = f"TOP = run_{name}({by})\n" if loads else ""
            put(root, f"tests/test_{name}.py", f"import sys\nfrom gen import given\nfrom own_{name} import run_{name}\n{loaded}"
                # The function's name holds no other file's name, whatever names were drawn.
                f"\n\n@given(range({by}, {by} + 5))\ndef test_{kind}_of_{name}(value):\n{needs}" + KINDS[kind][0].format(name=name, by=by))
        git(root, "add", "-A")
        git(root, "commit", "-qm", "suite")
        yield root


def lines(variable):
    if not os.path.exists(os.environ[variable]):
        return []
    with open(os.environ[variable]) as handle:
        return handle.read().splitlines()


def taken(variable):
    """The lines noted since the last time."""
    found = lines(variable)
    if found:
        os.remove(os.environ[variable])
    return found


def command_line(*argv):
    """(exit code, what was printed)."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main(list(argv))
    return code, out.getvalue()


@contextlib.contextmanager
def home_of(root, name):
    """A HOME of its own, which holds the audit's saved results, with the stand-in model on the PATH."""
    home = os.path.join(os.path.dirname(root), name)
    put(home, "bin/claude", MODEL.format(python=sys.executable))
    os.chmod(os.path.join(home, "bin/claude"), 0o700)
    with environment({"HOME": home, "PATH": f"{home}/bin:{os.environ['PATH']}", "CLAUDE_CONFIG_DIR": None}):
        yield


@IN_A_REPO
@given(parts=modules(), by=st.integers(2, 99), limit=limits)
def test_an_audit_stopped_again_and_again_ends_as_one_left_to_run(parts, by, limit):
    # rule: R-audit-2
    with suite(parts, by) as root:
        audit_it = ("audit", root, "--test", COMMAND, "--junit", REPORT)
        with home_of(root, "whole"):
            whole = command_line(*audit_it)
        runs, asked = len(taken("RUN_LOG")), taken("MODEL_LOG")
        jobs = []
        with home_of(root, "stopped"):
            while not jobs or jobs[-1][0] == 3:
                # Each job adds at least one saved result, so there are no more jobs than results.
                assert len(jobs) <= runs + len(parts)
                jobs.append(command_line(*audit_it, "--stop-after", str(limit)))
        assert jobs[-1] == whole
        assert len(jobs) > 1 or limit > 0
        # Only the run of the untouched code may be made again, once in each later job.
        assert 0 <= len(taken("RUN_LOG")) - runs <= len(jobs) - 1
        assert sorted(taken("MODEL_LOG")) == sorted(asked) and len(asked) == len(parts)
        assert git(root, "status", "--porcelain") == ""


@IN_A_REPO
@given(parts=modules(), by=st.integers(2, 99), owner=names, pin=st.from_regex(r"[0-9a-f]{40}", fullmatch=True))
def test_a_paused_install_writes_nothing(parts, by, owner, pin):
    # rule: R-audit-5
    with suite(parts, by) as root, home_of(root, "paused"):
        head = git(root, "rev-parse", "HEAD")
        code, _ = command_line("install", root, "--base", "main", "--test", COMMAND, "--mutation", COMMAND, "--setup", "true",
                               "--owner", owner, "--pin", pin, "--junit", REPORT, "--min-score", "0.8", "--stop-after", "0")
        assert code == 3
        assert git(root, "status", "--porcelain") == "" and git(root, "rev-parse", "HEAD") == head


@IN_A_REPO
@given(parts=modules(least=2), by=st.integers(2, 99))
def test_narrowing_the_runs_of_a_split_changes_nothing_the_breaks_show(parts, by):
    # rule: R-audit-2
    with suite(parts, by) as root:
        source = audit.Source(root, ("r.py",))
        outcomes, held = [], []
        for focused in (False, True):
            copy = breaks.Copy(root, COMMAND, [REPORT], source.product, source.listed)
            try:
                if focused:
                    copy.focus = audit.focuser(source, COMMAND)
                passing = [i for i, status in copy.run()[0].items() if status == "passed"]
                try:
                    outcomes.append(breaks.trial(copy, passing))
                except breaks.CannotJudge as refused:
                    # What the audit refuses to judge, it must refuse for the same reason.
                    outcomes.append(str(refused))
            finally:
                copy.close()
            held.append({len(line.split()) for line in taken("RUN_LOG")})
        assert outcomes[0] == outcomes[1]
        assert held[0] == {len(parts)}
        # The files that load the code lose their tests when it crashes. While those are told apart, no other file
        # runs, except one that a losing file leans on, directly or through another.
        needed = {number for number, (_, _, loads, _) in enumerate(parts) if loads}
        for number in range(len(parts) - 1, 0, -1):
            if number in needed and parts[number][3]:
                needed.add(number - 1)
        if needed and len(needed) < len(parts):
            assert min(held[1]) < len(parts)
