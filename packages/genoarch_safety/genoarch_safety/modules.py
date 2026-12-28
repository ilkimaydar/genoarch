"""The flag modules of section 4: each reads one source's blocks and returns candidate flags (no id yet) from fixed statement templates.

A flag states what one source record says. Nothing here scores, ranks by harm, predicts, or reads a dose (`dosing` is not read, section 4). A statement is
built from a fixed template plus identifiers and numbers from the record; a third-party word (a heading, an event term, a tissue) goes through
`rules.safe_term`, so a record cannot put forbidden wording into a statement. A module that meets a malformed row raises `ShapeError`: the assembly then
reports the source as NOT_ASSESSABLE instead of dropping the row, so a parsing problem can never read as "nothing found".
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Mapping, Optional

from . import rules
from .models import Params, Subject
from .sources import ShapeError, SourceReading

Candidate = dict[str, Any]


@dataclass
class ModuleResult:
    """Candidate flags, share-alike rows (class C, quarantined from flags) and the number of class C rows seen."""

    flags: list[Candidate] = field(default_factory=list)
    panel_rows: list[dict[str, str]] = field(default_factory=list)
    quarantined: int = 0


# ------------------------------------------------------------------------------------------------------------------------------- helpers


def fmt_num(value: float) -> str:
    """A number as the worked example writes it: 0.31, 0.6, 12.4, 1.0."""
    return repr(round(float(value), 6))


def _rows(reading: SourceReading, block: str) -> list[dict[str, Any]]:
    value = reading.blocks.get(block)
    if value is None:
        raise ShapeError(f"block {block} is missing")
    if isinstance(value, dict):
        value = value.get("rows")
    if not isinstance(value, list) or not all(isinstance(r, dict) for r in value):
        raise ShapeError(f"block {block} is not a list of rows")
    return value


def _num(row: Mapping[str, Any], key: str) -> float:
    value = row.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value or value in (float("inf"), float("-inf")):
        raise ShapeError(f"{key} is not a finite number")
    return float(value)


def _int(row: Mapping[str, Any], key: str) -> int:
    value = row.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ShapeError(f"{key} is not a non-negative integer")
    return value


def _text(row: Mapping[str, Any], key: str, *, required: bool = True) -> str:
    value = row.get(key)
    if value is None and not required:
        return ""
    if not isinstance(value, str) or not value.strip():
        if required:
            raise ShapeError(f"{key} is not text")
        return ""
    return value.strip()


def _candidate(
    kind: str,
    statement: str,
    *,
    source_name: str,
    reading: SourceReading,
    as_of_date: str,
    licence_class: str,
    datasource: Optional[str] = None,
    record_id: Optional[str] = None,
    applies_to: Optional[str] = None,
    organ: Optional[dict[str, str]] = None,
    counts: Optional[dict[str, float]] = None,
    severity: tuple[str, Optional[str]] = ("not_graded", None),
    join: Optional[str] = None,
    regulatory_ref: Optional[str] = None,
) -> Candidate:
    """One candidate flag. Level, scope and (where fixed) direction come from `rules.KINDS`, so a module cannot choose them."""
    rule = rules.KINDS[kind]
    direction = rule.applies_to if rule.applies_to is not None else applies_to
    if direction is None:
        raise ShapeError("this kind needs a direction from the record")
    source: dict[str, str] = {"name": source_name}
    if datasource:
        source["datasource"] = datasource
    if record_id:
        source["record_id"] = record_id
    out: Candidate = {
        "scope": rule.scope,
        "kind": kind,
        "evidence_level": rule.level,
        "applies_to": direction,
        "statement": statement,
        "source": source,
        "pin": reading.pin,
        "as_of_date": as_of_date,
        "licence_class": licence_class,
        "persist": licence_class != "D",
        "severity": {"basis": severity[0], **({"text": severity[1]} if severity[1] else {})},
    }
    if organ:
        out["organ"] = organ
    if counts:
        out["counts"] = counts
    if join:
        out["join"] = join
    if regulatory_ref:
        out["regulatory_ref"] = regulatory_ref
    return out


def datasource_class(datasource: str) -> str:
    """Licence class of a data source by its Open Targets datasource id (section 3). Terms not read default to D."""
    return rules.DATASOURCE_CLASS.get(datasource.strip().lower(), "D")


def merge_offset_pages(pages: list[list[dict[str, Any]]], key: str, expected_count: int) -> list[dict[str, Any]]:
    """Join the pages of an offset-paged answer, drop repeated rows, and refuse an incomplete answer.

    Section 7: Open Targets' `baselineExpression` returned all rows only when `size` was at least `count`, and `page.index` acts as a row offset, so pages
    can overlap. The rows are de-duplicated by `key`; if fewer than `expected_count` remain the answer is incomplete and a ShapeError is raised (the
    source becomes NOT_ASSESSABLE, never a shorter list read as complete).
    """
    seen: dict[str, dict[str, Any]] = {}
    for page in pages:
        for row in page:
            ident = row.get(key)
            if not isinstance(ident, str) or not ident:
                raise ShapeError("a paged row has no key")
            seen.setdefault(ident, row)
    if len(seen) < expected_count:
        raise ShapeError("the paged answer is incomplete")
    return [seen[k] for k in sorted(seen)]


# ------------------------------------------------------------------------------------------------------------------------------- target modules


def constraint(reading: SourceReading, params: Params) -> ModuleResult:
    """LOEUF is the `lof` `oeUpper` (section 4), flagged below S09's cut-off. Raw values are used: bins were recomputed in 26.09."""
    out = ModuleResult()
    for row in _rows(reading, "geneticConstraint"):
        if _text(row, "constraintType") != "lof":
            continue
        oe = _num(row, "oeUpper")
        if oe < params.loeuf_tolerance_min:
            statement = (
                f"LOEUF upper bound {fmt_num(oe)} is below the {fmt_num(params.loeuf_tolerance_min)} cut-off inherited from S09: "
                "fewer loss-of-function variants are observed than expected. The gene-level reliability mark of gnomAD is not available from this source."
            )
            out.flags.append(
                _candidate(
                    "lof_constraint",
                    statement,
                    source_name="Open Targets geneticConstraint (gnomAD v4)",
                    reading=reading,
                    as_of_date=reading.released,
                    licence_class=datasource_class("gnomad"),
                    datasource="gnomad",
                    record_id="lof",
                )
            )
    return out


