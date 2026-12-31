"""In a locked repository only the listed tests can change, and what replaces them catches what they caught."""
import json

from audited import COMMAND, HEAD, REPORT, one_test, repository
from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO, git, put
from strategies import names
from testlock.audit import Finding, Report, Source, listed_tests, rewrites
from testlock.repo import LIST, SETTINGS_FILE, Repo, digest

RULE = "R-one-1"


def lock(root, path, kinds, fix="rewrite"):
    """The base branch: locked, with an approved rule and these tests on the owner's list."""
    units = {t.split(" :: ")[1]: u.text for t, u in Source(root).units.items() if t.startswith(f"{path} ::")}
    rows = [{"path": path, "test": f"test_{k}", "digest": digest(units[f"test_{k}"]), "rules": [20], "fix": fix} for k in kinds]
    put(root, ".test-lock/config.json", json.dumps({"base_branch": "main", "test_command": COMMAND, "mutation_command": "true",
                                                    "judge_globs": [], "junit": [REPORT]}))
    put(root, ".test-lock/rules/one.md", f"- {RULE}: it holds.\n")
    put(root, LIST, json.dumps({"tests": rows}))
    put(root, SETTINGS_FILE, "{}\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "lock")
    git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
    git(root, "checkout", "-qb", "work")


@IN_A_REPO
@given(name=names, by=st.integers(2, 99), first=st.booleans(), fix=st.sampled_from(["rewrite", "merge", "delete"]))
def test_only_the_listed_tests_can_change(name, by, first, fix):
    # rule: R-audit-6
    path = f"tests/test_{name}.py"
    good, bad = one_test("honest", name, by), one_test("smoke", name, by)
    better = one_test("honest", name, by, cite=RULE, title="smoke")
    order = lambda *two: HEAD.format(name=name) + "".join(two if first else reversed(two))
    with repository(name, by, [good, bad] if first else [bad, good]) as root:
        lock(root, path, ["smoke"], fix)
        allowed = lambda text: Repo(root).violations(overrides={path: text}) == []
        assert allowed(order(good, better))
        assert allowed(order(good, "")) == (fix == "delete")
        assert not allowed(order(good.replace("value + 1", "value + 2"), better))
        assert not allowed(order("", better))
        # A listed test that is rewritten has to be as good as a new one.
        assert not allowed(order(good, bad + "    value = 2\n"))
        assert not allowed(order(good, better).replace("import given, later\n", "import given\n"))
        # Once the fix is on the base branch, the test is locked like any other.
        put(root, path, order(good, better))
        git(root, "commit", "-qam", "fix")
        git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
        assert not allowed(order(good, better.replace("value + 1", "value + 2")))


@IN_A_REPO
@given(name=names, by=st.integers(2, 99), left=st.booleans())
def test_the_change_that_fixes_the_last_listed_test_locks_the_file_again(name, by, left):
    # rule: R-audit-6
    path = f"tests/test_{name}.py"
    better, blind = one_test("honest", name, by, cite=RULE, title="smoke"), one_test("blind", name, by)
    with repository(name, by, [one_test("smoke", name, by), blind]) as root:
        lock(root, path, ["smoke", "blind"] if left else ["smoke"])
        put(root, path, HEAD.format(name=name) + better + blind)
        git(root, "commit", "-qam", "fix")
        clean = lambda: Repo(root, base="main", head="HEAD").violations() == []
        assert clean() == left
        again = Repo(root).relocked()
        assert (f"Edit(/{path})" in again) != left
        assert Repo(root).violations(overrides={SETTINGS_FILE: again + "\n"}) != []
        put(root, SETTINGS_FILE, again + "\n")
        git(root, "commit", "-qam", "lock again, and more")
        assert not clean()
        if not left:
            put(root, SETTINGS_FILE, again)
            git(root, "commit", "-qam", "lock again")
            assert clean()


@IN_A_REPO
@given(name=names, by=st.integers(2, 99), weaker=st.booleans(), fix=st.sampled_from(["rewrite", "merge"]))
def test_a_rewrite_catches_every_break_the_old_test_caught(name, by, weaker, fix):
    # rule: R-audit-6
    path, step = f"tests/test_{name}.py", f"assert run_{name}(value + 1) - run_{name}(value) == {by}"
    # The old test notices every change of the result. The strong new one does too, and the weak one sees only its direction.
    old = one_test("honest", name, by, title="old").replace(step, f"assert run_{name}(value) == value * {by} + 1")
    strong = one_test("honest", name, by, cite=RULE, title="new") + f"    assert run_{name}(0) == 1\n"
    weak = one_test("honest", name, by, cite=RULE, title="new").replace(step, f"assert run_{name}(value + 1) > run_{name}(value)")
    with repository(name, by, [old]) as root:
        lock(root, path, ["old"], fix)
        assert rewrites(root, "main") == []
        put(root, path, HEAD.format(name=name) + (weak if weaker else strong))
        assert [v.where for v in rewrites(root, "main")] == ([path] if weaker else [])


@given(rules=st.lists(st.tuples(st.sampled_from([5, 17, 20, 31]), st.sampled_from(["rewrite", "merge", "delete"])), min_size=1, max_size=4),
       others=st.sets(st.sampled_from(["clean", "kept", "needs a citation", "not judged"])))
def test_the_list_holds_the_bad_tests_and_no_others(rules, others):
    # rule: R-audit-6
    found = [Finding("a.py", "bad", rule, "r", fix) for rule, fix in rules]
    states = {("a.py", s): s for s in {"bad", *others}}
    row, = listed_tests(Report(states, found, {}, {}, {key: digest(key[1]) for key in states}))
    assert (row["path"], row["test"], row["digest"]) == ("a.py", "bad", digest("bad"))
    assert set(row["rules"]) == {rule for rule, _ in rules} and row["fix"] in {fix for _, fix in rules}
