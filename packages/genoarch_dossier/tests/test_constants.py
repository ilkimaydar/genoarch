import hashlib
import json

import pytest
from genoarch_dossier import constants as C
from genoarch_dossier import wording


def test_the_notice_is_the_s17_text_by_length_and_hash_prefix():
    assert len(C.RUO_NOTICE) == 1018
    assert C.RUO_NOTICE.startswith("RESEARCH USE ONLY \u2014 NOT FOR CLINICAL USE\n\n")
    assert hashlib.sha256(C.RUO_NOTICE.encode("utf-8")).hexdigest().startswith(C.RUO_NOTICE_SHA256_PREFIX)
    assert C.ruo_notice_sha256().startswith("0379e00fc64c")


def test_the_s17_titles_keep_their_relative_order_in_the_section_registry():
    titles = [title for _, title, _ in C.SECTIONS]
    positions = [titles.index(title) for title in C.S17_TITLES]
    assert positions == sorted(positions)
    assert len(set(titles)) == len(titles) == len(C.SECTION_IDS)


def test_every_stage_feeds_exactly_one_evidence_section():
    fed = [stage for _, _, stages in C.SECTIONS for stage in stages]
    assert sorted(fed) == sorted(C.STAGE_IDS) and len(fed) == len(set(fed)) == 16


@pytest.mark.parametrize("title", ["Results", "Interpretation", "Conclusion", "Conclusions", "Diagnosis"])
def test_no_section_is_titled_results_interpretation_or_conclusion(title):
    assert title not in [section_title for _, section_title, _ in C.SECTIONS]


def test_upstream_statuses_map_onto_the_four_dossier_states():
    assert set(C.UPSTREAM_STATUS) == {
        "PENDING",
        "READY",
        "RUNNING",
        "SUCCEEDED",
        "ABSTAINED",
        "SKIPPED",
        "FAILED",
        "BLOCKED",
        "DENIED",
        "CANCELLING",
        "CANCELLED",
    }
    assert set(C.UPSTREAM_STATUS.values()) == set(C.STATUSES) == {"REPORTED", "ABSTAINED", "NOT_RUN", "DENIED"}
    assert C.UPSTREAM_STATUS["SUCCEEDED"] == "REPORTED" and C.UPSTREAM_STATUS["FAILED"] == "NOT_RUN"
    assert set(C.STEP_NOTES) == set(C.UPSTREAM_STATUS) - {"SUCCEEDED"}
    assert "not a decline" in C.STEP_NOTES["FAILED"]


def test_severity_orders_denied_over_abstained_over_not_run_over_reported():
    assert sorted(C.STATUSES, key=C.SEVERITY.__getitem__) == ["REPORTED", "NOT_RUN", "ABSTAINED", "DENIED"]


def test_s17_fixed_statements_are_kept_word_for_word():
    assert C.FIXED["no_dx"] == "No diagnosis is asserted by this document."
    assert C.FIXED["reading_abstain"] == "Abstained means the platform declined to answer at its stated error target. It does not mean that nothing is wrong."
    assert C.FIXED["prepared_not_sent"].startswith("Prepared by the platform; nothing has been deposited, submitted or sent.")
    assert set(C.FIXED) == {
        "research_report",
        "no_dx",
        "no_e2e",
        "reading_negative",
        "reading_positive",
        "reading_abstain",
        "signoff_note",
        "fewer3",
        "secondary_not_sought",
        "prepared_not_sent",
    }


def test_the_required_limits_in_the_data_file_match_the_constants():
    rules = wording.load_rules()
    expected = {
        "run_status": [C.FIXED["research_report"]],
        "abstentions_limits": [C.FIXED["reading_abstain"]],
        "coverage": [C.FIXED["reading_negative"]],
        "genes_diseases": [C.OWN["genes_diseases"]],
        "variants": [C.FIXED["reading_positive"]],
        "review": [C.FIXED["signoff_note"]],
        "mechanism": [C.OWN["mechanism"]],
        "targets": [C.OWN["targets"]],
        "routing": [C.FIXED["prepared_not_sent"]],
        "how_to_read": [C.FIXED["no_dx"], C.FIXED["no_e2e"]],
        "versions": [C.OWN["versions"]],
        "provenance": [C.OWN["provenance"]],
    }
    assert {key: list(value) for key, value in rules.required_limits.items()} == expected
    assert set(rules.required_limits) == set(C.SECTION_IDS)


def test_every_required_sentence_passes_the_wording_rules_without_the_exemption():
    for sentences in wording.load_rules().required_limits.values():
        for sentence in sentences:
            assert wording.find_violations(sentence) == [], sentence


def test_only_the_notice_needs_the_exact_text_exemption():
    needing = {text[:40]: sorted(rule.id for rule, _ in wording.find_violations(text)) for text in C.EXEMPT_TEXTS if wording.find_violations(text)}
    assert needing == {C.RUO_NOTICE[:40]: ["efficacy_claim", "urgency"]}


def test_coverage_templates_fill_without_leftover_braces():
    for state, template in C.COVERAGE_TEXT.items():
        text = template.format(gene="GENE_X", ref="SRC", detail="a detail")
        assert "{" not in text and "GENE_X" in text, state


def test_the_wording_rules_file_is_valid_json_with_a_version():
    data = json.loads(wording.DATA_FILE.read_text(encoding="utf-8"))
    assert data["schema"] == "genoarch.dossier.wording_rules/1" and data["version"] == wording.load_rules().version
