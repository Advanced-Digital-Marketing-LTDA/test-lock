"""Judging a shell command before it runs."""
import os
import re
import shlex
from itertools import dropwhile, takewhile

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
# Words that can stand before a command in the same shell.
OPENERS = {"{", "}", "!", "if", "then", "elif", "else", "fi", "while", "until", "do", "done", "time", "command", "builtin"}
TEST_WORD = re.compile(r"\b(test|pytest|jest|vitest|nextest|mutants|mutmut)\b")
# A folder in a path or an address, with its slash. It is looked for only where a name starts, so a long word costs one look.
_FOLDER = re.compile(r"""(?<![^\s/'"=])([^\s/'"=]+)/""")


# What the shell sets apart as it reads: quoted text, comments and here-documents, whichever starts first.
# bash's $'...' becomes an ordinary quoted word. A # right after an escaped character is part of a word.
_APART = re.compile(r"""\$'(?P<ansi>(?:\\.|[^'\\])*)'|(?P<kept>\$\$|'[^']*'|"(?:\\.|[^"\\])*"|\\.\#*)|"""
                    r"""(?<![^ \t\n;&|()])#[^\n]*|"""
                    r"""(?<!<)<<-?[ \t]*(?P<q>['"]?)(?P<end>\w+)(?P=q)(?P<rest>[^\n]*)\n.*?^\s*(?P=end)\s*$""", re.S | re.M)


def _strip_text(command):
    """The command in plain quotes, without its comments and the bodies of its here-documents."""
    return _APART.sub(lambda m: shlex.quote(re.sub(r"\\(.)", r"\1", m["ansi"])) if m["ansi"] is not None
                      else m["kept"] or _strip_text(m["rest"] or ""), command)


# The number of the stream that a redirect is for, and streams that are joined or closed, as in 2>&1 or >&-.
# Neither names a file, and both would read as words. Quoted text is kept.
_STREAMS = re.compile(r"""(?P<kept>'[^']*'|"(?:\\.|[^"\\])*"|\\.)|(?<![^\s;&|()<>])\d+(?=[<>])|"""
                      r"""[<>]&[ \t]*(?:\d+-?|-)(?=[\s;&|()<>`]|$)""", re.S)


# Quoted or escaped, the shell's signs are text. They get stand-ins there, so the ones the shell acts on stand out.
# $ and { are text in single quotes only.
_QUOTED = str.maketrans("${();<>|&", "\ue000\ue001\ue002\ue003\ue004\ue005\ue006\ue007\ue008")
_UNQUOTED = {mark: sign for sign, mark in _QUOTED.items()}
_FILLED = {ord(c): _QUOTED[ord(c)] for c in "${"}
_SIGNS = {sign: mark for sign, mark in _QUOTED.items() if sign not in _FILLED}
_UNSIGNED = {mark: sign for sign, mark in _SIGNS.items()}
_ANGLES = {ord(c): _QUOTED[ord(c)] for c in "<>"}
# Programs that hand their words to a shell, which acts on the signs in them.
_READ_AGAIN = {"eval", "parallel", "sem", "ssh", "tmux", "watch"}


def segments(command, skip=()):
    """[(words, redirect targets, separator that follows)] for each simple command.

    What < or <<< hands to a command is one of its words, unless `skip` holds that sign."""
    return [([w.translate(_UNQUOTED) for w in words], [t.translate(_UNQUOTED) for t in targets], after)
            for words, targets, after in _marked(command, skip)]


def _marked(command, skip=()):
    """The segments of a command, with stand-ins for the signs that are text."""
    text = _STREAMS.sub(lambda m: (m["kept"] or " ").translate(_SIGNS), _strip_text(command)).replace("\n", " ; ")
    lexer = shlex.shlex(text, posix=True, punctuation_chars=True)
    lexer.commenters = ""
    lexer.whitespace_split = True
    found, words, targets, redirect, skipped = [], [], [], False, False
    # The lexer joins neighbouring punctuation, as in ");". Take brackets apart so each one separates.
    # A command in <( ) or >( ) is a command of its own.
    tokens = (part.lstrip("<>") if part.endswith("(") else part for token in lexer
              for part in (re.findall(r"[<>]?\(|&?[<>][<>&|]*|&&|\|\||;;|.", token)
                           if set(token) <= set("();|&<>") and set(token) & set("()") else [token]))
    for token in tokens:
        if token in SEPARATORS or token == "|&":
            found.append((words, targets, token.replace("|&", "|")))
            words, targets, redirect, skipped = [], [], False, False
        elif set(token) <= set("<>&|") and set(token) & set("<>"):
            redirect, skipped = ">" in token, token in skip
        elif redirect:
            targets.append(token)
            redirect = False
        elif skipped:
            skipped = False
        else:
            words.append(token)
    found.append((words, targets, ""))
    return found


