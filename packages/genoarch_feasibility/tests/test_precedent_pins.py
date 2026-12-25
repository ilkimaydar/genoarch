"""Four rules of the precedent ladder and the AT4 measure that the earlier tests left open (found by flipping one operator at a time in a scratch copy).

Each test names the S18 text it follows. The spec's reference note builder (`S18_examples/s18_note.py`) and its section 5 M5 wording are the sources; no
rule here is new. SYNTHETIC records only.
"""

from __future__ import annotations

import pytest
from genoarch_feasibility import PrecedentFixture, build_ladder
from genoarch_feasibility.precedent import precision_recall, row_precedent

from . import builders as B

KEYS = ("gene", "disease")
TITLE = "Exon skipping antisense for the disease"


def ladder_of(registry, asof="2026-12-23"):
    fixture = PrecedentFixture.model_validate({"pubmed": {"status": "ok", "records": []}, "registry": {"status": "ok", "records": list(registry)}})
    return build_ladder(fixture, asof, {}, KEYS)


def test_a_registered_study_first_posted_on_the_as_of_date_is_kept_and_one_posted_the_day_after_is_excluded_and_counted():
    """S18 M5: PR3 counts studies 'first posted on or before the as-of date'."""
    on_the_day = ladder_of([B.nct(1, "2026-12-23", "interventional", 20, TITLE)])
    assert on_the_day["rows"]["redirect_splicing"]["registered"] == {"interventional": 1, "observational": 0}
    assert on_the_day["excluded"] == {"after_asof": 0, "undated": 0}
    day_after = ladder_of([B.nct(1, "2026-12-24", "interventional", 20, TITLE)])
    assert day_after["rows"]["redirect_splicing"]["registered"] == {"interventional": 0, "observational": 0}
    assert day_after["excluded"] == {"after_asof": 1, "undated": 0}


@pytest.mark.parametrize(("enrollment", "individual"), [(1, 1), (0, 0), (2, 0), (None, 0)])
def test_a_registered_study_is_an_n_of_1_by_enrollment_only_at_exactly_one(enrollment, individual):
    """S18 M5: 'N-of-1 means enrollment 1 or an N-of-1 term'. No enrolled person, two, or no figure at all is not an individual-patient report."""
    result = ladder_of([B.nct(1, "2020-01-01", "interventional", enrollment, TITLE)])
    assert result["rows"]["redirect_splicing"]["individual_patient"] == individual
    assert result["rows"]["redirect_splicing"]["registered"]["interventional"] == 1, "the study is still counted as a registered study"


def test_one_source_failed_and_the_other_off_by_the_ceiling_gives_the_error_text_not_the_off_text():
    """The spec's reference builder gives the off text only when every gap is an `_off` gap; a failure beside an off source must not read as 'off'."""
    entry = {"literature": 0, "individual_patient": 0, "registered": {"interventional": 0, "observational": 0}}
    for sources in ({"pubmed": "off", "registry": "error"}, {"pubmed": "error", "registry": "off"}):
        mixed = row_precedent(entry, sources)
        assert (mixed["status"], mixed["text_id"]) == ("NOT_ASSESSED_ERROR", "error_not_assessed"), sources
    assert row_precedent(entry, {"pubmed": "off", "registry": "off"})["text_id"] == "off_by_ceiling"
    assert row_precedent(entry, {"pubmed": "off", "registry": "ok"})["text_id"] == "off_by_ceiling"
    assert row_precedent(entry, {"pubmed": "error", "registry": "ok"})["text_id"] == "error_not_assessed"


def test_precision_divides_by_the_predicted_positives_and_recall_by_the_true_positives_and_misses():
    """AT4 gate measure. The synthetic gold set has as many false positives as misses, so its two ratios are equal and cannot show a swapped denominator."""
    pairs = [(True, True)] * 3 + [(False, True)] * 1 + [(True, False)] * 2 + [(False, False)] * 4
    assert precision_recall(pairs) == (3, 1, 2, 0.75, 0.6)
    assert precision_recall([(False, False)]) == (0, 0, 0, None, None)
    assert precision_recall([(True, False)])[3:] == (None, 0.0) and precision_recall([(False, True)])[3:] == (0.0, None)
