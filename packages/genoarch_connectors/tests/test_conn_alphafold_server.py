"""AlphaFold Server preparer: it prepares input for a person to submit in a browser and makes no HTTP call of any kind.

Terms of the service are unread (UNVERIFIED), so the platform prepares and links out; it never submits, queues, caches or imports results.
"""

from __future__ import annotations

import ast
import dataclasses
import hashlib
import http.client
import inspect
import json
import socket
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import pytest
from conn_helpers import PACKAGE_DIR, fixed_clock, replay_all
from genoarch_connectors import (
    PREPARERS,
    AlphaFoldServerHandoff,
    AlphaFoldServerPreparer,
    NonCommercialAttestation,
    UniProtEntry,
    fetch,
)
from genoarch_connectors.adapters import alphafold_server
from genoarch_connectors.adapters.alphafold_server import LINK_OUT_URL, MAX_CODES, TOKEN_LIMIT
from genoarch_connectors.errors import HandoffRefusedError, HumanStepRequiredError
from genoarch_connectors.registry import ADAPTERS, all_policies

PREPARER = AlphaFoldServerPreparer()
NOW = "2026-12-23T12:00:00Z"
AT = "@"


@dataclass(frozen=True)
class Source:
    """A minimal sequence source (anything with an accession and a sequence)."""

    accession: str
    sequence: str | None


def attestation(**overrides) -> NonCommercialAttestation:
    values = {"statement_id": "stmt-2026-0001", "user_ref": "user-7f3a", "attested_at": NOW, "non_commercial": True, "organisation_is_commercial": False}
    values.update(overrides)
    return NonCommercialAttestation(**values)


@pytest.fixture
def record():
    """The synthetic UniProt entry from the fixtures: a fake 55-residue protein, never a real one."""
    return fetch(UniProtEntry(), replay_all(), clock=fixed_clock, accession="A0SYN1", fields=["accession", "sequence", "ft_domain"]).record


def prepare(source, **overrides) -> AlphaFoldServerHandoff:
    kwargs = {"source": source, "attestation": attestation(), "prepared_at": NOW}
    kwargs.update(overrides)
    return PREPARER.prepare(**kwargs)


# ----- what it hands over -----------------------------------------------------------------------------------------------------


def test_a_prepared_record_links_out_and_says_the_platform_submits_nothing(record) -> None:
    handoff = prepare(record)
    assert handoff.link_out_url == LINK_OUT_URL == "https://alphafoldserver.com/"
    assert (handoff.platform_submits, handoff.pooling_allowed, handoff.cache_results, handoff.nc_attestation_required) == (False, False, False, True)
    assert (handoff.results_licence_class, handoff.results_taint) == ("D", "no_docking_screening")
    assert "UNVERIFIED" in handoff.terms_banner and "yourself" in handoff.terms_banner and "Google" in handoff.egress_notice
    assert any("accept the provider's terms yourself" in step for step in handoff.steps_for_researcher)


def test_the_paste_blocks_carry_the_reference_sequence_when_no_substitution_is_asked_for(record) -> None:
    handoff = prepare(record)
    assert handoff.paste_blocks == (("Protein (A0SYN1, reference sequence)", record.sequence),)
    assert (handoff.residue_count, handoff.token_estimate, handoff.warnings, handoff.prepared_at) == (55, 55, (), NOW)


def test_the_input_document_is_canonical_json_with_a_matching_digest(record) -> None:
    handoff = prepare(record)
    document = json.loads(handoff.input_json)
    assert document["format"] == "genoarch-alphafold-server-handoff/1" and "provider's job format" in document["note"]
    assert document["entities"] == [
        {
            "kind": "protein",
            "uniprot_accession": "A0SYN1",
            "reference_sequence_sha256": hashlib.sha256(record.sequence.encode()).hexdigest(),
            "sequence": record.sequence,
        }
    ]
    assert handoff.input_sha256 == hashlib.sha256(handoff.input_json.encode("utf-8")).hexdigest()
    assert handoff.input_json == json.dumps(document, sort_keys=True, separators=(",", ":"))


