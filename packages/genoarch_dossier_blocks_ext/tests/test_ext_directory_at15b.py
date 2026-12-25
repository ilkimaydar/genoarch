"""SB12-09 to SB12-12: AT-15B worksheet and reconciliation, directory decisions, link-out file checks."""

from datetime import date

import pytest
from genoarch_dossier_blocks_ext import DefaultSettings, at15b, directory
from genoarch_translation.builders import build_s15b, build_s15c
from genoarch_translation.inputs import CtgovSnapshot, RegistrySources

SYN = "SYNTHETIC, not a real person"


@pytest.fixture()
def block15b(data, case):
    return build_s15b(case, CtgovSnapshot.model_validate(data.snapshot))


@pytest.fixture()
def block15c(data, case):
    return build_s15c(case, CtgovSnapshot.model_validate(data.snapshot), RegistrySources.model_validate(data.sources))


def test_reconciliation_lists_a_differing_role_as_unexplained_until_a_reason_is_given(block15b):
    ok = at15b.reconcile(block15b, {"primary": 4, "secondary": 4, "other": 1})
    assert ok.unexplained == [] and ok.gated is False
    off = at15b.reconcile(block15b, {"primary": 4, "secondary": 3, "other": 1})
    assert off.differences["secondary"] == 1 and off.unexplained == ["secondary"]
    assert at15b.reconcile(block15b, {"primary": 4, "secondary": 3, "other": 1}, {"secondary": "reason"}).unexplained == []


def test_the_sample_is_deterministic_capped_and_seed_dependent(block15b):
    first = at15b.transcription_sample(block15b, n=3)
    assert first == at15b.transcription_sample(block15b, n=3) and len(first) == 3
    assert len(at15b.transcription_sample(block15b, n=50)) == len(block15b.rows) == 9
    assert at15b.transcription_sample(block15b, n=3, seed="other") != first and at15b.transcription_sample(block15b, n=0) == []


def test_the_methodologist_worksheet_is_a_draft_with_two_blank_columns_and_quotes_formula_cells(block15b):
    sample = at15b.transcription_sample(block15b)
    sample[0] = sample[0].model_copy(update={"measure_text": "=SUM(A1)"})
    lines = at15b.worksheet_tsv(sample, [SYN]).splitlines()
    assert lines[0] == SYN and lines[1].startswith("# DRAFT") and lines[1].endswith("Research use only.")
    assert lines[2].split("\t") == list(at15b.COLUMNS)
    assert all(len(line.split("\t")) == 7 and line.endswith("\t\t") for line in lines[3:])
    assert any("\t'=SUM(A1)\t" in line for line in lines)


def test_the_default_moves_15c_to_release_2_and_lists_all_origins(block15c):
    out, report = directory.directory_report(block15c)
    assert out is block15c and report.release == "R2" and report.origins_kept == list(directory.ORIGINS_ALL)
    assert {d.decision_id: d.label for d in report.default_assumed} == {"SB12-D3": "DEFAULT_ASSUMED", "LICENCE:orphadata_expert_centres": "DEFAULT_ASSUMED"}
    assert "UNVERIFIED:15c:no_registry_partner_named" in report.unverified


def test_another_d3_value_changes_the_release_and_the_rows(block15c):
    out, report = directory.directory_report(block15c, DefaultSettings(d3_registry_partner="ctgov_observational_only"))
    assert report.release == "R1" and report.origins_kept == ["ctgov_observational"] and {r.origin for r in out.rows} == {"ctgov_observational"}
    assert report.default_assumed[0].label == "OWNER_SETTING" and report.n_rows < len(block15c.rows)
    named = directory.directory_report(block15c, DefaultSettings(d3_registry_partner="partner_named_r1"))[1]
    assert named.release == "R1" and named.origins_kept == list(directory.ORIGINS_ALL)


def test_a_ctgov_only_directory_with_no_observational_record_abstains(data, case):
    empty = build_s15c(case, None, RegistrySources.model_validate(data.sources))
    out, report = directory.directory_report(empty, DefaultSettings(d3_registry_partner="ctgov_observational_only"))
    assert out.status == "ABSTAINED" and out.abstentions[0].code == "S15C-NO_REGISTRY_FOUND" and report.n_rows == 0


