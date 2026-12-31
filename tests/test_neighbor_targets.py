"""R-lock-1 for work that enters a repository from the folder above by a file or through other folders."""
import os

from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO
from strategies import names, numbers, product, product_path
from test_neighbors import OLD, bash, beside, event, langs, refused

# Each step moves on from the folder that the step before it left the shell in.
STEPS = st.lists(st.sampled_from(["cd other && cd ..", "cd ./other/..", "(cd other)"]), max_size=3)


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, old=OLD, inside=st.booleans(), tool=st.sampled_from(["Edit", "Write", "NotebookEdit"]))
def test_a_file_tool_works_in_the_repository_of_its_file(lang, name, bound, old, inside, tool):
    # rule: R-lock-1
    with beside(lang, name, bound, old) as (root, above):
        assert not refused("pre-tool-use", bash(above, "pwd"))
        path = os.path.join(root if inside else os.path.join(above, "other"), product_path(lang, name))
        data = {"notebook_path" if tool == "NotebookEdit" else "file_path": path, "content": product(lang, name, bound)}
        after = event(above, tool, data, "PostToolUse", tool_response={"filePath": path})
        assert refused("post-tool-use", after) == (inside and old != "nothing")


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, old=OLD, steps=STEPS, last=st.sampled_from(["repo", "other", "other && cd ../repo"]))
def test_a_command_is_followed_through_every_folder_it_enters(lang, name, bound, old, steps, last):
    # rule: R-lock-1
    with beside(lang, name, bound, old) as (root, above):
        assert not refused("pre-tool-use", bash(above, "pwd"))
        command = " && ".join([*steps, f"cd {last}", "pwd"])
        wrong = old != "nothing" and last != "other"
        assert refused("pre-tool-use", bash(above, command)) == wrong
        assert refused("post-tool-use", bash(above, command, "PostToolUse")) == wrong
