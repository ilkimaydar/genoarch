"""R15 pins (IMP104, tranche A) for the table that ties each intake item to the rule that asks for it.

PIN15-intake-019 (KEY_RULE) and -020 (RULE_KEYS, derived from KEY_RULE).

The comment in `ledger.py` says KEY_RULE holds "the rule that reports each item as missing" and RULE_KEYS "the items each rule's request covers", used to
suppress a request whose open items are all declined; the S19 reference rules are the source of the pairing, and I could not compare them with the
shipped rule table here, so the tests pin the current pairing at its use (`is_suppressed`): a change is a spec or owner decision, not a bug fix. Found by
flips: pointing `assembly` at R18, and keeping only the last key of each rule in RULE_KEYS, left the old suite green. Cases are SYNTHETIC
(`genoarch_intake.synth`); declines are made-up records.
"""
import pytest
from genoarch_intake import ledger
from genoarch_intake.ledger import DeclineRecord, build_ledger, is_suppressed

from ._cases import triaged

SAMPLE_KEYS = ["sample_proband_dna", "sample_proband_rna", "sample_parent_dna", "sample_relative_dna", "sample_resampling"]
SAMPLE_FIELDS = ["proband_dna", "proband_rna_or_tissue", "parent_dna", "affected_relative_dna", "resampling_possible"]


def sample_ledger(declined):
    case, intake, result = triaged(*[["set", f"intake.samples.{field}", "UNKNOWN"] for field in SAMPLE_FIELDS])
    return build_ledger(case, intake, result, [DeclineRecord(key=key) for key in declined])


def test_the_sample_request_stays_open_while_one_of_its_five_items_is_still_unknown():
    """R17 covers five sample items: declining only the last one does not suppress the request."""
    assert not is_suppressed("R17", None, sample_ledger(["sample_resampling"]))
    assert not is_suppressed("R17", None, sample_ledger(SAMPLE_KEYS[:4]))


def test_the_sample_request_is_suppressed_once_all_five_items_are_declined():
    """RULE_KEYS, R17 (PIN15-intake-020): the sample request stays quiet once all five sample items are declined; its S19 source was not compared."""
    assert is_suppressed("R17", None, sample_ledger(SAMPLE_KEYS))


def test_a_declined_assembly_suppresses_the_request_of_rule_r19_and_no_other():
    """With a variant and no assembly given, the assembly item is open; declining it suppresses the R19 request only (R18 covers ancestry)."""
    case, intake, result = triaged(["set", "case.assembly", None])
    declined = build_ledger(case, intake, result, [DeclineRecord(key="assembly")])
    assert is_suppressed("R19", None, declined) and not is_suppressed("R18", None, declined)


def test_the_rule_of_every_item_is_the_current_one():
    """Value pin of the whole table (no seam shows all 24 items at once): the rule that reports each item as missing."""
    assert ledger.KEY_RULE == {
        "f1_gate": "R01", "phenotype_terms": "R03", "onset": "R05", "phenotype_review": "R06", "assembly": "R19", "prior_tests": "R07", "test_year": "R08",
        "test_build": "R09", "test_coverage": "R10", "test_raw_data": "R11", "report_copy": "R20", "prior_variants": "R12", "variant_detail": "R13",
        "variant_assembly": "R13", "parents": "R14", "relatives": "R15", "consanguinity": "R15", "pedigree": "R16", "sample_proband_dna": "R17",
        "sample_proband_rna": "R17", "sample_parent_dna": "R17", "sample_relative_dna": "R17", "sample_resampling": "R17", "ancestry": "R18",
    }


@pytest.mark.parametrize("rule,keys", [("R13", ["variant_detail", "variant_assembly"]), ("R15", ["relatives", "consanguinity"]), ("R17", SAMPLE_KEYS)])
def test_a_rule_that_covers_several_items_keeps_all_of_them_in_item_order(rule, keys):
    """RULE_KEYS (PIN15-intake-020): R13, R15 and R17 each cover several items in item order; derived from KEY_RULE, whose S19 source was not compared."""
    assert list(ledger.RULE_KEYS[rule]) == keys


# ---- PIN15-intake-021 (STATUS_ANSWER), second member: the answer class that each status word of the prior tests and the prior variants maps to ----
def answer_of(led, key):
    (found,) = [e for e in led.answers if e.key == key and e.subject is None]
    return found.answer


@pytest.mark.parametrize("status,expected", [("LISTED", "ANSWERED"), ("NONE_DONE", "NONE_DONE"), ("UNKNOWN", "UNKNOWN")])
def test_the_prior_tests_answer_follows_the_status_word(status, expected):
    """STATUS_ANSWER maps the status word to the answer class (a test is listed, none was done, or not known). The first flip of this row (NONE_REPORTED)
    was caught by an old test; the LISTED entry was not, so this pins the three words of the prior tests. The mapping is the package's own."""
    ops = [["set", "case.prior_tests_status", status]] + ([] if status == "LISTED" else [["set", "case.prior_tests", []]])
    case, intake, result = triaged(*ops)
    assert answer_of(build_ledger(case, intake, result), "prior_tests") == expected


@pytest.mark.parametrize("status,expected", [("NONE_REPORTED", "NONE_DONE"), ("UNKNOWN", "UNKNOWN")])
def test_the_prior_variants_answer_follows_the_status_word(status, expected):
    """STATUS_ANSWER (PIN15-intake-021): none-reported and unknown map to NONE_DONE and UNKNOWN; the mapping is the package's own, no source states it."""
    case, intake, result = triaged(["set", "intake.prior_variants_status", status], ["set", "intake.prior_variants", []])
    assert answer_of(build_ledger(case, intake, result), "prior_variants") == expected