def test_preparing_twice_gives_equal_records(record) -> None:
    assert prepare(record) == prepare(record)


def test_nothing_about_the_person_is_in_the_text_that_leaves_for_the_provider(record) -> None:
    handoff = prepare(record, attestation=attestation(user_ref="ref-9z8y", statement_id="stmt-4w5v"))
    sent = handoff.input_json + "".join(text for _, text in handoff.paste_blocks)
    assert "ref-9z8y" not in sent and "stmt-4w5v" not in sent and AT not in sent
    assert (handoff.attested_user_ref, handoff.attestation_statement_id) == ("ref-9z8y", "stmt-4w5v")


def test_the_handoff_record_is_frozen(record) -> None:
    with pytest.raises(dataclasses.FrozenInstanceError):
        prepare(record).platform_submits = True  # type: ignore[misc]


# ----- substitutions --------------------------------------------------------------------------------------------------------


def substitution_for(sequence: str, position: int) -> tuple[str, str, str]:
    ref = sequence[position - 1]
    alt = "A" if ref != "A" else "G"
    return ref, alt, f"{ref}{position}{alt}"


@pytest.mark.parametrize("style", ["one", "prefixed", "three"])
def test_one_observed_substitution_changes_exactly_one_residue_and_is_labelled(record, style: str) -> None:
    ref, alt, short = substitution_for(record.sequence, 34)
    names = {"A": "Ala", "G": "Gly"}
    three_ref = next(k for k, v in alphafold_server._THREE_TO_ONE.items() if v == ref)
    text = {"one": short, "prefixed": "p." + short, "three": f"{three_ref}34{names[alt]}"}[style]
    handoff = prepare(record, substitution=text)
    changed = [i for i, (a, b) in enumerate(zip(record.sequence, handoff.paste_blocks[0][1])) if a != b]
    assert changed == [33] and handoff.paste_blocks[0][1][33] == alt
    assert f"observed substitution {short}" in handoff.paste_blocks[0][0] and json.loads(handoff.input_json)["entities"][0]["substitution"] == short


@pytest.mark.parametrize(
    "text",
    ["", "R", "R34", "34A", "Arg34", "Xyz34Ala", "A34A", "a34g", "Q99999W", "p.p.Q34A", "Q34A, E35K", "Q 34 A", "Q034A"],
)
def test_a_substitution_that_is_malformed_or_changes_nothing_is_refused(record, text: str) -> None:
    with pytest.raises(HandoffRefusedError):
        prepare(record, substitution=text)


def test_the_reference_residue_must_match_the_sequence_at_that_position(record) -> None:
    ref, _, _ = substitution_for(record.sequence, 34)
    wrong = "W" if ref != "W" else "Y"
    with pytest.raises(HandoffRefusedError, match="does not match"):
        prepare(record, substitution=f"{wrong}34A")


def test_a_position_beyond_the_sequence_is_refused(record) -> None:
    with pytest.raises(HandoffRefusedError, match="beyond"):
        prepare(record, substitution="A56G")


# ----- the attestation -----------------------------------------------------------------------------------------------------------


def test_without_an_attestation_nothing_is_prepared(record) -> None:
    with pytest.raises(HandoffRefusedError, match="attestation"):
        prepare(record, attestation=None)


@pytest.mark.parametrize(
    "overrides",
    [{"non_commercial": False}, {"organisation_is_commercial": True}, {"non_commercial": None}, {"organisation_is_commercial": None}, {"non_commercial": 1}],
    ids=["not-non-commercial", "commercial-organisation", "none-1", "none-2", "truthy-int"],
)
def test_an_attestation_that_is_not_a_clear_non_commercial_yes_is_refused(record, overrides: dict) -> None:
    with pytest.raises(HandoffRefusedError, match="non-commercial|did not attest"):
        prepare(record, attestation=attestation(**overrides))


@pytest.mark.parametrize("field", ["user_ref", "statement_id"])
@pytest.mark.parametrize("value", ["someone" + AT + "example.org", "has space", "", "x" * 65, "line\nbreak"])
def test_attestation_references_must_be_opaque_and_never_an_email_address(record, field: str, value: str) -> None:
    with pytest.raises(HandoffRefusedError) as raised:
        prepare(record, attestation=attestation(**{field: value}))
    assert value.strip() == "" or value not in str(raised.value)


