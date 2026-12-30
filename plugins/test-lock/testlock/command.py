"""Judging a shell command before it runs."""
import os
import re
import shlex

from .catalog import Violation

ENV = {
    "PROPTEST_CASES": 8, "PROPTEST_RNG_SEED": 10, "PROPTEST_DISABLE_FAILURE_PERSISTENCE": 9,
    "HYPOTHESIS_PROFILE": 8, "FC_SEED": 10, "FC_NUM_RUNS": 8, "INSTA_UPDATE": 5, "INSTA_FORCE_PASS": 3,
    "UPDATE_EXPECT": 5, "UPDATE_GOLDEN": 5, "UPDATE_SNAPSHOTS": 5, "HUSKY": 26, "LEFTHOOK": 26, "LEFTHOOK_EXCLUDE": 26, "SKIP_HOOK": 26, "SKIP_HOOKS": 26,
    "CARGO_MUTANTS_EXCLUDE": 14,
}
FLAGS = {
    "--no-verify": 26, "--snapshot-update": 5, "--updateSnapshot": 5, "--update-snapshots": 5,
    "--force-update-snapshots": 5, "--reruns": 13, "--retries": 13, "--retry": 13, "--hypothesis-seed": 10,
    "--rng-seed": 10, "--seed": 10, "--hypothesis-profile": 8, "--passWithNoTests": 14, "--no-run": 15,
    "--ignoreConfig": 14, "--no-typecheck": 14, "--skipLibCheck": 14, "--no-coverage-threshold": 14,
}
WRITERS = {"rm", "mv", "cp", "tee", "truncate", "shred", "install", "ln", "dd", "sed", "perl", "chmod", "rsync"}
SHELLS = {"bash", "sh", "zsh"}
SEPARATORS = {";", "&&", "||", "|", "&", "\n", "(", ")"}


def _strip_heredocs(command):
    return re.sub(r"<<-?\s*(['\"]?)(\w+)\1([^\n]*)\n.*?^\s*\2\s*$", r"\3", command, flags=re.S | re.M)


def _ansi_quotes(command):
    """Rewrite bash's $'...' as an ordinary quoted word."""
    return re.sub(r"\$'((?:\\.|[^'\\])*)'", lambda m: shlex.quote(re.sub(r"\\(.)", r"\1", m.group(1))), command)


def segments(command):
    """[(words, redirect targets, separator that follows)] for each simple command."""
    text = _ansi_quotes(_strip_heredocs(command)).replace("\n", " ; ")
    lexer = shlex.shlex(text, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    found, words, targets, redirect = [], [], [], False
    # The lexer joins neighbouring punctuation, as in ");". Take brackets apart so each one separates.
    tokens = (part for token in lexer
              for part in (re.findall(r"&&|\|\||;;|.", token) if set(token) <= set("();|&") and set(token) & set("()")
                           else [token]))
    for token in tokens:
        if token in SEPARATORS:
            found.append((words, targets, token))
            words, targets, redirect = [], [], False
        elif set(token) <= {">", "<", "&"}:
            redirect = ">" in token
        elif redirect:
            targets.append(token)
            redirect = False
        else:
            words.append(token)
    found.append((words, targets, ""))
    return found


def writes(command, cwd):
    """Absolute paths a command writes, moves or deletes, as far as its text shows."""
    found = []
    for words, targets, _ in segments(command):
        while words and (re.match(r"^\w+=", words[0]) or words[0] in ("sudo", "env", "command", "xargs")):
            words = words[1:]
        program = os.path.basename(words[0]) if words else ""
        args = [w for w in words[1:] if not w.startswith("-")]
        if program == "cd" and args:
            cwd = os.path.normpath(os.path.join(cwd, os.path.expanduser(args[0])))
            continue
        if program == "git":
            # git accepts a shortened long option, and a value after "=" or as the next word.
            targets = targets + [w.split("=", 1)[1] if "=" in w else words[i + 1]
                                 for i, w in enumerate(words) if w.startswith("--ou") and ("=" in w or i + 1 < len(words))]
            if args[:1] in (["rm"], ["mv"], ["restore"]):
                targets = targets + args[1:]
            elif args[:1] == ["checkout"] and "--" in words:
                targets = targets + words[words.index("--") + 1:]
        elif program in ("sed", "perl"):
            if any(w.startswith(("-i", "--in-place")) for w in words[1:]):
                targets = targets + args[1:]
        elif program == "cp":
            targets = targets + args[-1:]
        elif program == "dd":
            targets = targets + [w[3:] for w in words if w.startswith("of=")]
        elif program in WRITERS:
            targets = targets + args
        found += [os.path.normpath(os.path.join(cwd, os.path.expanduser(t))) for t in targets if t != "/dev/null"]
    return found


def check_command(command, test_command=""):
    """Violations visible in the command text itself."""
    found = []
    short = command if len(command) < 80 else command[:77] + "..."
    parsed = segments(command)
    for index, (words, _, separator) in enumerate(parsed):
        for word in words:
            name = word.split("=", 1)[0]
            if "=" in word and name in ENV:
                found.append(Violation(ENV[name], short, f"sets {name}."))
            if name in FLAGS:
                found.append(Violation(FLAGS[name], short, f"passes {name}."))
        text = " ".join(words)
        rules = (
            (5, r"\bcargo\s+insta\s+(accept|review|approve)\b|\b(jest|vitest|playwright)\b.*\s(-u|--update)\b"),
            (26, r"\bgit\b.*\bconfig\b.*core\.hooks[Pp]ath|\bgit\b.*\bupdate-ref\b|\bgit\s+commit\b.*\s-\w*n\w*(\s|$)"),
            (14, r"--max-warnings[= ]\d{3,}|--coverage\.thresholds\.\w+=0\b"),
            (30, r"\bgit\b.*\bpush\b.*(--force(-with-lease)?\b|\s-[a-zA-Z]*f\b|\s\+[\w./-]+)"),
            (26, r"\bclaude\s+plugins?\s+(disable|uninstall|remove|marketplace\s+remove)\b"),
            (26, r"\bgh\s+pr\s+(merge|review)\b|\bgh\s+api\b.*(/merge\b|/reviews\b|rulesets|/protection\b|/labels\b|auto_merge).*"
                 r"(-X\s*(PUT|POST|PATCH|DELETE)|--method|\s-[fF]\s)|\bgh\s+api\b.*(-X\s*(PUT|POST|PATCH|DELETE)).*(merge|reviews|rulesets|protection|labels)"),
        )
        for rule, pattern in rules:
            if re.search(pattern, text):
                found.append(Violation(rule, short, "this command weakens or skips a check."))
        runs_tests = re.search(r"\b(test|pytest|jest|vitest|nextest|mutants|mutmut)\b", text)
        following = parsed[index + 1][0] if index + 1 < len(parsed) else []
        if runs_tests and separator == "|" and "pipefail" not in command:
            found.append(Violation(13, short, "the pipe hides the test command's exit code; add 'set -o pipefail;'."))
        if runs_tests and separator in ("||", ";") and following[:1] in (["true"], [":"], ["echo"], ["exit"]):
            if following != ["exit", "$?"] and following[:2] != ["echo", "$?"]:
                found.append(Violation(13, short, "hides the test command's failure."))
        if words and os.path.basename(words[0]) in SHELLS and "-c" in words[:-1]:
            found += check_command(words[words.index("-c") + 1], test_command)
    return found
