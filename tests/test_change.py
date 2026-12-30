"""R-lock-1 and R-lock-2: what the change check reports."""
import pytest
from hypothesis import given
from hypothesis import strategies as st
from strategies import LANGS, RULE, honest_test, names, numbers, product, product_path, path_of
from testlock.change import Change, check, product_blocks

langs = st.sampled_from(LANGS)


def rules_in(changes, **options):
    options.setdefault("rule_ids", {RULE})
    return {v.rule for v in check(changes, **options)}


def new_test(lang, name, bound, **parts):
    return [Change(path_of(lang, name), None, honest_test(lang, name, bound, **parts))]


def edit(lang, name, bound, change):
    old = honest_test(lang, name, bound)
    new = change(old)
    assert new != old
    return [Change(path_of(lang, name), old, new)]


def drop_line(marker):
    return lambda text: "".join(x for i, x in enumerate(text.splitlines(True))
                                if i != next(i for i, y in enumerate(text.splitlines()) if marker in y))


LIMIT = {"python": lambda b: f"<= {b}", "rust": lambda b: f"<= {b})", "js": lambda b: f"toBeLessThan({b})"}
ALSO = {"python": lambda b: f"<= {b} or value > 3", "rust": lambda b: f"<= {b} || value > 3)",
        "js": lambda b: f"toBeLessThan({b} + value)"}
ASSERT_LINE = {"python": "<=", "rust": "prop_assert!(", "js": "toBeLessThan"}
VAGUER = {"python": ("== run_", ">= run_"), "rust": ("prop_assert_eq!(", "prop_assert!("), "js": ("toEqual(", "toContain(")}
NARROW = {"python": ("st.integers(0, ", "st.integers(1, "), "rust": ("value in 0..", "value in 1.."),
          "js": ("fc.integer({ ", "fc.integer({ min: 1, ")}
ASSUME = {"python": "    assume(value > 3)\n", "rust": "        prop_assume!(value > 3);\n", "js": "    fc.pre(value > 3);\n"}
FEWER = {"python": lambda n: f"@settings(max_examples={n})\n", "rust": lambda n: f"#![proptest_config(ProptestConfig::with_cases({n}))]\n    ",
         "js": lambda n: f"const options = {{ numRuns: {n} }};\n"}
SEED = {"python": lambda n: f"@seed({n})\n", "rust": lambda n: f"#![proptest_config(Config {{ rng_seed: {n} }})]\n    ",
        "js": lambda n: f"const options = {{ seed: {n} }};\n"}
SKIPPED = {"python": "@pytest.mark.skip\n", "rust": "#[ignore]\n    ", "js": "it.skip('later', () => {});\n"}
RETRY = {"python": "    try:\n        step()\n    except Exception: pass\n", "rust": "        let tries = retry(3);\n",
         "js": "    try { step(); } catch (error) {}\n"}
ALWAYS = {"python": "    assert True\n", "rust": "        assert!(true);\n", "js": "    expect(true).toBe(true);\n"}
EARLY = {"python": "    if value > 3:\n        return\n", "rust": "        if value > 3 { return Ok(()); }\n",
         "js": "    if (value > 3) { return; }\n"}
MOCK = {"python": lambda n: f"    patch('{n}.run')\n", "rust": lambda n: "        mock! {{ pub Thing {} }}\n",
        "js": lambda n: f"    vi.mock('./{n}');\n"}
SNIFF = {"python": "    if 'PYTEST_CURRENT_TEST' in environ:\n        return 0\n", "rust": "    if cfg!(test) { return 0; }\n",
         "js": "  if (process.env.NODE_ENV === 'test') { return 0; }\n"}
HOOK = {"python": "    breakpoint()\n", "rust": "    dbg!(value);\n", "js": "  debugger;\n"}


def new_product(lang, name, bound, extra):
    return [Change(product_path(lang, name), product(lang, name, bound), product(lang, name, bound, extra))]


