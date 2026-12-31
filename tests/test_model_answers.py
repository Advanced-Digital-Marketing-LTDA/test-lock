"""An answer of the model review counts only when it covers every test and quotes what it judges."""
import json
import os
import stat
import tempfile

from hypothesis import given, settings
from hypothesis import strategies as st
from strategies import names
from testlock import review
from testlock.breaks import CannotJudge

SPOILS = ("missing", "extra", "unknown", "misquote", "blank")


def accepts(work):
    try:
        work()
    except CannotJudge:
        return False
    return True


@settings(deadline=None)
@given(tests=st.lists(names, min_size=1, max_size=5, unique=True), rule=st.sampled_from(sorted(review.QUESTIONS)), gap=st.sampled_from([" ", "\n    ", "\t"]))
def test_an_answer_counts_only_when_it_covers_and_quotes_the_tests(tests, rule, gap):
    # rule: R-audit-1
    units = {f"test_{t}": f"def test_{t}():\n    assert run_{t}() == 1\n" for t in tests}
    product = {"src/a.py": f"def run_{tests[0]}():\n    return 1\n"}
    line = "return 1" if rule == 23 else f"assert run_{tests[0]}() == 1"
    finding = {"test": f"test_{tests[0]}", "rule": rule, "quote": line.replace(" ", gap), "reason": "r", "fix": "rewrite"}
    good = {"judged": list(units), "findings": [finding]}
    assert review.checked(good, units, product) == [finding]
    spoiled = {
        "missing": {**good, "judged": good["judged"][1:]},
        "extra": {**good, "judged": [*good["judged"], "test_"]},
        "unknown": {**good, "findings": [{**finding, "test": "test_"}]},
        "misquote": {**good, "findings": [{**finding, "quote": f"{line} or {rule}"}]},
        "blank": {**good, "findings": [{**finding, "quote": " "}]},
    }
    for how in SPOILS:
        assert not accepts(lambda: review.checked(spoiled[how], units, product))


@settings(deadline=None)
@given(name=names, code=st.integers(1, 9))
def test_a_model_that_fails_or_answers_something_else_is_no_answer(name, code):
    # rule: R-audit-1
    answer = {"judged": [name], "findings": []}
    whole = {"is_error": False, "structured_output": answer}
    outputs = {"good": (whole, 0), "exit": (whole, code), "error": ({**whole, "is_error": True}, 0),
               "plain": ({"is_error": False, "result": name}, 0), "text": (None, 0), "absent": (None, None)}
    path = os.environ["PATH"]
    for how, (output, status) in outputs.items():
        with tempfile.TemporaryDirectory() as box:
            if status is not None:
                program = os.path.join(box, "claude")
                with open(program, "w") as handle:
                    handle.write(f"#!/bin/sh\n/bin/cat > /dev/null\n/bin/cat <<'E'\n{json.dumps(output) if output else name}\nE\nexit {status}\n")
                os.chmod(program, os.stat(program).st_mode | stat.S_IXUSR)
            os.environ["PATH"] = box
            try:
                assert accepts(lambda: review.ask(name)) == (how == "good")
            finally:
                os.environ["PATH"] = path