@pytest.mark.parametrize("stamp", ["", "2026-12-23", "2026-12-23 12:00:00", "2026-12-23T12:00:00", "2026-12-23T12:00:00+00:00", "2026-12-23T12:00:00Z\n"])
def test_the_attestation_and_preparation_times_must_be_utc_timestamps(record, stamp: str) -> None:
    with pytest.raises(HandoffRefusedError):
        prepare(record, attestation=attestation(attested_at=stamp))
    with pytest.raises(HandoffRefusedError):
        prepare(record, prepared_at=stamp)


def test_the_module_never_creates_an_attestation_itself() -> None:
    tree = ast.parse(Path(inspect.getsourcefile(alphafold_server)).read_text(encoding="utf-8"))
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "id", getattr(n.func, "attr", "")) == "NonCommercialAttestation"]
    assert calls == []


# ----- the source and the codes ----------------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "source",
    [
        Source("not-an-accession", "MKV"),
        Source("A0SYN1", None),
        Source("A0SYN1", ""),
        Source("A0SYN1", "MKVX"),
        Source("A0SYN1", "mkv"),
        Source("A0SYN1", "MK*V"),
        Source("A0SYN1", "MKV\n"),
        Source("A0SYN1-2", "MKV"),
    ],
    ids=["bad-accession", "no-sequence", "empty", "unknown-letter", "lower-case", "stop-symbol", "newline", "isoform-suffix"],
)
def test_a_source_without_a_valid_accession_and_a_standard_sequence_is_refused(source: Source) -> None:
    with pytest.raises(HandoffRefusedError):
        prepare(source)


def test_ligand_and_ion_codes_are_listed_and_checked_by_shape_only(record) -> None:
    handoff = prepare(record, ligands=["ATP", "HEM"], ions=["ZN", "MG"])
    assert [block for block in handoff.paste_blocks[1:]] == [("Ligand code", "ATP"), ("Ligand code", "HEM"), ("Ion code", "ZN"), ("Ion code", "MG")]
    kinds = [e["kind"] for e in json.loads(handoff.input_json)["entities"]]
    assert kinds == ["protein", "ligand", "ligand", "ion", "ion"]
    assert handoff.token_estimate == 55 + 2 and any("Ligand tokens are not counted" in w for w in handoff.warnings)


@pytest.mark.parametrize(
    "codes", ["ATP", ["atp"], ["TOOLONG"], [""], [5], ["A B"], ["AT\n"]], ids=["string", "lower", "long", "empty", "int", "space", "newline"]
)
def test_a_ligand_or_ion_code_of_wrong_shape_is_refused(record, codes: object) -> None:
    with pytest.raises(HandoffRefusedError):
        prepare(record, ligands=codes)
    with pytest.raises(HandoffRefusedError):
        prepare(record, ions=codes)


def test_at_most_ten_codes_are_allowed_in_one_record(record) -> None:
    assert MAX_CODES == 10
    assert prepare(record, ligands=["A1"] * 5, ions=["ZN"] * 5)
    with pytest.raises(HandoffRefusedError, match="at most"):
        prepare(record, ligands=["A1"] * 6, ions=["ZN"] * 5)


@pytest.mark.parametrize(("length", "expected"), [(4499, 0), (4500, 1), (4999, 1), (5000, 1)])
def test_a_job_near_the_secondary_source_token_limit_gets_a_warning(length: int, expected: int) -> None:
    warnings = prepare(Source("P35555", "A" * length)).warnings
    assert len(warnings) == expected
    if length >= TOKEN_LIMIT:
        assert "reaches" in warnings[0]
    elif expected:
        assert "close to" in warnings[0]
    assert all("UNVERIFIED" in w for w in warnings)


# ----- no HTTP, no submission --------------------------------------------------------------------------------------------------------


