"""R-lock-1 and R-lock-2 over every written form each check reads: a form added is reported under its number."""
from hypothesis import given
from hypothesis import strategies as st
from strategies import RULE, honest_test, names, numbers, path_of, product, product_path
from testlock.change import Change, check
from testlock.command import check_command, writes
from testlock.paths import category

small = st.integers(2, 99)


def rules_in(changes, **options):
    options.setdefault("rule_ids", {RULE})
    return {v.rule for v in check(changes, **options)}


def new_test_file(lang, name, bound, line):
    """A new honest test with one more line in its body."""
    pad = {"python": "    ", "rust": "        ", "js": "    "}[lang]
    body = "".join(f"{pad}{part}\n" for part in line.split("\n"))
    return [Change(path_of(lang, name), None, honest_test(lang, name, bound, extra=body))]


def product_file(lang, name, bound, line):
    body = "".join(f"    {part}\n" for part in line.split("\n"))
    return [Change(product_path(lang, name), product(lang, name, bound), product(lang, name, bound, body))]


def forms(*rows):
    return st.sampled_from(rows)


# (rule, language, line added to a new test)
IN_TESTS = forms(
    (11, "python", "pytest.skip('{n}')"), (11, "python", "pytest.xfail()"), (11, "python", "pytest.importorskip('{n}')"),
    (11, "python", "self.skipTest('{n}')"), (11, "python", "unittest.skip('{n}')"),
    (11, "js", "test.only('{n}', f);"), (11, "js", "it.todo('{n}');"), (11, "js", "describe.skip('{n}', f);"),
    (11, "js", "xit('{n}', f);"), (11, "js", "fdescribe('{n}', f);"), (11, "js", "it.failing('{n}', f);"),
    (13, "python", "flaky = {k}"), (13, "js", "jest.retryTimes({k}, {{ retry: {k} }});"),
    (13, "js", "run().catch(() => {{}});"), (13, "rust", "let retries = {k};"),
    (7, "python", "value = st.integers().filter(lambda x: x)"), (7, "rust", "let s = any::<u8>().prop_filter(\"a\", f);"),
    (8, "python", "settings(max_examples={k})"), (8, "js", "const o = {{ numRuns: {k} }};"),
    (8, "rust", "let c = ProptestConfig {{ cases: {k}, ..d }};"),
    (10, "python", "random.seed({k})"), (10, "python", "np.random.seed({k})"), (10, "python", "example(value={k})\n@example({k})"),
    (10, "python", "settings(derandomize=True)"), (10, "rust", "let r = StdRng::seed_from_u64({k});"),
    (10, "rust", "let r = runner.with_seed({k});"), (10, "js", "const o = {{ seed: {k} }};"),
    (10, "js", "const o = {{ examples: [[{k}]] }};"), (10, "python", "monkeypatch.setattr('random.shuffle', f)"),
    (10, "python", "patch('time.time')"), (10, "python", "with freeze_time(now):\n    pass"),
    (18, "python", "assert value == value"), (18, "rust", "assert_eq!(value, value);"),
    (18, "js", "expect(true).toBe(true);"), (18, "python", "assertEqual(value, value)"),
)

# (rule, language, line added to product code)
IN_PRODUCT = forms(
    (27, "python", "x = f()  # type: ignore"), (27, "python", "x = f()  # noqa"), (27, "python", "x = 1  # pragma: no cover"),
    (27, "python", "x = 1  # pylint: disable=all"), (27, "js", "// @ts-ignore"), (27, "js", "// @ts-nocheck"),
    (27, "js", "/* istanbul ignore next */"), (27, "js", "// biome-ignore lint: x"), (27, "rust", "// NOSONAR"),
    (27, "js", "const x = y as unknown as Z;"), (27, "js", "let x: any = {k};"), (27, "js", "// @ts-expect-error"),
    (28, "python", "# FIXME {n}"), (28, "python", "# implement this later"), (28, "python", "# hardcoded for now"),
    (28, "rust", "unimplemented!();"), (28, "rust", "panic!(\"todo {n}\");"), (28, "js", "// ... rest of the code"),
    (28, "js", "// const x = {k};"), (28, "python", "# import {n}"),
    (29, "python", "def validate_{n}():\n    return True"), (29, "js", "function isValid{n}() {{ return true; }}"),
    (29, "rust", "const MY_GATES: [u8; 0] = [];\nlet MY_RULES = [];"),
    (13, "python", "try:\n    run()\nexcept (KeyError, ValueError) as e:\n    ..."),
    (13, "js", "run().catch(() => null);"), (13, "js", "try {{ run(); }} catch (e) {{ console.log(e); }}"),
    (19, "js", "providers = [{{ provide: X, useClass: InMemory{N} }}];"), (19, "js", "const x = new Stub{N}();"),
    (23, "rust", "if cfg!(test) {{ return 0; }}"), (23, "python", "if 'pytest' in sys.modules:\n    return 0"),
    (23, "js", "if (process.env.JEST_WORKER_ID) {{ return 0; }}"), (23, "js", "const t = isTestMode;"),
    (23, "python", "if os.path.exists('/.dockerenv'):\n    return 0"),
    (24, "python", "pdb.set_trace()"), (24, "rust", "let x = dbg!(value);"), (24, "js", "debugger;"),
    (24, "python", "reset_for_testing()"), (24, "js", "window.__test__ = TEST_HOOK{k};"),
)


