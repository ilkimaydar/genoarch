"""Sub-step 4a: mitochondrial criteria that can be assessed from an external caller's output (SB3 sections 2, 4a, 5 and 7; backlog SB3-02 to SB3-05).

Three stages in one pure function, `run_4a`: `mt_ingest` (reference check, ids, field mapping), `mt_qc` (heteroplasmy class, site flags, contamination gate)
and `mt_evidence` (PVS1 for deletions, PM2, BA1 and BS1 from an injected frequency table, person-entered forms). The module imports calls and never makes them.
The output is S04-shaped evidence with `points` always None: S04 combines the codes under `acmg2015_combining` and `spec_id`, and no points are shown.
Heteroplasmy is shown with its class and tissue; no heteroplasmy threshold is inferred (SB3 section 4a). It never calls the network or a clock.
"""

from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from .common import RUO_NOTICE, Abstention, digest_of, dump, make_abstention, parse_date
from .mt_forms import validate_form
from .mt_models import (
    Evidence,
    Freq,
    FrequencyTable,
    GeneSpan,
    Hf,
    Modality,
    MtCall,
    MtVariant,
    S4aInput,
    S4aOutput,
    S20ChrMEvent,
    ToS04,
)
from .mt_reference import contains, hgvs_m, hgvs_m_deletion, mt_id, reference_state, shrink, span
from .mt_spec import (
    BA1_ABOVE,
    BS1_FROM,
    COMBINING_RULESET,
    FREQUENCY_CODES,
    HETEROPLASMIC_FROM,
    HOMOPLASMIC_ABOVE,
    PERSON_ENTERED,
    PM2_BELOW,
    PREDICTOR_FOR_LOCUS,
    SITE_FLAGS,
    SPEC_ID,
    ruleset_digest,
)

_CALL_FIELDS = ("pos", "ref", "alt", "hf", "depth", "tissue", "filters")
_REFERENCE_MESSAGES = {
    "MT_REFERENCE_UNSUPPORTED": (
        "This chrM call uses a 16,571 bp reference (UCSC hg19). Mitochondrial interpretation needs the 16,569 bp rCRS, so it was not run."
    ),
    "MT_REFERENCE_UNKNOWN": "This chrM call uses a reference of unknown length. Mitochondrial interpretation needs the 16,569 bp rCRS, so it was not run.",
}


# ----------------------------------------------------------------------------- intake
def apply_field_map(row: Mapping[str, Any], field_map: Optional[Mapping[str, str]] = None) -> Dict[str, Any]:
    """Rename one caller record to the call field names (`field_map` is call field -> caller field; the names a real caller uses are UNVERIFIED).

    Text values are converted: pos and depth to whole numbers, hf to a float, filters (`;` or `,` separated) to a list.
    A missing pos, ref or alt is a ValueError.
    """
    mapping = dict(field_map or {})
    out: Dict[str, Any] = {}
    for name in _CALL_FIELDS:
        source = mapping.get(name, name)
        if source in row and row[source] not in (None, ""):
            out[name] = row[source]
    for required in ("pos", "ref", "alt"):
        if required not in out:
            raise ValueError(f"the caller record has no {required} field (check the field map)")
    try:
        out["pos"] = int(out["pos"])
        if "depth" in out:
            out["depth"] = int(out["depth"])
        if "hf" in out:
            out["hf"] = float(out["hf"])
    except (TypeError, ValueError) as exc:
        raise ValueError("pos and depth must be whole numbers and hf a number") from exc
    if "filters" in out and isinstance(out["filters"], str):
        out["filters"] = [part.strip() for part in out["filters"].replace(",", ";").split(";") if part.strip()]
    return out


# ----------------------------------------------------------------------------- reference rules (same rules as the SB3 example checks)
def hf_class(hf: Optional[float]) -> str:
    """Heteroplasmy class: homoplasmic above 0.95, heteroplasmic from 0.10, below_floor under it; `hf_unknown` with no caller value (SB3 sections 4a, 7)."""
    if hf is None:
        return "hf_unknown"
    return "homoplasmic" if hf > HOMOPLASMIC_ABOVE else ("heteroplasmic" if hf >= HETEROPLASMIC_FROM else "below_floor")


