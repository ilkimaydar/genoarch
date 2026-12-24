"""The structured-field policy (SF3 task F3-06): what happens to each field of a CaseSpec, a Phenopacket v2 document or a variant list.

`fields` is an object with up to three keys: `phenopacket` (Phenopacket v2, camelCase JSON), `casespec` (the genoarch CaseSpec) and `variants` (a list
of `{gene, hgvs, zygosity}`). Everything else is dropped (the L0 allow-list). Every row names a JSON Pointer into `fields`; the specification's
examples write Phenopacket paths relative to the phenopacket, which cannot say which key a path belongs to, so the pointers here start with the key.

`plan_fields` only decides: it returns rows (path, action, rule), the phenotype view the scorer reads and counts. It never invents an id, so `assess`
stays deterministic. `apply_fields` produces the cleaned copy and takes the random id source as an argument. Rows appear in a fixed order, not in
the order of the input's keys.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from .keys import new_case_id
from .temporal import band_text

L0_RULE = "L0 allow-list (section 4.3)"
ROW_RULE = "section 4.1, Phenopacket v2 row"
HPO_ID = re.compile(r"^HP:[0-9]{7}$")
DURATION = re.compile(r"^P(?:([0-9]+)Y)?(?:([0-9]+)M)?(?:([0-9]+)W)?(?:([0-9]+)D)?$")
HGVS_TEXT = re.compile(
    r"(?<![A-Za-z0-9_])(?:(?:NM|NC|NP|NG|NR|XM|XR)_[0-9]+(?:\.[0-9]+)?:[cgmnpr]\.[^\s,;)]+|(?:ENST|ENSP|ENSG)[0-9]{6,}(?:\.[0-9]+)?:[cgmnpr]\.[^\s,;)]+"
    r"|[cgmnpr]\.[0-9_*+-]+(?:[ACGT]+>[ACGT]+|del|dup|ins|delins)[A-Za-z0-9]*)",
)
PAYLOAD_FLAGS: dict[str, dict[str, bool]] = {
    "text": {"terms": False, "gene": False, "variants": False, "sex": False, "age": False},
    "hpo": {"terms": True, "gene": False, "variants": False, "sex": True, "age": True},
    "hpo+gene": {"terms": True, "gene": True, "variants": False, "sex": True, "age": True},
    "variants": {"terms": False, "gene": False, "variants": True, "sex": False, "age": False},
    "export": {"terms": True, "gene": True, "variants": False, "sex": True, "age": True},
}
PAYLOAD_NOTE = {
    "text": "payload text carries the redacted text only (section 4.6)",
    "hpo": "payload hpo carries HPO terms, not genes or variants (section 4.6)",
    "hpo+gene": "payload hpo+gene carries the gene symbol only (section 4.6)",
    "variants": "payload variants carries variant strings only (section 4.6)",
    "export": "payload export carries the scored view and gene symbols, not variant strings (section 4.6)",
}
PHENOPACKET_DROPPED = ("files", "biosamples", "measurements", "diseases", "medicalActions")
PHENOPACKET_KEYS = ("id", "subject", "phenotypicFeatures", "interpretations", "metaData", *PHENOPACKET_DROPPED)
SUBJECT_KEYS = ("id", "alternateIds", "dateOfBirth", "timeAtLastEncounter", "sex", "karyotypicSex", "taxonomy", "vitalStatus")
METADATA_KEYS = ("created", "createdBy", "submittedBy", "resources", "updates", "phenopacketSchemaVersion", "externalReferences")
CASESPEC_KEYS = (
    "schema_version", "case_id", "created_year", "knowledge_asof", "f1_case_ref", "phenotype_terms", "onset_hpo", "modifier_hpo", "sex", "assembly",
    "inheritance_models", "variants", "pedigree", "prior_tests_status", "prior_tests", "requested_stages", "engine_mode", "universe",
)
# fields whose presence in a record means identifiers are present (used by the class-contradiction check)
IDENTIFIER_PATHS = (
    ("phenopacket", "subject", "alternateIds"), ("phenopacket", "subject", "dateOfBirth"), ("phenopacket", "metaData", "createdBy"),
    ("phenopacket", "metaData", "submittedBy"), ("phenopacket", "metaData", "externalReferences"), ("phenopacket", "files"), ("phenopacket", "biosamples"),
)


@dataclass(frozen=True)
class Row:
    path: str
    action: str
    rule: str


@dataclass(frozen=True)
class FieldView:
    """What the released fields would say about the case: present HPO terms, gene symbols, sex, and whether any variant string is present."""

    terms: tuple[str, ...] = ()
    genes: tuple[str, ...] = ()
    sex: Optional[str] = None
    variant_strings: int = 0
    age_released: bool = False


@dataclass(frozen=True)
class FieldPlan:
    rows: tuple[Row, ...]
    view: FieldView
    identifier_fields: int
    genomic: bool
    notices: tuple[str, ...] = field(default_factory=tuple)


def _present(container: Any, *keys: str) -> bool:
    node = container
    for key in keys:
        if not isinstance(node, dict) or key not in node:
            return False
        node = node[key]
    return node not in (None, "", [], {})


def _walk_symbols(node: Any, out: list[str]) -> None:
    """Gene symbols under any `geneContext` or `gene` object of a Phenopacket interpretation."""
    if isinstance(node, dict):
        for key, value in node.items():
            if key in ("geneContext", "gene") and isinstance(value, dict) and isinstance(value.get("symbol"), str):
                out.append(value["symbol"])
            _walk_symbols(value, out)
    elif isinstance(node, list):
        for item in node:
            _walk_symbols(item, out)


def _walk_hgvs(node: Any) -> int:
    """Count of variant expression strings in a Phenopacket interpretation (`expressions[].value`)."""
    count = 0
    if isinstance(node, dict):
        expressions = node.get("expressions")
        if isinstance(expressions, list):
            count += sum(1 for e in expressions if isinstance(e, dict) and isinstance(e.get("value"), str) and e["value"])
        count += sum(_walk_hgvs(v) for v in node.values())
    elif isinstance(node, list):
        count += sum(_walk_hgvs(v) for v in node)
    return count


def _duration_years(text: str) -> Optional[float]:
    match = DURATION.match(text)
    if not match or not any(match.groups()):
        return None
    y, m, w, d = (int(g) if g else 0 for g in match.groups())
    return y + m / 12 + w / 52 + d / 365


def _age_range(element: Any) -> Optional[tuple[int, int]]:
    """(low, high) years of the band that contains the age in a Phenopacket TimeElement, or None when it cannot be read."""
    if not isinstance(element, dict):
        return None
    age = element.get("age")
    if isinstance(age, dict) and isinstance(age.get("iso8601duration"), str):
        years = _duration_years(age["iso8601duration"])
        if years is not None:
            return _band_bounds(int(years))
    rng = element.get("ageRange")
    if isinstance(rng, dict):
        ends = []
        for end in ("start", "end"):
            node = rng.get(end)
            years = _duration_years(node["iso8601duration"]) if isinstance(node, dict) and isinstance(node.get("iso8601duration"), str) else None
            if years is None:
                return None
            ends.append(int(years))
        return _band_bounds(ends[0])[0], _band_bounds(ends[1])[1]
    return None


def _band_bounds(years: int) -> tuple[int, int]:
    text = band_text(years)
    if text.endswith("+ y"):
        return int(text.split("+")[0]), 120
    low, high = text[:-2].split("-")
    return int(low), int(high)


def _sex_letter(value: Any) -> Optional[str]:
    if isinstance(value, str):
        return {"FEMALE": "F", "MALE": "M", "F": "F", "M": "M"}.get(value.upper() if len(value) > 1 else value)
    return None


def _terms_of(phenopacket: Any, casespec: Any) -> list[str]:
    found: set[str] = set()
    if isinstance(phenopacket, dict) and isinstance(phenopacket.get("phenotypicFeatures"), list):
        for feature in phenopacket["phenotypicFeatures"]:
            if isinstance(feature, dict) and not feature.get("excluded"):
                node = feature.get("type")
                if isinstance(node, dict) and isinstance(node.get("id"), str) and HPO_ID.match(node["id"]):
                    found.add(node["id"])
    if isinstance(casespec, dict) and isinstance(casespec.get("phenotype_terms"), list):
        for term in casespec["phenotype_terms"]:
            if isinstance(term, dict) and term.get("status") == "present" and isinstance(term.get("hpo_id"), str) and HPO_ID.match(term["hpo_id"]):
                found.add(term["hpo_id"])
    return sorted(found)


def _variant_rows(variants: Any, payload: str, flags: dict[str, bool], rows: list[Row]) -> None:
    if not isinstance(variants, list):
        rows.append(Row("/variants", "drop", L0_RULE))
        return
    for i, item in enumerate(variants):
        base = f"/variants/{i}"
        if not isinstance(item, dict):
            rows.append(Row(base, "drop", L0_RULE))
            continue
        for key in sorted(item):
            path = f"{base}/{key}"
            if key == "gene":
                rows.append(Row(path, "keep" if flags["gene"] else "drop", "gene symbol is part of the view" if flags["gene"] else PAYLOAD_NOTE[payload]))
            elif key == "hgvs":
                rows.append(Row(path, "keep" if flags["variants"] else "drop", "variant string is the payload" if flags["variants"] else PAYLOAD_NOTE[payload]))
            elif key == "zygosity":
                rows.append(Row(path, "drop", "zygosity is not part of any payload"))
            else:
                rows.append(Row(path, "drop", L0_RULE))


def plan_fields(fields: Optional[dict[str, Any]], payload: str) -> FieldPlan:
    """Rows, view and counts for `fields` under `payload`. Pure: the same input always gives the same plan."""
    flags = PAYLOAD_FLAGS[payload]
    rows: list[Row] = []
    notices: list[str] = []
    fields = fields or {}
    pp = fields.get("phenopacket")
    cs = fields.get("casespec")
    for key in sorted(k for k in fields if k not in ("phenopacket", "casespec", "variants")):
        rows.append(Row(f"/{key}", "drop", L0_RULE))
    age_released = False
    if isinstance(pp, dict):
        for key in sorted(k for k in pp if k not in PHENOPACKET_KEYS):
            rows.append(Row(f"/phenopacket/{key}", "drop", L0_RULE))
        for key in ("id",):
            if key in pp:
                rows.append(Row("/phenopacket/id", "replace", "random case id (F3-06)"))
        subject = pp.get("subject")
        if isinstance(subject, dict):
            if "id" in subject:
                rows.append(Row("/phenopacket/subject/id", "replace", "random case id (F3-06)"))
            for key in ("alternateIds", "dateOfBirth"):
                if key in subject:
                    rows.append(Row(f"/phenopacket/subject/{key}", "drop", ROW_RULE))
            if "timeAtLastEncounter" in subject:
                band = _age_range(subject["timeAtLastEncounter"]) if flags["age"] else None
                if band is not None:
                    rows.append(Row("/phenopacket/subject/timeAtLastEncounter", "generalise", f"age band {band[0]}-{band[1]} y as an age range"))
                    age_released = True
                else:
                    rows.append(Row("/phenopacket/subject/timeAtLastEncounter", "drop", "age not released by this payload or not readable as a duration"))
            if "sex" in subject:
                rows.append(Row("/phenopacket/subject/sex", "keep" if flags["sex"] else "drop", "sex is part of the scored view" if flags["sex"] else PAYLOAD_NOTE[payload]))
            for key in ("karyotypicSex", "vitalStatus"):
                if key in subject:
                    rows.append(Row(f"/phenopacket/subject/{key}", "drop", "not part of the scored view"))
            if "taxonomy" in subject:
                rows.append(Row("/phenopacket/subject/taxonomy", "keep" if flags["terms"] else "drop", "species is not identifying" if flags["terms"] else PAYLOAD_NOTE[payload]))
            for key in sorted(k for k in subject if k not in SUBJECT_KEYS):
                rows.append(Row(f"/phenopacket/subject/{key}", "drop", L0_RULE))
        if "phenotypicFeatures" in pp:
            rows.append(Row("/phenopacket/phenotypicFeatures", "keep" if flags["terms"] else "drop", "scored view (section 4.4)" if flags["terms"] else PAYLOAD_NOTE[payload]))
        if "interpretations" in pp:
            if flags["gene"]:
                rows.append(Row("/phenopacket/interpretations", "generalise", "gene symbols only (section 4.6)"))
            elif flags["variants"]:
                rows.append(Row("/phenopacket/interpretations", "generalise", "variant strings only (section 4.6)"))
            else:
                rows.append(Row("/phenopacket/interpretations", "drop", PAYLOAD_NOTE[payload]))
        meta = pp.get("metaData")
        if isinstance(meta, dict):
            if "created" in meta:
                rows.append(Row("/phenopacket/metaData/created", "generalise" if flags["terms"] else "drop", "year only (D-SF3-4 option b)" if flags["terms"] else PAYLOAD_NOTE[payload]))
            for key in ("createdBy", "submittedBy", "externalReferences", "updates"):
                if key in meta:
                    rows.append(Row(f"/phenopacket/metaData/{key}", "drop", ROW_RULE))
            for key in sorted(k for k in meta if k not in METADATA_KEYS):
                rows.append(Row(f"/phenopacket/metaData/{key}", "drop", L0_RULE))
        for key in PHENOPACKET_DROPPED:
            if key in pp:
                rows.append(Row(f"/phenopacket/{key}", "drop", ROW_RULE))
    elif "phenopacket" in fields:
        rows.append(Row("/phenopacket", "drop", L0_RULE))
    if isinstance(cs, dict):
        for key in sorted(k for k in cs if k not in CASESPEC_KEYS):
            rows.append(Row(f"/casespec/{key}", "drop", L0_RULE))
        if "case_id" in cs:
            rows.append(Row("/casespec/case_id", "replace", "random case id (F3-06)"))
        if "f1_case_ref" in cs:
            rows.append(Row("/casespec/f1_case_ref", "drop", "a pointer back to the governance record"))
        if "knowledge_asof" in cs:
            rows.append(Row("/casespec/knowledge_asof", "generalise", "year only (D-SF3-4 option b)"))
        if "phenotype_terms" in cs:
            rows.append(Row("/casespec/phenotype_terms", "keep" if flags["terms"] else "drop", "scored view; excluded terms dropped" if flags["terms"] else PAYLOAD_NOTE[payload]))
        for key in ("onset_hpo", "modifier_hpo"):
            if key in cs:
                rows.append(Row(f"/casespec/{key}", "drop", "onset and modifiers are not part of the scored view (the corpus index holds none)"))
        if "sex" in cs:
            rows.append(Row("/casespec/sex", "keep" if flags["sex"] else "drop", "sex is part of the scored view" if flags["sex"] else PAYLOAD_NOTE[payload]))
        if "variants" in cs:
            rows.append(Row("/casespec/variants", "generalise" if flags["variants"] else "drop", "variant keys only, calls dropped (section 4.6)" if flags["variants"] else PAYLOAD_NOTE[payload]))
        for key in ("pedigree", "prior_tests"):
            if key in cs:
                rows.append(Row(f"/casespec/{key}", "drop", "pedigree and prior-test ledger can identify a family or a laboratory"))
    elif "casespec" in fields:
        rows.append(Row("/casespec", "drop", L0_RULE))
    if "variants" in fields:
        _variant_rows(fields["variants"], payload, flags, rows)
    terms = _terms_of(pp, cs) if flags["terms"] else []
    genes: list[str] = []
    if flags["gene"]:
        if isinstance(fields.get("variants"), list):
            genes += [v["gene"] for v in fields["variants"] if isinstance(v, dict) and isinstance(v.get("gene"), str) and v["gene"]]
        if isinstance(pp, dict):
            _walk_symbols(pp.get("interpretations"), genes)
    sex = None
    if flags["sex"]:
        sex = _sex_letter(cs.get("sex")) if isinstance(cs, dict) else None
        if sex is None and isinstance(pp, dict) and isinstance(pp.get("subject"), dict):
            sex = _sex_letter(pp["subject"].get("sex"))
    variant_strings = 0
    if isinstance(fields.get("variants"), list):
        variant_strings += sum(1 for v in fields["variants"] if isinstance(v, dict) and isinstance(v.get("hgvs"), str) and v["hgvs"])
    if isinstance(pp, dict):
        variant_strings += _walk_hgvs(pp.get("interpretations"))
    if isinstance(cs, dict) and isinstance(cs.get("variants"), list):
        variant_strings += len(cs["variants"])
    identifier_fields = sum(1 for path in IDENTIFIER_PATHS if _present(fields, *path))
    if age_released:
        notices.append("an age range is released with the view but the corpus index holds no age, so the score does not cover it")
    view = FieldView(terms=tuple(terms), genes=tuple(sorted(set(genes))), sex=sex, variant_strings=variant_strings, age_released=age_released)
    return FieldPlan(rows=tuple(rows), view=view, identifier_fields=identifier_fields, genomic=variant_strings > 0, notices=tuple(notices))


def _clean_phenopacket(pp: dict[str, Any], payload: str, new_id: Callable[[], str]) -> dict[str, Any]:
    flags = PAYLOAD_FLAGS[payload]
    out: dict[str, Any] = {}
    if "id" in pp:
        out["id"] = new_id()
    subject = pp.get("subject")
    if isinstance(subject, dict):
        s: dict[str, Any] = {}
        if "id" in subject:
            s["id"] = new_id()
        if flags["age"] and "timeAtLastEncounter" in subject:
            band = _age_range(subject["timeAtLastEncounter"])
            if band is not None:
                s["timeAtLastEncounter"] = {"ageRange": {"start": {"iso8601duration": f"P{band[0]}Y"}, "end": {"iso8601duration": f"P{band[1]}Y"}}}
        if flags["sex"] and "sex" in subject:
            s["sex"] = subject["sex"]
        if flags["terms"] and "taxonomy" in subject:
            s["taxonomy"] = subject["taxonomy"]
        out["subject"] = s
    if flags["terms"] and isinstance(pp.get("phenotypicFeatures"), list):
        out["phenotypicFeatures"] = [
            {"type": {"id": f["type"]["id"]}} for f in pp["phenotypicFeatures"]
            if isinstance(f, dict) and not f.get("excluded") and isinstance(f.get("type"), dict) and isinstance(f["type"].get("id"), str)
        ]
    if flags["gene"] and "interpretations" in pp:
        symbols: list[str] = []
        _walk_symbols(pp["interpretations"], symbols)
        out["interpretations"] = [{"gene": {"symbol": s}} for s in sorted(set(symbols))]
    meta = pp.get("metaData")
    if flags["terms"] and isinstance(meta, dict):
        m: dict[str, Any] = {}
        if isinstance(meta.get("created"), str) and re.match(r"^[0-9]{4}", meta["created"]):
            m["created"] = meta["created"][:4]
        for key in ("resources", "phenopacketSchemaVersion"):
            if key in meta:
                m[key] = meta[key]
        out["metaData"] = m
    return out


def apply_fields(fields: Optional[dict[str, Any]], payload: str, new_id: Callable[[], str] = new_case_id) -> dict[str, Any]:
    """The cleaned copy of `fields` for `payload`. Ids come from `new_id` (one call per replaced id); everything not allowed is absent."""
    fields = fields or {}
    flags = PAYLOAD_FLAGS[payload]
    out: dict[str, Any] = {}
    if isinstance(fields.get("phenopacket"), dict):
        out["phenopacket"] = _clean_phenopacket(fields["phenopacket"], payload, new_id)
    cs = fields.get("casespec")
    if isinstance(cs, dict):
        c: dict[str, Any] = {}
        if "case_id" in cs:
            c["case_id"] = new_id()
        for key in ("schema_version", "created_year", "assembly", "inheritance_models", "prior_tests_status", "requested_stages", "engine_mode", "universe"):
            if key in cs:
                c[key] = cs[key]
        if "knowledge_asof" in cs and isinstance(cs["knowledge_asof"], str):
            c["knowledge_asof"] = cs["knowledge_asof"][:4]
        if flags["terms"] and isinstance(cs.get("phenotype_terms"), list):
            c["phenotype_terms"] = [t for t in cs["phenotype_terms"] if isinstance(t, dict) and t.get("status") == "present"]
        if flags["sex"] and "sex" in cs:
            c["sex"] = cs["sex"]
        if flags["variants"] and isinstance(cs.get("variants"), list):
            c["variants"] = [{"key": v["key"]} for v in cs["variants"] if isinstance(v, dict) and "key" in v]
        out["casespec"] = c
    if isinstance(fields.get("variants"), list):
        kept = []
        for item in fields["variants"]:
            if not isinstance(item, dict):
                continue
            entry = {}
            if flags["gene"] and "gene" in item:
                entry["gene"] = item["gene"]
            if flags["variants"] and "hgvs" in item:
                entry["hgvs"] = item["hgvs"]
            kept.append(entry)
        out["variants"] = kept
    return out


def text_has_variant_string(text: str) -> bool:
    """True when the text holds an HGVS-style variant string (used for the `genomic` flag)."""
    return HGVS_TEXT.search(text) is not None
