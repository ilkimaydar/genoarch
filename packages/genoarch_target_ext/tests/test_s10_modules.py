"""Retrieval client, cache and as-of filters (S10 task 2), the exclusion list (task 8) and the upload switch (task 12). Replay fixtures only."""

import socket
from datetime import date, datetime, timedelta, timezone

import pytest
from genoarch_connectors.adapters.uniprot import UniProtEntry
from genoarch_connectors.errors import InvalidArgumentError
from genoarch_connectors.transports import ReplayTransport
from genoarch_structure.evidence import CaAtom, CaTable, LigandContact
from genoarch_target.models import StructureIn
from genoarch_target_ext import admission, ligand_sites, retrieval, synthetic
from genoarch_target_ext.defaults import DEFAULT_SETTINGS

NOW = datetime(2026, 12, 25, 8, 0, tzinfo=timezone.utc)
ASOF, SNAP = date(2026, 6, 30), date(2026, 6, 24)


def run(fixtures=None, asof=ASOF, settings=DEFAULT_SETTINGS, snap=SNAP):
    transport = ReplayTransport(synthetic.fixture_set() if fixtures is None else fixtures)
    client = retrieval.RetrievalClient(transport, lambda: NOW, settings=settings)
    return client.get_evidence("P0SYN1", asof, pdb_snapshot=snap), transport


# ---- retrieval -------------------------------------------------------------------------------------------------------------------------------------


def test_a_complete_run_builds_evidence_from_replay_only():
    result, transport = run()
    assert result.status == "COMPLETE" and len(result.evidence.pdb_candidates) == 3 and len(transport.served) == 6
    assert all(not c.observation_confirmed for c in result.evidence.pdb_candidates)
    assert [(f.feature_type, f.residues) for f in result.evidence.curated_features] == [("binding", [12, 13]), ("active_site", [20])]
    assert [c["type"] for c in result.uniprot_context] == ["domain"]
    assert {"residue_mapping_not_retrieved", "afdb_coordinates_not_retrieved"} <= set(result.flags)
    assert all(row["origin"] == "replay:SYNTHETIC" for row in result.log if "origin" in row)


def test_no_socket_can_be_opened_by_a_test():
    with pytest.raises(OSError):
        socket.create_connection(("example.invalid", 80))


def test_entries_released_after_the_date_never_enter_the_evidence():
    result, _ = run(asof=date(2020, 1, 1), snap=date(2019, 12, 25))
    assert [c.entry_id for c in result.evidence.pdb_candidates] == ["0SYN:A"]
    assert result.dropped_after_asof == 2 and "entries_after_asof_removed" in result.flags and "pdb_revised_after_asof" in result.flags


def test_a_date_before_the_first_release_returns_no_entries_and_says_why():
    result, _ = run(asof=date(2010, 1, 1), snap=date(2009, 12, 30))
    assert result.evidence.pdb_candidates == [] and result.dropped_after_asof == 3 and not result.asof_exact


def test_a_model_created_after_the_date_makes_the_run_approximate():
    result, _ = run(asof=date(2021, 1, 1), snap=date(2020, 12, 30))
    assert result.asof_exact is False and "asof_approximate" in result.flags


@pytest.mark.parametrize(
    "kwargs,flag,source",
    [
        ({"sifts_status": 503}, "sifts_degraded", "sifts"),
        ({"rcsb_status": 503}, "source_unavailable", "rcsb"),
        ({"afdb_status": 503}, "source_unavailable", "afdb"),
    ],
)
def test_a_source_that_is_down_makes_the_run_partial_and_the_count_unknown(kwargs, flag, source):
    result, _ = run(synthetic.fixture_set(**kwargs))
    assert result.status == "PARTIAL" and flag in result.flags and source in result.evidence.unavailable_sources
    counts = retrieval.structure_counts(result.evidence, result.afdb_models)
    assert counts["pin"] is None and None in (counts["n_experimental"], counts["n_predicted"])


def test_the_fallback_that_is_not_built_is_named_not_hidden():
    result, _ = run(synthetic.fixture_set(sifts_status=503))
    assert "rcsb_search_fallback_not_built" in result.flags and result.evidence.pdb_candidates == []


def test_without_the_reference_record_the_run_stops():
    result, _ = run([])
    assert result.status == "STOP" and result.evidence is None and "uniprot_unavailable" in result.flags


def test_a_failed_model_never_echoes_the_value_that_failed():
    body = synthetic.uniprot_body()
    body["sequence"] = {"value": "lowercase-secret-looking-text", "length": 5}
    request = UniProtEntry().build_request(accession="P0SYN1", fields=retrieval.UNIPROT_FIELDS)
    fixtures = [f for f in synthetic.fixture_set() if f.adapter != "uniprot.entry"] + [synthetic._fixture("uniprot.entry", "x", request, 200, body)]
    with pytest.raises(retrieval.RetrievalShapeError) as caught:
        run(fixtures)
    assert "lowercase" not in str(caught.value) and "sequence" in str(caught.value)


