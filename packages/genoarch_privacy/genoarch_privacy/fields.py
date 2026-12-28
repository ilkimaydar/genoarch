"""The structured-field policy (SF3 task F3-06): what happens to each field of a CaseSpec, a Phenopacket v2 document or a variant list.

`fields` is an object with up to three keys: `phenopacket` (Phenopacket v2, camelCase JSON), `casespec` (the genoarch CaseSpec) and `variants` (a list
of `{gene, hgvs, zygosity}`). Everything else is dropped (the L0 allow-list). Every row names a JSON Pointer into `fields`; the specification's
examples write Phenopacket paths relative to the phenopacket, which cannot say which key a path belongs to, so the pointers here start with the key.

`plan_fields` only decides: it returns rows (path, action, rule), the phenotype view the scorer reads and counts. It never invents an id, so `assess`
stays deterministic. `apply_fields` produces the cleaned copy and takes the random id source as an argument. Rows appear in a fixed order, not in
the order of the input's keys: id, subject, metadata, features, interpretations, then the dropped sections, which is the order of the specification's examples.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

from .keys import new_case_id
from .temporal import band_text

L0_RULE = "L0 allow-list (section 4.3)"
ROW_RULE = "section 4.1, Phenopacket v2 row"
NOT_A_SEX_CODE = "value is not a sex code"
HPO_ID = re.compile(r"^HP:[0-9]{7}$")
DURATION = re.compile(r"^P(?:([0-9]+)Y)?(?:([0-9]+)M)?(?:([0-9]+)W)?(?:([0-9]+)D)?$")
HGVS_TEXT = re.compile(
    r"(?<![A-Za-z0-9_])(?:(?:NM|NC|NP|NG|NR|XM|XR)_[0-9]+(?:\.[0-9]+)?:[cgmnpr]\.[^\s,;)]+|(?:ENST|ENSP|ENSG)[0-9]{6,}(?:\.[0-9]+)?:[cgmnpr]\.[^\s,;)]+"
    r"|[cgmnpr]\.[0-9_*+-]+(?:[ACGT]+>[ACGT]+|del|dup|ins|delins)[A-Za-z0-9]*)",
)
SAFE_CODE = re.compile(r"^[A-Za-z0-9_.:+-]{1,48}$")  # a short code: no space, so no sentence and no free-text name fits in it
MAX_CODE_LIST = 24
# Values that pass into a payload by shape. A value of the right shape is not looked up anywhere (a single word placed in a gene field passes), but a
# sentence, a name with a space or a long string cannot get through them.
SEX_CODES = frozenset({"F", "M", "unknown", "FEMALE", "MALE", "OTHER_SEX", "UNKNOWN_SEX"})
TAXON_ID = re.compile(r"^NCBITaxon:[0-9]{1,9}$")
GENE_SYMBOL = re.compile(r"^[A-Za-z][A-Za-z0-9-]{0,24}$")
_HGVS_TAIL = r"[A-Za-z0-9_*+>=<?.()\[\]^~|/-]{1,100}"
HGVS_VALUE = re.compile(
    r"^(?:(?:NM|NC|NP|NG|NR|XM|XR)_[0-9]+(?:\.[0-9]+)?:[cgmnpr]\." + _HGVS_TAIL + r"|(?:ENST|ENSP|ENSG)[0-9]{6,}(?:\.[0-9]+)?:[cgmnpr]\." + _HGVS_TAIL
    + r"|[cgmnpr]\.[0-9_*+-]+(?:[ACGT]+>[ACGT]+|del|dup|ins|delins)[A-Za-z0-9]*)$",
)
YEAR_PREFIX = re.compile(r"^[0-9]{4}")
RESOURCE_KEYS = ("id", "name", "url", "namespacePrefix", "iriPrefix", "version")
RESOURCE_NAME = re.compile(r"^[A-Za-z0-9 ().,_-]{1,120}$")
RESOURCE_URL = re.compile(r"^https?://[A-Za-z0-9._~:/?#=&%+-]{1,190}$")
CASESPEC_CODE_KEYS = ("schema_version", "created_year", "assembly", "inheritance_models", "prior_tests_status", "requested_stages", "engine_mode", "universe")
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
VARIANT_KEYS = ("gene", "hgvs", "zygosity")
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


def _is_code(value: Any) -> bool:
    """A number, a boolean, nothing, or a short code string."""
    if value is None or isinstance(value, (bool, int, float)):
        return True
    return isinstance(value, str) and SAFE_CODE.match(value) is not None


def _is_code_value(value: Any) -> bool:
    """A code, or a short list of codes: the shape of every structural CaseSpec field that is passed on as written."""
    if isinstance(value, list):
        return len(value) <= MAX_CODE_LIST and all(_is_code(v) for v in value)
    return _is_code(value)


def _sex_ok(value: Any) -> bool:
    return isinstance(value, str) and value in SEX_CODES


def _taxonomy_id(value: Any) -> Optional[str]:
    ident = value.get("id") if isinstance(value, dict) else None
    return ident if isinstance(ident, str) and TAXON_ID.match(ident) else None


def _valid_symbols(symbols: list[str]) -> tuple[list[str], int]:
    """The symbols that have the shape of a gene symbol, and how many did not."""
    good = [x for x in symbols if GENE_SYMBOL.match(x)]
    return good, len(symbols) - len(good)


def _clean_resources(value: Any) -> list[dict[str, str]]:
    """Ontology resource entries (`id`, `name`, `url`, `namespacePrefix`, `iriPrefix`, `version`) whose values have the shape of such a descriptor."""
    out: list[dict[str, str]] = []
    if not isinstance(value, list):
        return out
    for item in value:
        if not isinstance(item, dict):
            continue
        entry: dict[str, str] = {}
        for key in RESOURCE_KEYS:
            text = item.get(key)
            if not isinstance(text, str):
                continue
            ok = RESOURCE_NAME.match(text) if key == "name" else RESOURCE_URL.match(text) if key in ("url", "iriPrefix") else SAFE_CODE.match(text)
            if ok:
                entry[key] = text
        if entry:
            out.append(entry)
    return out


def _valid_feature_ids(phenopacket: Any) -> tuple[list[str], int]:
    """HPO ids of the non-excluded features, and the number of non-excluded features whose id is not an HPO id."""
    ids: list[str] = []
    invalid = 0
    features = phenopacket.get("phenotypicFeatures") if isinstance(phenopacket, dict) else None
    if isinstance(features, list):
        for feature in features:
            if not isinstance(feature, dict) or feature.get("excluded"):
                continue
            node = feature.get("type")
            ident = node.get("id") if isinstance(node, dict) else None
            if isinstance(ident, str) and HPO_ID.match(ident):
                ids.append(ident)
            else:
                invalid += 1
    return ids, invalid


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


def _flagged(path: str, on: bool, action: str, rule: str, payload: str) -> Row:
    """A row that keeps (or generalises) the field when the payload carries it, and drops it with the payload's reason when it does not."""
    return Row(path, action if on else "drop", rule if on else PAYLOAD_NOTE[payload])


