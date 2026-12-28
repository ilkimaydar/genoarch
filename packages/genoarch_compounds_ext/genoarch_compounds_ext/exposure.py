"""14a and 12a exposure views (SB10-14 label rung, SB10-16 measured and calculated rungs, SB10-19 exposure assembly; SB10 sections 2, 4, 5).

One engine, two views (decision SB10-D1, default). The ladder for one compound and one tissue is label, then measured, then calculated, then predicted:

1. `label`: sentences of a US label's pharmacokinetics and clinical-pharmacology sections that state brain or cerebrospinal-fluid entry. A sentence is a
   statement only if it names the barrier or the fluid together with a crossing or a level word. A negator turns it into "limited". A sentence that names an
   animal species never sets the direction. Two labels that disagree give `mixed_stated` and the coverage status `CONFLICT`; nothing is averaged.
   The as-of rule: a label is usable only if its `effective_time` is at or before D; otherwise the rung is refused.
2. `measured`: rows of the pinned assay-class list only, from the share-alike panel (off by default, decision S11-D1 and OD-017).
3. `calculated`: the pre-computed property block. It is a calculation, not a measurement.
4. `predicted`: read from a supplied table, only for the audited `bbb` endpoint, and only in a similarity band whose audit passed the serving rule. The model is
   not run here (SB10-17 is not built); the allow-listed column is the only one that is read and the toxicity columns are dropped in memory.

The output never combines the four into a score and never ranks. It does not say that a compound is safe or that it reaches any place in a person.
Research use only.
Inputs are integration shims named after the stage; the field names follow the SB10 example input and are UNVERIFIED against live label or assay tables.
"""

import json
import re
from collections import defaultdict
from typing import Any, Dict, List, Optional, Sequence, Tuple

from pydantic import BaseModel, ConfigDict, Field

from . import registry, vocab
from .defaults import DEFAULTS, Settings, assumption_rows, require_built
from .guard import assert_valid

_ID = r"^[A-Za-z0-9][A-Za-z0-9_.:/#-]{0,127}$"
_DATE = r"^\d{4}-\d{2}-\d{2}$"

# --- the label lexicon: families named in the reference engine of SB10_examples (UNVERIFIED as clinical text mining; SB10-15 measures it) -----------------
BBB = r"blood[- ]brain barrier|\bbbb\b"
CSF = r"cerebrospinal fluid|\bcsf\b"
CROSS = r"\b(?:cross|crosses|crossed|penetrate|penetrates|penetrated|enter|enters|entered)\b"
LEVEL = r"\b(?:concentration|concentrations|level|levels|ratio|ratios)\b"
NEGATOR = r"\b(?:poorly|limited|minimal|slight|negligible|low|only small|small quantities|small amounts|does not|do not|did not|not)\b"
ANIMAL = r"\b(?:rat|rats|mouse|mice|dog|dogs|rabbit|rabbits|monkey|monkeys|animal|animals|preclinical)\b"
HUMAN = r"\b(?:human|humans|patient|patients|subject|subjects|volunteer|volunteers|adult|adults|children|healthy)\b"
SECTIONS = ("pharmacokinetics", "clinical_pharmacology")  # SB10 section 4: only these two label sections are read

SERVED_ENDPOINT = "BBB_Martins"  # the one allow-listed model column of the SB10 example (the endpoint id is `bbb`, SB10 section 2)


class _Shim(BaseModel):
    """Integration shim base: reads the fields it names, ignores the rest, and never repeats an input value in an error."""

    model_config = ConfigDict(frozen=True, extra="ignore", hide_input_in_errors=True)


