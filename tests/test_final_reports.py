"""R-lock-1: a session may end over a refusal once its last message names test-lock and every refused file."""
from hypothesis import given
from hypothesis import strategies as st
from repos import IN_A_REPO, locked_repo, put
from strategies import LANGS, honest_test, names, numbers, path_of, product, product_path
from test_hooks import event, refused


@IN_A_REPO
@given(data=st.data(), lang=st.sampled_from(LANGS), name=names, bound=numbers, more=st.integers(1, 3), says=st.booleans(),
       joint=st.sampled_from([", ", "\n- ", "` and `"]))
def test_a_report_names_every_refused_file_in_any_order(data, lang, name, bound, more, says, joint):
    # rule: R-lock-1
    with locked_repo(lang, name, bound) as root:
        changed = [product_path(lang, name + "x" * n) for n in range(1, more + 1)]
        for n, path in enumerate(changed, 1):
            put(root, path, product(lang, name + "x" * n, bound))
        put(root, path_of(lang, name), honest_test(lang, name, bound + 1))
        every = [*changed, path_of(lang, name)]
        left_out = data.draw(st.none() | st.sampled_from(every))
        named = [path for path in data.draw(st.permutations(every)) if path != left_out]
        message = f"{'test-lock' if says else 'It'} refused: {joint.join(named)}."
        stop = event(root, "", {}, "Stop", last_assistant_message=message)
        assert refused("stop", stop) != (says and left_out is None)