READERS = {"cat", "head", "tail", "wc", "ls", "grep", "cd"}
GIT_READERS = {"status", "log", "show", "diff", "ls-files", "ls-remote"}
# Options, in any shortened form git accepts, that write a file or run a program.
GIT_ACTS = ("--ou", "--ext", "--exe", "--up")
GH_READS = {"--jq", "-q", "--paginate", "--include", "-i", "--silent", "--slurp", "--template", "-t"}
# Text that can run another command, or that only the shell can finish reading: here-documents, continued lines, $'\...'.
UNSETTLED = re.compile(r"\$\(|`|[<>]\(|<<|\\\n|\$'[^']*\\")
# Options of find and rg that write a file or start a program. In rg, z counts unless it belongs to another option's value.
FIND_ACTS = re.compile(r"-(?:exec|ok)(?:dir)?|-delete|-fls|-fprint[f0]?")
RG_ACTS = re.compile(r"(?s)--(?:pre|hostname-bin)(?:=.*)?|--search-zip|-[^-ABCEMTdefgjmrtz]*z.*")
# What can start a program or write a file in awk: system(), a single |, >, and gawk's @ and extension().
AWK_ACTS = re.compile(r"system|extension|[@>]|(?<!\|)\|(?!\|)")
# sed commands that print, delete from the output or stop, each with the lines it is for.
_LINE = r"(?:\d+|\$|/(?:\\.|[^\\/])*/)"
_PRINT = rf"(?:{_LINE}(?:,[+~]?{_LINE})?)?!?[pdq=]"
SED_PRINTS = re.compile(rf"{_PRINT}(?:[;\s]+{_PRINT})*[;\s]*")
SED_SWITCHES = re.compile(r"-[nErsuz]+|--(?:quiet|silent|regexp-extended|separate)")


def _sed_prints(args):
    """True when sed gets only scripts that print, and no option that is not known to be safe."""
    scripts, others, after_e = [], [], False
    for word in args:
        if after_e:
            scripts.append(word)
            after_e = False
        elif re.fullmatch(r"-[nErsuz]*e", word):
            after_e = True
        elif not word.startswith("-"):
            others.append(word)
        elif not SED_SWITCHES.fullmatch(word):
            return False
    return all(SED_PRINTS.fullmatch(script) for script in scripts or others[:1] or [""])


def _awk_prints(args):
    """True when awk gets its program in the command, and the program can only print."""
    while args and args[0].startswith("-"):
        if args[0][:2] not in ("-F", "-v"):
            return False
        args = args[1 if args[0][2:] else 2:]
    return bool(args) and not AWK_ACTS.search(args[0])


# Programs that read, each with what tells whether these words keep it to reading.
SEARCHERS = {
    "stat": lambda args: True,
    "find": lambda args: not any(FIND_ACTS.fullmatch(w) for w in args),
    "rg": lambda args: not any(RG_ACTS.fullmatch(w) for w in args),
    "sed": _sed_prints,
    "awk": _awk_prints,
}


def _reads(words, targets):
    """True when a simple command can only read. Anything not known to be safe is not."""
    if set(targets) - {"/dev/null"} or any(w and set(w) <= set("();<>|&") for w in words):
        return False
    program, args = words[0], words[1:]
    if program in READERS:
        return True
    # The shell can turn these into options that are not in the text.
    if any("$" in w or "{" in w for w in args):
        return False
    args = [w.translate(_UNQUOTED) for w in args]
    if program in SEARCHERS:
        return SEARCHERS[program](args)
    if program == "git":
        acts = GIT_ACTS + (("--u",) if args[:1] == ["ls-remote"] else ())
        return bool(args) and args[0] in GIT_READERS and not any(w.startswith(acts) for w in args)
    return words[:2] == ["gh", "api"] and all(w.split("=", 1)[0] in GH_READS for w in args if w.startswith("-"))


