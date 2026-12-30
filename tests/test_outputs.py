"""Properties for what a run reports, what leaves the private-cases job and where commands run."""
import copy
import os
import socket
import sys
from datetime import datetime, timedelta, timezone

from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO, git, locked_repo, put
from strategies import LANGS, names, numbers
from test_boxed import committed
from test_cli import call
from test_install import lock
from test_proof import records, rows
from testlock import evidence, watch
from testlock.proof import judge
from testlock.repo import command_files

langs = st.sampled_from(LANGS)


@given(records(), st.data())
def test_every_count_is_what_the_records_hold(record, data):
    # rule: R-proof-6
    plan, executed, faults = record
    every = rows(executed)
    skipped = data.draw(st.integers(0, len(every)))
    for _, row in every[:skipped]:
        row["attempts"][-1]["status"] = "skipped"
    survived = data.draw(st.integers(0, len(faults["results"])))
    for row in faults["results"][:survived]:
        row["outcome"] = "survived"
    summary = judge(plan, executed, faults)
    assert summary.get("skipped", 0) == skipped and summary.get("survived", 0) == survived
    # Every attempt and every break in these records takes one second.
    assert summary["seconds"] == len(every) + len(faults["results"])


@given(records(), st.data())
def test_each_kind_of_damage_is_reported_by_name_and_place(record, data):
    # rule: R-proof-1
    plan, executed, faults = record
    report = data.draw(st.sampled_from(executed["reports"]))
    where = f"{report['job']} {report['shard']}"
    row = data.draw(st.sampled_from(report["results"] or rows(executed)[0][0]["results"]))
    broken = data.draw(st.sampled_from(faults["results"]))["id"]

    def found(damage):
        damaged = copy.deepcopy((plan, executed, faults))
        target = next(r for r in damaged[1]["reports"] if (r["job"], r["shard"]) == (report["job"], report["shard"]))
        damage(damaged, target)
        return [(p["kind"], p["id"]) for p in judge(*damaged)["problems"]]

    assert ("repeated shard", where) in found(lambda d, r: d[1]["reports"].append(copy.deepcopy(r)))
    assert ("mismatched head", where) in found(lambda d, r: r.update(head=r["head"] + "x"))
    assert ("repeated break", broken) in found(
        lambda d, r: d[2]["results"].append(next(x for x in d[2]["results"] if x["id"] == broken)))
    if row in report["results"]:
        at = report["results"].index(row)
        assert ("repeated test", row["test"]) in found(lambda d, r: r["results"].append(r["results"][at]))
        for attempts in ([], [{**row["attempts"][0], "status": "ok"}]):
            assert ("no result", row["test"]) in found(lambda d, r: r["results"][at].update(attempts=attempts))


KINDS = st.lists(st.sampled_from(["missing test", "repeated test", "mismatched head", "no result"]), max_size=12)
amounts = st.integers(0, 10**6)


@given(KINDS, st.fixed_dictionaries({key: amounts for key in (
    "planned", "completed", "skipped", "first_try_failures", "passed_on_retry", "survived", "break_timeout")}))
def test_the_job_summary_shows_each_count(kinds, counts):
    # rule: R-suite-2
    text = evidence.markdown({"verdict": "FAIL", "problems": [{"kind": k, "id": "x"} for k in kinds],
                              "seconds": counts["planned"], **counts})
    shown = dict(line.strip("| ").split(" | ") for line in text.splitlines() if line.startswith("| "))
    wanted = {"Planned tests": counts["planned"], "Completed tests": counts["completed"],
              "Missing": sum(k.startswith("missing") for k in kinds),
              "Repeated": sum(k.startswith("repeated") for k in kinds), "Skipped": counts["skipped"],
              "First-try failures": counts["first_try_failures"], "Passed on retry": counts["passed_on_retry"],
              "Breaks not caught": counts["survived"], "Breaks timed out": counts["break_timeout"],
              "Seconds": counts["planned"]}
    assert {name: shown[name] for name in wanted} == {name: str(value) for name, value in wanted.items()}


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, fails=st.booleans())
def test_only_pass_or_fail_leaves_the_private_cases_job(lang, name, bound, fails):
    # rule: R-lock-8
    with locked_repo(lang, name, bound) as root, locked_repo(lang, name, bound) as vault, \
            socket.create_server(("127.0.0.1", 0)) as server:
        secret, extra = f"case-{name}-{bound}", f"ci/{name}_extra.sh"
        put(vault, "private.sh", f'echo {secret}; echo {secret} >&2\n'
                                 f'test ! -e "$TEST_LOCK_CASES/.git" && test ! -e {extra} && '
                                 f'test "$(cat value)" = {bound}\n')
        reach = f"import socket; socket.create_connection(('127.0.0.1', {server.getsockname()[1]}), 5)"
        config = {"cases_command": 'sh "$TEST_LOCK_CASES/private.sh"', "judge_globs": ["ci/*.sh"],
                  # Setup has a network.
                  "setup_command": f'{sys.executable} -c "{reach}"'}
        base = committed(root, config, {"value": f"{bound}\n"})
        # A judge file the change adds is not there when the cases run.
        head = committed(root, config, {"value": f"{bound + 1 if fails else bound}\n", extra: "exit 0\n"})
        done = lock(root, "cases", "--base", base, "--head", head, "--cases", vault)
        assert (done.returncode != 0) == fails
        assert secret not in done.stdout + done.stderr
        assert f"the private cases {'failed' if fails else 'passed'}" in done.stderr


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, holds=st.booleans())
def test_commands_run_at_the_root_after_setup_from_any_folder(lang, name, bound, holds):
    # rule: R-lock-8
    with locked_repo(lang, name, bound) as root:
        made = f"{name}.made"
        config = {"setup_command": f"echo {bound} > {made}",
                  "test_command": f'grep -qx {bound if holds else bound + 1} {made}'}
        base = committed(root, config, {f"sub/{name}": "x\n"})
        code = call(os.path.join(root, "sub"), "ci", "tests", "--base", base)[0]
        assert (code == 0) == holds


@given(folder=names, script=names)
def test_a_quoted_command_keeps_the_folder_it_is_run_from(folder, script):
    # rule: R-lock-3
    tracked = {f"{folder}/{script}.sh", f"{script}.sh"}
    command = f"cd {folder} && sh -c 'sh {script}.sh'"
    assert command_files({"test_command": command}, tracked) == (f"{folder}/{script}.sh",)


@given(workflow=names, hours=st.integers(1, 200), silent=st.integers(0, 400))
def test_the_watch_opens_one_issue_exactly_when_a_workflow_is_silent_too_long(workflow, hours, silent):
    # rule: R-suite-4
    moment = datetime(2030, 1, 1, tzinfo=timezone.utc)
    opened = []
    run = {"id": 1, "conclusion": "success", "updated_at": (moment - timedelta(hours=silent)).isoformat()}

    def api(method, path, body=None):
        if method == "POST":
            opened.append(body)
            return {"title": body["title"], "number": len(opened), "created_at": moment.isoformat()}
        assert method == "GET"
        if "/issues" in path:
            return []
        return {"jobs": []} if path.endswith("jobs?per_page=100") else {"workflow_runs": [run]}

    watch.watch(api, f"o/{workflow}", "main", {f"{workflow}.yml": hours}, moment)
    assert len(opened) == (silent > hours)