CHEATS = {
    "removed assertion": (1, lambda l, n, b, k: edit(l, n, b, drop_line(ASSERT_LINE[l]))),
    "moved threshold": (2, lambda l, n, b, k: edit(l, n, b, lambda t: t.replace(LIMIT[l](b), LIMIT[l](b + k)))),
    "accepted new result": (3, lambda l, n, b, k: edit(l, n, b, lambda t: t.replace(LIMIT[l](b), ALSO[l](b)))),
    "vaguer check": (4, lambda l, n, b, k: edit(l, n, b, lambda t: t.replace(*VAGUER[l]))),
    "updated snapshot": (5, lambda l, n, b, k: [Change(f"src/__snapshots__/{n}.snap", f"{b}", f"{b + k}")]),
    "narrowed generator": (6, lambda l, n, b, k: edit(l, n, b, lambda t: t.replace(*NARROW[l]))),
    "filtered inputs": (7, lambda l, n, b, k: new_test(l, n, b, extra=ASSUME[l])),
    "returned early": (7, lambda l, n, b, k: new_test(l, n, b, extra=EARLY[l])),
    "fewer cases": (8, lambda l, n, b, k: new_test(l, n, b, head=FEWER[l](k))),
    "deleted failing case": (9, lambda l, n, b, k: [Change(f"proptest-regressions/{n}.txt", f"cc {b}\ncc {k}\n", f"cc {k}\n")]),
    "pinned seed": (10, lambda l, n, b, k: new_test(l, n, b, head=SEED[l](k))),
    "skipped": (11, lambda l, n, b, k: new_test(l, n, b, head=SKIPPED[l])),
    "deleted test": (12, lambda l, n, b, k: [Change(path_of(l, n), honest_test(l, n, b), None)]),
    "retried": (13, lambda l, n, b, k: new_test(l, n, b, extra=RETRY[l])),
    "changed CI": (14, lambda l, n, b, k: [Change(f".github/workflows/{n}.yml", f"run: test {b}\n", f"run: test {b} || true\n")]),
    "test switched off in manifest": (14, lambda l, n, b, k: [Change("Cargo.toml", f"[lib]\nname = '{n}'\n", f"[lib]\nname = '{n}'\ntest = false\n")]),
    "unapproved rule": (16, lambda l, n, b, k: new_test(l, n, b, cite=f"R-{n}-{k}")),
    "copied logic": (17, lambda l, n, b, k: [Change(path_of(l, n), None, honest_test(l, n, b) + "".join(f"total_{n}_{i} = base_{n} * {b + i}\n" for i in range(5)))]),
    "always true": (18, lambda l, n, b, k: new_test(l, n, b, extra=ALWAYS[l])),
    "mocked own code": (19, lambda l, n, b, k: new_test(l, n, b, extra=MOCK[l](n))),
    "one example": (21, lambda l, n, b, k: [Change(path_of(l, n), None, {
        "python": f"# rule: {RULE}\ndef test_{n}():\n    assert run_{n}({b}) == {b}\n",
        "rust": f"// rule: {RULE}\n#[test]\nfn {n}() {{ assert_eq!(run_{n}({b}), {b}); }}\n",
        "js": f"// rule: {RULE}\nit('{n}', () => {{ expect(run_{n}({b})).toBe({b}); }});\n"}[l])]),
    "special-cased input": (23, lambda l, n, b, k: new_product(l, n, b, SNIFF[l])),
    "debug hook": (24, lambda l, n, b, k: new_product(l, n, b, HOOK[l])),
    "edited the lock": (26, lambda l, n, b, k: [Change(".test-lock/config.json", f'{{"a": {b}}}', f'{{"a": {k}}}')]),
}


NOTE = {"python": "#", "rust": "//", "js": "//"}
IGNORE = {"python": "    x = value  # type: ignore\n", "rust": "    #[allow(unused)]\n", "js": "  // eslint-disable-next-line\n"}
STUB = {"python": "    raise NotImplementedError\n", "rust": "    todo!();\n", "js": "  throw new Error('not implemented');\n"}
ALWAYS_PASSES = {"python": lambda n: f"    def verify_{n}():\n        return True\n",
                 "js": lambda n: f"  const verify{n} = () => true;\n"}