def _settled(command):
    """The command with stand-ins for a quoted < or >, which opens no here-document and no <( )."""
    return _APART.sub(lambda m: m[0].translate(_ANGLES) if m["kept"] else m[0], command)


def _literal(command, skip=()):
    """The segments of a command, with stand-ins for the signs that are text and for $ and { in single quotes."""
    return _marked(_APART.sub(lambda m: m[0].translate(_FILLED) if m[0].startswith("'") else m[0], command), skip)


def _reading(command):
    """For each simple command, whether it can only read."""
    if UNSETTLED.search(_settled(command)):
        return [False for _ in segments(command)]
    return [_reads(words, targets) if words else not targets for words, targets, _ in _literal(command)]


def reads_only(command):
    """True when nothing in the command can write a file, run a test or start another program."""
    return all(_reading(command))


def opening(words):
    """The words that open a simple command before its program: assignments, and shell words such as `then`."""
    return next((i for i, w in enumerate(words) if w not in OPENERS and not re.match(r"\w+=", w)), len(words))


# Commands of gh and git that start no program named in the call. An alias cannot take their names.
GH_TALKS = frozenset("""api auth browse cache gist issue label org pr project release repo ruleset run search secret status
variable workflow""".split())
GIT_TALKS = frozenset("""add blame branch checkout cherry-pick clean clone commit describe diff fetch init log ls-files
ls-remote merge merge-base mv pull push rebase reflog remote reset restore rev-list rev-parse revert rm show stash status switch
tag worktree""".split())
# Options, in any shortened form, and variables that hand these programs another one to start.
_HANDS = re.compile(r"--(?:u(?:p(?:l[\w-]*)?)?|rece[\w-]*|e|ex[\w-]*|conf[\w-]*|use-askpass)(?:=|$)|ext::")
_HANDS_HERE = {"rebase": re.compile(r"-\w*x"), "clone": re.compile(r"-\w*[uc]|--te"), "init": re.compile(r"--te")}
_HELPER = re.compile(r"\w*(?:PAGER|EDITOR|VISUAL|BROWSER|SSH|SSH_COMMAND|PROXY_COMMAND|ASKPASS|DIFF|CONFIG_\w+)=")


# Folders of the system's own programs. A script anywhere else can carry the name of one of them.
_SYSTEM = re.compile(r"^/(?:usr/(?:local/)?|opt/homebrew/)?s?bin/")


def _known(word):
    """The name of a program that is called by its name or from a system folder, and any other path as it is."""
    return _SYSTEM.sub("", word)


def _only_talks(words):
    """True for a program that prints, fetches, sends or keeps history, unless this call hands it a command to run."""
    start = opening(words)
    program, args = _known(words[start]) if words[start:] else "", words[start + 1:]
    if any("$(" in w or "`" in w for w in words) or any(_HANDS.match(w) for w in args):
        return False
    if any(_HELPER.match(w) and TEST_WORD.search(w) for w in words[:start]):
        return False
    if program == "gh":
        # What follows -- in gh repo clone goes to git clone.
        passed = args[args.index("--"):] if "--" in args else []
        return bool(args) and args[0] in GH_TALKS and not any(_HANDS_HERE["clone"].match(w) for w in passed)
    if program == "git":
        # Any other option ahead of the subcommand can set an alias.
        while args[:1] in (["-C"], ["--no-pager"], ["-P"]):
            args = args[2 if args[0] == "-C" else 1:]
        if not args or args[0] not in GIT_TALKS:
            return False
        here = _HANDS_HERE.get(args[0])
        return not (here and any(here.match(w) for w in args[1:]))
    return program in ("curl", "echo", "wget")


def _names_test(words):
    """True when the words name a test runner or a script called after a test.

    A folder on the way counts only when its whole name says so: test/run.sh does, test-tools/build.sh does not."""
    return bool(TEST_WORD.search(_FOLDER.sub(lambda m: m[0] if TEST_WORD.fullmatch(m[1]) else "", " ".join(words))))