def dosage(reading: SourceReading) -> ModuleResult:
    """ClinGen HI and TS scores 3 and 2 are flagged (section 4). TS 0 beside a disease id is shown and not graded: it means no evidence was curated,
    never tolerance. Scores 30 (recessive) and 40 (unlikely) have no flag kind; they are counted in the row total only (README, task B5)."""
    out = ModuleResult()
    for row in _rows(reading, "dosage"):
        record = _text(row, "hgnc")
        hi, ts = row.get("hi_score"), row.get("ts_score")
        disease = _text(row, "hi_disease_label", required=False)
        if hi in rules.CLINGEN_SCORE_LABEL:
            tail = f", for {rules.safe_term(disease)}" if disease else ""
            statement = f"ClinGen dosage record: haploinsufficiency score {hi}, {rules.CLINGEN_SCORE_LABEL[hi]}{tail}."
            out.flags.append(
                _candidate(
                    "haploinsufficiency",
                    statement,
                    source_name="ClinGen dosage sensitivity",
                    reading=reading,
                    as_of_date=reading.released,
                    licence_class=datasource_class("clingen"),
                    record_id=record,
                    severity=("source_stated", f"score {hi}"),
                )
            )
        if ts in rules.CLINGEN_SCORE_LABEL:
            statement = f"ClinGen dosage record names a triplosensitive disease; score {ts}, {rules.CLINGEN_SCORE_LABEL[ts]}."
            out.flags.append(
                _candidate(
                    "triplosensitivity",
                    statement,
                    source_name="ClinGen dosage sensitivity",
                    reading=reading,
                    as_of_date=reading.released,
                    licence_class=datasource_class("clingen"),
                    record_id=record,
                    severity=("source_stated", f"score {ts}"),
                )
            )
        elif ts == 0 and _text(row, "ts_disease_id", required=False):
            statement = "ClinGen dosage record names a triplosensitive disease; the score is 0, which means no evidence was curated, not tolerance."
            out.flags.append(
                _candidate(
                    "triplosensitivity",
                    statement,
                    source_name="ClinGen dosage sensitivity",
                    reading=reading,
                    as_of_date=reading.released,
                    licence_class=datasource_class("clingen"),
                    record_id=record,
                    severity=("not_graded", None),
                )
            )
    return out


