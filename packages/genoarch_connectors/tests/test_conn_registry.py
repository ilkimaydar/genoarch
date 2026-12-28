"""The adapter registry, the one-call client, per-adapter policies, the pacing table and the public API."""

from __future__ import annotations

import inspect
from datetime import datetime, timezone

import genoarch_connectors
import pytest
from conn_helpers import FIXTURE_PARAMS, FIXTURES_DIR, RETRIEVED_AT, all_fixture_files, fixed_clock, replay_all
from genoarch_connectors import ADAPTERS, PREPARERS, EuropePmcSearch, all_policies, fetch, get_adapter
from genoarch_connectors.adapters.base import Adapter
from genoarch_connectors.errors import EgressRefusedError, FixtureMissingError, NotFoundError
from genoarch_connectors.fixtures_io import RECORDED, SYNTHETIC
from genoarch_connectors.hosts import DEFAULT_INTERVAL_S, HOST_INTERVALS_S
from genoarch_connectors.policy import E1, E2, E3
from genoarch_connectors.refresh import load_manifest
from genoarch_connectors.wire import request_key

EXPECTED_NAMES = {
    "europepmc.search",
    "ncbi.esearch",
    "ncbi.esummary",
    "ncbi.efetch",
    "ensembl.lookup_symbol",
    "ensembl.vep_region",
    "uniprot.entry",
    "uniprot.search",
    "opentargets.associations",
    "chembl.target_by_uniprot",
    "chembl.mechanism",
    "monarch.association",
    "monarch.semsim_compare",
}


def test_the_registry_lists_thirteen_adapters_and_one_preparer() -> None:
    assert set(ADAPTERS) == EXPECTED_NAMES and len(ADAPTERS) == 13
    assert set(PREPARERS) == {"alphafold_server.prepare"}
    assert len(all_policies()) == 14


def test_every_adapter_is_an_adapter_subclass_with_a_unique_name_and_the_four_public_parts() -> None:
    for name, cls in ADAPTERS.items():
        assert issubclass(cls, Adapter) and cls.name == name
        assert callable(cls.build_request) and callable(cls.parse_response)
        assert cls.policy is not None and cls.fixture_kind in (RECORDED, SYNTHETIC)


def test_get_adapter_returns_a_fresh_instance_and_unknown_names_raise_key_error() -> None:
    first, second = get_adapter("europepmc.search"), get_adapter("europepmc.search")
    assert isinstance(first, EuropePmcSearch) and first is not second
    with pytest.raises(KeyError):
        get_adapter("no.such.adapter")


def test_the_pacing_table_matches_every_adapter_policy() -> None:
    hosts = set()
    for policy in all_policies().values():
        if policy.host is None:
            continue
        hosts.add(policy.host)
        assert HOST_INTERVALS_S[policy.host] == policy.min_interval_s, policy.source
        assert policy.base_url and policy.base_url.startswith("https://" + policy.host)
    assert hosts == set(HOST_INTERVALS_S)
    assert DEFAULT_INTERVAL_S >= max(HOST_INTERVALS_S.values()) - 1.0


def test_the_documented_gaps_follow_the_register() -> None:
    assert HOST_INTERVALS_S["www.ebi.ac.uk"] == 1.0  # Europe PMC self-limit (CE-064), shared with the ChEMBL REST path
    assert HOST_INTERVALS_S["eutils.ncbi.nlm.nih.gov"] <= 1 / 2  # at most 3 per second (CE-065): this package paces at 2 per second
    assert HOST_INTERVALS_S["api.platform.opentargets.org"] == 0.5  # CE-055


def test_licence_classes_and_taints_follow_a10_and_the_register() -> None:
    classes = {name: policy.licence_class for name, policy in all_policies().items()}
    assert classes["opentargets.associations"] == "A"
    assert classes["chembl.mechanism"] == classes["chembl.target_by_uniprot"] == "C"
    assert classes["alphafold_server.prepare"] == "D"
    assert {n for n, c in classes.items() if c == "B"} == EXPECTED_NAMES - {"opentargets.associations", "chembl.mechanism", "chembl.target_by_uniprot"}
    taints = {name: policy.licence_taint for name, policy in all_policies().items() if policy.licence_taint}
    assert taints == {"chembl.mechanism": "CC-BY-SA-3.0", "chembl.target_by_uniprot": "CC-BY-SA-3.0"}


def test_egress_levels_are_e1_except_the_variant_and_phenotype_calls_and_the_local_preparer() -> None:
    levels = {name: policy.egress_level for name, policy in all_policies().items()}
    assert levels["ensembl.vep_region"] == E2 and levels["monarch.semsim_compare"] == E3 and levels["alphafold_server.prepare"] == "E0"
    assert {n for n, level in levels.items() if level == E1} == EXPECTED_NAMES - {"ensembl.vep_region", "monarch.semsim_compare"}