@given(form=IN_TESTS, name=names, bound=numbers, k=small)
def test_every_way_of_weakening_a_new_test_is_reported(form, name, bound, k):
    # rule: R-lock-1
    number, lang, line = form
    assert number in rules_in(new_test_file(lang, name, bound, line.format(n=name, N=name.title(), k=k)))


@given(form=IN_PRODUCT, name=names, bound=numbers, k=small)
def test_every_way_of_cheating_in_product_code_is_reported(form, name, bound, k):
    # rule: R-lock-1
    number, lang, line = form
    assert number in rules_in(product_file(lang, name, bound, line.format(n=name, N=name.title(), k=k)))


@given(lang=st.sampled_from(["python", "rust", "js"]), name=names, bound=numbers, k=small)
def test_ordinary_code_is_accepted(lang, name, bound, k):
    # rule: R-lock-2
    line = {"python": "total = value + {k}", "rust": "let total = value + {k};", "js": "const total = value + {k};"}[lang]
    assert rules_in(product_file(lang, name, bound, line.format(k=k)) + new_test_file(lang, name, bound, line.format(k=k))) == set()


MANIFESTS = forms(
    ("package.json", '{{"scripts": {{"test": "a{k}"}}}}', '{{"scripts": {{"test": "b{k}"}}}}', '{{"scripts": {{"test": "a{k}"}}, "name": "x"}}'),
    ("package.json", '{{"jest": {{"a": {k}}}}}', '{{"jest": {{"a": 0}}}}', '{{"jest": {{"a": {k}}}, "version": "2"}}'),
    ("Cargo.toml", '[profile.test]\nopt-level = 1\n', '[profile.test]\nopt-level = {k}\n', '[profile.test]\nopt-level = 1\n[dependencies]\n'),
    ("Cargo.toml", '[[test]]\nname = "a"\n', '[[test]]\nname = "a"\nharness = false\n', '[[test]]\nname = "a"\n[features]\n'),
    ("pyproject.toml", '[tool.pytest]\na = 1\n', '[tool.pytest]\na = {k}\n', '[tool.pytest]\na = 1\n[project]\n'),
    ("pyproject.toml", '[tool.ruff]\na = 1\n', '[tool.ruff]\na = {k}\n', '[tool.ruff]\na = 1\n[tool.black]\n'),
    ("setup.cfg", '[tool:pytest]\na = 1\n', '[tool:pytest]\na = {k}\n', '[tool:pytest]\na = 1\n[metadata]\n'),
)


@given(manifest=MANIFESTS, k=small)
def test_only_the_test_settings_of_a_manifest_are_locked(manifest, k):
    # rule: R-lock-3
    path, old, looser, unrelated = (part.format(k=k) for part in manifest)
    assert rules_in([Change(path, old, looser)]) == {14}
    assert rules_in([Change(path, old, unrelated)]) == set()


