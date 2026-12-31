"""A finding of the model review counts only when it quotes one whole line of what it judges."""
from hypothesis import given, settings
from hypothesis import strategies as st
from strategies import names
from test_model_answers import accepts
from testlock import review


@settings(deadline=None)
@given(words=st.lists(names, min_size=2, max_size=6, unique=True), rule=st.sampled_from(sorted(review.QUESTIONS)), data=st.data(),
       gap=st.sampled_from(["", " ", "\t"]))
def test_a_quote_is_one_whole_line(words, rule, data, gap):
    # rule: R-audit-1
    lines = [f"    assert run_{word}(value) > value" for word in words]
    text = "\n".join(lines) + "\n"
    units, product = {"test_a": text if rule != 23 else ""}, {"src/a.py": text if rule == 23 else ""}
    first = data.draw(st.integers(0, len(lines) - 1))
    last = data.draw(st.integers(first, len(lines) - 1))
    counts = lambda quote: accepts(lambda: review.checked(
        {"judged": ["test_a"], "findings": [{"test": "test_a", "rule": rule, "quote": quote, "reason": "r", "fix": "rewrite"}]}, units, product))
    assert counts(gap + "\n".join(lines[first:last + 1]) + gap) == (first == last)
    parts = lines[first].split()
    cut = data.draw(st.integers(1, len(parts) - 1))
    assert not counts(" ".join(parts[:cut])) and not counts(" ".join(parts[cut:]))