def knockout(reading: SourceReading) -> ModuleResult:
    """Mouse phenotype rows on homozygous alleles only (section 4, "my rule"); viability classes are labelled viability."""
    out = ModuleResult()
    seen: set[str] = set()
    for row in _rows(reading, "mousePhenotypes"):
        if _text(row, "alleleZygosity") != "homozygous":
            continue
        record = _text(row, "id")
        if record in seen:
            continue
        seen.add(record)
        mp_class = _text(row, "mpClass")
        organ_label = "viability" if mp_class.lower() in rules.VIABILITY_CLASSES else mp_class.lower()
        statement = (
            f"Homozygous knockout allele: {rules.safe_term(_text(row, 'phenotype'))} ({rules.safe_term(mp_class)} class), "
            f"{rules.count_phrase(_int(row, 'models'), 'model')}, {rules.count_phrase(_int(row, 'publications'), 'publication')}."
        )
        organ = {"label": organ_label[:80], **({"mp": _text(row, "mpId")} if _text(row, "mpId", required=False) else {})}
        out.flags.append(
            _candidate(
                "ko_phenotype",
                statement,
                source_name="MGI via Open Targets mousePhenotypes",
                reading=reading,
                as_of_date=reading.released,
                licence_class=datasource_class("mgi"),
                datasource="mgi",
                record_id=record,
                organ=organ,
            )
        )
    return out


def expression(reading: SourceReading, params: Params) -> ModuleResult:
    """GTEx rows (through Open Targets) for the vital-organ panel at or above the display threshold. Exposure is not outcome (section 4)."""
    panel = rules.VITAL_PANELS[params.vital_panel]
    out = ModuleResult()
    block = reading.blocks.get("baselineExpression")
    if isinstance(block, dict) and isinstance(block.get("pages"), list):
        count = block.get("count")
        if isinstance(count, bool) or not isinstance(count, int) or count < 0:
            raise ShapeError("baselineExpression has no row count")
        rows = merge_offset_pages([p for p in block["pages"] if isinstance(p, list)], "id", count)
    else:
        rows = _rows(reading, "baselineExpression")
    for row in rows:
        organ_name = _text(row, "organ")
        tpm = _num(row, "tpm")
        if organ_name not in panel or tpm < params.expr_min_tpm:
            continue
        statement = (
            f"Median expression {fmt_num(tpm)} TPM in {rules.safe_term(_text(row, 'tissue'))}; display threshold {fmt_num(params.expr_min_tpm)} TPM. "
            "Exposure context, not an outcome."
        )
        organ = {"label": organ_name, **({"uberon": _text(row, "uberon")} if _text(row, "uberon", required=False) else {})}
        out.flags.append(
            _candidate(
                "expression_vital",
                statement,
                source_name="GTEx rows via Open Targets baselineExpression",
                reading=reading,
                as_of_date=reading.released,
                licence_class=datasource_class("gtex"),
                datasource="gtex",
                organ=organ,
            )
        )
    return out


_HPO_UNDERSCORE = re.compile(r"^HP_[0-9]{7}$")


def safety_rows(reading: SourceReading) -> ModuleResult:
    """Open Targets safety rows are copied with datasource, event id, direction and tissue; `dosing` is not read (section 4). Class C rows go to the panel."""
    out = ModuleResult()
    for row in _rows(reading, "safetyLiabilities"):
        datasource = _text(row, "datasource")
        klass = datasource_class(datasource)
        direction_raw = _text(row, "direction", required=False)
        direction = rules.ot_direction(direction_raw)
        direction_text = direction_raw.split("/")[0].lower() if direction != "direction_unknown" else "not in a recognised form"
        event, event_id, tissue = _text(row, "event"), _text(row, "eventId"), _text(row, "tissue", required=False) or "not given"
        statement = (
            f"Open Targets safety row: event {rules.safe_term(event)}, effect direction {rules.safe_term(direction_text)}, biosample {rules.safe_term(tissue)}."
        )
        if klass == "C":
            out.quarantined += 1
            out.panel_rows.append(
                {
                    "kind": "ot_safety_event",
                    "statement": statement,
                    "source": "Open Targets safetyLiabilities",
                    "pin": reading.pin,
                    "as_of_date": reading.released,
                }
            )
            continue
        organ_label = _text(row, "organ", required=False) or re.sub(r" system$", "", tissue)
        organ = {"label": organ_label[:80], **({"hpo": event_id} if _HPO_UNDERSCORE.match(event_id) else {})}
        out.flags.append(
            _candidate(
                "ot_safety_event",
                statement,
                source_name="Open Targets safetyLiabilities",
                reading=reading,
                as_of_date=reading.released,
                licence_class=klass,
                datasource=datasource,
                record_id=event_id,
                applies_to=direction,
                organ=organ,
            )
        )
    return out