def _shaped(path: str, on: bool, shape_ok: bool, action: str, rule: str, bad_rule: str, payload: str) -> Row:
    """Like `_flagged`, and a value that does not have the shape the field allows is dropped, with the reason."""
    if on and not shape_ok:
        return Row(path, "drop", bad_rule)
    return _flagged(path, on, action, rule, payload)


def _unlisted_rows(prefix: str, container: dict, allowed: tuple, rows: list[Row]) -> None:
    """One row per key that is not on the allow-list. The key itself is never written into a report (a key can hold an identifier), only its place."""
    unlisted = sorted(k for k in container if k not in allowed)
    for number in range(1, len(unlisted) + 1):
        rows.append(Row(f"{prefix}/<unlisted_field_{number}>", "drop", L0_RULE))


def _variant_rows(variants: Any, payload: str, flags: dict[str, bool], rows: list[Row]) -> None:
    if not isinstance(variants, list):
        rows.append(Row("/variants", "drop", L0_RULE))
        return
    for i, item in enumerate(variants):
        base = f"/variants/{i}"
        if not isinstance(item, dict):
            rows.append(Row(base, "drop", L0_RULE))
            continue
        for key in sorted(k for k in item if k in VARIANT_KEYS):
            path = f"{base}/{key}"
            if key == "gene":
                ok = isinstance(item[key], str) and GENE_SYMBOL.match(item[key]) is not None
                rows.append(_shaped(path, flags["gene"], ok, "keep", "gene symbol is part of the view", "value is not shaped like a gene symbol", payload))
            elif key == "hgvs":
                ok = isinstance(item[key], str) and HGVS_VALUE.match(item[key]) is not None
                rows.append(_shaped(path, flags["variants"], ok, "keep", "variant string is the payload", "value is not shaped like a variant string", payload))
            else:
                rows.append(Row(path, "drop", "zygosity is not part of any payload"))
        _unlisted_rows(base, item, VARIANT_KEYS, rows)