def test_the_calls_that_send_variant_or_phenotype_data_cannot_be_built_without_the_gate_flag() -> None:
    cases = {
        "ensembl.vep_region": {"variant_keys": ["1-100001-A-G"], "assembly": "GRCh38"},
        "monarch.semsim_compare": {"subjects": ["HP:0001250"], "objects": ["MONDO:0007947"]},
    }
    for name, params in cases.items():
        with pytest.raises(EgressRefusedError):
            get_adapter(name).build_request(**params)


def test_fixture_kinds_follow_where_the_parser_was_written_from() -> None:
    kinds = {name: cls.fixture_kind for name, cls in ADAPTERS.items()}
    assert {n for n, k in kinds.items() if k == RECORDED} == {"europepmc.search", "ncbi.esearch", "ncbi.esummary", "ncbi.efetch"}
    assert {n for n, k in kinds.items() if k == SYNTHETIC} == EXPECTED_NAMES - {"europepmc.search", "ncbi.esearch", "ncbi.esummary", "ncbi.efetch"}


def test_every_adapter_has_at_least_one_fixture_of_its_declared_kind_or_a_recorded_replacement() -> None:
    kinds_by_adapter: dict[str, set[str]] = {}
    for fixture in all_fixture_files():
        kinds_by_adapter.setdefault(fixture.adapter, set()).add(fixture.kind)
    for name, cls in ADAPTERS.items():
        assert kinds_by_adapter.get(name), name
        assert cls.fixture_kind in kinds_by_adapter[name] or RECORDED in kinds_by_adapter[name], name


def test_every_fixture_names_a_registered_adapter_and_holds_the_key_of_the_request_that_adapter_builds() -> None:
    manifest = {e.fixture_id: e for e in load_manifest(FIXTURES_DIR / "manifest.json")}
    for fixture in all_fixture_files():
        assert fixture.adapter in ADAPTERS, fixture.fixture_id
        params = FIXTURE_PARAMS.get(fixture.fixture_id) or manifest[fixture.fixture_id].params
        assert request_key(get_adapter(fixture.adapter).build_request(**params)) == fixture.key, fixture.fixture_id


# ----- the client ------------------------------------------------------------------------------------------------------------------


def test_fetch_builds_sends_and_parses_with_the_injected_clock() -> None:
    result = fetch(get_adapter("europepmc.search"), replay_all(), clock=fixed_clock, **FIXTURE_PARAMS["europepmc_search_lite_fbn1_page1"])
    assert result.retrieved_at == RETRIEVED_AT and result.returned_count == 3


def test_fetch_has_no_default_clock() -> None:
    parameter = inspect.signature(fetch).parameters["clock"]
    assert parameter.default is inspect.Parameter.empty and parameter.kind is inspect.Parameter.KEYWORD_ONLY
    with pytest.raises(TypeError):
        fetch(get_adapter("europepmc.search"), replay_all(), query="FBN1")  # type: ignore[call-arg]


def test_fetch_stamps_the_time_of_a_different_clock_not_the_wall_clock() -> None:
    moment = datetime(2030, 1, 2, 3, 4, 5, tzinfo=timezone.utc)
    result = fetch(get_adapter("europepmc.search"), replay_all(), clock=lambda: moment, **FIXTURE_PARAMS["europepmc_search_lite_fbn1_page1"])
    assert result.retrieved_at == "2030-01-02T03:04:05Z"


def test_fetch_refuses_a_bad_input_before_any_request_reaches_the_transport() -> None:
    class Spy:
        calls = 0

        def send(self, request):
            Spy.calls += 1
            raise AssertionError("must not be reached")

    with pytest.raises(EgressRefusedError):
        fetch(get_adapter("europepmc.search"), Spy(), clock=fixed_clock, query="HP:0001250")
    assert Spy.calls == 0


def test_fetch_through_replay_never_falls_back_to_the_network_for_a_request_without_a_fixture() -> None:
    with pytest.raises(FixtureMissingError):
        fetch(get_adapter("europepmc.search"), replay_all(), clock=fixed_clock, query="a query that was never recorded")


# ----- the public API ---------------------------------------------------------------------------------------------------------------


def test_every_name_in_all_is_importable_and_the_version_is_the_pyproject_version() -> None:
    for name in genoarch_connectors.__all__:
        assert hasattr(genoarch_connectors, name), name
    assert genoarch_connectors.__version__ == "0.1.0"


def test_all_lists_each_public_name_once() -> None:
    names = genoarch_connectors.__all__
    assert len(names) == len(set(names)) and "LiveTransport" in names and "fetch" in names


def test_results_carry_the_same_notes_as_the_policy_of_the_adapter_that_made_them() -> None:
    for fixture in all_fixture_files():
        adapter = get_adapter(fixture.adapter)
        request = fixture.request
        try:
            result = adapter.parse_response(request, fixture.replay_response(), retrieved_at=RETRIEVED_AT)
        except NotFoundError:  # the Open Targets not-found fixture raises by design
            continue
        policy = adapter.policy_for(request)
        assert (result.terms_note, result.licence_note, result.source, result.licence_taint) == (
            policy.terms_note,
            policy.licence_note,
            policy.source,
            policy.licence_taint,
        )
