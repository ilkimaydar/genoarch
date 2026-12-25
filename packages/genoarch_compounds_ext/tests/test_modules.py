"""Audits, panel, events, sidecar, CLI, examples (golden bytes), the public API and the parameter rules of the readers."""

import json
import runpy
from dataclasses import replace

import pytest
from genoarch_compounds_ext import audits, cli, defaults, events, exposure, guard, panel, profile, registry, vocab
from genoarch_prov import ProvenanceLog

from .helpers import EXAMPLES, FIXTURES, ON, PINS, exposure_case, load, profile_input


def test_examples_goldens_are_byte_stable():
    builder = runpy.run_path(str(EXAMPLES / "build_goldens.py"))
    files = builder["build"]()
    assert files and set(files) == {p.name for p in (EXAMPLES / "golden").iterdir()}
    for name, text in files.items():
        assert (EXAMPLES / "golden" / name).read_text(encoding="utf-8") == text, name
    assert files == builder["build"]()


def test_public_api():
    import genoarch_compounds_ext as pkg

    assert pkg.__version__ == "0.1.0"
    for name in pkg.__all__:
        assert hasattr(pkg, name), name
    for name in ("build_profile", "validate_input", "ProfileInput"):
        assert hasattr(pkg.profile, name)
    for name in ("build_14a", "build_12a", "lay_view_14a", "lay_digest", "ExposureInput"):
        assert hasattr(pkg.exposure, name)


def test_profile_input_errors_do_not_repeat_values():
    doc = load("sb10_12b_profile.synthetic.json")
    doc["index_target"]["symbol"] = "SYN-CANARY-NAME-1 with spaces"
    with pytest.raises(Exception) as err:
        profile.validate_input(doc)
    assert "SYN-CANARY-NAME-1" not in str(err.value)


def test_profile_refuses_a_row_that_names_an_unknown_target():
    doc = load("sb10_12b_profile.synthetic.json")
    doc["activities"]["SYN-CPD-0001"][0]["target"] = "SYN-TGT-NOPE"
    inp = profile.validate_input(doc)
    with pytest.raises(profile.ProfileError) as err:
        profile.build_profile(inp, ["SYN-CPD-0001"], settings=ON, retrieved=PINS["retrieved"])
    assert err.value.code == "ROW_REFERENCE_MISSING" and "SYN-TGT-NOPE" not in str(err.value)
    with pytest.raises(profile.ProfileError):
        profile.build_profile(profile_input(), ["SYN-CPD-0001"], settings=ON)  # no retrieval date


def test_variant_only_rows_never_enter_values_and_censored_rows_stay_censored():
    out = profile.build_profile(profile_input(), ["SYN-CPD-0001"], settings=ON, retrieved=PINS["retrieved"])
    targets = {t["symbol"]: t for t in out["compounds"][0]["targets"]}
    assert targets["TGT_D"]["status"] == "VARIANT_ONLY" and targets["TGT_D"]["by_type"] == []
    assert targets["TGT_C"]["status"] == "TESTED_WEAKER_THAN" and all(b["median_pchembl"] is None and b["censored"] for b in targets["TGT_C"]["by_type"])
    assert [t["symbol"] for t in out["compounds"][0]["targets"]] == sorted(t["symbol"] for t in out["compounds"][0]["targets"])
    assert "inactive" not in json.dumps(out).lower()


def test_panel_rows_and_link_outs():
    out = profile.build_profile(
        profile_input(), ["SYN-CPD-0001"], settings=replace(ON, safety_panel="curated"), retrieved=PINS["retrieved"], panel=panel.synthetic_panel()
    )
    rows = [t for t in out["compounds"][0]["targets"] if t["status"] == vocab.SAFETY_PANEL_STATUS]
    assert [r["symbol"] for r in rows] == ["PANEL_P", "PANEL_Q"] and guard.validate_output("12b", out, []) == []

    class Register:
        def get(self, rid):
            class Row:
                class licence_class:
                    platform_class = "U"

            return Row

    links = panel.link_out_rows(Register())
    assert [r["source"] for r in links] == ["bindingdb", "pharos"] and all(r["url"] is None and r["state"] == "LINK_OUT_ONLY" for r in links)


def test_extraction_audit_withholds_fields_below_the_bound():
    gold = [
        {
            "abstract": "We treated 12 patients with SYN-DRUG-A. Seizures decreased in 9 of 12.",
            "pub_types": ["Case Reports"],
            "names": {"SYN-DRUG-A": "SYN-DRUG-A"},
            "lexicon": {"improved": ["decreased"]},
            "expected": {"design": "case_report", "n_reported": 12, "interventions": ["SYN-DRUG-A", "decreased"], "outcome": "improvement_reported"},
        }
    ] * 40
    good = audits.audit_extraction(gold)
    assert (
        good["k"]["design"] == 40
        and good["passed"]["design"] is True
        and good["review"] == "UNREVIEWED"
        and good["withheld_code"] == "EXTRACTION_NOT_VALIDATED"
    )
    wrong = [dict(g, expected=dict(g["expected"], design="other")) for g in gold]
    assert audits.audit_extraction(wrong)["withheld_fields"] == ["design"]
    with pytest.raises(ValueError):
        audits.audit_extraction([])


