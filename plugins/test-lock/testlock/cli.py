"""Commands: hook <event>, check, ci <job>, proof, pre-push, guard, install."""
import argparse
import json
import os
import sys

from . import ci, guard, hooks, install, proof
from .catalog import report
from .repo import Repo, git


def main(argv=None):
    parser = argparse.ArgumentParser(prog="test-lock")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("hook").add_argument(
        "event", choices=["session-start", "user-prompt", "pre-tool-use", "post-tool-use", "stop"])
    checking = commands.add_parser("check")
    checking.add_argument("--repo", default=".")
    checking.add_argument("--base", required=True)
    checking.add_argument("--head", required=True)
    running = commands.add_parser("ci")
    running.add_argument("job", choices=["tests", "mutation"])
    running.add_argument("--base", required=True)
    proving = commands.add_parser("proof")
    proving.add_argument("directory", help="folder holding plan.json, executed.json and faults.json")
    proving.add_argument("--base", help="commit the base branch is at now")
    proving.add_argument("--head", help="commit the change is at now")
    commands.add_parser("pre-push")
    commands.add_parser("guard")
    install.arguments(commands.add_parser("install"))
    args = parser.parse_args(argv)

    if args.command == "hook":
        code, text = hooks.run(args.event, json.load(sys.stdin))
        if text:
            print(text, file=sys.stderr)
        return code
    if args.command == "check":
        root = os.path.abspath(args.repo)
        base = git(root, "merge-base", args.base, args.head).strip()
        found = Repo(root, base=base, head=args.head).violations()
        print(report(found) if found else "test-lock: no weakened or fake tests found.")
        return 1 if found else 0
    if args.command == "proof":
        summary = proof.check(args.directory, args.base, args.head)
        print(f"test-lock: {summary['verdict']}", file=sys.stderr)
        for problem in summary["problems"]:
            print(f"  {problem['kind']}: {problem['id']}", file=sys.stderr)
        return 0 if summary["verdict"] in ("PASS", "N/A") else 1
    if args.command == "install":
        return install.run(args)
    root = git(".", "rev-parse", "--show-toplevel").strip()
    if args.command == "ci":
        return ci.run(args.job, root, args.base)
    if args.command == "guard":
        if not guard.installed(root):
            print("test-lock: this repository has no .test-lock/run.py. Run install first.", file=sys.stderr)
            return 1
        guard.install_pre_push(root)
        return 0
    return guard.pre_push(root, sys.stdin.read(), approved=hooks.approved_for(root))