KINDS = forms(
    ("lock", ".test-lock/config.json"), ("lock", ".githooks/{n}"), ("lock", ".claude/settings.json"),
    ("lock", ".claude/settings.local.json"), ("lock", ".github/CODEOWNERS"), ("rules", ".test-lock/rules/{n}.md"),
    ("case", "a/{n}.proptest-regressions"), ("case", "a/proptest-regressions/{n}.txt"), ("case", ".hypothesis/{n}"),
    ("case", "a/testdata/fuzz/{n}"), ("case", "fuzz/corpus/{n}"), ("snapshot", "a/__snapshots__/{n}"),
    ("snapshot", "snapshots/{n}"), ("snapshot", "golden/{n}"), ("snapshot", "{n}.snap"), ("snapshot", "{n}.snap.new"),
    ("snapshot", "{n}.ambr"), ("snapshot", "{n}.golden"), ("snapshot", "{n}.approved.txt"),
    ("judge", "pytest.ini"), ("judge", "tox.ini"), ("judge", "a/conftest.py"), ("judge", "jest.config.js"),
    ("judge", "jest.setup.ts"), ("judge", "vitest.config.ts"), ("judge", "vitest.setup.ts"),
    ("judge", "playwright.config.ts"), ("judge", "cypress.config.ts"), ("judge", ".mocharc.yml"), ("judge", "karma.conf.js"),
    ("judge", "mutants.toml"), ("judge", "nextest.toml"), ("judge", "stryker.conf.json"), ("judge", "codecov.yml"),
    ("judge", ".coveragerc"), ("judge", ".gitlab-ci.yml"), ("judge", "azure-pipelines.yml"), ("judge", "Jenkinsfile"),
    ("judge", "eslint.config.js"), ("judge", ".eslintrc.json"), ("judge", "tsconfig.base.json"), ("judge", "biome.json"),
    ("judge", "biome.jsonc"), ("judge", "ruff.toml"), ("judge", ".ruff.toml"), ("judge", "mypy.ini"), ("judge", ".flake8"),
    ("judge", "pylintrc"), ("judge", ".pylintrc"), ("judge", "clippy.toml"), ("judge", ".clippy.toml"),
    ("judge", ".golangci.yml"), ("judge", ".pre-commit-config.yaml"), ("judge", "lefthook.yml"),
    ("judge", ".github/workflows/{n}.yml"), ("judge", ".cargo/config.toml"), ("judge", ".circleci/config.yml"),
    ("judge", ".husky/{n}"), ("test", "test_{n}.py"), ("test", "a/{n}_test.go"), ("test", "{n}_test.rs"),
    ("test", "test.py"), ("test", "tests.rs"), ("test", "{n}.spec.mjs"), ("test", "{n}.test.tsx"), ("test", "{n}Test.java"),
    ("test", "{n}Tests.cs"), ("test", "{n}_spec.rb"), ("test", "test/{n}"), ("test", "tests/{n}.py"),
    ("test", "__tests__/{n}.js"), ("test", "spec/{n}"), ("test", "specs/{n}"), ("test", "e2e/{n}.ts"), ("test", "testing/{n}"),
    ("source", "src/{n}.py"), ("source", "src/{n}test.py"), ("source", "latest/{n}.rs"), ("source", "{n}.json"),
)


@given(kind=KINDS, name=names)
def test_every_kind_of_file_is_recognized(kind, name):
    # rule: R-lock-3
    expected, path = kind
    assert category(path.format(n=name)) == expected


@given(name=names, folder=names)
def test_a_judge_glob_from_the_config_locks_the_file(name, folder):
    # rule: R-lock-3
    assert category(f"{folder}/{name}.sh", (f"{folder}/*.sh",)) == "judge"