def test_the_counts_are_what_the_stage_nine_input_model_reads():
    result, _ = run()
    counts = retrieval.structure_counts(result.evidence, result.afdb_models)
    parsed = StructureIn(**counts)
    assert parsed.n_experimental == 3 and parsed.n_predicted == 1 and parsed.pin.startswith("sha256:")
    assert retrieval.structure_counts(result.evidence, result.afdb_models) == counts


def test_coordinates_are_attached_by_the_caller_never_downloaded():
    result, _ = run()
    table = CaTable(atoms=[CaAtom(position=i, aa="A", x=float(i), y=0.0, z=0.0, plddt=90.0) for i in range(1, 4)])
    attached = retrieval.with_model_coordinates(result.evidence, result.afdb_models[0], table)
    assert len(attached.afdb_candidates) == 1 and attached.afdb_candidates[0].entry_id.endswith("@v6")
    assert result.afdb_models[0]["coordinates_retrieved"] is False


def test_a_bad_identifier_is_refused_before_a_request_is_built():
    with pytest.raises(InvalidArgumentError):
        retrieval.RcsbEntry().build_request(entry_id="zz")
    with pytest.raises(Exception):
        retrieval.SiftsBestStructures().build_request(accession="not an accession")


# ---- cache -----------------------------------------------------------------------------------------------------------------------------------------


def test_the_cache_key_changes_with_each_part_of_it():
    base = retrieval.VersionedCache()
    keys = {
        base.digest("P0SYN1", "sifts", "v1"),
        base.digest("P0SYN2", "sifts", "v1"),
        base.digest("P0SYN1", "rcsb", "v1"),
        base.digest("P0SYN1", "sifts", "v2"),
        retrieval.VersionedCache("other-revision").digest("P0SYN1", "sifts", "v1"),
    }
    assert len(keys) == 5


def test_class_d_is_never_stored():
    cache = retrieval.VersionedCache()
    outcome = cache.put("P0SYN1", "user", "v1", {"x": 1}, licence_class="D", kind="metadata", stored_at=NOW)
    assert not outcome.stored and outcome.reason == "refused_class_d" and len(cache) == 0


def test_model_coordinates_are_refused_while_the_terms_decision_is_link_out_only():
    cache = retrieval.VersionedCache()
    refused = cache.put("P0SYN1", "afdb", "v6", {"c": 1}, licence_class="B", kind="coordinates", stored_at=NOW)
    assert not refused.stored and refused.reason == "refused_afdb_coordinates_link_out_only"
    allowed = cache.put(
        "P0SYN1", "afdb", "v6", {"c": 1}, licence_class="B", kind="coordinates", stored_at=NOW, settings=DEFAULT_SETTINGS.changed(afdb_terms="cc_by_confirmed")
    )
    assert allowed.stored
    assert cache.put("P0SYN1", "afdb", "v6", {"m": 1}, licence_class="B", kind="metadata", stored_at=NOW).stored


def test_pdbe_entries_live_seven_days_and_rcsb_entries_until_the_next_wednesday():
    cache = retrieval.VersionedCache()
    cache.put("P0SYN1", "sifts", "w1", "s", licence_class="A", kind="metadata", stored_at=NOW)
    cache.put("P0SYN1", "rcsb", "w1", "r", licence_class="A", kind="metadata", stored_at=NOW)
    assert cache.get("P0SYN1", "sifts", "w1", now=NOW + timedelta(days=6, hours=23)) == "s"
    assert cache.get("P0SYN1", "sifts", "w1", now=NOW + timedelta(days=7)) is None
    wednesday = retrieval.next_wednesday_midnight(NOW)
    assert wednesday.weekday() == 2 and wednesday.hour == 0 and wednesday > NOW
    assert cache.get("P0SYN1", "rcsb", "w1", now=wednesday - timedelta(seconds=1)) == "r" and cache.get("P0SYN1", "rcsb", "w1", now=wednesday) is None
    assert retrieval.next_wednesday_midnight(wednesday) == wednesday + timedelta(days=7)


# ---- ligand sites and the exclusion list ------------------------------------------------------------------------------------------------------------


def _evidence():
    result, _ = run()
    contacts = [
        LigandContact(entry_id="0SYN:A", released=date(2019, 5, 1), ligand_id="LIG-SYN", contact_residues=[12, 13, 14]),
        LigandContact(entry_id="0SYM:A", released=date(2021, 3, 10), ligand_id="ADD-SYN", contact_residues=[25, 26]),
        LigandContact(entry_id="0SYZ:A", released=date(2027, 1, 10), ligand_id="LIG-SYN", contact_residues=[12]),
    ]
    return result.evidence.model_copy(update={"ligand_contacts": contacts})


def _list(state="unreviewed", **extra):
    return ligand_sites.ExclusionList(ligand_codes=("ADD-SYN",), review_state=state, **extra)