def plan_fields(fields: Optional[dict[str, Any]], payload: str) -> FieldPlan:
    """Rows, view and counts for `fields` under `payload`. Pure: the same input always gives the same plan."""
    flags = PAYLOAD_FLAGS[payload]
    rows: list[Row] = []
    notices: list[str] = []
    fields = fields or {}
    pp = fields.get("phenopacket")
    cs = fields.get("casespec")
    _unlisted_rows("", fields, ("phenopacket", "casespec", "variants"), rows)
    age_released = False
    if isinstance(pp, dict):
        _unlisted_rows("/phenopacket", pp, PHENOPACKET_KEYS, rows)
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
                ok = _sex_ok(subject["sex"])
                rows.append(_shaped("/phenopacket/subject/sex", flags["sex"], ok, "keep", "sex is part of the scored view", NOT_A_SEX_CODE, payload))
            for key in ("karyotypicSex", "vitalStatus"):
                if key in subject:
                    rows.append(Row(f"/phenopacket/subject/{key}", "drop", "not part of the scored view"))
            if "taxonomy" in subject:
                taxon = _taxonomy_id(subject["taxonomy"])
                if flags["terms"] and taxon is None:
                    rows.append(Row("/phenopacket/subject/taxonomy", "drop", "value is not a taxon id"))
                elif flags["terms"] and subject["taxonomy"] != {"id": taxon}:
                    rows.append(Row("/phenopacket/subject/taxonomy", "generalise", "only the taxon id is kept"))
                else:
                    rows.append(_flagged("/phenopacket/subject/taxonomy", flags["terms"], "keep", "species is not identifying", payload))
            _unlisted_rows("/phenopacket/subject", subject, SUBJECT_KEYS, rows)
        meta = pp.get("metaData")
        if isinstance(meta, dict):
            if "created" in meta:
                rows.append(_flagged("/phenopacket/metaData/created", flags["terms"], "generalise", "year only (D-SF3-4 option b)", payload))
            for key in ("createdBy", "submittedBy", "externalReferences", "updates"):
                if key in meta:
                    rows.append(Row(f"/phenopacket/metaData/{key}", "drop", ROW_RULE))
            if "resources" in meta:
                if not flags["terms"]:
                    rows.append(Row("/phenopacket/metaData/resources", "drop", PAYLOAD_NOTE[payload]))
                elif _clean_resources(meta["resources"]) != meta["resources"]:
                    rows.append(Row("/phenopacket/metaData/resources", "generalise", "only entries and values shaped like an ontology descriptor are kept"))
            if "phenopacketSchemaVersion" in meta:
                if not flags["terms"]:
                    rows.append(Row("/phenopacket/metaData/phenopacketSchemaVersion", "drop", PAYLOAD_NOTE[payload]))
                elif not _is_code(meta["phenopacketSchemaVersion"]):
                    rows.append(Row("/phenopacket/metaData/phenopacketSchemaVersion", "drop", "value is not a short code"))
            _unlisted_rows("/phenopacket/metaData", meta, METADATA_KEYS, rows)
        if "phenotypicFeatures" in pp:
            rows.append(_flagged("/phenopacket/phenotypicFeatures", flags["terms"], "keep", "scored view (section 4.4)", payload))
        if "interpretations" in pp:
            if flags["gene"]:
                rows.append(Row("/phenopacket/interpretations", "generalise", "gene symbols only (section 4.6)"))
            elif flags["variants"]:
                rows.append(Row("/phenopacket/interpretations", "generalise", "variant strings only (section 4.6)"))
            else:
                rows.append(Row("/phenopacket/interpretations", "drop", PAYLOAD_NOTE[payload]))
        for key in PHENOPACKET_DROPPED:
            if key in pp:
                rows.append(Row(f"/phenopacket/{key}", "drop", ROW_RULE))
    elif "phenopacket" in fields:
        rows.append(Row("/phenopacket", "drop", L0_RULE))
    if isinstance(cs, dict):
        _unlisted_rows("/casespec", cs, CASESPEC_KEYS, rows)
        for key in CASESPEC_CODE_KEYS:
            if key in cs and not _is_code_value(cs[key]):
                rows.append(Row(f"/casespec/{key}", "drop", "value is not a short code"))
        if "case_id" in cs:
            rows.append(Row("/casespec/case_id", "replace", "random case id (F3-06)"))
        if "f1_case_ref" in cs:
            rows.append(Row("/casespec/f1_case_ref", "drop", "a pointer back to the governance record"))
        if "knowledge_asof" in cs:
            if isinstance(cs["knowledge_asof"], str) and YEAR_PREFIX.match(cs["knowledge_asof"]):
                rows.append(Row("/casespec/knowledge_asof", "generalise", "year only (D-SF3-4 option b)"))
            else:
                rows.append(Row("/casespec/knowledge_asof", "drop", "value is not a date"))
        if "phenotype_terms" in cs:
            rows.append(_flagged("/casespec/phenotype_terms", flags["terms"], "keep", "scored view; excluded terms dropped", payload))
        for key in ("onset_hpo", "modifier_hpo"):
            if key in cs:
                rows.append(Row(f"/casespec/{key}", "drop", "onset and modifiers are not part of the scored view (the corpus index holds none)"))
        if "sex" in cs:
            rows.append(_shaped("/casespec/sex", flags["sex"], _sex_ok(cs["sex"]), "keep", "sex is part of the scored view", NOT_A_SEX_CODE, payload))
        if "variants" in cs:
            rows.append(_flagged("/casespec/variants", flags["variants"], "generalise", "variant keys only, calls dropped (section 4.6)", payload))
        for key in ("pedigree", "prior_tests"):
            if key in cs:
                rows.append(Row(f"/casespec/{key}", "drop", "pedigree and prior-test ledger can identify a family or a laboratory"))
    elif "casespec" in fields:
        rows.append(Row("/casespec", "drop", L0_RULE))
    if "variants" in fields:
        _variant_rows(fields["variants"], payload, flags, rows)
    terms = _terms_of(pp, cs) if flags["terms"] else []
    genes: list[str] = []
    bad_symbols = 0
    if flags["gene"]:
        found: list[str] = []
        if isinstance(fields.get("variants"), list):
            found += [v["gene"] for v in fields["variants"] if isinstance(v, dict) and isinstance(v.get("gene"), str) and v["gene"]]
        if isinstance(pp, dict):
            _walk_symbols(pp.get("interpretations"), found)
        genes, bad_symbols = _valid_symbols(found)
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
    if flags["terms"] and isinstance(pp, dict):
        invalid = _valid_feature_ids(pp)[1]
        if invalid:
            noun, verb = ("features", "were") if invalid != 1 else ("feature", "was")
            notices.append(f"{invalid} phenotypic {noun} without a valid HPO id {verb} left out of the payload")
    if bad_symbols:
        noun, verb = ("symbols", "were") if bad_symbols != 1 else ("symbol", "was")
        notices.append(f"{bad_symbols} gene {noun} not shaped like a gene symbol {verb} left out of the payload")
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
        if flags["sex"] and _sex_ok(subject.get("sex")):
            s["sex"] = subject["sex"]
        taxon = _taxonomy_id(subject.get("taxonomy"))
        if flags["terms"] and taxon is not None:
            s["taxonomy"] = {"id": taxon}
        out["subject"] = s
    if flags["terms"] and isinstance(pp.get("phenotypicFeatures"), list):
        out["phenotypicFeatures"] = [{"type": {"id": ident}} for ident in _valid_feature_ids(pp)[0]]
    if flags["gene"] and "interpretations" in pp:
        symbols: list[str] = []
        _walk_symbols(pp["interpretations"], symbols)
        out["interpretations"] = [{"gene": {"symbol": s}} for s in sorted(set(_valid_symbols(symbols)[0]))]
    meta = pp.get("metaData")
    if flags["terms"] and isinstance(meta, dict):
        m: dict[str, Any] = {}
        if isinstance(meta.get("created"), str) and re.match(r"^[0-9]{4}", meta["created"]):
            m["created"] = meta["created"][:4]
        if "resources" in meta:
            m["resources"] = _clean_resources(meta["resources"])
        if "phenopacketSchemaVersion" in meta and _is_code(meta["phenopacketSchemaVersion"]):
            m["phenopacketSchemaVersion"] = meta["phenopacketSchemaVersion"]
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
        for key in CASESPEC_CODE_KEYS:
            if key in cs and _is_code_value(cs[key]):
                c[key] = cs[key]
        if isinstance(cs.get("knowledge_asof"), str) and YEAR_PREFIX.match(cs["knowledge_asof"]):
            c["knowledge_asof"] = cs["knowledge_asof"][:4]
        if flags["terms"] and isinstance(cs.get("phenotype_terms"), list):
            c["phenotype_terms"] = [
                {"hpo_id": t["hpo_id"], "status": "present"} for t in cs["phenotype_terms"]
                if isinstance(t, dict) and t.get("status") == "present" and isinstance(t.get("hpo_id"), str) and HPO_ID.match(t["hpo_id"])
            ]
        if flags["sex"] and _sex_ok(cs.get("sex")):
            c["sex"] = cs["sex"]
        if flags["variants"] and isinstance(cs.get("variants"), list):
            keys = [{"key": v["key"]} for v in cs["variants"] if isinstance(v, dict) and isinstance(v.get("key"), str) and SAFE_CODE.match(v["key"])]
            if keys:
                c["variants"] = keys
        out["casespec"] = c
    if isinstance(fields.get("variants"), list):
        kept = []
        for item in fields["variants"]:
            if not isinstance(item, dict):
                continue
            entry = {}
            if flags["gene"] and isinstance(item.get("gene"), str) and GENE_SYMBOL.match(item["gene"]):
                entry["gene"] = item["gene"]
            if flags["variants"] and isinstance(item.get("hgvs"), str) and HGVS_VALUE.match(item["hgvs"]):
                entry["hgvs"] = item["hgvs"]
            if entry:
                kept.append(entry)
        if kept:
            out["variants"] = kept
    return out


def text_has_variant_string(text: str) -> bool:
    """True when the text holds an HGVS-style variant string (used for the `genomic` flag)."""
    return HGVS_TEXT.search(text) is not None
