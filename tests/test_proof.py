"""R-proof: any damaged record fails and any undamaged one passes, whatever the order of its rows."""
import copy
import json
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

from hypothesis import assume, given
from hypothesis import strategies as st
from test_cli import call
from testlock.proof import check, judge, scrub

commits = st.text("0123456789abcdef", min_size=40, max_size=40)
words = st.text("abcdefghijklmnop", min_size=1, max_size=8)
moments = st.datetimes(datetime(2020, 1, 1), datetime(2100, 1, 1), timezones=st.just(timezone.utc))
TRUSTED = ("PASS", "N/A")


@st.composite
def records(draw, breaks=True):
    start = draw(moments)
    identity = {"repo": f"{draw(words)}/{draw(words)}", "base": draw(commits), "head": draw(commits),
                "tested": draw(commits), "policy": draw(words)}
    digests = draw(st.dictionaries(words, words, max_size=3))
    jobs, reports = {}, []
    for job in draw(st.lists(words, min_size=1, max_size=3, unique=True)):
        tests = draw(st.lists(words, min_size=1, max_size=6, unique=True))
        shards = draw(st.integers(1, 3))
        jobs[job] = {"shards": shards, "tests": tests, "may_be_empty": False}
        for shard in range(1, shards + 1):
            results = [{"test": t, "attempts": [attempt("passed", start, draw(st.integers(0, 999)))]}
                       for t in tests[shard - 1::shards]]
            reports.append({"job": job, "shard": shard, **identity, "tools": {"python": draw(words)},
                            "digests": dict(digests), "results": results})
    ids = draw(st.lists(words, min_size=1, max_size=8, unique=True)) if breaks else []
    plan = {"format": 1, **identity, "planned_at": start.isoformat(), "jobs": jobs, "digests": digests,
            "breaks": {"ids": ids, "min_score": 1.0, "may_be_empty": not ids}, "exceptions": []}
    faults = {**identity, "results": [{"id": i, "outcome": "caught", **span(start, draw(st.integers(0, 999)))}
                                      for i in ids]}
    return plan, {"reports": reports}, faults


def span(start, seconds):
    return {"started": (start + timedelta(seconds=seconds)).isoformat(),
            "ended": (start + timedelta(seconds=seconds + 1)).isoformat()}


def attempt(status, start, seconds=0):
    return {"status": status, **span(start, seconds)}


def rows(executed):
    return [(report, row) for report in executed["reports"] for row in report["results"]]


def old(moment):
    return (datetime.fromisoformat(moment) - timedelta(days=1)).isoformat()


def move(identity_key):
    def damage(data, plan, executed, faults):
        record = data.draw(st.sampled_from(executed["reports"] + [faults]))
        record[identity_key] += "x"
    return damage


def on_row(change):
    def damage(data, plan, executed, faults):
        report, row = data.draw(st.sampled_from(rows(executed)))
        change(report, row)
    return damage