def _reviewed():
    return _list("reviewed", reviewer_role=ligand_sites.REVIEWER_ROLE, reviewed_on=date(2026, 12, 25))


def test_by_default_observed_ligand_sites_wait_for_a_reviewed_list():
    for listing in (None, _list()):
        preview = ligand_sites.site_preview(_evidence(), ASOF, listing=listing)
        assert preview["observed_ligand"] == [] and "observed_ligand_sites_withheld" in preview["flags"]
        assert preview["exclusion"]["assumptions"][0]["label"] == "DEFAULT_ASSUMED"


def test_a_reviewed_list_removes_additives_and_later_entries():
    preview = ligand_sites.site_preview(_evidence(), ASOF, listing=_reviewed())
    assert preview["observed_ligand"] == [{"ligands_seen": ["LIG-SYN"], "residues": [12, 13, 14]}] and preview["flags"] == []
    assert any("exclusion list" in n for n in preview["notes"]) and any("after knowledge_asof" in n for n in preview["notes"])


def test_the_provisional_setting_uses_an_unreviewed_list_and_flags_it():
    preview = ligand_sites.site_preview(_evidence(), ASOF, DEFAULT_SETTINGS.changed(ligand_exclusion="provisional_flagged"), _list())
    assert preview["observed_ligand"] and preview["flags"] == ["exclusion_list_unreviewed"]
    assert preview["exclusion"]["assumptions"][0]["label"] == "CALLER_SET"


def test_the_list_digest_follows_the_content_and_the_review_state():
    assert _list().list_digest != _reviewed().list_digest
    assert _list().list_digest == ligand_sites.ExclusionList(ligand_codes=("ADD-SYN",)).list_digest


@pytest.mark.parametrize(
    "kwargs",
    [
        {"ligand_codes": ("bad code!!",)},
        {"ligand_codes": ("A", "A")},
        {"ligand_codes": ("A",), "review_state": "reviewed"},
        {"ligand_codes": ("A",), "review_state": "maybe"},
    ],
)
def test_a_malformed_list_is_refused_and_the_error_keeps_no_input(kwargs):
    with pytest.raises(Exception) as caught:
        ligand_sites.ExclusionList(**kwargs)
    assert "bad code!!" not in str(caught.value) and "input_value" not in str(caught.value)


def test_uniprot_binding_and_active_site_features_become_priors_and_domains_stay_context():
    from genoarch_connectors import fetch

    transport = ReplayTransport(synthetic.fixture_set())
    record = fetch(UniProtEntry(), transport, clock=lambda: NOW, accession="P0SYN1", fields=retrieval.UNIPROT_FIELDS).record
    priors, context = ligand_sites.curated_from_uniprot(record)
    assert [(p.feature_type, p.residues) for p in priors] == [("binding", [12, 13]), ("active_site", [20])]
    assert [c["type"] for c in context] == ["domain"] and "never a site" in context[0]["use"]


# ---- upload switch ---------------------------------------------------------------------------------------------------------------------------------


def test_by_default_a_server_upload_is_refused_with_the_licence_code():
    result = admission.admit_user_structure("alphafold_server")
    assert not result.admitted and result.denial.code == "licence_forbids" and result.requests_sent == 0
    assert result.assumptions[0]["label"] == "DEFAULT_ASSUMED" and result.assumptions[0]["decision"] == "S10-D8"


def test_the_alternative_admits_it_as_class_d_with_the_taint_and_the_downstream_refusals():
    settings = DEFAULT_SETTINGS.changed(user_prediction_upload="accept_class_d_tainted")
    result = admission.admit_user_structure("alphafold_server", settings)
    assert result.admitted and result.licence_class == "D" and result.persist is False and result.use_restrictions == ("no_docking_screening",)
    assert result.downstream["docking"].startswith("DENIED") and result.downstream["s12_screening"].startswith("DENIED")
    weights = admission.admit_user_structure("af3_weights", settings)
    assert weights.downstream["healthcare_decision"].startswith("DENIED")


def test_an_origin_the_spec_names_no_taint_for_is_not_refused_by_this_switch():
    result = admission.admit_user_structure("unknown")
    assert result.admitted and result.use_restrictions == () and result.persist is False


@pytest.mark.parametrize("origin", ["", None, "mystery", "AlphaFold_Server", "alphafold server"])
def test_an_origin_outside_the_known_list_is_rejected_and_never_admitted_by_the_default_switch(origin):
    """VER22-011: the refusal keys on the origin name, so a blank or misspelt origin must not slip through as an untainted upload."""
    with pytest.raises(ValueError) as caught:
        admission.admit_user_structure(origin)
    assert "origin" in str(caught.value) and (not origin or origin not in str(caught.value))


def test_every_origin_on_the_known_list_is_still_decided_not_rejected():
    for origin in sorted(admission.KNOWN_ORIGINS):
        assert admission.admit_user_structure(origin).licence_class == "D"
