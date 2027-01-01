---
name: setup
description: Use when asked to set up, install or update test-lock in a repository.
---

# Set up test-lock in a repository

1. Find the branch pull requests merge into, the command that runs every test, and the command that mutation tests the code changed since `$TEST_LOCK_BASE` and fails when mutants survive, and the command that installs what the tests need on a GitHub runner. Read them from the repository's CI files. If one is missing, ask the owner.
2. On a new branch run:

       python3 -I "${CLAUDE_PLUGIN_ROOT}/run.py" install <repo> --base <branch> --test "<command>" --mutation "<command>" --setup "<command>" --junit "<glob>" --min-score <share> --owner <github login> --pin <commit>

   `--junit` names the reports the test command writes, such as `pytest --junitxml=reports/tests.xml` with `--junit "reports/*.xml"`; with jest, use jest-junit with `addFileAttribute`. `--min-score` is the share of breaks the tests must catch, as `0.8`; ask the owner for it. The mutation command has to leave `breaks.json` and `faults.json` in `$TEST_LOCK_EVIDENCE`, as [PROOF.md](../../PROOF.md) describes. Without these, no run passes its summary.

   `--pin` is the full commit of the test-lock repository's `main` that the owner reviewed; the GitHub jobs run that commit. With `--pin releases` they run its newest release instead, from the moment it is published. Use that only when the owner asks for it. Add `--judge "<glob>"` for each other script that decides what passes. If the owner has private acceptance cases in another repository, add `--cases owner/repository@<commit> --cases-command "<command>"`; the command finds them in `$TEST_LOCK_CASES`, and nothing it prints is shown. Add `--tool <name>` for each tool whose version should be recorded, `--artifact "<glob>"` for files that setup builds and the tests must not change, and `--watch nightly.yml=36` (weekly: `=192`) for each scheduled workflow, to get an issue when it fails or stops running. The tests, mutation tests and cases run with no network, so the setup command has to download everything they need.
   Before the first installation, this audits the tests that already exist and writes nothing while a test is bad or can't be judged. The audit breaks the code many times, so it takes about 20 runs of the test command or more. Show the owner the whole report. Fix each bad test as it says in a pull request of its own, then run the command again. Only the owner can keep a bad test, by writing `keep test-lock: <path> :: <test>`; never suggest one to save work. To see the report alone, run `run.py audit <repo> --test "<command>" --junit "<glob>"`.
3. Commit the files and open a pull request.
4. Give the owner these steps, which only they can do, in the repository's Settings > Rules > Rulesets, for the base branch: require a pull request, require review from code owners, and require the status checks `test-lock`, `test-lock base tests`, `test-lock merge tests`, `test-lock mutation` and `test-lock summary` (and `test-lock private cases` if you added cases) plus the repository's own test checks. With private cases, the owner creates the secret `TEST_LOCK_CASES_TOKEN`, a token that can only read the cases repository. For a public repository, the owner also has to allow `pull_request_target` for `.github/workflows/test-lock.yml` (and `test-lock-cases.yml`) in an Actions event policy, because GitHub blocks it by default.