def test_build_request_and_parse_response_are_human_steps_and_always_raise() -> None:
    with pytest.raises(HumanStepRequiredError):
        PREPARER.build_request(sequence="MKV")
    with pytest.raises(HumanStepRequiredError):
        PREPARER.parse_response(None, None, retrieved_at=NOW)


BANNED_IMPORTS = {
    "socket", "ssl", "http", "urllib", "urllib3", "requests", "httpx", "aiohttp", "ftplib", "smtplib", "telnetlib", "subprocess", "webbrowser", "asyncio",
    "selectors", "xmlrpc", "multiprocessing", "threading", "os", "sys", "shutil", "pathlib", "importlib", "ctypes",
}  # fmt: skip
BANNED_PACKAGE_MODULES = {"transports", "client", "registry", "refresh", "fixtures_io", "wire"}


def imported_names(path: Path) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0:
                names.add((node.module or "").split(".")[0])
            else:
                names.add("." * node.level + (node.module or ""))
                names.update("." * node.level + alias.name for alias in node.names)
    return names


def test_the_module_imports_nothing_that_can_reach_a_network_a_process_or_a_file() -> None:
    names = imported_names(Path(inspect.getsourcefile(alphafold_server)))
    assert names & BANNED_IMPORTS == set()
    assert not {n for n in names if n.lstrip(".").split(".")[0] in BANNED_PACKAGE_MODULES}, "the preparer must not touch a transport"


def test_the_module_text_has_no_call_that_opens_a_connection() -> None:
    text = Path(inspect.getsourcefile(alphafold_server)).read_text(encoding="utf-8")
    for word in ("urlopen", "HTTPConnection", "HTTPSConnection", "create_connection", "requests.", "Session(", "open(", "exec(", "eval(", "__import__"):
        assert word not in text, word


def test_preparing_opens_no_socket_and_calls_no_http_function(monkeypatch: pytest.MonkeyPatch, record) -> None:
    calls: list[str] = []

    def trap(name: str):
        def _trap(*_a: object, **_k: object) -> None:
            calls.append(name)
            raise AssertionError(f"{name} was called")

        return _trap

    monkeypatch.setattr(urllib.request, "urlopen", trap("urlopen"))
    monkeypatch.setattr(urllib.request.OpenerDirector, "open", trap("OpenerDirector.open"))
    monkeypatch.setattr(http.client.HTTPConnection, "connect", trap("HTTPConnection.connect"))
    monkeypatch.setattr(http.client.HTTPSConnection, "connect", trap("HTTPSConnection.connect"))
    monkeypatch.setattr(socket, "getaddrinfo", trap("getaddrinfo"))
    handoff = prepare(record, substitution=substitution_for(record.sequence, 34)[2], ligands=["ATP"], ions=["ZN"])
    assert handoff.platform_submits is False and calls == []


def test_the_public_surface_has_no_way_to_submit_run_fetch_send_log_in_or_upload() -> None:
    public = {name for name in dir(AlphaFoldServerPreparer) if not name.startswith("_")}
    assert public == {"build_request", "parse_response", "prepare", "name", "policy", "fixture_kind"}
    assert set(inspect.signature(PREPARER.prepare).parameters) == {"source", "attestation", "prepared_at", "substitution", "ligands", "ions"}


def test_the_preparer_is_registered_as_a_preparer_and_not_as_a_transport_adapter() -> None:
    assert PREPARERS == {"alphafold_server.prepare": AlphaFoldServerPreparer}
    assert "alphafold_server.prepare" not in ADAPTERS
    policy = all_policies()["alphafold_server.prepare"]
    assert (policy.host, policy.base_url, policy.min_interval_s, policy.licence_class, policy.egress_level) == (None, None, None, "D", "E0")
    assert AlphaFoldServerPreparer.fixture_kind == "NONE"
    assert any("terms" in item for item in policy.unverified) and any("30 jobs" in item for item in policy.unverified)


def test_the_package_test_helpers_locate_the_module_where_the_static_checks_expect_it() -> None:
    assert Path(inspect.getsourcefile(alphafold_server)) == PACKAGE_DIR / "genoarch_connectors" / "adapters" / "alphafold_server.py"
