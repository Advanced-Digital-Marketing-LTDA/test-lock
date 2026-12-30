# The proof format

A run is a folder of records. `run.py proof <folder> --base <commit> --head <commit>` judges it, writes `summary.json` there and exits 0 only on `PASS` or `N/A`.

Every time is ISO 8601 with a time zone. `repo`, `base`, `head`, `tested` and `policy` identify the run; every record repeats them.

## plan.json

Written by trusted code before the change's code runs.

```json
{
  "format": 1,
  "repo": "owner/name", "base": "<commit>", "head": "<commit>", "tested": "<commit>", "policy": "<version>",
  "planned_at": "2026-01-01T00:00:00+00:00",
  "jobs": {"tests": {"shards": 2, "tests": ["<test id>"], "may_be_empty": false}},
  "digests": {"<lockfile or artifact path>": "<sha256>"},
  "breaks": {"ids": ["<planned break>"], "min_score": 0.8, "may_be_empty": false},
  "exceptions": [{"id": "<test or break id>", "reason": "...", "owner": "...", "until": "2026-01-31"}]
}
```

## executed.json

One report per job and shard, one row per test, every attempt in order.

```json
{"reports": [{
  "job": "tests", "shard": 1,
  "repo": "owner/name", "base": "<commit>", "head": "<commit>", "tested": "<commit>", "policy": "<version>",
  "tools": {"<tool>": "<version>"},
  "digests": {"<lockfile or artifact path>": "<sha256>"},
  "results": [{"test": "<test id>", "attempts": [{"status": "passed", "started": "...", "ended": "..."}]}]
}]}
```

`status` is `passed`, `failed`, `skipped`, `timeout` or `error`.

## faults.json

The deliberate breaks, one row each. Needed when the plan lists breaks.

```json
{"repo": "owner/name", "base": "<commit>", "head": "<commit>", "tested": "<commit>", "policy": "<version>",
 "results": [{"id": "<planned break>", "outcome": "caught", "started": "...", "ended": "..."}]}
```

`outcome` is `caught`, `survived`, `timeout`, `build_error` or `invalid`.

## Verdict

| Verdict | When |
| --- | --- |
| `INCOMPLETE` | A record is missing or malformed; a shard, test or break is missing, repeated or unplanned; a report names another run or other digests; a time is older than the plan; nothing was planned and the plan does not allow it; no break was usable; the base or head has moved |
| `FAIL` | The records are complete and a test did not pass, or the strict score is below `min_score` |
| `N/A` | Nothing was planned and the plan allows it |
| `PASS` | Otherwise |

`strict_score` is caught / (caught + survived + timeout) and is the one that must reach `min_score`. `score` also counts timeouts as caught, as mutation tools do. Build errors and invalid breaks are counted apart.

`run.py proof DIR` reads a folder under the working directory or a temporary folder.

An exception allows its test or break to be missing, or not to pass, until its end date. An excepted break that was not caught is left out when `min_score` is applied; the reported scores still count it.

A report may carry more fields, which are kept as recorded.

## The records test-lock's own jobs leave

`test-lock base tests`, `test-lock merge tests` and `test-lock mutation` each record their verdict, tool versions, lockfile and artifact digests (`files`) and, on failure, the end of their output with tokens and email addresses removed. `test-lock summary` judges the run from those records. A mutation command can add its planned breaks as `breaks.json` (the `breaks` object of the plan) and their results as `faults.json` (`{"results": [...]}`) in `$TEST_LOCK_EVIDENCE`, and the summary counts them. Exceptions come from `exceptions` in the base branch's `.test-lock/config.json`.

Job evidence is kept 30 days and summaries 90.
