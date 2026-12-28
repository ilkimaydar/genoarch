#!/usr/bin/env python3
"""Reference rules for S21 (Indication and unmet-need landscape).  SYNTHETIC examples only; research use only.
Pure Python, no network.  Every threshold marked MY PICK is a starting value for owner review, not a validated cut-off.
Run the validator (validate_examples.py), not this file."""

PUBS_MIN = 5                 # K1 threshold on PubMed title/abstract hits.  MY PICK.
INDIVIDUALIZED_MAX = 2       # FDA draft ASO guidance (Dec 2021): variant typically in one or two patients.
CLUSTER_MAX = 9              # guidance says "more than a few" without a number.  MY PICK; owner decision.
DISCORDANCE_RATIO = 5        # flag PubMed versus Open Targets literature counts that differ by more than this factor.  MY PICK.
CLASS_BOUNDS_PER_100K = {    # my reading of the Orphadata class labels; "Not yet documented" and "Unknown" carry no bounds
    ">1/1,000": (100.0, None), "1-5/10,000": (10.0, 50.0), "6-9/10,000": (60.0, 90.0),
    "1-9/100,000": (1.0, 9.0), "1-9/1,000,000": (0.1, 0.9), "<1/1,000,000": (0.0, 0.1)}
THERAPY_KINDS = {"approved_product_us", "approved_anywhere_open_targets", "label_text", "treatable_list"}
RUNGS = ("pub", "trial", "designation", "therapy")     # descriptive order, adapted from the PLUTO ladder

def band(rows):
    """Hull of class bounds, validated rows first.  Returns None when no row carries bounds; never a single point."""
    use = [r for r in rows if r.get("validated")] or list(rows)
    b = [CLASS_BOUNDS_PER_100K[r["class"]] for r in use if r["class"] in CLASS_BOUNDS_PER_100K]
    if not b:
        return None
    return {"low": min(x[0] for x in b), "high": None if any(x[1] is None for x in b) else max(x[1] for x in b)}

def discordant(n_pubmed, n_ot):
    if n_pubmed is None or n_ot is None:
        return None
    ratio = max(n_ot, 1) / max(n_pubmed, 1)
    return ratio > DISCORDANCE_RATIO or ratio < 1 / DISCORDANCE_RATIO

def _m12(d):
    return d["M1"] + d["M2"]

def facts(o):
    """Extract the rule inputs from one landscape output (the stored example), never from free text."""
    des = o["designations"]["us"]
    eu = o["designations"]["eu"]
    n_des = 0
    for part in (des, eu):
        if part["status"] == "ASSESSED":
            n_des += _m12(part["match_level_counts"])
    dis_key = [k for k in o["trials"]["by_key"] if k["kind"] == "disease_terms"]
    return {
        "n_pubmed": o["literature"]["n_pubmed_tiab"] or 0,
        "orphanet_gene_association": o["maturity"]["inputs"]["orphanet_gene_association"],
        "interventional_trials_m1m2": sum(k["n_interventional"] for k in dis_key),
        "designations_m1m2": n_des,
        "therapy_m1m2": sum(1 for r in o["therapy_triage"]["rows"]
                            if r["match_level"] in ("M1", "M2") and r["kind"] in THERAPY_KINDS),
    }

STRATA = [  # evaluated top-down, first match wins
    ("K4", "K4.therapy_recorded", lambda f: f["therapy_m1m2"] > 0),
    ("K3", "K3.designated",       lambda f: f["designations_m1m2"] > 0),
    ("K2", "K2.trial_registered", lambda f: f["interventional_trials_m1m2"] > 0),
    ("K1", "K1.described",        lambda f: f["n_pubmed"] >= PUBS_MIN or bool(f["orphanet_gene_association"])),
    ("K0", "K0.default",          lambda f: True),
]

def rungs(f):
    return {"pub": f["n_pubmed"] >= PUBS_MIN or bool(f["orphanet_gene_association"]),
            "trial": f["interventional_trials_m1m2"] > 0,
            "designation": f["designations_m1m2"] > 0,
            "therapy": f["therapy_m1m2"] > 0}

