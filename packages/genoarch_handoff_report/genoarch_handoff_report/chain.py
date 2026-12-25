"""The worked chain: stage outputs of S05, S06, S07 and S08 to one report input, then the report (research use only; every input is synthetic).

`build_report_input` composes the adapters of this package with the shipped models: S05 and S08 come from the models of `genoarch_reconcile` and
`genoarch_routing`, the S07
output from `genoarch_omics`, the S06 verdicts from `genoarch_mechanism`; the stages S01 to S04 are carried as the report-shaped records the report package
ships for its own
example (INTEGRATION SHIMS: no stage package for them is composed here). Nothing is read from a clock or a network; the as-of date and the assembly time
are arguments.
"""

from __future__ import annotations

from typing import Any, Mapping, Optional, Sequence

from genoarch_reconcile.models_s05 import S05Output
from genoarch_report import sha_obj
from genoarch_routing.contract import S08Output

from .envelope import make_envelope
from .picks import DEFAULT_PICKS, Picks, default_assumed
from .pins import pinref_to_report_pin, to_pinref
from .s05_s17 import s05_envelope
from .s07_s17 import s07_envelope
from .s08_s17 import s08_envelope
from .status import s06_stage_word

SHIM_STAGES = ("S01", "S02", "S03", "S04")  # carried as given; no stage package is composed for them in this package


def s06_envelope(
    verdicts: Sequence[Mapping[str, Any]], *, pins: Sequence[int] = (), prov_events: Sequence[Any] = (), picks: Picks = DEFAULT_PICKS
) -> dict[str, Any]:
    """The report envelope of S06 from its per-gene verdicts. The stage word comes from the verdicts (S06 emits none): all unassessable gives ABSTAINED,
    some gives SUCCEEDED."""
    word = s06_stage_word(verdicts, picks)
    status = "ABSTAINED" if word == "abstained" else "SUCCEEDED"
    return make_envelope("S06", status, {"verdicts": [dict(v) for v in verdicts]}, pins=pins, prov_events=prov_events)


@default_assumed("TH01", "TH04", "TH10", "TH11", "TH12", "TH15", "TH20")
def build_report_input(
    *,
    case_id: str,
    run_id: str,
    knowledge_asof: str,
    assembled_at: str,
    s05: S05Output,
    s06_verdicts: Sequence[Mapping[str, Any]],
    s07: Any,
    links: Mapping[str, int],
    s08: S08Output,
    shim_envelopes: Mapping[str, Mapping[str, Any]],
    pin_register: Mapping[str, Mapping[str, str]],
    pin_rows: Sequence[Mapping[str, Any]],
    pin_lookup: Mapping[str, int],
    stage_pins: Mapping[str, Sequence[int]],
    stage_prov: Mapping[str, Sequence[Any]],
    signoffs: Sequence[Any] = (),
    coverage: Optional[Mapping[str, Any]] = None,
    picks: Picks = DEFAULT_PICKS,
) -> dict[str, Any]:
    """The report input (`S17Input` as a dictionary) from the stage outputs. DEFAULT_ASSUMED TH01, TH04, TH10, TH11, TH12, TH15, TH20.

    `pin_rows` are pin dictionaries (any of the pin spellings); each becomes a `PinRef` and then a report pin through `pin_register`. `s07` is the omics
    output and `links` the rank link
    from `rank_link` (candidate id to S05 rank). `shim_envelopes` holds the S01 to S04 records. The result is returned as given by the adapters; the report
    validates it.
    """
    pins = [pinref_to_report_pin(to_pinref(row), pin_register, picks).model_dump(mode="json") for row in pin_rows]
    envelopes = [dict(shim_envelopes[stage]) for stage in SHIM_STAGES]
    envelopes.append(s05_envelope(s05, pins=stage_pins.get("S05", ()), prov_events=stage_prov.get("S05"), picks=picks))
    envelopes.append(s06_envelope(s06_verdicts, pins=stage_pins.get("S06", ()), prov_events=stage_prov.get("S06", ()), picks=picks))
    envelopes.append(s07_envelope(s07, links, pin_lookup, prov_events=stage_prov.get("S07", ()), picks=picks))
    envelopes.append(s08_envelope(s08, s05.gate, pins=stage_pins.get("S08"), prov_events=stage_prov.get("S08", ()), picks=picks))
    return {
        "case_id": case_id,
        "run_id": run_id,
        "profile": "phase_a",
        "knowledge_asof": knowledge_asof,
        "assembled_at": assembled_at,
        "config": {"allow_causative": False, "require_second_reviewer": False, "secondary_findings": "not_sought"},
        "pins": pins,
        "envelopes": envelopes,
        "coverage": dict(coverage) if coverage is not None else {"source": None, "rows": []},
        "hgvs_checks": [],
        "signoffs": [s.model_dump(mode="json") if hasattr(s, "model_dump") else dict(s) for s in signoffs],
    }


def input_digest(report_input: Mapping[str, Any]) -> str:
    """The `sha256:` hash of a report input, by the report's own function (used to show that a rebuilt input is byte-equal)."""
    return sha_obj(dict(report_input))


__all__ = ["SHIM_STAGES", "build_report_input", "input_digest", "s06_envelope"]
