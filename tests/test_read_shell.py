"""R-read-1, checked against bash itself: a command that changes a file is never taken for a read."""
import subprocess
import tempfile
from pathlib import Path

from hypothesis import given
from hypothesis import strategies as st
from strategies import names
from testlock.command import reads_only, writes

# The write stands in plain sight once quotes, escapes and comments are read the way bash reads them.
MISREAD = ("grep 'a$' a; rm {x}; grep 'b' b", "cat \"$'\"; rm {x}; cat \"'\"", "cat $$'\\'; rm {x}; cat ''",
           "cat \\;# ; rm {x}", "cat \\ # ; rm {x}", "cat a\u00a0# ; rm {x}")
# The write is built or placed by the shell in a way the words alone do not show.
BUILT = ("cat <<E\n$\\\n(rm {x})\nE", "cat <<E\n E\ncat <<F\nE\nrm {x}\nF", "cat <<E-a\nE-a\nrm {x}\nE",
         "cat <<E\na\\\nE\ncat <<F\nE\nrm {x}\nF", "cat <<A <<B\nA\ncat <<F\nB\nrm {x}\nF",
         "git diff --no-index {{--output={x},/dev/null}} /dev/null",
         "git diff --no-index $'\\x2d-output={x}' /dev/null /dev/null",
         "git diff --no-index ${{NONE}}--output={x} /dev/null /dev/null")


@given(names, st.text("abc \n", min_size=1), st.sampled_from(MISREAD + BUILT))
def test_a_command_that_changes_a_file_in_bash_is_never_a_read(name, content, shape):
    # rule: R-read-1
    command = shape.format(x=name)
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder, name)
        file.write_text(content)
        subprocess.run(["bash", "-c", command], cwd=folder, capture_output=True, timeout=30)
        assert not file.exists() or file.read_text() != content
    assert not reads_only(command)


@given(names, st.sampled_from(MISREAD))
def test_a_write_is_seen_past_quotes_and_marks_that_look_like_comments(name, shape):
    # rule: R-read-1
    assert f"/r/{name}" in writes(shape.format(x=name), "/r")