# Programs that run what they are piped when one of _STDIN or nothing but options follows them.
# Each with its options that hold the program itself, which can stand in the same word.
INTERPRETERS = dict.fromkeys(("python", "python3"), r"-[bBdEhiIOPqRsSuvVx]*c.*") | {
    "node": r"-p?e|-p|--(?:eval|print)(?:=.*)?", "perl": r"-[alnpw0]*[eE].*", "php": "-r.*", "ruby": r"-[alnpw0]*e.*"}
_STDIN = {"-", "/dev/stdin", "/dev/fd/0", "/proc/self/fd/0"}
# Programs that start another one with the names they are piped, and their options that take the next word.
# A short one can follow others in the same word, and a long one can be cut short.
HANDERS = {"xargs", "parallel"}
_TAKES_NEXT = re.compile(r"-[0oprtx]*[adEIjLnPs]")
_TAKE_NEXT = ("--arg-file", "--delimiter", "--max-args", "--max-chars", "--max-procs", "--process-slot-var")
# Programs that start the one named after their own options, and leave it what they are piped.
WRAPPERS = {"chroot", "doas", "env", "exec", "flock", "ionice", "nice", "nohup", "setsid", "stdbuf", "sudo", "taskset",
            "timeout", "unbuffer"}
# Programs that start nothing, whatever name they are given.
_STARTS_NOTHING = {"[", "[[", "basename", "chmod", "cp", "dirname", "echo", "for", "md5sum", "mv", "printf", "read",
                   "readlink", "realpath", "rm", "select", "sha256sum", "touch"}
_KNOWN = _STARTS_NOTHING | READERS | {"sort", "stat", "tee"}
# What the shell does itself, without a program.
_BUILTINS = {":", "break", "case", "continue", "declare", "exit", "export", "false", "getopts", "let", "local", "readonly", "return",
             "set", "shift", "test", "true", "typeset", "unset", "wait"}
_LOOPS = ("while", "until", "for", "select")
# Commands of the shell whose words are assignments.
_ASSIGNS = {"declare", "eval", "export", "let", "local", "readonly", "typeset"}
# The options that take the next word, of what fills the variables it names behind its options. The one after read -a is a variable.
_FILLS = {"read": r"-[ers]*[diNnptu]", "mapfile": r"-t*[CcdnOsu]", "readarray": r"-t*[CcdnOsu]"}
# The variable that each of them fills when it names none.
_UNNAMED = {"read": "REPLY", "mapfile": "MAPFILE", "readarray": "MAPFILE"}
# A word of a loop's list that can turn into an option. A variable followed by a slash is a folder.
_MAY_BE_OPTION = re.compile(r"(?:^[-{])|\$(?!$|\(|\{?\w+\}?/)")


def _takes_next(option):
    """True when an option of xargs takes the next word as its value."""
    return bool(_TAKES_NEXT.fullmatch(option)) or len(option) > 2 and any(name.startswith(option) for name in _TAKE_NEXT)


def _named(word, files):
    """The word with stand-ins for {} and the variables in `files`. A file's name, or what is left of it, gives no option.
    Any other variable can, and so can ${v:+-x}."""
    return re.sub(r"\$(?:\{(?=\w+(?:\[[@*0]\])?[}%#^,]))?(\w+)|\{\}", lambda m: m[0].translate(_QUOTED) if m[1] is None or m[1] in files else m[0], word)


def _starts(words, files=()):
    """True when a command may start a program whose name it gets, such as a test file. `files` are the variables that hold one."""
    named = [_named(w, files).translate(_SIGNS) for w in words]
    program = [_known(w) for w in named[:1]]
    return bool(words) and not (program[0] in _STARTS_NOTHING | _BUILTINS or _reads(program + named[1:], ()) or _only_talks(words))


def _ahead(args):
    """How many words behind a wrapper can be its program: none after one that names a program that starts nothing.

    That name can also be the value of an option, as in sudo -u cat bash."""
    return next((i for i, (before, w) in enumerate(zip([""] + args, args))
                 if _known(w) in _KNOWN and not before.startswith("-")), len(args))


def _code(args):
    """The command line in the arguments of a shell, which is the word after -c."""
    while args and args[0].startswith("-"):
        if re.fullmatch(r"-\w*c", args[0]):
            return "".join(args[1:2])
        args = args[2 if args[0] in ("-o", "-O") else 1:]
    return ""