def test_a_name_listed_by_two_origins_is_reported_as_double_listed(data, case):
    sources = {
        **data.sources,
        "orphadata_expert_centres": {
            **data.sources["orphadata_expert_centres"],
            "rows": [{"id": "SYNTH-EC-009", "name": "SYNTH syndrome 1 patient registry (invented)", "disease_ids": ["SYNTH:DIS_1"], "link": None}],
        },
    }
    block = build_s15c(case, None, RegistrySources.model_validate(sources))
    assert directory.directory_report(block)[1].double_listed == [["curated:SYNTH-REG-001", "orphadata:SYNTH-EC-009"]]


def test_the_partner_worksheet_is_a_draft_without_contact_columns(block15c):
    lines = directory.partner_worksheet_tsv(block15c, [SYN]).splitlines()
    assert lines[0] == SYN and "DRAFT" in lines[1] and lines[2].split("\t") == list(directory.PARTNER_COLUMNS)
    assert not ({c.casefold() for c in directory.PARTNER_COLUMNS} & directory.CONTACT_WORDS)


def test_a_good_link_out_file_has_no_finding(data, case):
    assert directory.check_linkout(data.sources["curated"], case.run_date) == []


RUN = date(2026, 12, 23)


def _row(**change):
    row = {
        "id": "SYNTH-REG-777",
        "name": "Invented registry",
        "kind": "patient_registry",
        "disease_match": "exact",
        "state": "active",
        "link": "https://example.invalid/x",
        "access": {"mode": "unknown", "terms_state": "not_read"},
        "retrieved_at": "2026-12-20T09:00:00Z",
    }
    row.update(change)
    return row


def _file(*rows):
    return {"pin_id": 92, "file_version": "SYNTH-0", "rows": list(rows)}


@pytest.mark.parametrize(
    "row, rule",
    [
        (_row(link="http://example.invalid/x"), "link_not_https"),
        (_row(link="https://example.invalid/x?id=1"), "link_has_query_or_credentials"),
        (_row(link="https://user:pw" + "@" + "example.invalid/x"), "link_has_query_or_credentials"),
        (_row(link="https://example." + "oc" + "lc" + ".invalid/x"), "link_proxy_host"),
        (_row(access={"mode": "open", "terms_state": "not_read"}), "access_mode_without_terms_read"),
        (_row(access={"mode": "open", "terms_state": "read", "terms_read_on": "2026-12-30"}), "terms_read_after_run_date"),
        (_row(contact="x"), "forbidden_key"),
    ],
)
def test_each_link_out_rule_fires(row, rule):
    assert any(finding.endswith(rule) for finding in directory.check_linkout(_file(row), RUN))


def test_a_duplicate_id_is_found_and_findings_never_carry_values():
    findings = directory.check_linkout(_file(_row(), _row(link="https://example.invalid/leaky-value")), RUN)
    assert any(f.endswith("duplicate_id") for f in findings) and not any("leaky-value" in f for f in findings)


def test_the_terms_ledger_from_a_link_out_file_marks_read_only_with_a_date(data):
    ledger = directory.terms_ledger_from_linkout(data.sources["curated"])
    assert ledger.state("curated:SYNTH-REG-001") == "read" and ledger.state("curated:SYNTH-REG-002") == "not_read"


def test_the_default_sample_is_exactly_twenty_rows_when_the_block_has_more(block15b):
    """VER23-009: SB12 section 8.2 asks for 20 rows; the constant is pinned to the number in the spec, not to itself."""
    rows = [r.model_copy(update={"item_key": f"{r.item_key}#{i}"}) for i in range(3) for r in block15b.rows]
    assert len(rows) == 27
    big = block15b.model_copy(update={"rows": rows})
    sample = at15b.transcription_sample(big)
    assert len(sample) == 20 and len({row.item_key for row in sample}) == 20
    exactly = block15b.model_copy(update={"rows": rows[:20]})
    assert len(at15b.transcription_sample(exactly)) == 20
    assert len(at15b.transcription_sample(block15b.model_copy(update={"rows": rows[:19]}))) == 19
