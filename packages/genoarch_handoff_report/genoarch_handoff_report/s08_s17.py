"""S08 to S17 hand-off: the S08 output as a report envelope (IFC02 adapters AD05, AD08, AD13, AD25; themes TH11, TH12, TH13, TH14, TH15; rows IF02-013,
IF02-056, IF02-057, IF02-058, IF02-059, IF02-061, IF02-065).

S08 copies the cascade status from S05; here it is compared with the one the S05 gate gives and a disagreement stops the hand-off. The S08 status word becomes a
stage status through the interop table, the S08 abstention must convert through the per-code table, a DENIED output becomes an envelope with a denial and
no hash
(rule RN-04), and S08's own digest travels inside the payload as `stage_output_hash` while the envelope carries the report's hash.
"""

from __future__ import annotations

from typing import Any, Optional, Sequence

from genoarch_interop import normalise_status
from genoarch_routing.contract import S08Output

from .abstentions import convert_abstention, fix_denied
from .envelope import make_envelope
from .hashes import check_hex
from .picks import DEFAULT_PICKS, Picks, default_assumed
from .pins import s08_pin_to_pinref
from .status import require_cascade_agreement


@default_assumed("TH11", "TH12", "TH13", "TH14", "TH15")
def s08_envelope(
    output: S08Output,
    s05_gate: Any,
    *,
    pins: Optional[Sequence[int]] = None,
    prov_events: Sequence[Any] = (),
    picks: Picks = DEFAULT_PICKS,
) -> dict[str, Any]:
    """The report envelope of an S08 output. DEFAULT_ASSUMED TH11, TH12, TH13, TH14, TH15.

    The cascade status must agree with the S05 gate (`HR-CASCADE-DISAGREE`). `pins` default to the integer ids of the S08 pin records (converted to
    `PinRef` first, so
    a pin with a date quality that `PinRef` cannot hold is refused by the shipped conversion). An S08 abstention is checked against the per-code table and
    kept in the
    shape S08 wrote it.
    """
    cascade = require_cascade_agreement(s05_gate, output)
    state = normalise_status(output.status)
    body: dict[str, Any] = {"status": output.status, "cascade_status": cascade, "abstention": None, "exports": dict(output.exports)}
    if output.abstention is not None:
        record = output.abstention.model_dump(mode="json", exclude_none=True)
        if output.status != "DENIED":
            convert_abstention(record, "S08", picks)
        body["abstention"] = record
    if output.status == "DENIED":
        denied = fix_denied({"status": "DENIED", "abstention": body["abstention"], "output_hash": output.output_hash, "cascade_status": cascade})
        return make_envelope("S08", "DENIED", {"status": "DENIED", "denial": denied["denial"]}, pins=pins or [], prov_events=prov_events)
    check_hex(output.output_hash)
    body["stage_output_hash"] = output.output_hash
    body["notice"] = output.notice
    ids = [s08_pin_to_pinref(pin).pin_id for pin in output.pins] if pins is None else list(pins)
    abstentions = [body["abstention"]] if body["abstention"] is not None else []
    return make_envelope("S08", state.status.value, body, abstentions=abstentions, pins=ids, prov_events=prov_events)


__all__ = ["s08_envelope"]
