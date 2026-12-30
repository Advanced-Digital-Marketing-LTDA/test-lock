#!/usr/bin/env python3
"""Mutation test the lock with mutmut. Fails when fewer than 80% of the sampled mutants are killed.

A full run takes hours, so this tests a sample drawn from the mutant names. Pass a number to change its size.

mutmut needs the package at the top of its working directory, so this copies it into one.
The copy runs 3 generated cases per property, which can only kill fewer mutants than a full run.
Needs: pip install mutmut==3.10.0 pytest==9.2.0 hypothesis==6.179.0
"""
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

GOAL = 80
SAMPLE = 400
ROOT = Path(__file__).resolve().parent.parent
CONFTEST = """import os
import sys
from hypothesis import HealthCheck, settings

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
settings.register_profile("mutation", max_examples=3, deadline=None, derandomize=True, database=None,
                          suppress_health_check=list(HealthCheck))
settings.load_profile("mutation")
"""
CONFIG = """[mutmut]
source_paths=testlock
also_copy=
    testlock
    tests
    plugins
    templates
    run.py
pytest_add_cli_args_test_selection=tests
"""


def main():
    with tempfile.TemporaryDirectory() as box:
        work = Path(box)
        skip = shutil.ignore_patterns("__pycache__", ".hypothesis")
        shutil.copytree(ROOT / "plugins" / "test-lock" / "testlock", work / "testlock", ignore=skip)
        shutil.copytree(ROOT / "plugins", work / "plugins", ignore=skip)
        shutil.copytree(ROOT / "plugins" / "test-lock" / "templates", work / "templates")
        shutil.copy(ROOT / "plugins" / "test-lock" / "run.py", work / "run.py")
        shutil.copytree(ROOT / "tests", work / "tests", ignore=skip)
        (work / "tests" / "conftest.py").write_text(CONFTEST)
        (work / "setup.cfg").write_text(CONFIG)
        # A run's evidence names the lock's own commit, so the copy needs one.
        for step in (["init", "-q"], ["commit", "-q", "--allow-empty", "-m", "mutation copy"]):
            subprocess.run(["git", "-c", "user.name=mutation", "-c", "user.email=mutation@localhost", *step],
                           cwd=work, check=True)
        mutmut = lambda *args: subprocess.run([sys.executable, "-m", "mutmut", *args], cwd=work, check=True)
        mutmut("run", "testlock.cli.*")  # writes every mutant and records which tests reach each
        names = sorted(n for meta in (work / "mutants" / "testlock").glob("*.meta")
                       for n in json.loads(meta.read_text())["exit_code_by_key"])
        # The same code always draws the same sample, so a refused run cannot be retried into a pass.
        chosen = random.Random("\n".join(names)).sample(names, min(int(sys.argv[1]) if sys.argv[1:] else SAMPLE, len(names)))
        mutmut("run", *chosen)
        codes = {}
        for meta in (work / "mutants" / "testlock").glob("*.meta"):
            codes.update(json.loads(meta.read_text())["exit_code_by_key"])
    from mutmut.stats import status_by_exit_code

    survivors = sorted(n for n in chosen if status_by_exit_code[codes[n]] not in ("killed", "timeout", "segfault"))
    killed = len(chosen) - len(survivors)
    score = 100 * killed / len(chosen)
    print("\n".join(f"{status_by_exit_code[codes[n]]}: {n}" for n in survivors))
    print(f"{killed} of {len(chosen)} sampled mutants killed, of {len(names)} in all: {score:.1f}% (goal {GOAL}%)")
    return 0 if score >= GOAL else 1


if __name__ == "__main__":
    sys.exit(main())
