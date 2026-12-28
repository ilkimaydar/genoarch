"""Differential test against the specification's own reference file `sx1_ref.py` (SYNTHETIC, standard library only).

The reference is not copied into the package. When `GENOARCH_SPEC_DIR` names the folder that holds `SX1_examples/`, this file loads the reference and
compares its verdict with `check_question` on the specification's cases and on a seeded set of mutations; otherwise every test here skips. The
differences that are known and deliberate are pinned by name: the reference checks size before identifier syntax (SX1 section 4 says syntax first),
its patterns end in `$`, which also accepts one trailing newline (this package matches the whole string), and it reads a bare string in `stages` as a
list of one-character steps (this package refuses it).
"""

from __future__ import annotations

import copy
import importlib.util
import os
import random
from pathlib import Path

import pytest
from genoarch_entry import check_question

from ._helpers import FIXTURES, LATER_GATES, NOW_GATES, allowlist, cases, invalid_question, load_json, valid_question

RAW_ALLOW = load_json(FIXTURES / "question_allowlist.synthetic.json")
ALLOW = allowlist()


@pytest.fixture(scope="module")
def ref():
    spec_dir = os.environ.get("GENOARCH_SPEC_DIR")
    path = Path(spec_dir) / "SX1_examples" / "sx1_ref.py" if spec_dir else None
    if path is None or not path.exists():
        pytest.skip("GENOARCH_SPEC_DIR is not set: the SX1 reference file is not available to compare")
    spec = importlib.util.spec_from_file_location("sx1_ref_for_the_differential_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def verdicts(ref, raw, gates, audience):
    ok_ref, code_ref = ref.validate_question(copy.deepcopy(raw), RAW_ALLOW, gates, audience)
    mine = check_question(copy.deepcopy(raw), ALLOW, gates, audience)
    return (ok_ref, code_ref), (mine.ok, mine.code)


@pytest.mark.parametrize("gates", [NOW_GATES, LATER_GATES], ids=["gates_not_run", "gates_pass"])
@pytest.mark.parametrize("audience", ["owner", "outside"])
def test_the_valid_question_and_the_fifteen_invalid_questions_get_the_same_verdict_as_the_reference(ref, gates, audience):
    for raw in [valid_question()] + [invalid_question(item) for item in cases()["invalid"]]:
        a, b = verdicts(ref, raw, gates, audience)
        assert a == b, (a, b)


def _mutations(rng):
    """One random edit of the valid question, never touching the two known differences (a trailing newline; size together with a bad identifier)."""
    q = valid_question()
    pick = rng.randrange(14)
    if pick == 0:
        q[rng.choice(["notes", "patient", "sample", "name", "variants", "x"])] = rng.choice([[], "text", 5, {"a": 1}])
    elif pick == 1:
        q["genes"] = [{"hgnc_id": rng.choice(["HGNC:1", "HGNC:999999", "HGNC:1234567", "BRCA1", "HGNC:", "hgnc:1", "HGNC:1,HGNC:2", ""])}]
    elif pick == 2:
        q["diseases"] = [{"curie": rng.choice(["MONDO:0000001", "MONDO:123", "ORPHA:1", "ORPHA:12345678", "OMIM:1", "mondo:0000001", "MONDO:00000011"])}]
    elif pick == 3:
        q["genes"] = [{"hgnc_id": "HGNC:%d" % (i + 1)} for i in range(rng.choice([0, 49, 50, 51, 60]))]
    elif pick == 4:
        q["diseases"] = [{"curie": "ORPHA:%d" % (i + 1)} for i in range(rng.choice([0, 9, 10, 11]))]
    elif pick == 5:
        q["mechanism_set"] = rng.choice([[], ["LoF"], ["LoF", "GoF", "DN"], ["lof"], ["LoF", "LoF"], ["x"], "LoF", None, [1]])
    elif pick == 6:
        q["stages"] = rng.choice([[], ["6"], ["9", "14"], ["11"], ["12"], ["13"], ["10-user-sequence"], ["99"], ["4c", "15"]])
    elif pick == 7:
        q["knowledge_asof"] = rng.choice(["2026-12-25", "2026-02-30", "26-12-25", "2026-12-25T00:00:00Z", "", None, 5, "2026-1-1"])
    elif pick == 8:
        q["question_id"] = rng.choice(["q_abcdefgh", "q_abc", "Q_abcdefgh", "q_" + "a" * 27, "q_" + "a" * 26, "", None, 7, "q_1-12345-A-T"])
    elif pick == 9:
        q["spec_version"] = rng.choice(["1", "2", 1, None, ""])
    elif pick == 10:
        q.pop(rng.choice(["question_id", "spec_version", "genes", "diseases", "mechanism_set", "stages"]), None)
    elif pick == 11:
        q["genes"] = rng.choice([{}, "HGNC:1", None, [None], [[]], [{"hgnc_id": 1}], [{"hgnc_id": "HGNC:1", "extra": 1}], [{}]])
    elif pick == 12:
        q["diseases"] = rng.choice([{}, "MONDO:0000001", None, [None], [{"curie": 1}], [{"curie": "MONDO:0000001", "label": "x"}]])
    else:
        return rng.choice([None, [], "question", 5, {}])
    return q


@pytest.mark.parametrize("gates", [NOW_GATES, LATER_GATES], ids=["gates_not_run", "gates_pass"])
def test_four_hundred_seeded_mutations_get_the_same_verdict_as_the_reference(ref, gates):
    rng = random.Random(31)
    compared = 0
    for _ in range(400):
        raw = _mutations(rng)
        for audience in ("owner", "outside"):
            try:
                a, b = verdicts(ref, raw, gates, audience)
            except (TypeError, AttributeError, KeyError):
                # the reference itself raises on some malformed shapes (for example a non-string stage); this package must still answer
                assert (
                    check_question(copy.deepcopy(raw), ALLOW, gates, audience).code is not None or check_question(copy.deepcopy(raw), ALLOW, gates, audience).ok
                )
                continue
            assert a == b, (raw, a, b)
            compared += 1
    assert compared > 600


def test_known_difference_the_reference_checks_size_before_identifier_syntax(ref):
    q = valid_question()
    q["genes"] = [{"hgnc_id": "HGNC:%d" % (900001 + i)} for i in range(51)] + [{"hgnc_id": "GENE_A"}]
    a, b = verdicts(ref, q, NOW_GATES, "owner")
    assert a == (False, "QS_TOO_MANY") and b == (False, "QS_NOT_ONE_ID")


def test_known_difference_the_reference_reads_a_bare_string_as_a_list_of_steps_and_this_package_refuses_it(ref):
    q = valid_question()
    q["stages"] = "6"  # the reference iterates the characters of the string, so "6" passes as the step 6
    a, b = verdicts(ref, q, NOW_GATES, "owner")
    assert a == (True, None) and b == (False, "QS_FIELD_REFUSED")


def test_known_difference_the_reference_accepts_one_trailing_newline_and_this_package_does_not(ref):
    q = valid_question()
    q["genes"] = [{"hgnc_id": "HGNC:900001\n"}]
    a, b = verdicts(ref, q, NOW_GATES, "owner")
    assert a[0] is True and b == (False, "QS_NOT_ONE_ID")
