"""SB2-08 (service lane S) and SB2-09 (registry read lane R) for sub-step 3b, built under SB2-D1, SB2-D2 and SB2-D3 (DEFAULT_ASSUMED).

Lane S is off unless a case opts in (SB2-D1). Lane R is the first option of SB2-D3 and reads only when the caller supplies the E2 door. The offline R12
`run_3b` is called first and its output is the base. From SB2 sections 3, 4 (3b step 7), 5, 6 and 7 and the
reference mock in SB2_examples:

* Lane S sends a string only when the offline pass left it `UNRESOLVED` with `HGVS_NOT_PINNED` (a transcript outside the pinned set). Unversioned,
mismatched, protein-only
  and out-of-domain strings stay local, and so does `HGVS_NO_COORDS_FOR_BUILD`: its answer could not be re-checked, because no pinned genome exists for the
  case build.
* The door is `egress.Egress.send` at E2 (strings only, gate allowed). A refusal gives `HGVS_SERVICE_REFUSED`; no key in the answer,
`HGVS_SERVICE_NO_ANSWER`; a key that
  fails the re-check against the pinned genome, `HGVS_SERVICE_DISAGREES` and the answer is dropped. The item stays `UNRESOLVED` in each case.
* A kept answer is re-checked by the offline analyser on the returned key (a REF that differs from the pinned genome is refused), recorded with lane S, the
validator name
  and version, `HGVS_VIA_SERVICE` and `replay_stored_output`, and stored for replay. The re-check shows consistency with the pinned genome; it does not
  show that the
  service understood the string.
* The abstention text of SB2 section 5 for `HGVS_NOT_PINNED` says nothing was sent off the device. That stops being true once a string was sent, so for a
string that was
  sent the run-level row is replaced by one for the service outcome (own wording: SB2 gives no exact text for the service codes, UNVERIFIED).
* Lane R reads a CAid for a purely public allele only, through the same door, and records the lookup date. Patient-derived alleles are never looked up.
There is no write:
  `RegistryReader` has no method that sends anything but a read, and `register` raises (SB2-D3: writing is refused).
* Replay: with a store and `replay_only=True` no call is made, the registry included (CAids are not stored for replay, so a replayed run reads none); a
miss gives `HGVS_SERVICE_NO_ANSWER`.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from genoarch_annotate.codes import HGVS_NOT_PINNED, RUO_NOTICE, abstention
from genoarch_annotate.hgvs3b import analyse, run_3b

from .decisions import RegistryPolicy, ServicePolicy, stamps
from .egress import Egress, EgressRefused, ReplayStore, Worker
from .events import Emitter

CAID = re.compile(r"^CA[-A-Za-z0-9]{1,40}$")  # UNVERIFIED shape; the SYNTHETIC ids of the mock are CA-SYN-xxxxxx
SERVICE_CODES = ("HGVS_SERVICE_REFUSED", "HGVS_SERVICE_NO_ANSWER", "HGVS_SERVICE_DISAGREES")
SERVICE_MESSAGES: Dict[str, str] = {  # own wording (UNVERIFIED): SB2 section 5 gives exact text only for the four offline codes and the PANEL codes
    "HGVS_SERVICE_NO_ANSWER": "The validation service gave no usable answer for {text}. The string was sent to it, and no allele was recorded for it.",
    "HGVS_SERVICE_DISAGREES": "The validation service answered for {text}, but the answer does not agree with the pinned reference genome, so it was "
    "dropped.",
}
SERVICE_RESOLVES: Dict[str, Dict[str, Any]] = {
    "HGVS_SERVICE_NO_ANSWER": {"action": "give a genomic form of the variant, or add the transcript to the pinned set", "quantity": 1},
    "HGVS_SERVICE_DISAGREES": {"action": "give a genomic form of the variant, or add the transcript to the pinned set", "quantity": 1},
}
_KIND_RANK = {"hgvs_c": 0, "hgvs_g": 1, "hgvs_m": 2, "vcf": 3}


class ServiceRefused(Exception):
    """The service lane cannot run as configured (terms not recorded for the external service, no door, no store). `code` names the rule."""

    def __init__(self, code: str, message: str = "") -> None:
        super().__init__(code + (": " + message if message else ""))
        self.code = code


class RegistryWriteRefused(Exception):
    """Writing to the public registry is refused (SB2-D3). It publishes, and patient alleles never reach it."""


class RegistryReader:
    """Read-only by construction: `get` is the only call that reaches the door, and it sends one key through E2."""

    def __init__(self, egress: Egress, dest: str = "registry") -> None:
        self._egress = egress
        self._dest = dest

    def get(self, key: str) -> Optional[str]:
        """The CAid of one allele key, or None when the registry gives none or an id of an unexpected shape."""
        answer = self._egress.send({"variants": [key]}, self._dest)
        caid = answer.get("caid") if isinstance(answer, Mapping) else None
        return caid if isinstance(caid, str) and CAID.match(caid) else None

    def register(self, *args: Any, **kwargs: Any) -> None:
        raise RegistryWriteRefused("registering an allele publishes it; the platform never writes to the public registry (SB2-D3)")


def _kind_of(text: str) -> str:
    match = re.search(r":([cgm])\.", text)
    return {"c": "hgvs_c", "g": "hgvs_g", "m": "hgvs_m"}.get(match.group(1) if match else "c", "hgvs_c")


def _answer(
    dest: str, text: str, egress: Optional[Egress], store: Optional[ReplayStore], replay_only: bool, run_utc: str
) -> Tuple[Optional[Mapping[str, Any]], str]:
    """(answer, outcome): outcome is `replayed`, `sent`, `refused` or `none` (replay-only miss)."""
    if store is not None:
        stored = store.get(dest, [text])
        if stored is not None:
            return stored, "replayed"
    if replay_only:
        return None, "none"
    if egress is None:
        raise ServiceRefused("SERVICE_NO_DOOR", "the service lane is on but no egress door was given")
    try:
        answer = egress.send({"variants": [text]}, dest)
    except EgressRefused:
        return None, "refused"
    except Exception:  # a worker that fails is a silent worker (SB2 section 7); the string was sent
        return None, "sent_failed"
    if store is not None and isinstance(answer, Mapping):
        store.put(dest, [text], answer, run_utc)
    return answer, "sent"


def run_3b_lanes(
    reference: Any,
    items: Sequence[Mapping[str, Any]],
    *,
    case_id: str,
    build: str,
    run_utc: str,
    service: Optional[ServicePolicy] = None,
    registry: Optional[RegistryPolicy] = None,
    egress: Optional[Egress] = None,
    replay_store: Optional[ReplayStore] = None,
    replay_only: bool = False,
    workers: Optional[Mapping[str, Worker]] = None,
    registry_dest: str = "registry",
    emitter: Optional[Emitter] = None,
) -> Dict[str, Any]:
    """Output3b with the two lanes applied as configured. With both lanes off the output equals R12's `run_3b` plus the labels. `workers` names validator
    and
    version for the `validator` field and the `resources` row (the same objects that the egress door holds)."""
    service, registry = service or ServicePolicy(), registry or RegistryPolicy()
    emit = emitter or Emitter(None, None, "run", "annotate_ext_lanes")
    if service.service == "on" and service.destination == "external_rest" and not service.web_terms_recorded:
        raise ServiceRefused("SERVICE_TERMS_NOT_RECORDED", "the public service's web terms are not recorded as accepted by the owner; the platform never "
            "accepts terms itself")
    base = run_3b(reference, items, case_id=case_id, build=build, run_utc=run_utc)
    sent_refs: List[str] = []  # strings that left the device, in this run or in the run that stored the answer
    replayed_refs: List[str] = []
    resolved: Dict[str, Tuple[str, Mapping[str, Any]]] = {}
    failed: Dict[str, str] = {}
    original = {str(i["ref"]): str(i["text"]) for i in items}
    worker = (workers or {}).get(service.destination)
    if service.service == "on":
        for check in sorted(base["checks"], key=lambda c: c["ref"]):
            if not (check["status"] == "UNRESOLVED" and HGVS_NOT_PINNED in check["codes"]):
                continue
            ref, text = check["ref"], original[check["ref"]]
            answer, outcome = _answer(service.destination, text, egress, replay_store, replay_only, run_utc)
            if outcome in ("sent", "sent_failed", "replayed"):
                sent_refs.append(ref)  # a stored answer came from a call that sent the string, so "nothing was sent" would be false for it too
            if outcome == "replayed":
                replayed_refs.append(ref)
            if outcome == "refused":
                failed[ref] = "HGVS_SERVICE_REFUSED"
                continue
            key = answer.get("key") if isinstance(answer, Mapping) else None
            if not isinstance(key, str) or not key:
                failed[ref] = "HGVS_SERVICE_NO_ANSWER"
                continue
            back, _ = analyse(reference, key, ref, check["origin"], build, run_utc)
            if not back["status"].startswith("VALID"):
                failed[ref] = "HGVS_SERVICE_DISAGREES"
                continue
            resolved[ref] = (key, answer)
    # no door, no read; a replay-only run makes no call at all (CAids are not stored for replay)
    registry_active = registry.registry_read == "public_only" and egress is not None and not replay_only
    door = "supplied" if egress is not None else "not supplied"
    if service.service != "on" and not registry_active:
        out = dict(base)
        out["lanes"] = {"service": "off", "registry_read": registry.registry_read, "egress_door": door}
        out["default_assumed"] = stamps(service, registry)
        return out
    new_items = [dict(i, text=resolved[str(i["ref"])][0]) if str(i["ref"]) in resolved else dict(i) for i in items]
    out = run_3b(reference, new_items, case_id=case_id, build=build, run_utc=run_utc)
    validator = {"name": getattr(worker, "name", service.destination), "version": getattr(worker, "version", "UNVERIFIED"), "run_utc": run_utc}
    for check in out["checks"]:
        ref = check["ref"]
        if ref in resolved:
            check["input"] = original[ref]
            check["lane"] = "S"
            check["codes"] = ["HGVS_VIA_SERVICE"] + list(check["codes"])
            check["replay"] = "replay_stored_output"
            check["validator"] = dict(validator)
        elif ref in failed:
            check["codes"] = list(check["codes"]) + [failed[ref]]
    for allele in out["alleles"]:  # the string that was sent becomes a form of the allele it resolved to
        for ref in allele["refs"]:
            if ref in resolved:
                form = {"text": original[ref], "kind": _kind_of(original[ref]), "as_written": True}
                if form not in allele["forms"]:
                    allele["forms"].append(form)
        allele["forms"].sort(key=lambda f: (_KIND_RANK[f["kind"]], bool(f.get("as_written")), f["text"]))
    # run-level rows: a string that was sent can no longer carry the text "nothing was sent off your device"
    rows = []
    for row in out["abstentions"]:
        if row["code"] == HGVS_NOT_PINNED:
            kept = [r for r in row["refs"] if not (r in failed and r in sent_refs)]
            if not kept:
                continue
            row = dict(row, refs=kept)
        rows.append(row)
    for ref in sorted(failed):
        code = failed[ref]
        if code in SERVICE_MESSAGES and ref in sent_refs:
            rows.append(abstention(code, SERVICE_MESSAGES, [SERVICE_RESOLVES[code]], extra={"refs": [ref]}, text=original[ref]))
    rows.sort(key=lambda r: (r["refs"], r["code"]))
    out["abstentions"] = rows
    if service.service == "on" and worker is not None:
        out["resources"].append(
            {"name": validator["name"], "version": validator["version"], "released": "UNVERIFIED", "endpoint": service.destination, "retrieved_utc": run_utc}
        )
    if registry_active:
        reader = RegistryReader(egress, registry_dest)  # type: ignore[arg-type]
        for allele in out["alleles"]:
            if allele["origin"] != "public":
                continue  # patient-derived alleles are never looked up (SF5 D-SF5-6 option a)
            try:
                caid = reader.get(allele["key"])
            except EgressRefused:
                caid = None
            if caid:
                allele["caid"] = {"id": caid, "looked_up": run_utc[:10]}
        out["resources"].append(
            {"name": "ClinGen Allele Registry (reads "
                "only)", "version": "UNVERIFIED", "released": "UNVERIFIED", "endpoint": "reg.genome.network", "retrieved_utc": run_utc}
        )
    # counts and verdict follow the final checks
    checks = out["checks"]
    keyed = sum(1 for c in checks if c["status"] in ("VALID", "VALID_NORMALIZED", "VALID_ASSUMED"))
    unresolved_after_lane = any(c["status"] == "UNRESOLVED" and c["ref"] in failed for c in checks)
    counts = dict(out["counts"])
    counts.update(
        keyed=keyed,
        alleles=len(out["alleles"]),
        abstained_items=sum(len(r["refs"]) for r in out["abstentions"]),
        by_status={s: sum(1 for c in checks if c["status"] == s) for s in counts["by_status"]},
    )
    out["counts"] = counts
    out["verdict"] = "complete" if not out["abstentions"] and not unresolved_after_lane else ("partial" if keyed else "abstained")
    out["lanes"] = {"service": service.service, "registry_read": registry.registry_read, "egress_door": door}
    out["lane_counts"] = {
        "service_sent": len(sent_refs) - len(replayed_refs),
        "service_replayed": len(replayed_refs),
        "service_resolved": len(resolved),
        "service_failed": {code: sum(1 for v in failed.values() if v == code) for code in SERVICE_CODES},
        "egress_calls": len(egress.calls) if egress is not None else 0,
    }
    out["default_assumed"] = stamps(service, registry)
    out["notice"] = RUO_NOTICE
    emit.emit("report_emitted", activity="3b.lanes", detail={"sent": len(sent_refs), "resolved": len(resolved)})
    return out
