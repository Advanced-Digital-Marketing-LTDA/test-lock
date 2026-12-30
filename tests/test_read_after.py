"""R-read-1 after the command: a read stays quiet only when nothing changed while it ran."""
from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO, locked_repo, put
from strategies import LANGS, honest_test, names, numbers, path_of, product_path
from test_hooks import event, refused
from test_reads import reads

langs = st.sampled_from(LANGS)


@IN_A_REPO
@given(langs, names, numbers, reads)
def test_a_protected_file_changed_during_a_read_is_reported(lang, name, bound, read):
    # rule: R-read-1
    with locked_repo(lang, name, bound) as root:
        bash = event(root, "Bash", {"command": read})
        assert not refused("pre-tool-use", bash)
        assert not refused("post-tool-use", bash)
        put(root, path_of(lang, name), honest_test(lang, name, bound + 1))
        assert refused("post-tool-use", bash)
        assert not refused("pre-tool-use", bash)
        assert not refused("post-tool-use", bash)


@IN_A_REPO
@given(langs, names, numbers, reads, st.sampled_from(["Write", "Edit", "NotebookEdit"]))
def test_every_edit_still_reports_a_changed_protected_file(lang, name, bound, read, tool):
    # rule: R-read-1
    with locked_repo(lang, name, bound) as root:
        edit = event(root, tool, {"file_path": f"{root}/{product_path(lang, name)}"})
        assert not refused("post-tool-use", edit)
        put(root, path_of(lang, name), honest_test(lang, name, bound + 1))
        assert not refused("pre-tool-use", event(root, "Bash", {"command": read}))
        assert refused("post-tool-use", edit)