def _handed(words):
    """The command line that a command hands to a shell here, or that holds signs which a shell elsewhere acts on.

    The name counts where it can start the program. A file that grep looks into can be called watch."""
    words = words[opening(words):]
    if not _starts(words):
        return ""
    wrapped = os.path.basename(words[0]) in WRAPPERS
    at = next((i for i, w in enumerate(words) if os.path.basename(w) in _READ_AGAIN | SHELLS), len(words))
    if at == len(words) or wrapped and at > _ahead(words[1:]):
        return ""
    program, args, runs = os.path.basename(words[at]), words[at + 1:], wrapped or at == 0
    if program in SHELLS:
        return _code(args) if runs else ""
    if runs and program != "ssh":
        return " ".join(dropwhile(lambda w: w.startswith("-") or w.isdigit(), args))
    if not any(ord(c) in _SIGNS for w in args for c in w):
        return ""
    return " ".join(shlex.quote(w) if re.search(r"""[\s'"\\]""", w) else w for w in args)


def _runs_piped(words):
    """True when a command may run a test script, or a file by its name, that is piped to it."""
    program, args = os.path.basename("".join(words[:1])), words[1:]
    if program in HANDERS:
        while args and args[0].startswith("-"):
            args = args[2 if _takes_next(args[0]) else 1:]
        return _starts(args)
    if program in WRAPPERS:
        # An option can take the next word, and env -S takes a whole command as one, so the program may be any of them.
        args = " ".join(args).split()
        return any(_runs_piped(args[i:]) for i, w in enumerate(args[:_ahead(args)]) if os.path.basename(w) not in WRAPPERS)
    if program not in INTERPRETERS:
        return program in SHELLS
    ahead = list(takewhile(lambda w: not re.fullmatch(INTERPRETERS[program], w), args))
    return bool(_STDIN & set(ahead)) or ahead == args and all(w.startswith("-") for w in args)


def _filled(command):
    """The variables that a command of the shell fills in."""
    program, args = "".join(command[:1]), command[1:]
    if program in _FILLS:
        while args and args[0].startswith("-"):
            args = args[2 if re.fullmatch(_FILLS[program], args[0]) else 1:]
        return args or [_UNNAMED[program]]
    if program == "printf" and "".join(args[:1]).startswith("-v"):
        return [args[0][2:] or "".join(args[1:2])]
    return args[1:2] if program == "getopts" else []


