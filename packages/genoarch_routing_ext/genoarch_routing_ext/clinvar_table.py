"""SB7-03: the ClinVar-table writer from a pinned template, with the person checklist (SB7 section 4 8d, backlog row 03, flag LICENCE). Built under
DEFAULT_ASSUMED.

The archive's real template was NOT read here (SB7-01 is a person's task and the terms are an open LICENCE reading, UNVERIFIED). The writer therefore takes the
template as an input record, the way the template register (name, `retrieved_on`, hash) would hold it, and checks three things before it writes: every column
maps from a named, allowed source (a field is written only if the pinned template maps it, SB7 section 4 8d); the recorded hash equals the hash of the columns;
and the terms are marked as read by a person or as UNVERIFIED. The columns of the example template are placeholders and say so.

The class column holds the string of an active human sign-off, copied byte for byte (SB7-D3 default). Under the alternative setting the class column is dropped
and the loss manifest says so. The gates of `deposit_gates` run first; nothing is submitted.
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional

from genoarch_routing.common import RoutingError, seal
from genoarch_routing.provenance import refusal_event
from genoarch_schema import sha256_hex

from .deposit_gates import gated_deposit
from .settings import DEFAULT_CLASS_SOURCE, DEFAULT_SCOPE, DEFAULT_TARGETS, ClassSourcePolicy, ScopePolicy, TargetPolicy

ALLOWED_SOURCES = (
    "row_number",
    "item.gene_symbol",
    "item.variant",
    "item.condition.mondo",
    "item.allele_origin",
    "signoff.acmg_class",
)  # the sources the writer reads
CLASS_SOURCE = "signoff.acmg_class"
PIN_KEYS = ("pin_id", "resource", "version_label", "published_at", "date_quality")
TEMPLATE_KEYS = {"name", "header_comment", "columns", "pin", "retrieved_on", "hash", "terms_recorded_by_person", "synthetic_notice"}


def template_hash(template: Mapping[str, Any]) -> str:
    """`sha256:` plus the hash of the template's name, header comment and columns (the pin and the register fields are not part of it)."""
    return "sha256:" + sha256_hex({"name": template["name"], "header_comment": template["header_comment"], "columns": template["columns"]})


def load_template(spec: Mapping[str, Any]) -> Dict[str, Any]:
    """Validate a template record from the register and return it. Refuses an unknown key, a source outside the allow-list, a repeated or unsafe column name,
    a pin without the five pin fields, and a hash that does not match the columns. The message names the rule, never the value."""
    if set(spec) - TEMPLATE_KEYS or not {"name", "header_comment", "columns", "pin", "retrieved_on", "hash"} <= set(spec):
        raise RoutingError("the template record has missing or unknown keys")
    names = [column.get("name") for column in spec["columns"]]
    if not names or len(set(names)) != len(names) or any((not isinstance(n, str)) or not n or "\t" in n or "\n" in n for n in names):
        raise RoutingError("template column names are missing, repeated or hold a tab or line break")
    if any(column.get("source") not in ALLOWED_SOURCES for column in spec["columns"]):
        raise RoutingError("a template column maps from a source outside the allow-list")
    if set(spec["pin"]) != set(PIN_KEYS):
        raise RoutingError("the template pin does not hold exactly the five pin fields")
    if template_hash(spec) != spec["hash"]:
        raise RoutingError("the template hash does not match its columns")
    return {**{k: v for k, v in spec.items() if k != "synthetic_notice"}, "terms_recorded_by_person": bool(spec.get("terms_recorded_by_person", False))}


def apply_class_source(template: Mapping[str, Any], policy: ClassSourcePolicy) -> Dict[str, Any]:
    """The template with the class column removed under `variant_list_without_class`; unchanged under `copy_signoff`."""
    if policy.source == "copy_signoff":
        return dict(template)
    return {**dict(template), "columns": [c for c in template["columns"] if c["source"] != CLASS_SOURCE]}


def person_checklist(template: Mapping[str, Any]) -> List[Dict[str, str]]:
    """The extra steps a person does for this template, after the four that `genoarch_routing` lists. Every step is a person's; none is done here."""
    pin = template["pin"]
    steps = [
        "Compare each column with the archive's current template (template pin " + str(pin["pin_id"]) + ", retrieved on " + str(template["retrieved_on"]) + ")",
        "Check the class strings against your own sign-offs before you upload",
    ]
    if not template["terms_recorded_by_person"]:
        steps.insert(0, "Read the archive terms and record the outcome in the template register (not yet recorded)")
    return [{"step": step, "owner": "person", "state": "needs_person"} for step in steps]


def write_clinvar_table(
    inp: Mapping[str, Any],
    template_spec: Mapping[str, Any],
    *,
    on: Any,
    at: str,
    attestation: Any,
    signoffs: Any,
    gov_record: Mapping[str, Any],
    now: Any,
    gov_projection: Optional[Mapping[str, Any]] = None,
    class_source: ClassSourcePolicy = DEFAULT_CLASS_SOURCE,
    targets: TargetPolicy = DEFAULT_TARGETS,
    scope: ScopePolicy = DEFAULT_SCOPE,
    attestation_rows: Any = (),
) -> Dict[str, Any]:
    """Validate the template, apply the class-source setting, run the gates and build the draft. Returns `{"output", "files", "refusal_event"}`.

    The sealed output adds `template` (pin id, whether the hash was verified, `terms`: `UNVERIFIED` or `recorded_by_person`), the person checklist
    for this template
    and the SB7-D3 label next to the SB7-D1 and SB7-D2 labels of the gates. `files` is empty on a refusal.
    """
    template = apply_class_source(load_template(template_spec), class_source)
    built = gated_deposit(
        inp,
        on=on,
        at=at,
        attestation=attestation,
        signoffs=signoffs,
        gov_record=gov_record,
        now=now,
        gov_projection=gov_projection,
        template=template,
        targets=targets,
        scope=scope,
        attestation_rows=attestation_rows,
    )
    output = dict(built["output"])
    terms = "recorded_by_person" if template["terms_recorded_by_person"] else "UNVERIFIED"
    output["default_assumed"] = list(output["default_assumed"]) + [class_source.note("SB7-03")]
    output["template"] = {"pin_id": template["pin"]["pin_id"], "hash_verified": True, "terms": terms, "retrieved_on": template["retrieved_on"]}
    package = output.get("package")
    if package is not None:
        package = dict(package)
        package["checklist"] = list(package["checklist"]) + person_checklist(template)
        if class_source.source != "copy_signoff":
            package["loss_manifest"] = list(package["loss_manifest"]) + ["classification (SB7-D3: variant list without class)"]
        output["package"] = package
    sealed = seal(output)  # re-sealed after the added fields, so the refusal event is rebuilt from the final hash
    return {"output": sealed, "files": built["files"], "refusal_event": refusal_event(sealed, run_id=str(inp.get("run_id", "")), at=at)}
