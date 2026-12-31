"""R-read-1 and R-lock-7 when a settings file of a locked repository can't be read."""
import os

from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO, git, put
from strategies import names, numbers, product, product_path
from test_neighbors import bash, beside, event, langs, refused

# A text its reader stops at, for each settings file test-lock looks into.
BROKEN = st.sampled_from([("package.json", "{"), ("Cargo.toml", "[package"), ("pyproject.toml", "= 1")])
SOUND = {"package.json": "{}\n", "Cargo.toml": "\n", "pyproject.toml": "\n"}
READS = st.sampled_from(["cat {}", "git status", "git diff {}", "ls; cat {}", "git restore {}", "git checkout -- {}"])


def stopped(call):
    """True when the command is refused. run.py refuses whatever the lock fails to check."""
    try:
        return refused("pre-tool-use", call)
    except ValueError:
        return True


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, broken=BROKEN, read=READS, first=st.booleans())
def test_a_settings_file_nobody_can_read_can_be_looked_at_and_put_back(lang, name, bound, broken, read, first):
    # rule: R-read-1
    # rule: R-lock-7
    path, text = broken
    with beside(lang, name, bound, "nothing") as (root, above):
        put(root, path, SOUND[path])
        git(root, "add", path)
        git(root, "commit", "-qm", "settings")
        put(root, path, f"{text}{name}")
        write = f"cp {product_path(lang, name)} copy"
        # The lock can't judge the repository, so it refuses work there.
        if first:
            assert stopped(bash(root, write))
        assert not stopped(bash(root, read.format(path)))
        # Work beside it can still be edited.
        beside_it = {"file_path": os.path.join(above, "other", "notes.md"), "content": product(lang, name, bound)}
        assert not stopped(event(above, "Write", beside_it))
        assert stopped(bash(root, write))
        # Put back, it is judged again.
        put(root, path, SOUND[path])
        assert not stopped(bash(root, write))
