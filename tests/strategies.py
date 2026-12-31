"""Generated repositories' files: honest tests and product code in Python, Rust and TypeScript."""
import keyword

from hypothesis import strategies as st

RULE = "R-x-1"
LANGS = ("python", "rust", "js")

# The last four are what rule 28 reads as a placeholder in a comment.
names = st.from_regex(r"[a-z]{3,8}", fullmatch=True).filter(
    lambda n: not keyword.iskeyword(n) and n not in {"test", "mock", "seed", "retry", "assume", "flaky", "todo", "fixme", "xxx", "hack"})
numbers = st.integers(min_value=1000, max_value=99999)


def path_of(lang, name):
    return {"python": f"tests/test_{name}.py", "rust": f"crates/a/tests/{name}.rs", "js": f"src/{name}.test.ts"}[lang]


def product_path(lang, name):
    return {"python": f"src/{name}.py", "rust": f"crates/a/src/{name}.rs", "js": f"src/{name}.ts"}[lang]


def honest_test(lang, name, bound, extra="", head="", cite=RULE):
    """A test over generated inputs that cites a rule. `extra` goes in the body, `head` before the test."""
    if lang == "python":
        return (f"from hypothesis import given, strategies as st\n\n{head}# rule: {cite}\n@given(st.integers(0, {bound}))\n"
                f"def test_{name}(value):\n{extra}    assert run_{name}(value) <= {bound}\n"
                f"    assert run_{name}(value) == run_{name}(value + 0)\n")
    if lang == "rust":
        return (f"proptest! {{\n    {head}// rule: {cite}\n    #[test]\n    fn {name}(value in 0..{bound}) {{\n{extra}"
                f"        prop_assert!(run_{name}(value) <= {bound});\n"
                f"        prop_assert_eq!(run_{name}(value), run_{name}(value + 0));\n    }}\n}}\n")
    return (f"{head}// rule: {cite}\nit('{name}', () => {{\n  fc.assert(fc.property(fc.integer({{ max: {bound} }}), (value) => {{\n"
            f"{extra}    expect(run_{name}(value)).toBeLessThan({bound});\n    expect(run_{name}(value)).toEqual(run_{name}(value));\n"
            f"  }}));\n}});\n")


def product(lang, name, bound, extra=""):
    if lang == "python":
        return f"def run_{name}(value):\n{extra}    return min(value, {bound})\n"
    if lang == "rust":
        return f"pub fn run_{name}(value: u32) -> u32 {{\n{extra}    value.min({bound})\n}}\n"
    return f"export function run_{name}(value) {{\n{extra}  return Math.min(value, {bound});\n}}\n"