def maturity(o):
    f = facts(o)
    for sid, rid, pred in STRATA:
        if pred(f):
            stratum, rule_id = sid, rid
            break
    r = rungs(f)
    seq = [r[k] for k in RUNGS]
    off_sequence = any(seq[j] and not seq[i] for j in range(len(seq)) for i in range(j))
    comps = [o["literature"]["status"], o["trials"]["status"], o["designations"]["us"]["status"], o["therapy_triage"]["status"]]
    incomplete = any(c not in ("ASSESSED", "THERAPY_FOUND", "NO_THERAPY_FOUND_IN_SCOPE") for c in comps)
    return {"stratum": stratum, "rule_id": rule_id, "off_sequence": off_sequence,
            "floor_only": bool(incomplete and stratum != "K4")}

def stop_rule(mapping_status, therapy_status):
    if mapping_status in ("ambiguous", "none"):
        return "stop_for_review", ["AMBIGUOUS_MAPPING" if mapping_status == "ambiguous" else "OUT_OF_DOMAIN"]
    outcome, reasons = "proceed", []
    if therapy_status == "THERAPY_FOUND":
        outcome, reasons = "proceed_with_context", reasons + ["THERAPY_RECORDED"]
    if mapping_status in ("broader", "narrower"):
        outcome, reasons = "proceed_with_context", reasons + ["MAPPING_NOT_EXACT"]
    return outcome, reasons

def group_definition(supported):
    if not supported:
        return None
    return "variant" if "allele_selective_reduction" in supported else "mechanism_group"

def frame(group_def, n_variant_obs, n_group_variants):
    n = {"variant": n_variant_obs, "mechanism_group": n_group_variants}.get(group_def)
    if group_def is None or n is None:
        return "not_assessable", "F0.no_count", "no_count"
    if n <= INDIVIDUALIZED_MAX:
        return "individualized", "F1.few_observations", ("absence_in_scope" if n == 0 else "observed_count")
    if n <= CLUSTER_MAX:
        return "cluster", "F2.some_observations", "observed_count"
    return "broader", "F3.many_observations", "observed_count"

# Fixed user-facing templates.  No generated text reaches a user.
T_AMBIGUOUS = ("Disease mapping is ambiguous for {label}: {n} candidate identifiers fit ({ids}). This platform has not chosen between them, "
               "so disease-level counts, designations and therapy lookup are not shown. Pick one identifier to continue; the evidence that "
               "would resolve this is listed below. Research use only; not a treatment recommendation.")
T_NO_THERAPY = ("No disease-specific therapy was found for {label} in the sources searched on {date} ({sources}). This does not show that none "
                "exists: supportive care, off-label use, manifestation-directed treatments and therapies outside these sources are not covered. "
                "Research use only; not a treatment recommendation.")
T_THERAPY = ("{n} record(s) naming a therapy for {label} were found in {sources} (match levels: {levels}). They are listed with sources and dates, "
             "not as advice; whether any applies to a person is outside this platform's scope. Research use only; not a treatment recommendation.")
T_FRAME = ("Frame label: {label} (rule {rule_id}). Lower-bound count of independent reported observations for the {group}: {n} in {sources} "
           "on {date}. Absence from these sources does not show that no one else carries it. Research use only; not a treatment recommendation.")
T_FRAME_NA = ("Frame label: not_assessable (rule F0.no_count). No group definition could be set, either because Step 9 offered no supported "
              "modality or because no count was returned. Research use only; not a treatment recommendation.")
GROUP_PHRASE = {"variant": "exact variant",
                "mechanism_group": "mechanism group (distinct pathogenic or likely pathogenic variants with the same predicted consequence)"}

def unmet_need_statement(o):
    ts = o["therapy_triage"]
    label = o["candidate"]["disease"]["label"]
    if ts["status"] == "THERAPY_FOUND":
        levels = ", ".join(sorted({r["match_level"] for r in ts["rows"]}))
        srcs = ", ".join(sorted({r["source"] for r in ts["rows"]}))
        return T_THERAPY.format(n=len(ts["rows"]), label=label, sources=srcs, levels=levels)
    if ts["status"] == "NO_THERAPY_FOUND_IN_SCOPE":
        return T_NO_THERAPY.format(label=label, date=ts["scope"]["searched_on"], sources=", ".join(ts["scope"]["sources"]))
    return None