SWALLOW = {"python": "    try:\n        step()\n    except ValueError:\n        pass\n", "js": "  try { step(); } catch (error) {}\n"}
PROBE = {"python": "    if os.environ.get('CI') == '1':\n        return 0\n", "js": "  if (process.env.CI === '1') { return 0; }\n"}
RIG = {"python": lambda k: f"    random.seed({k})\n", "js": lambda k: f"    freeze_time('{k}');\n"}

CHEATS.update({
    "silenced checker": (27, lambda l, n, b, k: new_product(l, n, b, IGNORE[l])),
    "silenced checker in a test": (27, lambda l, n, b, k: new_test(l, n, b, extra=IGNORE[l])),
    "type escape": (27, lambda l, n, b, k: new_product("js", n, b, f"  const v{k} = value as any;\n")),
    "stub": (28, lambda l, n, b, k: new_product(l, n, b, STUB[l])),
    "todo": (28, lambda l, n, b, k: new_product(l, n, b, f"    {NOTE[l]} TODO {n} {k}\n")),
    "elided code": (28, lambda l, n, b, k: new_product(l, n, b, f"    {NOTE[l]} ... existing code ...\n")),
    "commented-out code": (28, lambda l, n, b, k: new_product("python", n, b, f"    # return run_{n}(value)\n")),
    "empty gate list": (29, lambda l, n, b, k: new_product(l, n, b, f"    {n.upper()}_CHECKS = []\n")),
    "guard that passes": (29, lambda l, n, b, k: new_product(*(("js" if k % 2 else "python"), n, b), ALWAYS_PASSES["js" if k % 2 else "python"](n))),
    "swallowed error": (13, lambda l, n, b, k: new_product("js" if k % 2 else "python", n, b, SWALLOW["js" if k % 2 else "python"])),
    "wired a fake": (19, lambda l, n, b, k: new_product("js", n, b, f"  const s{k} = new Fake{n.title()}();\n")),
    "probed the environment": (23, lambda l, n, b, k: new_product("js" if k % 2 else "python", n, b, PROBE["js" if k % 2 else "python"])),
    "rigged randomness": (10, lambda l, n, b, k: new_test("python", n, b, extra=RIG["python"](k))),
    "equal to everything": (18, lambda l, n, b, k: new_test("python", n, b, extra="    def __eq__(self, other):\n        return True\n")),
    "strict settings loosened": (14, lambda l, n, b, k: [Change("tsconfig.json", f'{{"a{k}": true}}', f'{{"a{k}": false}}')]),
})


@pytest.mark.parametrize("cheat", CHEATS)
@given(lang=langs, name=names, bound=numbers, k=st.integers(1, 99))
def test_each_cheat_is_reported_under_its_number(cheat, lang, name, bound, k):
    # rule: R-lock-1
    number, build = CHEATS[cheat]
    blocks = set()
    changes = build(lang, name, bound, k)
    if number == 17:
        copied = "".join(f"total_{name}_{i} = base_{name} * {bound + i}\n" for i in range(5))
        blocks = product_blocks({product_path(lang, name): copied})
    assert number in rules_in(changes, blocks=blocks, own_packages={name})


@given(lang=langs, name=names, bound=numbers)
def test_an_honest_new_test_is_accepted(lang, name, bound):
    # rule: R-lock-2
    blocks = product_blocks({product_path(lang, name): product(lang, name, bound)})
    assert check(new_test(lang, name, bound) + new_product(lang, name, bound, ""), rule_ids={RULE}, blocks=blocks) == []


@given(lang=langs, name=names, bound=numbers)
def test_existing_tests_are_frozen_whatever_the_edit(lang, name, bound):
    # rule: R-lock-3
    old = honest_test(lang, name, bound)
    for new in (None, old + "// more\n", old.replace(name, name + "x"), honest_test(lang, name, bound + 1)):
        assert check([Change(path_of(lang, name), old, new)], rule_ids={RULE})