DAMAGE = {
    **{f"other {key}": move(key) for key in ("repo", "base", "head", "tested", "policy")},
    "missing report": lambda data, p, e, f: e["reports"].remove(data.draw(st.sampled_from(e["reports"]))),
    "repeated report": lambda data, p, e, f: e["reports"].append(data.draw(st.sampled_from(e["reports"]))),
    "missing test": on_row(lambda report, row: report["results"].remove(row)),
    "repeated test": on_row(lambda report, row: report["results"].append(row)),
    "unplanned test": on_row(lambda report, row: report["results"].append({**row, "test": row["test"] + "x"})),
    "unplanned job": lambda data, p, e, f: e["reports"].append({**e["reports"][0], "job": "unplanned job"}),
    "no attempt": on_row(lambda report, row: row.update(attempts=[])),
    "unknown status": on_row(lambda report, row: row["attempts"][0].update(status="ok")),
    "failed": on_row(lambda report, row: row["attempts"][0].update(status="failed")),
    "skipped": on_row(lambda report, row: row["attempts"][0].update(status="skipped")),
    "timed out": on_row(lambda report, row: row["attempts"][0].update(status="timeout")),
    "errored": on_row(lambda report, row: row["attempts"][0].update(status="error")),
    "old time": on_row(lambda report, row: row["attempts"][0].update(started=old(row["attempts"][0]["started"]))),
    "no time zone": on_row(lambda report, row: row["attempts"][0].update(ended="2030-01-01T00:00:00")),
    "no tools": lambda data, p, e, f: e["reports"][0].update(tools={}),
    "other digest": lambda data, p, e, f: e["reports"][0]["digests"].update(extra="0"),
    "missing field": lambda data, p, e, f: e["reports"][0].pop(data.draw(st.sampled_from(sorted(e["reports"][0])))),
    "missing break": lambda data, p, e, f: f["results"].remove(data.draw(st.sampled_from(f["results"]))),
    "repeated break": lambda data, p, e, f: f["results"].append(data.draw(st.sampled_from(f["results"]))),
    "unplanned break": lambda data, p, e, f: f["results"].append({**f["results"][0], "id": "unplanned break"}),
    "survived": lambda data, p, e, f: f["results"][0].update(outcome="survived"),
    "break timed out": lambda data, p, e, f: f["results"][0].update(outcome="timeout"),
    "no usable break": lambda data, p, e, f: [r.update(outcome=data.draw(st.sampled_from(["invalid", "build_error"])))
                                              for r in f["results"]],
    "nothing planned": lambda data, p, e, f: next(iter(p["jobs"].values())).update(tests=[]),
    "unowned exception": lambda data, p, e, f: p["exceptions"].append({"id": "x"}),
}


@given(records(), st.sampled_from(sorted(DAMAGE)), st.data())
def test_any_damaged_record_is_refused(record, kind, data):
    # rule: R-proof-1
    plan, executed, faults = record
    assert judge(plan, executed, faults)["verdict"] == "PASS"
    damaged = copy.deepcopy(record)
    DAMAGE[kind](data, *damaged)
    assert judge(*damaged)["verdict"] not in TRUSTED


@given(records(), st.data())
def test_the_order_of_the_rows_changes_nothing(record, data):
    # rule: R-proof-2
    plan, executed, faults = copy.deepcopy(record)
    executed["reports"] = data.draw(st.permutations(executed["reports"]))
    for report in executed["reports"]:
        report["results"] = data.draw(st.permutations(report["results"]))
    faults["results"] = data.draw(st.permutations(faults["results"]))
    assert judge(plan, executed, faults) == judge(*record)


@given(records(), st.integers(0, 12), st.integers(0, 12), st.floats(0, 1))
def test_the_strict_score_counts_a_timeout_as_not_caught(record, survived, slow, wanted):
    # rule: R-proof-3
    plan, executed, faults = record
    total = len(faults["results"])
    assume(survived + slow <= total)
    for row, outcome in zip(faults["results"], ["survived"] * survived + ["timeout"] * slow):
        row["outcome"] = outcome
    plan["breaks"]["min_score"] = wanted
    summary = judge(plan, executed, faults)
    strict = (total - survived - slow) / total
    assert summary["strict_score"] == strict and summary["score"] == (total - survived) / total
    assert (summary["verdict"] == "PASS") == (strict >= wanted)


@given(records(), st.integers(-30, 30), st.sampled_from(["failed", "skipped", None]), st.data())
def test_an_exception_allows_its_test_until_its_end_date(record, days, status, data):
    # rule: R-proof-4
    plan, executed, faults = record
    report, row = data.draw(st.sampled_from(rows(executed)))
    name = row["test"]
    # The same name in another job shares the exception, so only this row is damaged.
    if status:
        row["attempts"][-1]["status"] = status
    else:
        report["results"].remove(row)
    until = (datetime.fromisoformat(plan["planned_at"]) + timedelta(days=days)).date().isoformat()
    plan["exceptions"] = [{"id": name, "reason": "r", "owner": "o", "until": until}]
    assert (judge(plan, executed, faults)["verdict"] == "PASS") == (days >= 0)