def essentiality(reading: SourceReading) -> ModuleResult:
    """`isEssential` from Open Targets (DepMap inside; class D, UNVERIFIED). Essentiality in cultured cells is context, not an outcome."""
    out = ModuleResult()
    value = reading.blocks.get("isEssential")
    if isinstance(value, list) and len(value) == 1:
        value = value[0]
    if not isinstance(value, bool):
        raise ShapeError("isEssential is not a boolean")
    if value:
        statement = "Open Targets marks this gene as essential in cell-line screens (DepMap); essentiality in cultured cells is context, not an outcome."
        out.flags.append(
            _candidate(
                "essentiality",
                statement,
                source_name="Open Targets isEssential",
                reading=reading,
                as_of_date=reading.released,
                licence_class=datasource_class("depmap"),
                datasource="depmap",
            )
        )
    return out


def phewas(reading: SourceReading, params: Params, *, catalogue: str) -> ModuleResult:
    """GWAS Catalog and FinnGen rows count only when the variant lies inside the gene and the -log10 p reaches the threshold (section 4).

    Other rows are locus context and make no flag. Non-coding variants, and rows with no stated effect, carry `direction_unknown`. One flag per
    distinct variant and trait.
    """
    start, end = reading.context.get("gene_start"), reading.context.get("gene_end")
    if isinstance(start, bool) or isinstance(end, bool) or not isinstance(start, int) or not isinstance(end, int) or start > end:
        raise ShapeError("the gene region is missing, so the in-gene test cannot be made")
    out = ModuleResult()
    seen: set[tuple[str, str]] = set()
    klass = "B" if catalogue == "GWAS Catalog" else "D"
    for row in _rows(reading, "associations"):
        pos, mlogp = _int(row, "pos"), _num(row, "mlogp")
        if not (start <= pos <= end) or mlogp < params.phewas_mlogp_min:
            continue
        variant, trait = _text(row, "variant"), _text(row, "trait")
        if (variant, trait) in seen:
            continue
        seen.add((variant, trait))
        effect = _text(row, "effect", required=False)
        direction = effect if (row.get("consequence") == "coding" and effect in ("increase", "decrease")) else "direction_unknown"
        statement = (
            f"{catalogue} association inside the gene: {rules.safe_term(trait)}, variant {rules.safe_term(variant)}, genome-wide threshold met. "
            "A locus-level association; the direction of effect on this gene is not established."
        )
        organ_label = _text(row, "organ", required=False)
        out.flags.append(
            _candidate(
                "phewas_locus",
                statement,
                source_name=catalogue,
                reading=reading,
                as_of_date=reading.released,
                licence_class=klass,
                record_id=variant,
                applies_to=direction,
                counts={"mlogp": mlogp},
                organ={"label": organ_label[:80]} if organ_label else None,
            )
        )
    return out


# ------------------------------------------------------------------------------------------------------------------------------- compound modules


def label(reading: SourceReading, subject: Subject) -> ModuleResult:
    """Boxed-warning and contraindication headings with `set_id` and `effective_time`; the text is linked, never copied (section 4)."""
    out = ModuleResult()
    for row in _rows(reading, "labels"):
        if "boxed_warning_heading" not in row or "contraindication_headings" not in row:
            raise ShapeError("a label without the harmonised block is not 'no boxed warning'")
        set_id, effective = _text(row, "set_id"), _text(row, "effective_time")
        if not rules.is_record_date(effective):
            raise ShapeError("effective_time is not a date")
        heading = row["boxed_warning_heading"]
        if heading is not None:
            out.flags.append(
                _candidate(
                    "label_boxed",
                    f"Boxed warning heading on the current US label: {rules.safe_term(str(heading))}.",
                    source_name="openFDA drug label",
                    reading=reading,
                    as_of_date=effective,
                    licence_class="A",
                    record_id=set_id,
                    severity=("source_stated", "boxed warning"),
                    join=reading.join,
                    regulatory_ref="REG1",
                )
            )
        contraindications = row["contraindication_headings"]
        if not isinstance(contraindications, list):
            raise ShapeError("contraindication_headings is not a list")
        for text in contraindications:
            out.flags.append(
                _candidate(
                    "label_contraindication",
                    f"Contraindication heading on the current US label: {rules.safe_term(str(text))}.",
                    source_name="openFDA drug label",
                    reading=reading,
                    as_of_date=effective,
                    licence_class="A",
                    record_id=set_id,
                    severity=("source_stated", "contraindication"),
                    join=reading.join,
                )
            )
    return out


