"""A listed test is fixed by other code, not by a comment, and nothing outside the listed tests changes with it."""
import json
import string

from audited import HEAD, one_test, repository
from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO, git, put
from strategies import names
from test_opened_files import RULE, lock
from testlock.change import frame
from testlock.repo import AROUND, LIST, Repo, digest

words = st.text(string.ascii_lowercase + " ", min_size=1, max_size=30).map(lambda t: f"# {t.strip()}")


def list_as(root, change):
    """Rewrite the owner's list on the base branch."""
    with open(f"{root}/{LIST}") as handle:
        rows = json.load(handle)["tests"]
    put(root, LIST, json.dumps({"tests": change(rows)}))
    git(root, "commit", "-qam", "list")
    git(root, "update-ref", "refs/remotes/origin/main", "HEAD")


@IN_A_REPO
@given(name=names, by=st.integers(2, 99), note=st.one_of(words, st.just(f"# rule: {RULE}")), above=st.booleans(),
       fix=st.sampled_from(["rewrite", "merge", "delete"]), kind=st.sampled_from(["smoke", "blind"]), cite=st.sampled_from(["", RULE]))
def test_a_comment_does_not_fix_a_listed_test(name, by, note, above, fix, kind, cite):
    # rule: R-audit-6
    path, bad, good = f"tests/test_{name}.py", one_test(kind, name, by, cite), one_test("honest", name, by)
    spot = "@given" if above else bad.rstrip().split("\n")[-1]
    noted = bad.replace(spot, f"{note}\n{spot}" if above else f"{spot}  {note}")
    with repository(name, by, [good, bad]) as root:
        lock(root, path, [kind], fix)
        text = lambda second, first=good: HEAD.format(name=name) + first + second
        put(root, path, text(noted))
        assert Repo(root).fixed() == [] and Repo(root).violations() != []
        put(root, path, text(one_test("honest", name, by, cite=RULE, title=kind)))
        assert Repo(root).fixed() == [path]
        # A test beside it that is not listed may still get its citation.
        put(root, path, text(bad, one_test("honest", name, by, cite=RULE)))
        assert Repo(root).fixed() == [] and Repo(root).violations() == []


@IN_A_REPO
@given(name=names, by=st.integers(2, 99), rule=st.sampled_from([27, 28]), note=words)
def test_a_comment_that_is_what_is_wrong_is_fixed_by_its_removal(name, by, rule, note):
    # rule: R-audit-6
    path = f"tests/test_{name}.py"
    bad = one_test("honest", name, by) + f"    {note}\n    value = 0\n"
    with repository(name, by, [bad]) as root:
        lock(root, path, ["honest"])
        list_as(root, lambda rows: [{**row, "rules": [rule]} for row in rows])
        for cited in (False, True):
            put(root, path, HEAD.format(name=name) + (bad.replace("@given", f"# rule: {RULE}\n@given") if cited else bad))
            assert Repo(root).fixed() == []
        put(root, path, HEAD.format(name=name) + bad.replace(f"    {note}\n", ""))
        assert Repo(root).fixed() == [path]


@IN_A_REPO
@given(name=names, by=st.integers(2, 99), added=st.integers(-99, 99), last=st.booleans(), around=st.booleans())
def test_code_around_the_listed_tests_changes_only_when_it_is_listed(name, by, added, last, around):
    # rule: R-audit-6
    path, better = f"tests/test_{name}.py", one_test("honest", name, by, cite=RULE, title="smoke")
    second = f"\n\ndef run_{name}(value):\n    return value + {added}\n"
    head, good, bad = HEAD.format(name=name), one_test("honest", name, by), one_test("smoke", name, by)
    with repository(name, by, [good, bad]) as root:
        lock(root, path, ["smoke"])
        if around:
            row = {"path": path, "test": AROUND, "digest": digest(frame(path, head + good + bad)), "rules": [19], "fix": "rewrite"}
            list_as(root, lambda rows: [*rows, row])
        for fixed in (bad, better):
            text = head + good + fixed + second if last else head + second + good + fixed
            found = Repo(root).violations(overrides={path: text})
            assert (3 in {v.rule for v in found}) != around
        assert Repo(root).violations(overrides={path: head + good + better}) == []