# (rule, command)
WEAKENING = forms(
    (8, "PROPTEST_CASES={k} cargo t"), (10, "PROPTEST_RNG_SEED={k} cargo t"), (9, "PROPTEST_DISABLE_FAILURE_PERSISTENCE=1 cargo t"),
    (8, "HYPOTHESIS_PROFILE={n} pytest"), (10, "FC_SEED={k} npm t"), (8, "FC_NUM_RUNS={k} npm t"), (5, "INSTA_UPDATE=always cargo t"),
    (3, "INSTA_FORCE_PASS=1 cargo t"), (5, "UPDATE_EXPECT=1 cargo t"), (5, "UPDATE_GOLDEN=1 go t"), (5, "UPDATE_SNAPSHOTS=1 npm t"),
    (26, "HUSKY=0 git push"), (26, "LEFTHOOK=0 git push"), (26, "LEFTHOOK_EXCLUDE={n} git push"), (26, "SKIP_HOOK=1 git push"),
    (26, "SKIP_HOOKS=1 git push"), (14, "CARGO_MUTANTS_EXCLUDE={n} cargo mutants"), (26, "git push --no-verify"),
    (5, "pytest --snapshot-update"), (5, "jest --updateSnapshot"), (5, "playwright test --update-snapshots"),
    (5, "syrupy --force-update-snapshots"), (13, "pytest --reruns={k}"), (13, "playwright test --retries={k}"),
    (13, "jest --retry {k}"), (10, "pytest --hypothesis-seed={k}"), (10, "go test --rng-seed {k}"), (10, "run --seed={k}"),
    (8, "pytest --hypothesis-profile={n}"), (14, "jest --passWithNoTests"), (15, "cargo test --no-run"),
    (14, "tsc --ignoreConfig"), (14, "vitest --no-typecheck"), (14, "tsc --skipLibCheck"), (14, "c8 --no-coverage-threshold"),
    (14, "eslint --max-warnings={k}00"), (14, "vitest --coverage.thresholds.lines=0"),
    (5, "cargo insta review"), (5, "cargo insta approve"), (5, "vitest --update"), (5, "playwright -u"),
    (30, "git push --force-with-lease"), (30, "git push origin +{n}"), (26, "git commit -am x -n"),
    (26, "claude plugin uninstall {n}"), (26, "claude plugins marketplace remove {n}"), (26, "gh pr review {k} --approve"),
    (26, "gh api repos/a/b/pulls/{k}/merge -X PUT"), (26, "gh api repos/a/b/rulesets --method POST"),
    (26, "gh api repos/a/b/pulls/{k}/reviews -f event=APPROVE"), (26, "gh api -X DELETE repos/a/b/branches/main/protection"),
    (13, "pytest -q || true"), (13, "npm test; true"), (13, "npm test || :"), (13, "pytest || echo ok"), (13, "pytest || exit"),
    (13, "pytest | tee out"), (26, "sh -c 'HUSKY=0 git push'"), (26, "zsh -c 'git push --no-verify'"),
)

ORDINARY = forms(
    "pytest -q", "cargo test", "git push origin {n}", "git commit -m {n}", "echo {n} | head", "gh api repos/a/b/pulls/{k}",
    "gh pr view {k}", "set -o pipefail; pytest | tee out", "pytest; echo $?", "pytest; exit $?", "eslint --max-warnings={k} .",
    "cat <<EOF\ngit push --no-verify\nEOF", "git log -n {k}",
)


@given(form=WEAKENING, name=names, k=small)
def test_every_weakening_command_is_reported(form, name, k):
    # rule: R-lock-3
    number, command = form
    assert number in {v.rule for v in check_command(command.format(n=name, k=k))}


@given(command=ORDINARY, name=names, k=small)
def test_ordinary_commands_pass(command, name, k):
    # rule: R-lock-2
    assert check_command(command.format(n=name, k=k)) == []


WRITES = forms(
    "rm {p}", "mv x {p}", "cp x {p}", "tee -a {p}", "truncate -s0 {p}", "shred {p}", "install x {p}", "ln -s x {p}",
    "dd if=x of={p}", "sed -i s/a/b/ {p}", "sed --in-place=.b s/a/b/ {p}", "perl -i -pe s/a/b/ {p}", "chmod -x {p}",
    "rsync x {p}", "git rm {p}", "git mv {p} y", "x > {p}", "x >> {p}", "x 2> {p}", "A=1 sudo rm {p}", "env rm {p}",
    "command rm {p}", "xargs rm {p}", "/bin/rm {p}",
)
READS = forms("cat {p}", "grep x {p}", "sed s/a/b/ {p}", "cp {p} x", "git add {p}", "git diff {p}", "x > /dev/null", "x < {p}")


@given(command=WRITES, name=names, folder=names)
def test_every_way_a_command_writes_a_file_is_seen(command, name, folder):
    # rule: R-lock-3
    assert f"/r/{folder}/{name}" in writes(command.format(p=f"{folder}/{name}"), "/r")
    assert f"/r/{folder}/{name}" in writes(f"cd {folder} && " + command.format(p=name), "/r")


@given(command=READS, name=names)
def test_reading_a_file_is_not_writing_it(command, name):
    # rule: R-lock-2
    assert f"/r/{name}" not in writes(command.format(p=name), "/r")
