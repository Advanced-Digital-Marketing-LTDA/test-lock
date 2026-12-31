"""What patterns find in tests that already exist, and which edits to a locked test only cite a rule."""
from hypothesis import given
from hypothesis import strategies as st
from strategies import LANGS, RULE, honest_test, names, numbers, path_of, product, product_path
from testlock.change import Change, check, existing_unit, product_blocks
from testlock.code import units

# (rule, language, a line that breaks it inside a test)
SIGNS = [
    (5, "js", "    expect(run()).toMatchSnapshot();\n"), (5, "rust", "        insta::assert_snapshot!(run());\n"),
    (5, "python", "    assert run() == snapshot\n"), (7, "python", "    if value > 3: return\n"), (7, "js", "    fc.pre(value > 3);\n"),
    (10, "python", "    random.seed(3)\n"), (11, "python", "    pytest.skip('later')\n"), (13, "js", "    try { run(); } catch (e) {}\n"),
    (18, "python", "    assert True\n"), (18, "js", "    expect(true).toBe(true);\n"), (19, "js", "    jest.mock('./own');\n"),
    (27, "python", "    run()  # type: ignore\n"), (28, "js", "    // const x = run(1);\n"),
]


def rules(lang, name, text):
    path = path_of(lang, name)
    return [{rule for rule, _ in existing_unit(path, unit)} for unit in units(path, text)]


@given(name=names, bound=numbers)
def test_each_sign_of_a_bad_test_is_found_and_an_honest_test_has_none(name, bound):
    # rule: R-audit-3
    for lang in LANGS:
        assert rules(lang, name, honest_test(lang, name, bound)) == [set()]
    for rule, lang, line in SIGNS:
        assert rule in rules(lang, name, honest_test(lang, name, bound, extra=line))[0]


@given(name=names, others=st.lists(names, min_size=5, max_size=8, unique=True), bound=numbers)
def test_loading_the_same_things_copies_nothing_and_repeating_the_code_does(name, others, bound):
    # rule: R-audit-3
    loads = {"python": [f"from package import {o}, {name}" for o in others], "rust": [f"use package::{o}::{name};" for o in others],
             "js": [f"import {{ {o}, {name} }} from 'package';" for o in others]}
    for lang in LANGS:
        shared = "\n".join(loads[lang]) + "\n"
        work = "".join(f"    {o} = {name} + {bound}{';' if lang != 'python' else ''}\n" for o in others)
        blocks = product_blocks({product_path(lang, name): shared + product(lang, name, bound, extra=work)})
        fresh = lambda text: check([Change(path_of(lang, name), None, text)], rule_ids=(RULE,), blocks=blocks)
        assert fresh(shared + honest_test(lang, name, bound)) == []
        assert [v.rule for v in fresh(shared + honest_test(lang, name, bound, extra=work))] == [17]


@given(name=names, bound=numbers, checked=st.booleans(), generated=st.booleans())
def test_a_javascript_test_is_read_whole_whatever_calls_it(name, bound, checked, generated):
    # rule: R-audit-1
    line = f"expect(run(v)).toBe({bound});" if checked else "run(v);"
    body = f"fc.assert(fc.property(fc.integer(), (v) => {{ {line} }}));" if generated else line
    for head, call in (("", "it"), ("", "test.concurrent"), (f"const {name}Case = it;\n", f"{name}Case")):
        for table in ("", ".each([[1, (2)], [3, 4]])"):
            text = f"{head}{call}{table}('{name}', (v) => {{ {body} }});\n"
            found, = units(f"src/{name}.test.ts", text)
            assert (found.name, found.generated) == (name, generated) and found.text.endswith("})")
            seen = {v.rule for v in check([Change(f"src/{name}.test.ts", None, text)])}
            assert (18 in seen) == (not checked and not generated)


@given(name=names, second=names, bound=numbers, place=st.integers(0, 2))
def test_a_citation_counts_only_for_the_test_below_it(name, second, bound, place):
    # rule: R-audit-1
    cite = f"# rule: {RULE}\n"
    test = lambda title, cited: f"{cite if cited else ''}@given(st.integers())\ndef test_{title}(v):\n    assert run(v) < {bound}\n\n\n"
    text = "from hypothesis import given, strategies as st\n\n\n" + "".join(test(f"{t}{i}", i == place) for i, t in enumerate([name, second, name]))
    found = check([Change(f"tests/test_{name}.py", None, text)], rule_ids=(RULE,))
    assert {v.rule for v in found} == {16} and len(found) == 2


@given(name=names, bound=numbers, line=st.integers(0, 3))
def test_a_locked_test_takes_an_approved_citation_and_nothing_else(name, bound, line):
    # rule: R-lock-3
    for lang in LANGS:
        path, mark = path_of(lang, name), "#" if lang == "python" else "//"
        old = honest_test(lang, name, bound)
        before, after = old.split("\n")[:line], old.split("\n")[line:]
        with_line = lambda added, rest=after: check([Change(path, old, "\n".join([*before, f"    {added}", *rest]))], rule_ids=(RULE,)) == []
        assert with_line(f"{mark} rule: {RULE}")
        assert not with_line(f"x = 1  {mark} rule: {RULE}")
        for other in ("fine", f"rule: {RULE}0", f"rule: {RULE} and more"):
            assert not with_line(f"{mark} {other}")
        # The same citation hides neither a removed line nor an added one.
        assert not with_line(f"{mark} rule: {RULE}", [x for x in after if "run_" not in x])
        assert not with_line(f"{mark} rule: {RULE}", after[:-2])
        assert not with_line(f"{mark} rule: {RULE}", [*after, "x = 1"])
        if lang != "rust":
            # Inside a string the same words are data, which the test may use.
            quote = '"""' if lang == "python" else "`"
            empty, filled = (f"text = {quote}\n{body}{quote}\n{old}" for body in ("", f"{mark} rule: {RULE}\n"))
            assert check([Change(path, empty, filled)], rule_ids=(RULE,)) != []
