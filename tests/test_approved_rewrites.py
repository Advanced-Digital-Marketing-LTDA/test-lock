"""R-lock-1 and R-lock-6: an existing test the owner approved may change beside product code, and no other may."""
from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO, locked_repo, put
from strategies import LANGS, RULE, honest_test, names, numbers, path_of, product, product_path
from test_hooks import event, refused
from testlock.change import Change, check

langs = st.sampled_from(LANGS)


def refuses_product_code(changes, **options):
    return 22 in {v.rule for v in check(changes, rule_ids={RULE}, **options)}


@given(lang=langs, code=names, bound=numbers, deleted=st.booleans(),
       tests=st.dictionaries(names, st.booleans(), min_size=1, max_size=4))
def test_only_unapproved_test_edits_count_beside_product_code(lang, code, bound, deleted, tests):
    # rule: R-lock-1
    moved = Change(product_path(lang, code), product(lang, code, bound), product(lang, code, bound + 1))
    edits = [Change(path_of(lang, n), honest_test(lang, n, bound), None if deleted else honest_test(lang, n, bound + 1))
             for n in tests]
    approved = {path_of(lang, n) for n, yes in tests.items() if yes}
    left = not all(tests.values())
    assert refuses_product_code([moved, *edits], approved=approved) == left
    # Approving the product file says nothing about the tests.
    assert refuses_product_code([moved, *edits], approved=approved | {moved.path}) == left
    # A test-only job refuses product code whatever was approved.
    assert refuses_product_code([moved, *edits], approved=approved, tests_only=True)


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, theirs=st.booleans())
def test_a_commit_opens_once_the_owner_approves_the_edited_test(lang, name, bound, theirs):
    # rule: R-lock-6
    with locked_repo(lang, name, bound) as root:
        put(root, product_path(lang, name), product(lang, name, bound + 1))
        put(root, path_of(lang, name), honest_test(lang, name, bound + 1))
        commit = event(root, "Bash", {"command": "git commit -am x"})
        assert refused("pre-tool-use", commit)
        path = path_of(lang, name if theirs else name + "x")
        assert not refused("user-prompt", event(root, "", {}, "UserPromptSubmit", prompt=f"approve test-lock: {path}"))
        assert refused("pre-tool-use", commit) != theirs