def submissions(reading: SourceReading, as_of: Optional[str]) -> ModuleResult:
    """Drugs@FDA submissions carry dated class codes (LABELING 8, REMS 7). They are reported as submissions: whether a REMS is active is UNVERIFIED."""
    by_app: dict[str, dict[str, list[str]]] = {}
    for row in _rows(reading, "submissions"):
        date_text = _text(row, "date")
        if not rules.is_record_date(date_text):
            raise ShapeError("a submission date is not a date")
        if as_of is not None and not rules.known_by(date_text, as_of):
            continue  # section 6: submissions are kept up to the as-of date
        code = _text(row, "class_code")
        if code in ("REMS", "LABELING"):
            by_app.setdefault(_text(row, "application_number"), {}).setdefault(code, []).append(date_text)
    out = ModuleResult()
    for app in sorted(by_app):
        groups = by_app[app]
        for code, kind, count_key, tail in (
            ("REMS", "rems_submission", "rems_class_submissions", "whether a REMS is active is not read from that record"),
            ("LABELING", "label_change", "labeling_class_submissions", "the content of the changes is not read from that record"),
        ):
            dates = groups.get(code)
            if not dates:
                continue
            n = len(dates)
            statement = f"Drugs@FDA lists {n} submission{'' if n == 1 else 's'} of class {code} on this application; {tail}."
            out.flags.append(
                _candidate(
                    kind,
                    statement,
                    source_name="Drugs@FDA",
                    reading=reading,
                    as_of_date=max(dates),
                    licence_class="A",
                    record_id=app,
                    counts={count_key: n},
                    join=reading.join,
                )
            )
    return out


# Keyword rules for the stop reason (section 4: "classed by keyword rules (safety, efficacy, business, other) with a reviewed sample"). The keyword list is
# this package's own pick (UNVERIFIED) and the reviewed sample does not exist: the rules only decide what is shown, they are not evidence.
_SAFETY_PHRASE = re.compile(
    r"liver enzyme elevations?|elevated liver enzymes|hepatotox\w*|toxicit\w*|adverse (?:events?|effects?|reactions?)|safety(?: concerns?| signals?| issues?)?|"
    r"serious [a-z]+|deaths?|cardiac [a-z]+|qt [a-z]+",
    re.I,
)
_EFFICACY_PHRASE = re.compile(r"efficacy|futility|lack of (?:benefit|effect)|no benefit", re.I)
_BUSINESS_PHRASE = re.compile(r"business|funding|sponsor decision|strategic|commercial|enrol?lment|recruit", re.I)
STOPPED_STATUSES = ("TERMINATED", "WITHDRAWN", "SUSPENDED")


def classify_stop_reason(text: str) -> tuple[str, str]:
    """(class, matched phrase) for a `whyStopped` text: safety, efficacy, business or other. Safety is checked first, so a mixed reason is not hidden."""
    for name, pattern in (("safety", _SAFETY_PHRASE), ("efficacy", _EFFICACY_PHRASE), ("business", _BUSINESS_PHRASE)):
        match = pattern.search(text)
        if match:
            return name, match.group(0)
    return "other", ""


def trials(reading: SourceReading) -> ModuleResult:
    """Terminated, withdrawn or suspended trials with a safety-class stop reason, and raw serious-event counts from posted result groups."""
    out = ModuleResult()
    for row in _rows(reading, "studies"):
        nct, verified = _text(row, "nctId"), _text(row, "statusVerifiedDate")
        if not rules.is_record_date(verified):
            raise ShapeError("statusVerifiedDate is not a date")
        status = _text(row, "overallStatus")
        why = _text(row, "whyStopped", required=False)
        if status in STOPPED_STATUSES and why:
            klass, phrase = classify_stop_reason(why)
            if klass == "safety":
                statement = f"Registered trial {status.lower()}; the sponsor's stated reason mentions {rules.safe_term(phrase.lower())}."
                out.flags.append(
                    _candidate(
                        "trial_stop_safety",
                        statement,
                        source_name="ClinicalTrials.gov",
                        reading=reading,
                        as_of_date=verified,
                        licence_class="D",
                        record_id=nct,
                        join=reading.join,
                    )
                )
        groups = row.get("resultsGroups", [])
        if not isinstance(groups, list):
            raise ShapeError("resultsGroups is not a list")
        for group in groups:
            if not isinstance(group, dict):
                raise ShapeError("a results group is not an object")
            affected, at_risk = _int(group, "affected"), _int(group, "at_risk")
            if affected > 0:
                statement = (
                    f"Posted results for a registered trial: {affected} of {at_risk} participants in one group had serious adverse events. "
                    "Raw counts from one group; event terms are not given and no rate is implied."
                )
                out.flags.append(
                    _candidate(
                        "trial_serious_events",
                        statement,
                        source_name="ClinicalTrials.gov",
                        reading=reading,
                        as_of_date=verified,
                        licence_class="D",
                        record_id=nct,
                        counts={"participants_with_serious_events": affected, "participants_in_group": at_risk},
                        join=reading.join,
                    )
                )
    return out


