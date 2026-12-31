"""The code around the tests of an opened file stays exactly as it is, whatever happens to the listed tests."""
from hypothesis import given, settings
from hypothesis import strategies as st
from strategies import names
from testlock.change import Opened
from testlock.code import units

# {language: (path, a helper that returns text over several lines, a test)}
SHAPES = {
    "python": ("tests/test_a.py", "def {n}():\n    if ready:\n        value = 1\n    return \"\"\"{n}\n\n{k}\"\"\"\n",
               "@given(st.integers())\ndef test_{n}(value):\n    assert run(value) > {k}\n"),
    "js": ("src/a.test.js", "function {n}() {{\n  if (ready) {{\n    value = 1;\n  }}\n  return `{n}\n\n{k}`;\n}}\n",
           "it('{n}', () => {{\n  expect(run({k})).toBe(1);\n}});\n"),
    "go": ("a_test.go", "func {n}() string {{\n\tif ready {{\n\t\tvalue = 1\n\t}}\n\treturn `{n}\n\n{k}`\n}}\n",
           "func Test{n}(t *testing.T) {{\n\tcheck(t, {k})\n}}\n"),
    "rust": ("tests/a.rs", "fn {n}() -> &'static str {{\n    if ready {{\n        value = 1;\n    }}\n    \"{n}\n\n{k}\"\n}}\n",
             "#[test]\nfn {n}() {{\n    assert!(run({k}));\n}}\n"),
}


@settings(deadline=None)
@given(lang=st.sampled_from(sorted(SHAPES)), words=st.lists(names, min_size=4, max_size=4, unique=True), number=st.integers(2, 99),
       order=st.permutations(range(4)), gaps=st.lists(st.integers(0, 3), min_size=8, max_size=8), space=st.sampled_from([" ", "\t"]))
def test_only_blank_lines_next_to_a_test_may_change_around_the_listed_tests(lang, words, number, order, gaps, space):
    # rule: R-audit-6
    path, helper, test = SHAPES[lang]
    parts = [shape.format(n=word, k=number) for shape, word in zip((helper, helper, test, test), words)]
    listed = test.format(n=words[3], k=number + 1)

    def text(parts, gaps):
        """The file. Blank lines next to a test are free, those between two helpers are not."""
        out = ""
        for place, i in enumerate(order):
            beside = place and (i > 1 or order[place - 1] > 1)
            out += "\n" * (gaps[place] if beside else 1) + parts[i]
        return out

    old = text(parts, gaps[:4])
    mine = [u.text for u in units(path, old) if words[3] in u.name]
    assert len(mine) == 1
    for fix, last in (("rewrite", listed), ("delete", "")):
        opened = Opened(old, ((mine[0], fix, False),), False)
        assert opened.lost(path, text([*parts[:3], last], gaps[4:])) is None
        for before, after in (("\n\n", "\n"), ("\n\n", f"\n{space}\n"), (f"{words[0]}\n", f"{words[0]}{space}\n"), ("value", f"{space}value")):
            assert before in parts[0]
            spoiled = parts[0].replace(before, after)
            assert opened.lost(path, text([spoiled, *parts[1:3], last], gaps[:4]))[0] == 3
