"""SYNTHETIC scenario builders for the worked examples and the tests. No real person, case, protocol or data exists anywhere in what they build.

`consent_scenario(base)` takes a complete synthetic `cgr/1.0` record (the tests and the generator script pass one of the synthetic records of
`genoarch_gov`) and builds a three-version chain for one invented case, ten artefacts (one of each kind, two grants, two relative links), four actors and
the eight events of the specification's scenario file `consent_scenario.synthetic.json`. The chain is sealed with `genoarch_gov.seal`, so every hash is
computed, never typed.
"""

from __future__ import annotations

import copy
from typing import Any, Dict, List, Mapping

import genoarch_gov as gov
from genoarch_schema import sha256_hex

EXAMPLE_MARKER = "SYNTHETIC_EXAMPLE_NOT_REAL_DATA"
HEADER = "SYNTHETIC, not a real person"

ARTEFACTS: List[Dict[str, Any]] = [
    {"id": "art_case_run_01", "kind": "case_run", "state": "live"},
    {"id": "art_cache_01", "kind": "derived_cache", "state": "live"},
    {"id": "art_export_prepared_01", "kind": "export_prepared", "state": "prepared_not_sent"},
    {"id": "art_export_sent_01", "kind": "export_sent", "state": "user_says_sent"},
    {"id": "art_watch_01", "kind": "watch", "state": "active"},
    {"id": "art_grant_01", "kind": "grant", "state": "live", "flags": ["see"]},
    {"id": "art_grant_02", "kind": "grant", "state": "live", "flags": ["see", "run", "export"]},
    {"id": "art_signoff_01", "kind": "signoff", "state": "live"},
    {"id": "art_relative_m3", "kind": "relative_linked", "state": "live", "relative_ref": "m3"},
    {"id": "art_relative_m4", "kind": "relative_linked", "state": "live", "relative_ref": "m4"},
]
ACTORS: Dict[str, Dict[str, Any]] = {
    "human_admin": {"type": "human_session", "aal": 2, "caps": ["admin"]},
    "human_viewer": {"type": "human_session", "aal": 2, "caps": ["see"]},
    "script": {"type": "service", "aal": 1, "caps": ["admin"]},
    "system": {"type": "system", "aal": 0, "caps": []},
}
_WHEN = "2026-12-23T12:00:00Z"
EVENTS: Dict[str, Dict[str, Any]] = {
    "withdrawn": {"event_id": "ce_synth01", "kind": "withdrawn", "record_version": 3, "effective_at": _WHEN},
    "scope_watch": {"event_id": "ce_synth02", "kind": "scope_changed", "record_version": 3, "effective_at": _WHEN, "scope_removed": ["reanalysis_watch"]},
    "scope_sharing": {"event_id": "ce_synth03", "kind": "scope_changed", "record_version": 3, "effective_at": _WHEN, "scope_removed": ["sharing"]},
    "recontact": {"event_id": "ce_synth04", "kind": "recontact_changed", "record_version": 3, "effective_at": _WHEN, "recontact": "no"},
    "expired": {"event_id": "ce_synth05", "kind": "expired", "record_version": 3, "effective_at": _WHEN},
    "relative": {"event_id": "ce_synth06", "kind": "relative_withdrawn", "record_version": 3, "effective_at": _WHEN, "relative_ref": "m3"},
    "stale_version": {"event_id": "ce_synth07", "kind": "withdrawn", "record_version": 2, "effective_at": _WHEN},
    "unknown_kind": {"event_id": "ce_synth08", "kind": "deceased", "record_version": 3, "effective_at": _WHEN},
}
_VERSION_TIMES = ("2026-12-01T09:00:00Z", "2026-12-10T09:00:00Z", "2026-12-20T09:00:00Z")
_RECONTACT = ("no", "unknown", "yes")


def build_chain(base: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """Three sealed versions of one synthetic case record. The case allows reanalysis watch and level 1 sharing and has said yes to data sharing, so that every
    event of the scenario has something to narrow. The first version has no predecessor; each later one links to the entry hash before it."""
    first = copy.deepcopy(dict(base))
    first["platform_uses"]["reanalysis_watch"] = True
    first["platform_uses"]["sharing_level"] = 1
    first["platform_uses"]["drug_development_research"] = False  # as in the specification's scenario file
    first["legal_basis"]["consent_elements"] = {
        "data_linkage": "no",
        "data_sharing": "yes",
        "familial_participation": "yes",
        "recontact_for_matching": _RECONTACT[0],
        "return_of_results_to_family": "unknown",
    }
    level1 = dict(
        first["attestations"][0],
        attestation_id="att_synth00002",
        scope="level1_terms",
        attested_at="2026-12-01T09:05:00Z",
        statement_sha256=sha256_hex("synthetic level 1 statement"),
    )
    first["attestations"] = [first["attestations"][0], level1]
    chain: List[Dict[str, Any]] = []
    for index, (stamp, recontact) in enumerate(zip(_VERSION_TIMES, _RECONTACT), start=1):
        body = copy.deepcopy(first)
        body["record_version"] = index
        body["created_at"] = stamp
        body["legal_basis"]["consent_elements"]["recontact_for_matching"] = recontact
        body["audit"] = {"prev_hash": chain[-1]["audit"]["entry_hash"] if chain else None, "entry_hash": "0" * 64}
        chain.append(gov.seal(body))
    return chain


def consent_scenario(base: Mapping[str, Any]) -> Dict[str, Any]:
    """The whole SYNTHETIC consent scenario as one JSON-ready dictionary (the file `examples/consent_run.input.synthetic.json` is this, written out)."""
    return {
        "example_marker": EXAMPLE_MARKER,
        "header": HEADER,
        "note": (
            "F1c scenario. One invented case with a three-version governance chain and ten artefacts. "
            "Hashes were computed by genoarch_gov.seal; no person exists."
        ),
        "chain": build_chain(base),
        "artefacts": copy.deepcopy(ARTEFACTS),
        "actors": copy.deepcopy(ACTORS),
        "events": copy.deepcopy(EVENTS),
    }
