"""R-lock-1 when a file tool edits a locked repository away from the session's folder."""
import os

from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO
from strategies import names, numbers, product, product_path
from test_neighbors import OLD, beside, event, langs, refused


@IN_A_REPO
@given(lang=langs, name=names, bound=numbers, old=OLD, inside=st.booleans(), relative=st.booleans())
def test_an_edit_answers_for_the_repository_it_is_made_in(lang, name, bound, old, inside, relative):
    # rule: R-lock-1
    with beside(lang, name, bound, old) as (root, above):
        here = os.path.join(above, "other")
        path = os.path.join(root if inside else here, product_path(lang, name))
        data = {"file_path": os.path.relpath(path, here) if relative else path, "content": product(lang, name, bound)}
        after = event(here, "Write", data, "PostToolUse", tool_response={"filePath": path})
        assert refused("post-tool-use", after) == (inside and old != "nothing")