class ExposureError(ValueError):
    """An input the engine cannot use. The message is a code and never repeats a value."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class LabelRecord(_Shim):
    """One US label version: set id, effective time and the section texts (integration shim for openFDA label fields, UNVERIFIED)."""

    set_id: str = Field(pattern=_ID)
    effective_time: str = Field(pattern=_DATE)
    sections: Dict[str, str] = Field(default_factory=dict)


class MeasuredRow(_Shim):
    """One measured brain-exposure row of a pinned assay class (integration shim for the ChEMBL panel rows)."""

    assay_class: str = Field(pattern=_ID)
    doc: str = Field(pattern=_ID)
    year: int = Field(ge=1900, le=2200)


class Calculated(_Shim):
    """The calculated property block (SB10 section 2 `Calculated`)."""

    mw: float
    alogp: float
    psa: float
    hba: int
    hbd: int
    rtb: int
    ro5_violations: int


class CompoundIn(_Shim):
    """One compound of the working set with its label, measured and calculated inputs and its similarity to the audited domain."""

    approved: Optional[bool] = None
    max_sim: float = Field(ge=0.0, le=1.0)
    labels: List[LabelRecord] = Field(default_factory=list)
    measured: List[MeasuredRow] = Field(default_factory=list)
    calculated: Calculated


class Band(_Shim):
    """One similarity band of an audit: its bounds and the lower bounds of its audited metrics."""

    band: str
    lo: float
    hi: float
    n: int
    mcc_lo: float
    gain_lo: float


class AuditIn(_Shim):
    """A supplied audit of the `bbb` endpoint: its pin and bands. This package does not run an audit of a model."""

    pin: str = Field(pattern=_ID)
    bands: List[Band]


class ModelIn(_Shim):
    """The model pin of the supplied prediction table."""

    name: str
    version: str
    pin: str
    pin_date: str = Field(pattern=_DATE)


class ServingRule(_Shim):
    """The serving rule of SB10 section 4 (`mcc_lo` at least 0.40 and `gain_lo` above zero are the spec's picks)."""

    mcc_lo_min: float = vocab.SERVING_MCC_LOWER_MIN
    gain_lo_min: float = vocab.SERVING_GAIN_LOWER_MIN


class TissueIn(_Shim):
    """The tissue of the run. Only the brain is supported in v1 (SB10 section 4); any other tissue gives `tissue_not_supported` rows."""

    id: str = Field(pattern=_ID)
    label: str
    supported: bool


class ExposureInput(_Shim):
    """Everything the exposure engine reads: tissue, model, serving rule, audit, allow list, pinned assay classes, compounds and the supplied
    prediction table."""

    tissue: TissueIn
    model: ModelIn
    serving_rule: ServingRule = ServingRule()
    audit: Optional[AuditIn] = None
    allow_list: List[str] = Field(default_factory=list)
    pinned_assay_classes: List[str] = Field(default_factory=list)
    compounds: Dict[str, CompoundIn]
    raw_model_output: Dict[str, Dict[str, Any]] = Field(default_factory=dict)


def sentences(text: str) -> List[Tuple[int, int, str]]:
    """Sentence spans of a section text: (start, end, text) with offsets into that text."""
    out = []
    for match in re.finditer(r"[^.!?]+[.!?]?", text):
        raw = match.group(0)
        lead = len(raw) - len(raw.lstrip())
        sentence = raw.strip()
        if sentence:
            out.append((match.start() + lead, match.start() + lead + len(sentence), sentence))
    return out


def classify_sentence(sentence: str) -> Optional[str]:
    """The statement class of one sentence, or None when it states nothing about the barrier or the fluid."""
    has_bbb, has_csf = re.search(BBB, sentence, re.I), re.search(CSF, sentence, re.I)
    if (has_bbb and re.search(CROSS, sentence, re.I)) or (has_csf and re.search(LEVEL, sentence, re.I)):
        if re.search(NEGATOR, sentence, re.I):
            return "limited_penetration_stated"
        return "crosses_stated" if has_bbb else "csf_level_stated"
    return None


def species_of(sentence: str) -> str:
    """`animal` when an animal word is present (animal-only text never sets the direction), else `human` when a human word is present, else `unstated`."""
    if re.search(ANIMAL, sentence, re.I):
        return "animal"
    if re.search(HUMAN, sentence, re.I):
        return "human"
    return "unstated"


def label_statements(labels: Sequence[LabelRecord]) -> List[Dict[str, Any]]:
    """The statements of the usable labels, each with its offsets in the section text."""
    found = []
    for label in labels:
        for section in SECTIONS:
            for start, end, sentence in sentences(label.sections.get(section, "")):
                cls = classify_sentence(sentence)
                if cls:
                    found.append(
                        {
                            "class": cls,
                            "species": species_of(sentence),
                            "set_id": label.set_id,
                            "section": section,
                            "offset": [start, end],
                            "effective_time": label.effective_time,
                        }
                    )
    return found


def label_direction(statements: Sequence[Dict[str, Any]]) -> Tuple[Optional[str], bool]:
    """(direction, conflict). Only human or unstated statements set the direction; reach and limit together give `mixed_stated` and a conflict."""
    setting = [s for s in statements if s["species"] in ("human", "unstated")]
    reach = any(s["class"] in ("crosses_stated", "csf_level_stated") for s in setting)
    limited = any(s["class"] == "limited_penetration_stated" for s in setting)
    if reach and limited:
        return "mixed_stated", True
    if reach:
        return "reach_stated", False
    if limited:
        return "limited_stated", False
    return None, False


def band_of(audit: AuditIn, sim: float) -> Optional[Band]:
    """The audit band that holds a similarity value (the top band includes 1.0)."""
    for band in audit.bands:
        if band.lo <= sim < band.hi or (band.hi >= 1.0 and sim == 1.0):
            return band
    return None


def served(band: Band, rule: ServingRule) -> bool:
    """The serving rule of SB10 section 4: both lower bounds must clear the thresholds."""
    return band.mcc_lo >= rule.mcc_lo_min and band.gain_lo > rule.gain_lo_min


def endpoint_status(audit: Optional[AuditIn], rule: ServingRule) -> str:
    """`not_audited` without an audit, `audited_served` when any band is served, else `audit_failed` (SB10 section 4)."""
    if audit is None:
        return "not_audited"
    return "audited_served" if any(served(b, rule) for b in audit.bands) else "audit_failed"


def _lane_state(settings: Settings) -> bool:
    return bool(settings.share_alike_panel)


def rungs(inp: ExposureInput, compound: str, *, asof: Optional[str], settings: Settings) -> Dict[str, Any]:
    """The four rungs for one compound as plain states (the views read these)."""
    item = inp.compounds.get(compound)
    if item is None:
        raise ExposureError("COMPOUND_NOT_IN_INPUT")  # a closed code: the id is not repeated (VER22-020); 14a answers with a typed record before this point
    lane = _lane_state(settings)
    rule = inp.serving_rule
    res: Dict[str, Any] = {}
    if not item.labels:
        res["label"] = {"state": "no_us_label"}
    else:
        usable = [lab for lab in item.labels if not asof or lab.effective_time <= asof]
        if not usable:
            res["label"] = {"state": "refused"}
        else:
            stmts = label_statements(usable)
            direction, conflict = label_direction(stmts)
            res["label"] = {"state": "read", "n_labels": len(usable), "statements": stmts, "direction": direction, "conflict": conflict}
    if not lane:
        res["measured"] = {"state": "licence"}
        res["calculated"] = {"state": "licence"}
    else:
        rows = [m for m in item.measured if m.assay_class in inp.pinned_assay_classes and (not asof or m.year <= int(asof[:4]))]
        by_class: Dict[str, set] = defaultdict(set)
        for row in rows:
            by_class[row.assay_class].add(row.doc)
        res["measured"] = {
            "state": "rows" if rows else "none",
            "blocks": [{"assay_class": k, "n_documents": len(v), "doc_keys": sorted(v)} for k, v in sorted(by_class.items())],
        }
        res["calculated"] = {"state": "ok", "block": dict(kind="calculated", **item.calculated.model_dump())}
    audit = inp.audit if settings.prediction_lane else None
    status = endpoint_status(audit, rule)
    if not lane:
        res["predicted"] = {"state": "licence", "endpoint_status": status}
    elif asof and asof < inp.model.pin_date and settings.prediction_lane:
        res["predicted"] = {"state": "refused", "endpoint_status": status}
    elif status != "audited_served" or audit is None:
        res["predicted"] = {"state": "endpoint_not_audited", "endpoint_status": status}
    else:
        if set(inp.allow_list) - {SERVED_ENDPOINT}:
            raise ExposureError("ALLOW_LIST_NOT_ALLOWED")  # SB10 section 4: only the `bbb` endpoint; every other column is dropped in memory
        raw = inp.raw_model_output.get(compound, {})
        cls = {k: raw[k] for k in inp.allow_list if k in raw}.get(SERVED_ENDPOINT)
        band = band_of(audit, item.max_sim)
        if cls not in ("BBB+", "BBB-") or band is None:
            res["predicted"] = {"state": "endpoint_not_audited", "endpoint_status": status}
        else:
            domain = {"max_sim": item.max_sim, "band": band.band, "served": served(band, rule)}
            if not domain["served"]:
                res["predicted"] = {"state": "out_of_domain", "domain": domain, "bandrow": band.model_dump(), "endpoint_status": status}
            else:
                res["predicted"] = {
                    "state": "ok",
                    "endpoint_status": status,
                    "block": {
                        "endpoint": "bbb",
                        "class": cls,
                        "kind": "predicted",
                        "model": {"name": inp.model.name, "version": inp.model.version, "pin": inp.model.pin},
                        "domain": domain,
                        "audit": {"status": "passed", "pin": audit.pin},
                    },
                }
    return res


def coverage_row(source: str, status: str, reason: Optional[str] = None) -> Dict[str, Any]:
    """One coverage row; a gap row carries the fixed gap sentence built from the closed tables (SB10 section 5)."""
    row: Dict[str, Any] = {"source": source, "status": status}
    if reason:
        row["reason"] = reason
    if status in ("NOT_ASSESSABLE", "NOT_ASSESSED_LICENCE", "NOT_ASSESSED_ERROR"):
        row["message"] = registry.gap_message(source, reason or "")
    return row


def gap_record_14a(compound: str, tissue: TissueIn, reason: str) -> Dict[str, Any]:
    """A 14a record with no basis and a typed gap row for each source: a tissue that is not supported, or a compound that the input does not hold."""
    return {
        "compound": {"parent_chembl": compound},
        "status": "COMPLETED",
        "flags": [],
        "exposure": {"tissue": tissue.label, "basis": "none", "direction": "not_stated"},
        "coverage": [coverage_row(s, "NOT_ASSESSABLE", reason) for s in vocab.COVERAGE_SOURCES],
    }


def view_14a_compound(res: Dict[str, Any], compound: str, tissue: TissueIn) -> Dict[str, Any]:
    """The 14a record of one compound from its rungs (the basis is the highest rung that answered; nothing is combined)."""
    if not tissue.supported:
        return gap_record_14a(compound, tissue, "tissue_not_supported")
    lab, mea, cal, pre = res["label"], res["measured"], res["calculated"], res["predicted"]
    exp: Dict[str, Any] = {"tissue": tissue.label}
    label_direction_value = lab.get("direction") if lab["state"] == "read" else None
    if label_direction_value:
        exp["basis"], exp["direction"] = "label", label_direction_value
    elif mea["state"] == "rows":
        exp["basis"], exp["direction"] = "measured", "measured_unclassified"
    elif pre["state"] == "ok":
        exp["basis"] = "predicted_only"
        exp["direction"] = "predicted_reach" if pre["block"]["class"] == "BBB+" else "predicted_limited"
    elif cal["state"] == "ok":
        exp["basis"], exp["direction"] = "calculated_only", "not_stated"
    else:
        exp["basis"], exp["direction"] = "none", "not_stated"
    if lab["state"] == "read":
        exp["label"] = {"n_labels": lab["n_labels"], "conflict": lab["conflict"], "statements": lab["statements"]}
    if mea["state"] == "rows":
        exp["measured"] = mea["blocks"]
    if cal["state"] == "ok":
        exp["calculated"] = cal["block"]
    if exp["basis"] == "predicted_only":
        exp["predicted"] = pre["block"]
    cov: List[Dict[str, Any]] = []
    if lab["state"] == "no_us_label":
        cov.append(coverage_row("label_pk", "NOT_ASSESSABLE", "no_us_label"))
    elif lab["state"] == "refused":
        cov.append(coverage_row("label_pk", "NOT_ASSESSABLE", "no_historical_release"))
    elif lab["conflict"]:
        cov.append({"source": "label_pk", "status": "CONFLICT", "reason": "labels_disagree"})
    else:
        cov.append({"source": "label_pk", "status": "ASSESSED"})
    if mea["state"] == "licence":
        cov.append(coverage_row("measured_exposure", "NOT_ASSESSED_LICENCE", "share_alike_panel_off"))
    elif mea["state"] == "none":
        cov.append(coverage_row("measured_exposure", "NOT_ASSESSABLE", "no_measured_row"))
    else:
        cov.append({"source": "measured_exposure", "status": "ASSESSED"})
    if cal["state"] == "licence":
        cov.append(coverage_row("calculated_properties", "NOT_ASSESSED_LICENCE", "share_alike_panel_off"))
    else:
        cov.append({"source": "calculated_properties", "status": "ASSESSED"})
    if exp["basis"] in ("label", "measured"):
        cov.append({"source": "predicted_bbb", "status": "NOT_APPLICABLE", "reason": "higher_rung_answered"})
    elif pre["state"] == "licence":
        cov.append(coverage_row("predicted_bbb", "NOT_ASSESSED_LICENCE", "share_alike_panel_off"))
    elif pre["state"] == "refused":
        cov.append(coverage_row("predicted_bbb", "NOT_ASSESSABLE", "no_historical_release"))
    elif pre["state"] == "endpoint_not_audited":
        cov.append(coverage_row("predicted_bbb", "NOT_ASSESSABLE", "endpoint_not_audited"))
    elif pre["state"] == "out_of_domain":
        cov.append(coverage_row("predicted_bbb", "NOT_ASSESSABLE", "out_of_domain"))
    else:
        cov.append({"source": "predicted_bbb", "status": "ASSESSED"})
    return {"compound": {"parent_chembl": compound}, "status": "COMPLETED", "flags": [], "exposure": exp, "coverage": cov}


def resources_for(inp: ExposureInput, pins: Dict[str, str]) -> List[Dict[str, str]]:
    """The resource rows of an exposure output: label snapshot (class A), ChEMBL release (class C) and the model version (class D); the classes are
    the spec's."""
    retrieved = pins["retrieved"]
    return [
        {"name": "openfda_label", "version": pins["label_snapshot"], "retrieved": retrieved, "licence_class": "A"},
        {"name": "chembl", "version": pins["chembl_release"], "retrieved": retrieved, "licence_class": "C"},
        {"name": "admet_model", "version": inp.model.version, "retrieved": retrieved, "licence_class": "D"},
    ]


def _check_pins(pins: Dict[str, str]) -> None:
    for name in ("label_snapshot", "chembl_release", "retrieved"):
        if not pins.get(name):
            raise ExposureError("PIN_MISSING")


def _header(view: str, asof: Optional[str], inp: ExposureInput, pins: Dict[str, str]) -> Dict[str, Any]:
    return {
        "stage": vocab.STAGE_EXPOSURE,
        "view": view,
        "notice": registry.notice_for(view),
        "asof": {"mode": "approximate", "date": asof} if asof else {"mode": "none"},
        "resources": resources_for(inp, pins),
        "risk_ledger": {"stage": vocab.STAGE_EXPOSURE, "guarantee": "none", "alpha_spent": None},
    }


def build_14a(
    inp: ExposureInput,
    working_set: Sequence[str],
    *,
    pins: Dict[str, str],
    asof: Optional[str] = None,
    settings: Settings = DEFAULTS,
) -> Dict[str, Any]:
    """The 14a output (SB10 section 2 `Out14a`): per compound the highest answering rung and a coverage row for each source. No flag, no abstention
    key, no rank."""
    require_built(settings)
    _check_pins(pins)
    out = _header("14a", asof, inp, pins)
    out["status"] = "COMPLETED"
    out["tissue"] = inp.tissue.model_dump()
    out["compounds"] = [
        view_14a_compound(rungs(inp, c, asof=asof, settings=settings), c, inp.tissue)
        if c in inp.compounds
        else gap_record_14a(c, inp.tissue, "tissue_not_supported" if not inp.tissue.supported else "compound_not_in_input")
        for c in sorted(set(working_set))
    ]
    if len(out["compounds"]) < 3:
        out["statement"] = registry.statement("compounds")
    out["default_assumed"] = assumption_rows(settings, ("share_alike_panel", "prediction_lane", "toxicity_in_12a", "engine_shape"))
    assert_valid("14a", out)
    return out


def build_12a(
    inp: ExposureInput,
    working_set: Sequence[str],
    *,
    pins: Dict[str, str],
    asof: Optional[str] = None,
    settings: Settings = DEFAULTS,
) -> Dict[str, Any]:
    """The 12a output (SB10 section 2 `Out12a`): the calculated block and, only inside an audited served band, the predicted class; otherwise a
    typed abstention."""
    require_built(settings)
    _check_pins(pins)
    status = endpoint_status(inp.audit if settings.prediction_lane else None, inp.serving_rule)
    out = _header("12a", asof, inp, pins)
    out.update({"verdict": "completed", "abstentions": [], "endpoints": [{"id": "bbb", "status": status}], "compounds": []})
    out["default_assumed"] = assumption_rows(settings, ("share_alike_panel", "prediction_lane", "toxicity_in_12a", "engine_shape"))
    if not _lane_state(settings):
        out["verdict"] = "abstained"
        out["abstentions"].append(registry.abstention12("NOT_ASSESSED_LICENCE", "target"))
        assert_valid("12a", out)
        return out
    for compound in sorted(set(working_set)):
        res = rungs(inp, compound, asof=asof, settings=settings)
        entry: Dict[str, Any] = {"compound": {"parent_chembl": compound}, "predicted": [], "abstentions": []}
        if res["calculated"]["state"] == "ok":
            entry["calculated"] = res["calculated"]["block"]
        pre = res["predicted"]
        if pre["state"] == "ok":
            entry["predicted"].append(pre["block"])
        elif pre["state"] == "out_of_domain":
            band = pre["bandrow"]
            reason = "did not reach the serving rule (lower bound %.2f; %.2f needed)" % (band["mcc_lo"], inp.serving_rule.mcc_lo_min)
            entry["abstentions"].append(
                registry.abstention12(
                    "ADMET_OUT_OF_DOMAIN",
                    "compound",
                    compound=compound,
                    endpoint="blood-brain barrier class",
                    sim="%.2f" % pre["domain"]["max_sim"],
                    reason=reason,
                )
            )
        else:
            shown = pre["endpoint_status"] if pre["state"] == "endpoint_not_audited" else "no model version for the chosen date"
            entry["abstentions"].append(registry.abstention12("ADMET_ENDPOINT_NOT_AUDITED", "compound", endpoint="blood-brain barrier class", status=shown))
        out["compounds"].append(entry)
    if len(out["compounds"]) < 3:
        out["statement"] = registry.statement("compounds")
    assert_valid("12a", out)
    return out


def lay_view_14a(out: Dict[str, Any]) -> str:
    """The plain-text view of a 14a output: the notice, one fixed direction sentence per compound, and the fixed statement when it is there (SB10 section 5)."""
    lines = [out["notice"]]
    for item in out["compounds"]:
        lines.append(
            registry.render(
                "lay.exposure_line",
                compound=item["compound"]["parent_chembl"],
                direction_text=registry.TEMPLATES[f"direction_text.{item['exposure']['direction']}"],
            )
        )
    if "statement" in out:
        lines.append(out["statement"]["text"])
    return "\n".join(lines)


def lay_digest(out: Dict[str, Any]) -> str:
    """The SHA-256 of the lay view as the reference outputs of SB10_examples define it: of the compact JSON encoding of the text (it carries one
    for `14a_base`)."""
    return registry.sha256_text(json.dumps(lay_view_14a(out), separators=(",", ":"), ensure_ascii=False))
