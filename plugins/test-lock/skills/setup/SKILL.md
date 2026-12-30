---
name: setup
description: Use when asked to set up, install or update test-lock in a repository.
---

# Set up test-lock in a repository

1. Find the branch pull requests merge into, the command that runs every test, and the command that mutation tests the code changed since `$TEST_LOCK_BASE` and fails when mutants survive, and the command that installs what the tests need on a GitHub runner. Read them from the repository's CI files. If one is missing, ask the owner.
2. On a new branch run:

       python3 -I "${CLAUDE_PLUGIN_ROOT}/run.py" install <repo> --base <branch> --test "<command>" --mutation "<command>" --setup "<command>" --owner <github login>

   Add `--judge "<glob>"` for each other script that decides what passes.
3. Commit the files and open a pull request.
4. Give the owner these steps, which only they can do, in the repository's Settings > Rules > Rulesets, for the base branch: require a pull request, require review from code owners, and require the status checks `test-lock`, `test-lock base tests` and `test-lock mutation` plus the repository's own test checks. For a public repository, the owner also has to allow `pull_request_target` for `.github/workflows/test-lock.yml` in an Actions event policy, because GitHub blocks it by default.
