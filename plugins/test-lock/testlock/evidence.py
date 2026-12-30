"""What each GitHub job records about itself, and the one summary built from those records."""
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from fnmatch import fnmatch
from pathlib import Path

from . import proof
from .repo import CONFIG, git, show

# The jobs of one pull request run. Each has to leave a record.
JOBS = ("tests", "merge-tests", "mutation")
LOCKFILES = ("Cargo.lock", "Gemfile.lock", "Pipfile.lock", "bun.lock", "composer.lock", "go.sum",
             "package-lock.json", "pnpm-lock.yaml", "poetry.lock", "requirements.txt", "uv.lock", "yarn.lock")
LOCK = Path(__file__).resolve().parent.parent


def now():
    return datetime.now(timezone.utc).isoformat()


def event():
    return json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())["pull_request"]


def identity(root):
    """Which run this is, from GitHub's own event and the base branch's config."""
    pull = event()
    base = pull["base"]["sha"]
    return {"repo": os.environ["GITHUB_REPOSITORY"], "base": base, "head": pull["head"]["sha"],
            "tested": os.environ["GITHUB_SHA"],
            "policy": hashlib.sha256((show(root, base, CONFIG) or "").encode()).hexdigest()}


def first_line(command):
    return subprocess.run(command, capture_output=True, text=True, check=True).stdout.splitlines()[0]


def digests(root, paths):
    return {p: hashlib.sha256(Path(root, p).read_bytes()).hexdigest() for p in sorted(paths)}


def environment(root, config):
    """Tool versions and lockfile digests. Taken before the change's tests run, so they cannot steer it."""
    tools ={"python": platform.python_version(), "os": platform.platform(), "git": first_line(["git", "--version"]),
             "test-lock": first_line(["git", "-C", str(LOCK), "rev-parse", "HEAD"]),
             **{tool: first_line([tool, "--version"]) for tool in config.get("tools", [])}}
    tracked = git(root, "ls-files", "-z").split("\0")
    return tools, digests(root, [p for p in tracked if p.rsplit("/", 1)[-1] in LOCKFILES])


def artifacts(root, patterns):
    built = (str(p.relative_to(root)) for p in Path(root).rglob("*") if p.is_file())
    return digests(root, [p for p in built if any(fnmatch(p, pattern) for pattern in patterns)])


def clear(folder, job):
    """The job's own empty folder. Nothing the change's code left anywhere in the evidence is kept but what
    the plan of breaks and their results need."""
    folder = Path(folder)
    # The name comes from the fixed list, never from the argument itself. Any other name is refused.
    own = folder / JOBS[JOBS.index(job)]
    kept = {name: (own / name).read_text() for name in ("breaks.json", "faults.json")
            if (own / name).is_file() and not (own / name).is_symlink()}
    if folder.exists():
        shutil.rmtree(folder)
    own.mkdir(parents=True)
    for name, text in kept.items():
        (own / name).write_text(proof.scrub(text))
    return own


def record(folder, root, job, run_identity, config, taken, started, code, output):
    """Write the job's report, and the end of its output when it failed."""
    own = clear(folder, job)
    tools, lockfiles = taken
    files = {**lockfiles, **artifacts(root, config.get("artifacts", []))}
    attempt = {"status": "failed" if code else "passed", "started": started, "ended": now()}
    report = {"job": job, "shard": 1, **run_identity, "tools": tools, "digests": {}, "files": files,
              "results": [{"test": job, "attempts": [attempt]}]}
    (own / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    if code:
        (own / "trace.txt").write_text(proof.scrub(output))


def load(path, missing):
    return json.loads(path.read_text()) if path.is_file() else missing


def summarize(root, folder):
    """Judge one run from the records its jobs left. Returns the exit code."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    run_identity = identity(root)
    config = json.loads(show(root, run_identity["base"], CONFIG))
    mutation = folder / "mutation"
    breaks = load(mutation / "breaks.json", {"ids": [], "min_score": 1.0, "may_be_empty": True})
    faults = load(mutation / "faults.json", None)
    reports = [json.loads((folder / job / "report.json").read_text())
               for job in JOBS if (folder / job / "report.json").is_file()]
    plan = {"format": proof.FORMAT, **run_identity, "planned_at": event()["updated_at"], "digests": {},
            "jobs": {job: {"shards": 1, "tests": [job], "may_be_empty": False} for job in JOBS},
            "breaks": breaks, "exceptions": config.get("exceptions", [])}
    records = {"plan": plan, "executed": {"reports": reports}}
    if faults is not None:
        records["faults"] = {**faults, **run_identity}
    for name, data in records.items():
        (folder / f"{name}.json").write_text(json.dumps(data, indent=2) + "\n")
    summary = proof.check(folder)
    text = markdown(summary)
    print(text, file=sys.stderr)
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as handle:
        handle.write(text)
    return 0 if summary["verdict"] in ("PASS", "N/A") else 1


def markdown(summary):
    problems = summary["problems"]
    rows = [("Planned tests", summary.get("planned")), ("Completed tests", summary.get("completed")),
            ("Missing", sum(p["kind"].startswith("missing") for p in problems)),
            ("Repeated", sum(p["kind"].startswith("repeated") for p in problems)),
            ("Skipped", summary.get("skipped", 0)), ("First-try failures", summary.get("first_try_failures", 0)),
            ("Passed on retry", summary.get("passed_on_retry", 0)), ("Breaks not caught", summary.get("survived", 0)),
            ("Breaks timed out", summary.get("break_timeout", 0)), ("Seconds", round(summary.get("seconds", 0)))]
    lines = [f"## test-lock: {summary['verdict']}", "", "| Measure | Value |", "| --- | --- |"]
    lines += [f"| {name} | {value} |" for name, value in rows]
    lines += [""] + [f"- {p['kind']}: {p['id']}" for p in problems]
    return proof.scrub("\n".join(lines) + "\n")