def _testing(text):
    """For each simple command, whether it may run tests: by its own words, by what is piped to it or listed for its loop,
    or as the end of a loop that ran some. Then whether a loop lists test files and anything here could start a program."""
    # `loops` holds what was known where each open loop begins. `depth` counts the brackets that are open in a list, and
    # `more` says that what comes next is words of the list again, not a command in it. `array` says that of x=( ).
    found, files, variables, loops = [], set(), set(), []
    fed = piped = listing = listed = handed = ran = more = array = starts = False
    depth = 0
    for (marked, targets, after), (given, _, _) in zip(_literal(text), _literal(text, ("<", "<<<"))):
        words = [w.translate(_UNSIGNED) for w in marked + targets]
        words = words[:len(marked)] + [t for t in words[len(marked):] if "$(" in t or "`" in t]
        words = ["for", "", "in"] * more + words
        start, named = opening(words), _names_test(words)
        ends = words[:1] == ["done"]
        # What follows `done` is where the loop reads from.
        command = [] if ends or array else words[start:]
        lists = command[:1] in (["for"], ["select"])
        # A list can go on in commands of its own, as in: for f in $(ls tests); do
        inside = listing and "do" not in words[:start]
        listing = lists or inside
        begins = 0 if more else sum(w in _LOOPS for w in words[:start + 1])
        loops += [(handed, piped, ran, inside, depth, variables)] * begins
        ran, piped = ran and not begins, piped or begins > 0 and fed
        handed = handed or begins > 0 and fed or listing and named
        # A variable that is filled again can hold an option.
        given_to = (w.split("=", 1) for w in (words if command and command[0] in _ASSIGNS else words[:start]) if re.match(r"\w+=", w))
        files = files - {v for v, value in given_to if _MAY_BE_OPTION.search(_named(value, files)) or after == "(" and not value}
        # What the command reads from is no name of a variable.
        filled = set(_filled(given[opening(given):]))
        files = files - filled
        if begins and (lists or command[:1] == ["read"]):
            variables = set(command[1:2]) if lists else filled
            files = files | variables
        if lists:
            depth = int(command[2:3] != ["in"])
            # Without a list, the loop goes through "$@".
            if depth and after != "(" or any(_MAY_BE_OPTION.search(_named(w, files - variables)) for w in command[3:]):
                files = files - variables
        # Naming a test file in a list, or looking into one, is no run, unless the shell fills in a command there.
        # A command such as eval fills in what single quotes hold.
        varies = "$" in "".join(command).translate(_UNQUOTED)
        fills = any("$(" in w or "`" in w for w in words)
        # What runs ahead of the list gets its files only around it, or when a loop comes round again.
        listed = listed or lists and named
        starts = starts or (listed or bool(loops) or after == "(") and (_starts(command, files) or fills)
        # A command gets a loop's file from a variable, or reads what is piped to the loop.
        runs = ((fed or piped) and _runs_piped(command) or handed and varies and _starts(command, files)
                or named and (fills or not lists and command[:1] not in (["test"], ["["], ["[["])) and not _only_talks(words))
        looks = bool(marked[start:]) and _reads(marked[start:], targets) and not fills
        # A loop's result is that of its `done`, and its list is no part of it.
        ran = ran or runs and not looks and not lists
        found.append(runs or ran and ends)
        # What a loop, or a command in it, makes of its files goes on through the pipe behind it.
        fed = after in ("|", "(", ")") and (fed or named or handed and (ends or varies))
        if ends and loops:
            # A loop in another one's list hands its files on.
            around, piped, earlier, listing, depth, variables = loops.pop()
            handed, ran = around or listing and handed, earlier or ran
        depth += (after == "(") - (after == ")")
        more = listing and depth == 0 and after == ")"
        array = after == "(" and "".join(words[-1:]).endswith("=")
    return found, listed and starts


def starts_tests(command):
    """True when any part of a command may run tests, a script typed into it included."""
    if "<<" in _settled(command) and TEST_WORD.search(command):
        # Text typed into a command runs when the shell fills it in, or when a program that may run it is there.
        parts = [words for words, _, _ in segments(command)]
        return bool(re.search(r"\$\(|`", command)) or any(
            words[opening(words):] and not _only_talks(words) and not _reads(words[opening(words):], ()) for words in parts)
    testing, leaves = _testing(command)
    # A loop can leave its files to a later command in a variable, a file or its output, so there any program counts.
    return leaves or any(tests and not reads for tests, reads in zip(testing, _reading(command)))


def _after(parsed, index):
    """The separator that takes a command's result and the words after it, looking past the brackets around it."""
    while parsed[index][2] == ")" and index + 1 < len(parsed) and not parsed[index + 1][0]:
        index += 1
    return parsed[index][2], parsed[index + 1][0] if index + 1 < len(parsed) else []


def writes(command, cwd):
    """Absolute paths a command writes, moves or deletes, as far as its text shows."""
    # The text after <<< can name a file for xargs, but it is never what cp copies to. So look with and without it.
    return list(dict.fromkeys(path for skip in (("<",), ("<", "<<<")) for path in _written(segments(command, skip), cwd)))


def _written(parsed, cwd):
    found = []
    for words, targets, _ in parsed:
        if handed := _handed(words):
            found += writes(handed, cwd)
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
    reading, testing = _reading(command), _testing(command)[0]
    for index, (words, _, _) in enumerate(parsed):
        if reading[index]:
            continue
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
        tests = testing[index]
        separator, following = _after(parsed, index)
        if tests and separator == "|" and "pipefail" not in command:
            found.append(Violation(13, short, "the pipe hides the test command's exit code; add 'set -o pipefail;'."))
        if tests and separator in ("||", ";") and following[:1] in (["true"], [":"], ["echo"], ["exit"]):
            if following != ["exit", "$?"] and following[:2] != ["echo", "$?"]:
                found.append(Violation(13, short, "hides the test command's failure."))
        found += check_command(_handed(words), test_command)
    return found
