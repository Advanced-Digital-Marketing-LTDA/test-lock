"""R-lock-1 and R-lock-2 for Go tests and product code."""
from hypothesis import given
from hypothesis import strategies as st
from strategies import RULE, names, numbers
from testlock.change import Change, check


def go_test(name, bound, extra="", kind="quick"):
    if kind == "fuzz":
        return (f"// rule: {RULE}\nfunc Fuzz{name.title()}(f *testing.F) {{\n\tf.Fuzz(func(t *testing.T, v int) {{\n{extra}"
                f"\t\tif run(v) > {bound} {{\n\t\t\tt.Error(v)\n\t\t}}\n\t}})\n}}\n")
    checker = "quick.Check" if kind == "quick" else "rapid.Check"
    return (f"// rule: {RULE}\nfunc Test{name.title()}(t *testing.T) {{\n\tproperty := func(v int) bool {{\n{extra}"
            f"\t\treturn run(v) <= {bound}\n\t}}\n\tif err := {checker}(property, nil); err != nil {{\n\t\tt.Error(err)\n\t}}\n}}\n")


def rules_in(old, new, name):
    return {v.rule for v in check([Change(f"pkg/{name}_test.go", old, new)], rule_ids={RULE})}


kinds = st.sampled_from(["quick", "rapid", "fuzz"])


@given(name=names, bound=numbers, kind=kinds)
def test_a_go_property_is_accepted_and_then_frozen(name, bound, kind):
    # rule: R-lock-2
    text = go_test(name, bound, kind=kind)
    assert rules_in(None, text, name) == set()
    assert rules_in(text, go_test(name, bound + 1, kind=kind), name) == {2}


@given(name=names, bound=numbers, kind=kinds,
       cheat=st.sampled_from([(11, "\t\tt.Skip()\n"), (11, "\t\tt.Skipf(\"x\")\n"), (7, "\t\tif v > 3 {\n\t\t\treturn\n\t\t}\n")]))
def test_a_weakened_go_property_is_reported(name, bound, kind, cheat):
    # rule: R-lock-1
    number, extra = cheat
    assert number in rules_in(None, go_test(name, bound, extra, kind), name)


@given(name=names, bound=numbers)
def test_a_go_test_of_one_example_is_reported(name, bound):
    # rule: R-lock-1
    text = f"// rule: {RULE}\nfunc Test{name.title()}(t *testing.T) {{\n\tif run({bound}) != {bound} {{\n\t\tt.Fail()\n\t}}\n}}\n"
    assert 21 in rules_in(None, text, name)