@given(records(breaks=False), st.booleans())
def test_nothing_to_test_is_not_applicable_only_when_the_plan_says_so(record, allowed):
    # rule: R-proof-5
    plan, executed, faults = record
    for job in plan["jobs"].values():
        job.update(tests=[], may_be_empty=allowed)
    for report in executed["reports"]:
        report["results"] = []
    assert judge(plan, executed, faults)["verdict"] == ("N/A" if allowed else "INCOMPLETE")


@given(records(), st.sampled_from(["failed", "timeout", "error"]), st.data())
def test_a_pass_on_retry_keeps_the_first_result_in_view(record, first, data):
    # rule: R-proof-6
    plan, executed, faults = record
    _, row = data.draw(st.sampled_from(rows(executed)))
    row["attempts"].insert(0, attempt(first, datetime.fromisoformat(plan["planned_at"])))
    summary = judge(plan, executed, faults)
    assert summary["verdict"] == "PASS"
    assert summary["first_try_failures"] == 1 and summary["passed_on_retry"] == 1


@given(records(), st.sampled_from([None, "plan", "executed", "faults"]), st.sampled_from([None, "base", "head"]))
def test_the_folder_passes_only_when_whole_and_current(record, broken, moved):
    # rule: R-proof-7
    with tempfile.TemporaryDirectory() as folder:
        for name, data in zip(("plan", "executed", "faults"), record):
            text = json.dumps(data)
            Path(folder, f"{name}.json").write_text(text[:-1] if name == broken else text)
        now = {key: record[0][key] + ("x" if key == moved else "") for key in ("base", "head")}
        summary = check(folder, **now)
        assert (summary["verdict"] == "PASS") == (broken is None and moved is None)
        assert json.loads(Path(folder, "summary.json").read_text())["verdict"] == summary["verdict"]


@given(records(breaks=False), st.sampled_from(["whole", "nothing to test", "failed", "stale base", "stale head"]),
       st.data())
def test_the_proof_command_exits_zero_only_for_a_verdict_that_can_be_trusted(record, state, data):
    # rule: R-proof-7
    plan, executed, faults = record
    if state == "nothing to test":
        for job in plan["jobs"].values():
            job.update(tests=[], may_be_empty=True)
        for report in executed["reports"]:
            report["results"] = []
    if state == "failed":
        data.draw(st.sampled_from(rows(executed)))[1]["attempts"][0]["status"] = "failed"
    now = {key: plan[key] + ("x" if state == f"stale {key}" else "") for key in ("base", "head")}
    with tempfile.TemporaryDirectory() as folder:
        for name, part in zip(("plan", "executed", "faults"), record):
            Path(folder, f"{name}.json").write_text(json.dumps(part))
        code = call(folder, "proof", folder, "--base", now["base"], "--head", now["head"])[0]
    assert (code == 0) == (state in ("whole", "nothing to test"))


token_text = st.text("ABCDEFGHJKLMNPQRSTUVWXYZ23456789", min_size=20, max_size=30)
secrets = st.one_of(
    st.builds("{}@{}.com".format, words, words),
    st.builds("ghp_{}".format, token_text),
    st.builds("github_pat_{}".format, token_text),
    st.builds("sk-{}".format, token_text),
    st.builds("AKIA{}".format, st.text("ABCDEFGHJKLMNPQRSTUVWXYZ23456789", min_size=16, max_size=16)),
    st.builds("eyJ{}.{}.{}".format, token_text, token_text, token_text),
    st.builds("Bearer {}".format, token_text),
    st.builds("session_id={}".format, token_text),
)


@given(st.lists(st.tuples(words, secrets), min_size=1, max_size=5))
def test_scrubbing_leaves_no_token_or_address(parts):
    # rule: R-proof-8
    clean = scrub("\n".join(f"{word} {secret}" for word, secret in parts))
    for word, secret in parts:
        assert secret.split(" ")[-1].split("=")[-1] not in clean
        assert word in clean
    assert scrub(clean) == clean
