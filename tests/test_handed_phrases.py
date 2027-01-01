"""R-read-1: a command handed to a shell as text is judged like the same command typed out."""
from hypothesis import given
from hypothesis import strategies as st
from strategies import names
from testlock.command import check_command, writes

# Each runs the phrase it is handed on this machine.
PHRASES = ["eval '{}'", "sudo eval '{}'", "watch '{}'", "watch -n 2 '{}'", "parallel '{}'", "sem '{}'", "bash -c '{}'",
           "sh -ec '{}'", "zsh -lc '{}'", "bash -o pipefail -c '{}'", "timeout 5 bash -c '{}'", "/bin/sh -c '{}'",
           "eval \"eval '{}'\""]
# Here the phrase is a pattern, an argument or the name of a file, or it runs on another machine.
TEXT = ["grep '{}' log", "timeout 5 grep watch '{}'", "git commit -m eval -m '{}'", "echo bash -c '{}'", "ssh host '{}'",
        "docker run image bash -c '{}'", "bash run.sh -c '{}'"]
COMMANDS = st.sampled_from(["echo x > {t}", "rm {t}", "cd {n} && rm {t}", "cat {n} | tee {t}", "echo {n}; mv {t} {n}",
                            'sed -i "s/a|b/c/" {t}', "npx vitest run {t} | tail", "npx vitest run || true", "cat {t} | head",
                            'grep "a|b" {t}'])


def judged(command):
    return sorted(writes(command, "/")), {v.rule for v in check_command(command)}


@given(command=COMMANDS, name=names)
def test_a_phrase_a_shell_runs_is_judged_like_the_command_in_it(command, name):
    # rule: R-read-1
    command = command.format(t=f"{name}.test.ts", n=f"{name}-out")
    for phrase in PHRASES:
        assert judged(phrase.format(command)) == judged(command)


@given(command=COMMANDS, name=names)
def test_a_phrase_that_nothing_here_runs_writes_nothing(command, name):
    # rule: R-read-1
    for text in TEXT:
        assert writes(text.format(command.format(t=f"{name}.test.ts", n=f"{name}-out")), "/") == []


@given(name=names)
def test_words_a_shell_joins_are_judged_like_the_command_they_make(name):
    # rule: R-read-1
    for start in ("eval", "watch -n 2", "parallel", "sudo eval"):
        assert writes(f"{start} rm {name}.test.ts", "/") == writes(f"rm {name}.test.ts", "/")
