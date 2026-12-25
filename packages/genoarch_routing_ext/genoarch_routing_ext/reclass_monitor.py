"""SB7-17: the local reclassification monitor against ClinVar pins (SB7 section 4 8h, section 6, section 12; backlog row 17; OWNER D7). Built under
DEFAULT_ASSUMED SB7-D7.

For the variants a person signed off (the real S17 `SignOff`, through `signed_from_s17`) or that an earlier report listed (an S19 shim), the monitor
compares the
label each pinned ClinVar release holds for the variant, release after release, and writes trigger events for `genoarch_routing.run_triggers`. It
runs on the device:
no request is made, no variant string or case id leaves, and the sealed output holds opaque variant references and counts, never the labels or the
variant strings
(those stay in `events`, which are local working data).

Per variant it also says whether the latest label differs from the signed class and whether the label flip-flopped (changed and came back), because
SB7 section 12
lists a flip-flopping classification as a risk. Label text is normalised to lower case with underscores to compare it with the signed class; that
rule, and ClinVar's
own label wording, were not read here (UNVERIFIED). The monitor only compares text: it classifies nothing and a changed label is a prompt for a
person to look again.

D7 default: R2, built first. Pulling the monitor into R1 as local-only is valid only if the release watcher (S08-07) is in the R1 slice; the setting
`R1_local_only`
without that fact gives a SKIPPED output.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping, Sequence

from genoarch_interop import KEY_PATTERN
from genoarch_report.model import SignOff
from genoarch_routing.common import RoutingError
from genoarch_routing.contract import PinRecord
from genoarch_routing.deposit import check_hgvsg
from genoarch_routing.triggers import detect_reclassifications

from .common_ext import ext_output, opaque_id
from .settings import DEFAULT_RECLASS, ReclassPolicy
from .shims import S19ReportedVariants

_KEY = re.compile(KEY_PATTERN) if isinstance(KEY_PATTERN, str) else KEY_PATTERN


def normalise_label(text: str) -> str:
    """Lower case, runs of other characters become one underscore: `Likely pathogenic` and `likely_pathogenic`
    compare equal (UNVERIFIED reading of the labels)."""
    return re.sub(r"[^a-z0-9]+", "_", str(text).lower()).strip("_")


def variant_id_ok(text: Any) -> bool:
    """A variant identifier the monitor accepts: the A10 genomic HGVS pattern, a keyed `NC_` string, or the shipped chrom-pos-ref-alt key (IFC04 TH01)."""
    return isinstance(text, str) and (check_hgvsg(text)["ok"] or bool(_KEY.match(text)))


def signed_from_s17(signoffs: Sequence[SignOff]) -> Dict[str, str]:
    """`{variant id: signed class}` from the active, human-session S17 sign-offs about a variant; the class string
    is copied unchanged. The latest decision wins."""
    live = [s for s in signoffs if s.status == "active" and s.actor_type == "human_session" and s.subject.kind == "variant"]
    return {s.subject.id: s.acmg_class for s in sorted(live, key=lambda s: (s.decided_at, s.signoff_id))}


def _ref(variant: str) -> str:
    return opaque_id("vr_", {"variant": variant}, 12)


def monitor(
    signed: S19ReportedVariants,
    releases: Sequence[Mapping[str, Any]],
    *,
    case_id: str,
    observed_on: str,
    policy: ReclassPolicy = DEFAULT_RECLASS,
    release_watcher_in_slice: bool = False,
) -> Dict[str, Any]:
    """Compare the signed variants across successive ClinVar pins. Returns `{"output": sealed output, "events": [trigger events]}`.

    `releases`: `{"pin": <S08 pin record>, "table": {variant id: label}}`, any order; they are sorted by release date then pin id. A pin that is not
    ClinVar is refused.
    Fewer than two releases give SKIPPED (nothing to compare). The events are one per variant per successive pair whose label changed.
    """
    notes = [policy.note("SB7-17")]
    if policy.release_slice == "R1_local_only" and not release_watcher_in_slice:
        skipped = "pulling SB7-17 into R1 is valid only if the release watcher (S08-07) is in the R1 slice"
        return {"output": ext_output("SKIPPED", notes, monitor=None, skipped_reason=skipped, outbound_calls=0), "events": []}
    bad = [v for v in signed if not variant_id_ok(v)]
    if bad:
        raise RoutingError("a signed variant is neither an A10 genomic HGVS string nor a chrom-pos-ref-alt key (" + str(len(bad)) + " found)")
    ordered = sorted(releases, key=lambda r: (str(r["pin"]["published_at"]), int(r["pin"]["pin_id"])))
    pins = [PinRecord.model_validate(dict(r["pin"])) for r in ordered]
    if any(p.resource != "clinvar" for p in pins):
        raise RoutingError("a release is not a ClinVar pin")
    if len(ordered) < 2:
        return {"output": ext_output("SKIPPED", notes, monitor=None, skipped_reason="two ClinVar pins are needed to compare", outbound_calls=0), "events": []}
    events: List[Dict[str, Any]] = []
    for before, after, pin_a, pin_b in zip(ordered, ordered[1:], pins, pins[1:]):
        events.extend(
            detect_reclassifications(
                dict(signed), before["table"], after["table"], case_id=case_id, observed_on=observed_on, from_pin=pin_a.pin_id, to_pin=pin_b.pin_id
            )
        )
    findings = []
    for variant in sorted(signed):
        labels = [normalise_label(r["table"][variant]) for r in ordered if variant in r["table"]]
        changed = [i for i in range(1, len(labels)) if labels[i] != labels[i - 1]]
        flip = any(labels[i] in labels[: i - 1] for i in changed if i >= 2)  # a label that returns to an earlier one after another label
        findings.append(
            {
                "variant_ref": _ref(variant),
                "pins_seen": len(labels),
                "changes": len(changed),
                "differs_from_signoff": bool(labels) and labels[-1] != normalise_label(signed[variant]),
                "absent_in_latest": variant not in ordered[-1]["table"],  # then the label compared is from an earlier release
                "flip_flop": flip,
            }
        )
    monitor_out = {
        "release_slice": policy.release_slice,
        "pins": [p.pin_id for p in pins],
        "variants": len(signed),
        "events": len(events),
        "findings": findings,
        "device_local": True,
        "note": "A changed label is a prompt for a person to look again. Nothing was re-run.",
    }
    return {"output": ext_output("ANSWERED", notes, monitor=monitor_out, outbound_calls=0), "events": events}