def pm2_state(ac: Optional[int], n: Optional[int], cls: str) -> str:
    """PM2 Supporting needs a frequency under 0.00002; withheld below the floor, with no heteroplasmy value, or with no frequency (SB3 sections 4a, 7)."""
    if cls == "below_floor":
        return "withheld_below_floor"
    if cls == "hf_unknown":
        return "withheld_hf_unknown"
    if ac is None or n is None:
        return "withheld_no_frequency"
    return "PM2_Supporting" if ac / n < PM2_BELOW else "none"


def freq_benign(af: float, marker_in_own_haplogroup: bool) -> str:
    """BA1 above 1 percent or for a marker of the sample's own haplogroup; BS1 from 0.5 percent up to and including 1 percent."""
    if marker_in_own_haplogroup or af > BA1_ABOVE:
        return "BA1"
    return "BS1_Strong" if af >= BS1_FROM else "none"


def pvs1_deletion(start: int, end: int, hf: Optional[float], genes: Sequence[GeneSpan], ci_start: int = 0, ci_end: int = 0) -> Tuple[str, List[str]]:
    """PVS1 Very Strong for a heteroplasmic deletion that completely contains at least one gene (control regions are not genes).

    Above 95 percent: no PVS1 and a check-the-call flag. No heteroplasmy value: withheld. With breakpoint uncertainty the gene must lie in the inner interval.
    """
    if hf is None:
        return "withheld_hf_unknown", ["HF_UNKNOWN"]
    if hf > HOMOPLASMIC_ABOVE:
        return "none", ["HOMOPLASMIC_DELETION_CHECK_CALL"]
    inner = shrink(start, end, ci_start, ci_end)
    if inner is None or not any(contains(inner, (g.start, g.end)) for g in genes if g.kind != "control"):
        return "none", []
    return "PVS1_VeryStrong", (["LOW_HF_UNCONFIRMED"] if hf < HETEROPLASMIC_FROM else [])


def contamination_gate(cls: str, contamination: Optional[str]) -> str:
    """Heteroplasmic and below-floor calls (and calls with no heteroplasmy value) are not assessed when contamination is suspected (my pick, SB3 section 4a)."""
    return "MT_CONTAMINATION_SUSPECTED" if contamination == "suspected" and cls != "homoplasmic" else "ok"


def _locus_of(pos: int, genes: Sequence[GeneSpan]) -> Tuple[Optional[str], Optional[str], bool]:
    """(locus, gene name, overlap flag) of a position from the injected gene table; (None, None, False) when no entry holds it."""
    hits = sorted((g for g in genes if pos in span(g.start, g.end)), key=lambda g: (g.start, g.name))
    if not hits:
        return None, None, False
    first = hits[0]
    return ("control" if first.kind == "control" else first.kind), first.name, len(hits) > 1


# ----------------------------------------------------------------------------- the stage
def _asof_ok(as_of: Optional[date], released: Optional[str]) -> bool:
    """True when no as-of date is asked, or the resource has a known release date on or before it (an unknown date cannot be placed)."""
    if as_of is None:
        return True
    return released is not None and parse_date(released, "released") <= as_of


def _freq_block(
    table: Optional[FrequencyTable], variant_id: str, cls: str, freq_on: bool, freq_asof_ok: bool
) -> Tuple[Freq, Optional[int], Optional[int], List[str]]:
    """The frequency block of one variant, its (ac, n) and flags that explain a missing value."""
    if not freq_on:
        return Freq(source="none", ac=None, n=None, state="not_used"), None, None, []
    if table is None:
        return Freq(source="gnomad_v3.1", ac=None, n=None, state="table_unavailable"), None, None, ["FREQ_TABLE_UNAVAILABLE"]
    if not freq_asof_ok:
        return Freq(source="gnomad_v3.1", ac=None, n=None, state="refused_asof"), None, None, ["FREQ_ASOF_REFUSED"]
    if variant_id in table.counts:
        ac: Optional[int] = table.counts[variant_id]
    else:
        ac = 0 if table.complete else None
    if ac is None:
        return Freq(source="gnomad_v3.1", ac=None, n=None, state="withheld_no_frequency"), None, None, []
    state = "withheld_below_floor" if cls == "below_floor" else ("observed" if ac > 0 else "absent")
    return Freq(source="gnomad_v3.1", ac=ac, n=table.n, state=state), ac, table.n, []