OT_VIEW_ID_TOKEN = "{OT_VIEW_ID}"


def faers_open_targets(reading: SourceReading, params: Params, subject: Subject) -> ModuleResult:
    """View 1: Open Targets' `logLR` against `criticalValue` (reading above it as significant is the spec's own interpretation). Never merged with view 2."""
    out = ModuleResult()
    block = reading.blocks.get("adverseEvents")
    if not isinstance(block, dict):
        raise ShapeError("adverseEvents is not an object")
    critical = _num(block, "criticalValue")
    rows = block.get("rows")
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise ShapeError("adverseEvents rows are not a list of rows")
    eligible = [r for r in rows if _num(r, "logLR") > critical and _int(r, "count") >= params.faers_min_reports]
    if eligible:
        top = sorted(eligible, key=lambda r: (-_num(r, "logLR"), _text(r, "name")))[0]
        statement = (
            f"Top reaction term by Open Targets significance: {rules.safe_term(_text(top, 'name'))}. Unvalidated spontaneous reports with no denominator."
        )
        record = subject.compound.chembl_id if subject.compound and subject.compound.chembl_id else None
        out.flags.append(
            _candidate(
                "faers_signal",
                statement,
                source_name="Open Targets adverseEvents (FAERS-derived)",
                reading=reading,
                as_of_date=reading.released,
                licence_class=datasource_class("faers"),
                record_id=record,
                counts={"reports": _int(top, "count"), "ot_logLR": _num(top, "logLR"), "ot_criticalValue": critical},
                join=reading.join,
            )
        )
    return out


def faers_raw(reading: SourceReading, params: Params, subject: Subject, *, beside_open_targets: bool) -> ModuleResult:
    """View 2: openFDA raw report counts by term, minimum `faers_min_reports` (after Evans 2001, "my pick"). No denominator, so no rate."""
    out = ModuleResult()
    rows = _rows(reading, "reactions")
    eligible = [r for r in rows if _int(r, "count") >= params.faers_min_reports]
    if eligible:
        top = sorted(eligible, key=lambda r: (-_int(r, "count"), _text(r, "term")))[0]
        tail = f"shown beside {OT_VIEW_ID_TOKEN}, never merged with it" if beside_open_targets else "never merged with another view"
        statement = f"Top reaction term by raw count: {rules.safe_term(_text(top, 'term'))}. Raw-count order is not an order of severity, and is {tail}."
        out.flags.append(
            _candidate(
                "faers_signal",
                statement,
                source_name="openFDA drug event",
                reading=reading,
                as_of_date=_last_updated(reading),
                licence_class="A",
                record_id=f"name:{subject.name}",
                counts={"reports": _int(top, "count"), "reports_all_terms": reading.total_rows},
                join="name_only",
            )
        )
    return out


def _last_updated(reading: SourceReading) -> str:
    return reading.released


def chembl_panel(reading: SourceReading) -> ModuleResult:
    """ChEMBL safety-assay records and withdrawal fields enter the share-alike panel only (class C; section 4)."""
    out = ModuleResult()
    for block, kind in (("safety_assays", "in_vitro_liability"), ("withdrawn", "withdrawal")):
        for row in _rows(reading, block):
            text = rules.safe_term(_text(row, "label"))
            out.panel_rows.append(
                {"kind": kind, "statement": f"ChEMBL record: {text}.", "source": "ChEMBL", "pin": reading.pin, "as_of_date": reading.released}
            )
            out.quarantined += 1
    return out
