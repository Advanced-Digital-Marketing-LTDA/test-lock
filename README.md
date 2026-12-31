# test-lock

Keep Claude from making bad tests and changing good ones.

The lock refuses the 26 behaviors in [catalog.py](plugins/test-lock/testlock/catalog.py), such as removing an assertion, skipping a test or claiming a pass without a full run, and four more: silencing a checker, leaving stubs, adding a check that always passes and rewriting pushed history.

## Add it to your account

On claude.ai: Customize > Plugins > Add marketplace, enter `Advanced-Digital-Marketing-LTDA/test-lock`, turn on "Sync automatically" and install `test-lock`.

In Claude Code:

    /plugin install test-lock --marketplace advanced-digital-marketing-ltda/test-lock

## Lock a repository

Ask Claude to "set up test-lock in this repository". It commits `.test-lock/`, a GitHub check, deny rules, a sandbox setting and CODEOWNERS. The hooks act only in repositories that have `.test-lock/config.json`.

Then, in Settings > Rules > Rulesets for the main branch: require a pull request, require review from code owners, and require the status checks `test-lock`, `test-lock base tests`, `test-lock merge tests`, `test-lock mutation`, `test-lock summary` and your test checks. Also turn on "Require branches to be up to date before merging", so a moved base runs the checks again. The hooks warn early; these checks decide. In a public repository, also allow `pull_request_target` for `.github/workflows/test-lock.yml` (and `test-lock-cases.yml`, if you added private cases) in an [Actions event policy](https://docs.github.com/actions/how-tos/administer/control-workflow-execution); GitHub blocks it by default.

## What runs where

| Layer | Runs in |
| --- | --- |
| Hooks: each edit and command is judged before it runs | Claude Code, including cloud sessions and project threads, and Cowork |
| A model review of each edit for copied logic, tautologies and mocks of the thing under test | Claude Code and Cowork, in every repository |
| Rules as a skill | Everywhere plugins load, including claude.ai chat |
| Git pre-push: change check, full tests, mutation tests | Any clone, after `python3 .test-lock/run.py guard` |
| GitHub check: change check, run from the commit of this repository pinned at setup; refuses edits to the workflows | Every pull request |
| GitHub jobs: the base branch's tests, saved cases, snapshots and test settings run against the change and against the merge result | Every pull request |
| GitHub job: mutation tests on the changed code | Every pull request |
| GitHub job: private acceptance cases from another repository, showing only pass or fail | Every pull request, if set up |
| GitHub job: one summary of the run in the [proof format](plugins/test-lock/PROOF.md), failing when a record, a test's result or the mutation results of changed code are missing | Every pull request |
| GitHub job: an issue for each scheduled run that fails or does not happen, closed by a newer pass | Daily, if set up |
| Deny rules and sandbox | Claude Code started in the repository |

In those jobs the setup command has a network. The tests, mutation tests and cases then run with no network, without root, and see no other processes.

## Approve a change

Write `approve test-lock: <path>` in your message to the agent. The GitHub check does not read chat approvals, so merge an approved test change with your ruleset bypass. For a test-only job, start a line with `tests only`.

## Develop

    pip install pytest==9.2.0 hypothesis==6.179.0 pytest-xdist==3.9.0 mutmut==3.10.0
    pytest -q -n auto
    python3 scripts/mutation.py

## License

[PolyForm Shield 1.0.0](LICENSE). The borrowed checks keep their own licenses.

## Borrowed checks

Patterns from [RavenRepo/agent-guard](https://github.com/RavenRepo/agent-guard) (Apache-2.0) and [hahahahahahahahah6/agent-guard](https://gitlab.com/hahahahahahahahah6/agent-guard) (MIT). Their licenses are in [licenses/](plugins/test-lock/testlock/licenses/).