def run_4a(inp: S4aInput) -> S4aOutput:
    """Assess the chrM calls and deletion events of one case. Pure: the same input gives the same bytes. Refusals are abstentions, never guesses."""
    as_of = parse_date(inp.as_of, "as_of") if inp.as_of else None
    abstentions: List[Abstention] = []
    limits: List[str] = []
    resources: Dict[str, Any] = {"ruleset": {"spec_id": SPEC_ID, "combining": COMBINING_RULESET, "digest": ruleset_digest()}, "frequency": None, "genes": None}
    state = "OK"
    if inp.build != "rCRS":
        state = "MT_REFERENCE_UNSUPPORTED"
    elif inp.reference_length is not None:
        state = reference_state(inp.reference_length)
    qc: Dict[str, Any] = {
        "reference": {"name": inp.build, "length": inp.reference_length, "state": state},
        "contamination": inp.qc_imports.contamination or "unknown",
        "haplogroup": dump(inp.qc_imports.haplogroup) if inp.qc_imports.haplogroup else None,
        "ignored_filters": [],
        "limits": limits,
        "unmatched_user_evidence": [],
    }
    if state != "OK":
        abstentions.append(make_abstention(state, _REFERENCE_MESSAGES[state], "rerun_against_rcrs"))
        return _finish("abstained", abstentions, resources, qc, [], "ABSTAINED")
    if as_of is not None and not _asof_ok(as_of, inp.params.spec_released):
        abstentions.append(
            make_abstention(
                "ASOF_NO_SNAPSHOT",
                "The release date of the mtDNA specification ruleset is unknown or later than the as-of date, "
                "so the run cannot be placed in time and was not made.",
                "supply_release_date",
            )
        )
        return _finish("abstained", abstentions, resources, qc, [], "ABSTAINED")
    if not inp.calls and not inp.events:
        abstentions.append(
            make_abstention(
                "MT_NO_CALLS",
                "No chrM call or deletion was supplied, so no mitochondrial assessment was made. This is not a negative result.",
                "supply_chrm_calls",
            )
        )
        return _finish("abstained", abstentions, resources, qc, [], "NOT_RUN")

    freq_on = inp.params.freq_source == "gnomad_v3.1"
    table = inp.frequency
    freq_asof_ok = _asof_ok(as_of, table.released if table else None)
    if table is not None and freq_on:
        resources["frequency"] = {
            "source": table.source,
            "n": table.n,
            "complete": table.complete,
            "table_digest": table.table_digest,
            "released": table.released,
        }
    if inp.genes:
        resources["genes"] = {"digest": digest_of([dump(g) for g in inp.genes]), "count": len(inp.genes)}
    contamination = inp.qc_imports.contamination
    haplogroup = inp.qc_imports.haplogroup
    ignored = set()
    items: List[Tuple[str, MtVariant]] = []
    matched_evidence = set()

    entries: List[Tuple[str, Any]] = [("snv", c) for c in inp.calls] + [("del", e) for e in inp.events]
    for kind, item in entries:
        flags: List[str] = []
        deviations: List[str] = []
        evidence: List[Evidence] = []
        if kind == "snv":
            call: MtCall = item
            vid, hgvs = mt_id(call.pos, call.ref, call.alt), hgvs_m(call.pos, call.ref, call.alt)
            hf_value, tissue = call.hf, call.tissue
            locus, gene, overlap = _locus_of(call.pos, inp.genes) if inp.genes else (None, None, False)
            if not inp.genes:
                flags.append("GENE_TABLE_ABSENT")
            if overlap:
                flags.append("OVERLAPPING_GENES")
            for name in call.filters:
                if name in SITE_FLAGS:
                    flags.append(name)
                else:
                    ignored.add(name)
        else:
            event: S20ChrMEvent = item
            vid, hgvs = event.id, hgvs_m_deletion(event.start, event.end)
            hf_value, tissue, locus, gene = event.hf, event.tissue, "deletion", None
        cls = hf_class(hf_value)
        gate = contamination_gate(cls, contamination)
        if gate != "ok":
            flags.append(gate)
            variant = MtVariant(
                id=vid,
                hgvs_m=hgvs,
                locus=locus,
                gene=gene,
                hf=Hf(value=hf_value, class_=cls, tissue=tissue),
                freq=Freq(source="gnomad_v3.1" if freq_on else "none", ac=None, n=None, state="not_assessed"),
                flags=tuple(sorted(set(flags))),
                deviations=(),
                evidence=(),
                to_S04=ToS04(ruleset=COMBINING_RULESET, spec_id=SPEC_ID),
                entry_forms=(),
            )
            items.append((vid, variant))
            continue
        if contamination == "suspected":
            flags.append("CONTAMINATION_SUSPECTED_WARNING")
        elif contamination is None and cls != "homoplasmic":
            flags.append("CONTAMINATION_UNKNOWN")
            limits.append("CONTAMINATION_UNKNOWN")
        if cls == "below_floor":
            flags.append("MT_HET_BELOW_FLOOR")
            abstentions.append(
                make_abstention(
                    "MT_HET_BELOW_FLOOR",
                    "This variant is below 10 percent heteroplasmy, where gnomAD v3.1 lists no heteroplasmic frequency; "
                    "the frequency criterion was not applied and the call needs confirmation.",
                    "deeper_sequencing",
                    "other_tissue",
                    "orthogonal_assay",
                    subject=vid,
                )
            )
        if cls == "hf_unknown":
            flags.append("HF_UNKNOWN")
        freq_auto = False
        if kind == "snv":
            freq, ac, n, freq_flags = _freq_block(table, vid, cls, freq_on, freq_asof_ok)
            flags.extend(freq_flags)
            freq_auto = freq_on and table is not None and freq_asof_ok
            if freq_auto:
                own_marker = bool(haplogroup and vid in inp.haplogroup_markers.get(haplogroup.name, ()))
                if haplogroup is None:
                    flags.append("HAPLOGROUP_UNRESOLVED")
                pm2 = pm2_state(ac, n, cls)
                if pm2 == "PM2_Supporting":
                    evidence.append(Evidence(code="PM2", strength="supporting", status="automated", source="mt_evidence"))
                elif pm2.startswith("withheld"):
                    evidence.append(Evidence(code="PM2", strength="supporting", status="withheld", source="mt_evidence", reasons=(pm2,)))
                benign = freq_benign(ac / n if (ac is not None and n) else 0.0, own_marker) if (ac is not None or own_marker) else "none"
                if benign == "BA1":
                    evidence.append(Evidence(code="BA1", strength="stand_alone", status="automated", source="mt_evidence"))
                elif benign == "BS1_Strong":
                    evidence.append(Evidence(code="BS1", strength="strong", status="automated", source="mt_evidence"))
                if ac is not None and (cls != "below_floor" or benign != "none"):
                    flags.append("FREQ_SOURCE_DEVIATION")
                    deviations.append("FREQ_SOURCE_DEVIATION")
        else:
            freq = Freq(source="none", ac=None, n=None, state="not_applicable")
            if not inp.genes:
                flags.append("GENE_TABLE_ABSENT")
                evidence.append(Evidence(code="PVS1", strength="very_strong", status="withheld", source="mt_evidence", reasons=("gene_table_absent",)))
            else:
                code, extra = pvs1_deletion(event.start, event.end, hf_value, inp.genes, event.ci_start, event.ci_end)
                flags.extend(extra)
                if code == "PVS1_VeryStrong":
                    evidence.append(Evidence(code="PVS1", strength="very_strong", status="automated", source="mt_evidence"))
                elif code.startswith("withheld"):
                    evidence.append(Evidence(code="PVS1", strength="very_strong", status="withheld", source="mt_evidence", reasons=(code,)))
                if event.ci_start or event.ci_end:
                    deviations.append("INNER_INTERVAL_ONLY")
            if hf_value is not None and hf_value > HOMOPLASMIC_ABOVE:
                deviations.append("HOMOPLASMIC_DELETION_NO_PVS1")
        if cls == "below_floor":
            deviations.append("PM2_WITHHELD_BELOW_FLOOR")
        if cls == "hf_unknown":
            deviations.append("HF_UNKNOWN_PM2_WITHHELD")
        if not freq_auto and kind == "snv":
            deviations.append("FREQUENCY_PERSON_ENTERED_UNTIL_O3")
        for entered in inp.user_evidence:
            if entered.variant != vid:
                continue
            matched_evidence.add(vid)
            problems = _evidence_problems(entered.code, entered.form, locus, freq_auto)
            if problems:
                evidence.append(Evidence(code=entered.code, strength=entered.strength, status="rejected", source=entered.citation, reasons=tuple(problems)))
            else:
                evidence.append(Evidence(code=entered.code, strength=entered.strength, status="person_entered", source=entered.citation))
        forms = sorted(code for code in PERSON_ENTERED if code not in ("PP3", "BP4") or locus in PREDICTOR_FOR_LOCUS)
        if kind == "snv" and not freq_auto:
            forms = sorted(set(forms) | set(FREQUENCY_CODES))
        items.append(
            (
                vid,
                MtVariant(
                    id=vid,
                    hgvs_m=hgvs,
                    locus=locus,
                    gene=gene,
                    hf=Hf(value=hf_value, class_=cls, tissue=tissue),
                    freq=freq,
                    flags=tuple(sorted(set(flags))),
                    deviations=tuple(sorted(set(deviations))),
                    evidence=tuple(sorted(evidence, key=lambda e: (e.code, e.status))),
                    to_S04=ToS04(ruleset=COMBINING_RULESET, spec_id=SPEC_ID),
                    entry_forms=tuple(forms),
                ),
            )
        )

    gated = [vid for vid, v in items if "MT_CONTAMINATION_SUSPECTED" in v.flags]
    if gated:
        abstentions.append(
            make_abstention(
                "MT_CONTAMINATION_SUSPECTED",
                "Contamination is suspected in this sample, so heteroplasmic mitochondrial calls were not assessed. "
                "Homoplasmic calls are shown with a warning.",
                "rerun_haplocheck",
                "new_sample",
            )
        )
    known_ids = {vid for vid, _ in items}
    qc["unmatched_user_evidence"] = sorted({e.variant for e in inp.user_evidence if e.variant not in known_ids})
    if qc["unmatched_user_evidence"]:
        limits.append("USER_EVIDENCE_UNMATCHED")
    qc["ignored_filters"] = sorted(ignored)
    qc["limits"] = sorted(set(limits))
    variants = [v for _, v in items]
    if len(gated) == len(variants):
        verdict, modality = "abstained", "ABSTAINED"
    else:
        verdict, modality = ("partial" if abstentions or qc["limits"] else "complete"), "SUCCEEDED"
    return _finish(verdict, abstentions, resources, qc, variants, modality)


def _evidence_problems(code: str, form: Mapping[str, Any], locus: Optional[str], freq_auto: bool) -> List[str]:
    """Problems with one person-entered item. Frequency codes may be entered only when the package does not compute them for the variant (SB3-D2)."""
    if code in FREQUENCY_CODES:
        if freq_auto:
            return [f"{code} is computed from the frequency table in this run"]
        return [f"{name} is not a field of the {code} form" for name in sorted(form)]
    return validate_form(code, form, locus)


def _finish(verdict: str, abstentions: List[Abstention], resources: Dict[str, Any], qc: Dict[str, Any], variants: List[MtVariant], status: str) -> S4aOutput:
    """Assemble the output and stamp the digest of its body."""
    fields: Dict[str, Any] = {
        "verdict": verdict,
        "abstentions": tuple(abstentions),
        "resources": resources,
        "qc": qc,
        "variants": tuple(variants),
        "modality": Modality(status=status),
        "notice": RUO_NOTICE,
    }
    draft = S4aOutput(output_digest="0" * 64, **fields)
    body = dump(draft)
    del body["output_digest"]
    return S4aOutput(output_digest=digest_of(body), **fields)