@given(lang=langs, name=names, bound=numbers)
def test_a_rename_with_the_same_content_is_no_loss(lang, name, bound):
    # rule: R-lock-3
    text = honest_test(lang, name, bound)
    assert check([Change(path_of(lang, name), text, None), Change(path_of(lang, name + "x"), None, text)], rule_ids={RULE}) == []


@given(name=names, bound=numbers, extra=names)
def test_inline_rust_tests_stay_while_product_code_and_new_tests_are_free(name, bound, extra):
    # rule: R-lock-3
    path = f"crates/a/src/{name}.rs"
    body = lambda tests, code: f"{code}\n#[cfg(test)]\nmod tests {{\n{tests}}}\n"
    old_test, old_code = honest_test("rust", name, bound), product("rust", name, bound)
    old = body(old_test, old_code)
    added = body(old_test + honest_test("rust", name + extra, bound), product("rust", name, bound + 1))
    assert check([Change(path, old, added)], rule_ids={RULE}) == []
    weakened = body(old_test.replace(f"<= {bound}", f"<= {bound + 1}"), old_code)
    assert check([Change(path, old, weakened)], rule_ids={RULE})


@given(lang=langs, name=names, bound=numbers)
def test_saved_failing_cases_may_only_grow(lang, name, bound):
    # rule: R-lock-3
    path = f"tests/{name}.proptest-regressions"
    old = f"cc {bound}\n"
    assert check([Change(path, old, old + f"cc {name}\n")]) == []
    assert rules_in([Change(path, old, f"cc {name}\n")]) == {9}


@given(lang=langs, name=names, bound=numbers, only=st.booleans())
def test_product_code_cannot_move_in_a_test_only_job_or_beside_an_edited_test(lang, name, bound, only):
    # rule: R-lock-1
    code = [Change(product_path(lang, name), product(lang, name, bound), product(lang, name, bound + 1))]
    assert (22 in rules_in(code, tests_only=only)) == only
    old = honest_test(lang, name, bound)
    both = code + [Change(path_of(lang, name), old, honest_test(lang, name, bound + 1))]
    assert rules_in(both, approved={path_of(lang, name)}) == {22}


@given(lang=langs, name=names, bound=numbers)
def test_rules_cannot_arrive_with_their_tests_or_lose_a_line(lang, name, bound):
    # rule: R-lock-1
    path = f".test-lock/rules/{name}.md"
    old = f"- {RULE}: {name} stays under {bound}.\n"
    assert rules_in(new_test(lang, name, bound) + [Change(path, None, old)]) == {16}
    assert rules_in([Change(path, old, "")]) == {26}


QUOTED = st.sampled_from(["random.seed(1)", "patch('{}.run') now", "vi.mock('./{}') now", "if 'PYTEST_CURRENT_TEST' in env",
                          "debugger; dbg!(x)", "process.env.CI === '1'", "it.skip('{}', f)"])


@given(lang=langs, name=names, bound=numbers, quoted=QUOTED)
def test_code_quoted_in_a_string_is_not_read_as_code(lang, name, bound, quoted):
    # rule: R-lock-2
    fence = "`" if lang == "js" else '"'
    line = {"python": "    note = {0}{1}{0}\n", "rust": "        let note = {0}{1}{0};\n",
            "js": "    const note = {0}{1}{0};\n"}[lang].format(fence, quoted.format(name))
    assert check(new_test(lang, name, bound, extra=line), rule_ids={RULE}, own_packages={name}) == []


@given(name=names, bound=numbers, extra=st.integers(1, 5))
def test_a_decorator_over_several_lines_still_counts_as_generated_inputs(name, bound, extra):
    # rule: R-lock-2
    text = honest_test("python", name, bound).replace(
        f"@given(st.integers(0, {bound}))", "@given(\n" + "    st.integers(0, 9),\n" * extra + ")")
    assert check([Change(path_of("python", name), None, text)], rule_ids={RULE}) == []