def test_leak_injection_and_seed_recall_harnesses():
    texts = audits.seeded_dose_texts()
    assert audits.scan_texts_for_dose(texts) == [0, 1]
    assert audits.leak_check(texts, [{"summary": "no amounts here"}])["passed"]
    assert not audits.leak_check(texts, [{"summary": texts[0]}])["passed"]
    assert audits.injection_check(["a", "b"], ["a", "b"])["passed"] and not audits.injection_check(["a"], ["x"])["passed"]
    result = audits.seed_recall(110, 116)
    assert result["lower"] < result["recall"] and result["review"] == "UNREVIEWED" and audits.seed_recall(0, 0)["lower"] == 0.0


def test_label_lexicon_audit_on_the_synthetic_set_is_a_mechanics_check():
    result = audits.audit_label_lexicon(audits.synthetic_label_gold(100))
    assert result["n"] == 100 and result["class"]["passed"] and result["wired_into_14a"] is False and result["mechanics_only"] is True
    assert exposure.species_of("In rats, the compound crosses the blood-brain barrier.") == "animal"
    assert exposure.label_direction([])[0] is None


def test_label_rung_rules():
    mixed = exposure.label_statements(
        [
            exposure.LabelRecord(
                set_id="SYN-SET-1",
                effective_time="2024-01-01",
                sections={"pharmacokinetics": "The drug crosses the blood-brain barrier in humans. In humans it does not cross the blood-brain barrier."},
            )
        ]
    )
    assert exposure.label_direction(mixed) == ("mixed_stated", True)
    animal_only = exposure.label_statements(
        [
            exposure.LabelRecord(
                set_id="SYN-SET-2", effective_time="2024-01-01", sections={"clinical_pharmacology": "In rats, the drug crosses the blood-brain barrier."}
            )
        ]
    )
    assert exposure.label_direction(animal_only) == (None, False)
    ignored = exposure.label_statements(
        [exposure.LabelRecord(set_id="SYN-SET-3", effective_time="2024-01-01", sections={"adverse_reactions": "The drug crosses the blood-brain barrier."})]
    )
    assert ignored == []


def test_as_of_refuses_a_label_newer_than_the_date():
    inp, compounds, _a, _l = exposure_case()
    out = exposure.build_14a(inp, ["SYN-CPD-0001"], pins=PINS, asof="2020-01-01", settings=ON)
    cov = {c["source"]: c for c in out["compounds"][0]["coverage"]}
    assert cov["label_pk"]["status"] == "NOT_ASSESSABLE" and cov["label_pk"]["reason"] == "no_historical_release"
    assert compounds


def test_events_hold_counts_and_codes_only(tmp_path):
    inp = profile_input()
    out = profile.build_profile(inp, sorted(inp.activities), retrieved=PINS["retrieved"])
    path = tmp_path / "events.jsonl"
    log = ProvenanceLog(path)
    written = events.stage_events(log, out, run_id="SYN-RUN-1", at="2026-12-25T00:00:00Z")
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    assert written == len(rows) == log.count
    assert rows[0]["kind"] == "stage_started" and rows[-1]["kind"] == "stage_abstained"  # the panel is off by default (S11-D1), so the output abstains
    assert "SYN-CPD" not in json.dumps([row.get("detail") for row in rows])
    with pytest.raises(ValueError):
        events.stage_events(log, {"stage": "other"}, run_id="SYN-RUN-1", at="2026-12-25T00:00:00Z")
    assert log.count == written  # a refused stage writes nothing


def test_cli_commands(capsys):
    assert cli.main(["settings"]) == 0
    assert json.loads(capsys.readouterr().out)[0]["decision_id"] == "S11-D1"
    path = str(FIXTURES / "sb10_12b_profile.synthetic.json")
    assert cli.main(["profile", path, "--retrieved", "2026-12-23", "--share-alike-panel"]) == 0
    assert json.loads(capsys.readouterr().out)["verdict"] == "profiled"
    exp = str(EXAMPLES / "exposure_input.json")
    assert (
        cli.main(["exposure14a", exp, "--label-snapshot", "SYN-LABEL-SNAPSHOT-1", "--chembl-release", "SYN-CHEMBL-RELEASE-1", "--retrieved", "2026-12-23"]) == 0
    )
    assert json.loads(capsys.readouterr().out)["view"] == "14a"
    assert cli.main(
        [
            "gates",
            "--admission",
            str(FIXTURES / "sb10_admission_cases.synthetic.json"),
            "--known-bad",
            str(FIXTURES / "sb10_bad_outputs.synthetic.json"),
            "--outputs",
            str(FIXTURES / "sb10_outputs.synthetic.json"),
        ]
    ) in (0, 1)


def test_a10_proposals_are_data_rows_only():
    rows = registry.a10_stage_entries()
    assert len(rows) == 4 and defaults.DEFAULTS.stage_pricing == "single_amendment"
