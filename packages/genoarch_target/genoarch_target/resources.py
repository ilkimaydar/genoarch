"""Resources, licence classes and egress (backlog B7, SB9-03): the `resources[]` shape, the class gate, the taint check and the gene-only egress guard.

Licence classes are A10's (S09 section 3): A public domain, B attribution, C share-alike, D restricted or unverified. The platform register
(`genoarch_resources.LicenceClass`) is mapped onto them by `class_of`. Rules: class C never reaches the verdict, a feature or the risk ledger (AT6,
taint check);
class D values may be used inside one request but are never persisted (SB9 X2, owner decision OD-002 (a)); only gene and disease ids leave the platform and
calls are spaced at least 0.5 s apart (SB9 X8). The package opens no connection: `check_egress` reads a log that a caller (a replay client in the tests) wrote.
"""

from __future__ import annotations

from typing import Any, Iterable, Mapping, Sequence

from genoarch_resources import LicenceClass

from .vocab import EGRESS_HOSTS, EGRESS_MIN_SPACING_S, EGRESS_VARIABLES, LICENCE_CLASSES, RESOURCE_FIELDS


def class_of(licence: LicenceClass) -> str:
    """A10 class letter of a register licence class, taken from `LicenceClass.platform_class` (A public domain, B attribution, C share-alike, D restricted).
    The register also has `U` for an unresolved licence; S09 section 3 has four classes and calls D "restricted or unverified", so `U` is folded into `D`."""
    letter = licence.platform_class
    return "D" if letter == "U" else letter


def resource(name: str, version: str | None, released: str | None, endpoint: str, retrieved_utc: str, licence_class: str) -> dict[str, Any]:
    """One `resources[]` item with exactly the six S09 fields (SB9 X1)."""
    if licence_class not in LICENCE_CLASSES:
        raise ValueError("licence_class is one of A, B, C, D")
    return {"name": name, "version": version, "released": released, "endpoint": endpoint, "retrieved_utc": retrieved_utc, "licence_class": licence_class}


def persistable(res: Mapping[str, Any]) -> bool:
    """Only class A and B sources may be stored; class C and D sources, and values derived from them, are request-scoped (SB9 X2, OD-002 (a) default)."""
    return res["licence_class"] in ("A", "B")


def store_manifest(resources: Sequence[Mapping[str, Any]], derived: Iterable[tuple[str, str]] = ()) -> list[dict[str, Any]]:
    """What may be persisted: one object per resource, and one per derived value `(name, source resource name)` that inherits its source's class."""
    by_name = {r["name"]: r for r in resources}
    objects = [{"name": r["name"], "source": r["name"], "licence_class": r["licence_class"], "persisted": persistable(r)} for r in resources]
    for name, source in derived:
        src = by_name[source]
        objects.append({"name": name, "source": source, "licence_class": src["licence_class"], "persisted": persistable(src), "derived": True})
    return objects


def taint_findings(output: Mapping[str, Any]) -> list[str]:
    """AT6: places where a class C source reached the verdict. The verdict is `decision`, `direction`, `mechanism`, `modalities` and `risk_ledger`;
    a drug-precedent row (class C) used, or a class C resource named in the evidence pins or the ledger, is a finding."""
    found: list[str] = []
    for ev in output["mechanism"]["evidence"]:
        if ev["level"] == "drug_precedent" and ev["used"]:
            found.append("a class C evidence row is used in the mechanism")
    class_c = {r["name"] for r in output["resources"] if r["licence_class"] == "C"}
    text = repr((output["decision"], output["direction"], output["mechanism"], output["modalities"], output["risk_ledger"]))
    found.extend(f"class C resource named in the verdict: {name}" for name in class_c if name in text)
    for neg in output["negative_evidence"]:
        if (
            neg["claim"] in ("no_chemical_probe", "no_clinical_precedent")
            and neg["status"] not in ("NOT_ASSESSED_LICENCE",)
            and not output.get("share_alike_panel")
        ):
            found.append(f"class C claim {neg['claim']} was assessed with the share-alike panel off")
    return found


def check_egress(log: Sequence[Mapping[str, Any]]) -> list[str]:
    """Problems in an egress log (one dict per request: `t` seconds, `host`, `op`, `vars`): a host off the allow-list, a variable that is not a gene
    or disease id
    or the page size, a controlled-access source name, or spacing below 0.5 s. An empty list is a clean log (SB9 X6, X8)."""
    problems: list[str] = []
    last: float | None = None
    for i, entry in enumerate(log):
        if entry.get("host") not in EGRESS_HOSTS:
            problems.append(f"request {i}: host not on the allow-list")
        extra = set(entry.get("vars", {})) - set(EGRESS_VARIABLES)
        if extra:
            problems.append(f"request {i}: variables other than gene and disease ids: {sorted(extra)}")
        if any(token in str(entry).lower() for token in ("dbgap", "ega", "uk biobank", "controlled access", "all of us")):
            problems.append(f"request {i}: names a controlled-access source")
        t = float(entry.get("t", 0.0))
        if last is not None and t - last < EGRESS_MIN_SPACING_S - 1e-9:
            problems.append(f"request {i}: spaced {t - last:.2f} s after the previous one (minimum {EGRESS_MIN_SPACING_S} s)")
        last = t
    return problems


__all__ = ["class_of", "resource", "persistable", "store_manifest", "taint_findings", "check_egress", "RESOURCE_FIELDS"]
