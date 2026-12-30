"""Set the lock up in a repository."""
import json
import os
import shutil
from pathlib import Path

from .guard import install_pre_push
from .paths import category
from .repo import command_files, git

PLUGIN = Path(__file__).resolve().parent.parent
TEMPLATES = PLUGIN / "templates"
START, END = "<!-- test-lock:start -->", "<!-- test-lock:end -->"
LOCKED_PATHS = [".test-lock/*.json", ".test-lock/run.py", ".test-lock/testlock/**", ".test-lock/templates/**",
                ".github/**", ".claude/settings.json", ".claude/settings.local.json"]
OWNED = ["/.test-lock/", "/.github/", "/.claude/", "/AGENTS.md"]


def arguments(parser):
    parser.add_argument("repo")
    parser.add_argument("--base", required=True, help="branch that pull requests merge into")
    parser.add_argument("--test", required=True, help="command that runs every test")
    parser.add_argument("--mutation", required=True,
                        help="command that mutation tests the code changed since $TEST_LOCK_BASE and fails on survivors")
    parser.add_argument("--setup", help="command that installs what the tests need on a GitHub runner")
    parser.add_argument("--judge", action="append", default=[], help="glob of another file that decides what passes")
    parser.add_argument("--owner", required=True, help="GitHub login that must approve lock and test changes")


def settings(existing, frozen):
    """Deny rules and sandbox, merged into the repository's settings."""
    data = dict(existing)
    permissions = data.setdefault("permissions", {})
    deny = [f"Edit(/{p})" for p in LOCKED_PATHS + frozen]
    permissions["deny"] = sorted(set(permissions.get("deny", [])) | set(deny))
    sandbox = data.setdefault("sandbox", {})
    sandbox["enabled"] = True
    sandbox["allowUnsandboxedCommands"] = False
    files = sandbox.setdefault("filesystem", {})
    files["denyWrite"] = sorted(set(files.get("denyWrite", [])) | {f"./{p.removesuffix('/**')}" for p in LOCKED_PATHS + frozen if "*.json" not in p})
    return data


def section(existing, text):
    block = f"{START}\n{text.strip()}\n{END}\n"
    if START in existing:
        return existing[:existing.index(START)] + block + existing[existing.index(END) + len(END):].lstrip("\n")
    return existing.rstrip("\n") + ("\n\n" if existing.strip() else "") + block


def write(root, path, text):
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text)


def read(root, path):
    target = root / path
    return target.read_text() if target.exists() else ""


def run(args):
    root = Path(git(os.path.abspath(args.repo), "rev-parse", "--show-toplevel").strip())
    write(root, ".test-lock/config.json", json.dumps(
        {"base_branch": args.base, "test_command": args.test, "mutation_command": args.mutation,
         "judge_globs": args.judge, **({"setup_command": args.setup} if args.setup else {})}, indent=2) + "\n")
    skip = shutil.ignore_patterns("__pycache__")
    for name in ("testlock", "templates"):
        shutil.copytree(PLUGIN / name, root / ".test-lock" / name, dirs_exist_ok=True, ignore=skip)
    shutil.copy(PLUGIN / "run.py", root / ".test-lock" / "run.py")
    write(root, ".test-lock/rules/README.md", (TEMPLATES / "rules.md").read_text())
    write(root, ".github/workflows/test-lock.yml", (TEMPLATES / "workflow.yml").read_text())
    write(root, ".github/workflows/test-lock-run.yml", (TEMPLATES / "run.yml").read_text())
    write(root, "AGENTS.md", section(read(root, "AGENTS.md"), (TEMPLATES / "agents.md").read_text()))
    tracked = git(str(root), "ls-files", "-z").split("\0")
    judge = tuple(args.judge) + command_files(json.loads(read(root, ".test-lock/config.json")), set(tracked))
    frozen = [p for p in tracked if p and category(p, judge) in ("test", "snapshot", "judge")]
    existing = json.loads(read(root, ".claude/settings.json") or "{}")
    write(root, ".claude/settings.json", json.dumps(settings(existing, frozen), indent=2) + "\n")
    owners = "".join(f"{p} @{args.owner}\n" for p in OWNED)
    current = read(root, ".github/CODEOWNERS")
    write(root, ".github/CODEOWNERS", current + "".join(
        line for line in owners.splitlines(keepends=True) if line not in current))
    install_pre_push(str(root))
    print(f"test-lock installed in {root}. Commit these files and open a pull request.")
    return 0
