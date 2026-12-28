#!/usr/bin/env python3
"""SB3 reference rules and checks. SYNTHETIC data only (see the JSON files in this folder).

Run:  python3 -I sb3_checks.py        (standard library only; exit code 0 when every check passes)

Each rule is the executable form of a sentence in
'SB3 - Pathogenicity sub-steps 4a 4c 4d.md'. Rules marked (my pick) are design choices of that
spec, not published thresholds; rules marked [MC20] or [LA22] restate a published statement
that the spec cites. Nothing here is a clinical rule."""

import json
import os
import re
import sys
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = []


def check(name, cond):
    RESULTS.append((name, bool(cond)))


def load(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as fh:
        return json.load(fh)


# ----------------------------------------------------------------------------- 4a
RCRS, UCSC_HG19 = 16569, 16571  # chrM lengths named in S02 section 4.3 (rCRS vs UCSC hg19)
FLOOR, HOMO = 0.10, 0.95  # gnomAD v3.1 mtDNA heteroplasmy convention [LA22]
NA = {"PM1", "PM3", "PP2", "PP5", "BP1", "BP3", "BP6"}  # judged not applicable in the mtDNA spec [MC20]
AUTO = {"PVS1", "PM2", "BA1", "BS1"}  # automated in v1 (my pick)


def reference_state(length):
    if length == RCRS:
        return "OK"
    return "MT_REFERENCE_UNSUPPORTED" if length == UCSC_HG19 else "MT_REFERENCE_UNKNOWN"


def norm_chrom(c):
    return "MT" if re.sub(r"^chr", "", c, flags=re.I).upper() in ("M", "MT") else c


def mt_key(pos, ref, alt):
    return "MT-%d-%s-%s" % (pos, ref, alt)


def hgvs_m(pos, ref, alt):
    return "NC_012920.1:m.%d%s>%s" % (pos, ref, alt)


def parse_hgvs_m(s):
    m = re.fullmatch(r"NC_012920\.1:m\.(\d+)([ACGT])>([ACGT])", s)
    return (int(m.group(1)), m.group(2), m.group(3)) if m else None


def hf_class(hf):
    return "homoplasmic" if hf > HOMO else ("heteroplasmic" if hf >= FLOOR else "below_floor")


def pm2(ac, n, cls):
    """PM2 Supporting needs a frequency below 0.00002 (1 in 50,000) [MC20]; withheld below the 10 percent floor [LA22]."""
    if cls == "below_floor":
        return "withheld_below_floor"
    if n is None:
        return "withheld_no_frequency"
    return "PM2_Supporting" if ac / n < 0.00002 else "none"


def freq_benign(af, marker_in_own_haplogroup):
    """BA1 above 1 percent or for a haplogroup-defining variant in that haplogroup; BS1 from 0.5 percent [MC20].
    The sliver 0.99 to 1.0 percent is assigned to BS1 (my reading of the published ranges)."""
    if marker_in_own_haplogroup or af > 0.01:
        return "BA1"
    return "BS1_Strong" if af >= 0.005 else "none"


def span(a, b, length=RCRS):
    """Positions covered by a 1-based interval on the circular chrM; start greater than end wraps the origin."""
    if a <= b:
        return set(range(a, b + 1))
    return set(range(a, length + 1)) | set(range(1, b + 1))


def pvs1_del(ds, de, hf, genes):
    """PVS1 Very Strong: heteroplasmic large deletion with at least one gene completely deleted [MC20]."""
    if hf > HOMO:
        return "none", ["HOMOPLASMIC_DELETION_CHECK_CALL"]
    if not any(span(*g) <= span(ds, de) for g in genes.values()):
        return "none", []
    return "PVS1_VeryStrong", (["LOW_HF_UNCONFIRMED"] if hf < FLOOR else [])


def route(code):
    base = code.split("_")[0]
    return "not_applicable" if base in NA else ("automated" if base in AUTO else "human_entered")


def mt_gate(cls, contamination):
    """Heteroplasmic calls abstain when contamination is suspected (my pick)."""
    return "MT_CONTAMINATION_SUSPECTED" if contamination == "suspected" and cls != "homoplasmic" else "ok"


def run_4a(ex, contamination=None):
    contamination = contamination or ex["contamination"]
    out = {}
    for c in ex["calls"]:
        cls = hf_class(c["hf"])
        if c["type"] == "snv":
            f = ex["freq"].get(c["id"])
            code = pm2(f["ac"], f["n"], cls) if f else pm2(0, None, cls)
            flags = ["FREQ_SOURCE_DEVIATION"] if (f and cls != "below_floor") else []
            if cls == "below_floor":
                flags.append("MT_HET_BELOW_FLOOR")
        else:
            code, flags = pvs1_del(c["start"], c["end"], c["hf"], ex["genes"])
        out[c["id"]] = {"hf_class": cls, "codes": [code], "flags": flags, "gate": mt_gate(cls, contamination)}
    return out


# ----------------------------------------------------------------------------- 4c
HIGH = {"Moderate", "Strong", "Definitive"}
LOW = {"Limited", "Disputed Evidence", "Refuted Evidence"}
ORDER = ["No Known Disease Relationship", "Refuted Evidence", "Disputed Evidence", "Limited", "Moderate", "Strong", "Definitive"]
SYN = {
    "definitive": "Definitive",
    "strong": "Strong",
    "moderate": "Moderate",
    "limited": "Limited",
    "disputed evidence": "Disputed Evidence",
    "disputed": "Disputed Evidence",
    "refuted evidence": "Refuted Evidence",
    "refuted": "Refuted Evidence",
    "no known disease relationship": "No Known Disease Relationship",
    "animal model only": "Animal Model Only",
    "supportive": "Supportive",
}
GATE = {"OK": "PASS", "UNKNOWN": "PASS_WITH_NOTICE", "UNGRADED": "PASS_WITH_NOTICE", "CONFLICT": "HOLD", "LIMITED_OR_BELOW": "HOLD"}
GENCC_BETA = date(2020, 12, 1)  # GenCC database beta launched December 2020 [DI22]; day UNVERIFIED


def norm_term(t):
    """Unknown or likelihood-only words (Confirmed, Likely, Insufficient) are not guessed."""
    return SYN.get(re.sub(r"\s+", " ", t.strip().lower()), "UNMAPPED")


def conflict_levels(rows):
    """[level 1, level 2, level 3] as defined in [DI22] Table 2: a conflict is Limited, Disputed or Refuted
    against Moderate, Strong or Definitive, grouped by gene; gene and MOI; gene, disease and MOI."""
    res = []
    for kf in (lambda r: (r["gene"],), lambda r: (r["gene"], r["moi"]), lambda r: (r["gene"], r["disease"], r["moi"])):
        groups = {}
        for r in rows:
            groups.setdefault(kf(r), set()).add(r["term"])
        res.append(any((v & HIGH) and (v & LOW) for v in groups.values()))
    return res


def pair_state(terms):
    graded = [t for t in terms if t in ORDER]
    if not terms:
        return "UNKNOWN"
    if not graded:
        return "UNGRADED"
    hi = any(t in HIGH for t in graded)
    lo = any(t in ORDER[:4] for t in graded)
    return "CONFLICT" if (hi and lo) else ("LIMITED_OR_BELOW" if lo else "OK")


def headline(terms):
    graded = [t for t in terms if t in ORDER]
    return min(graded, key=ORDER.index) if graded else None


def asof_view(rows, d, snapshot_pins=(), row_filter_admitted=False):
    """SF5 section 4.3 vocabulary. GenCC history is not retrievable (S08 section 6, SF5 section 6).
    exact: an archived snapshot on or before D is pinned (rows then come from that snapshot).
    approximate: a row-date filter on the current file, admitted only after SF5's reconstruction test.
    refused: otherwise, and always before the database existed."""
    if d < GENCC_BETA:
        return "refused", []
    kept = [r for r in rows if date.fromisoformat(r["evaluated"]) <= d]
    if any(date.fromisoformat(p) <= d for p in snapshot_pins):
        return "exact", kept
    if row_filter_admitted:
        return "approximate", kept
    return "refused", []


# ----------------------------------------------------------------------------- 4d
WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
COUNT_RE = re.compile(
    r"\b(\d+|one|two|three|four|five|six|seven|eight|nine|ten)\s+(?:unrelated\s+)?"
    r"(probands?|patients?|individuals?|families|family|cases?)\b",
    re.I,
)


def asof_eligible(first_pub, first_idx, asof):
    """Both dates must be on or before the as-of date (my pick). The index date is tested first, so a record that
    was not yet findable reports FUTURE_INDEX; a record indexed early but dated later reports FUTURE_PUBLICATION."""
    if date.fromisoformat(first_idx) > asof:
        return "excluded:FUTURE_INDEX"
    if date.fromisoformat(first_pub) > asof:
        return "excluded:FUTURE_PUBLICATION"
    return "eligible"


def status(updated_by, pubtypes, asof=None, lookup_ok=True):
    if not lookup_ok:
        return "unchecked"
    for u in updated_by:
        if u["type"] == "retraction" and (asof is None or date.fromisoformat(u["date"]) <= asof):
            return "retracted"
    if asof is None and "Retracted Publication" in pubtypes:
        return "retracted"
    if any(u["type"] in ("correction", "erratum", "addendum") for u in updated_by):
        return "corrected"
    return "clear"


def counts(sentence):
    out = []
    for m in COUNT_RE.finditer(sentence):
        w = m.group(1).lower()
        out.append({"n": int(w) if w.isdigit() else WORDS[w], "unit": m.group(2).lower(), "offset": m.start(), "status": "unconfirmed"})
    return out


def triage_key(r, asof):
    st = {"clear": 0, "corrected": 1, "unchecked": 2, "retracted": 3}[status(r["updated_by"], r["pubtypes"], asof)]
    mt = {"fulltext_results": 0, "abstract": 1, "gene_only": 2}[r["match"]]
    dz = {"case_report": 0, "cohort": 0, "functional": 0, "review": 1}.get(r["design"], 2)
    return (st, mt, dz, 0 if r["oa"] else 1, -r["overlap"], r["first_index"])


def egress_class(q):
    if q.get("hpo") or q.get("free_text") or q.get("sex") or q.get("age"):
        return "E3"
    return "E2" if q.get("variant") else "E1"


def build_request(target, local_phenotype):
    """The case phenotype is used only after retrieval; it never enters the request string."""
    return "gene=%s;variant=%s" % (target.get("gene", ""), target.get("variant", ""))


def clopper_pearson_upper(n):
    """One-sided 95 percent upper bound on the error rate after n error-free trials."""
    return 1 - 0.05 ** (1 / n)


# ----------------------------------------------------------------------------- checks
def main():
    # 4a unit checks
    check("4a ref rCRS 16569 ok", reference_state(16569) == "OK")
    check("4a ref UCSC hg19 16571 refused", reference_state(16571) == "MT_REFERENCE_UNSUPPORTED")
    check("4a ref other length unknown", reference_state(16570) == "MT_REFERENCE_UNKNOWN")
    check("4a chrom aliases chrM M MT", all(norm_chrom(x) == "MT" for x in ("chrM", "M", "MT", "chrMT")))
    check("4a nuclear chrom unchanged", norm_chrom("chr12") == "chr12")
    check("4a key and hgvs round trip", parse_hgvs_m(hgvs_m(13094, "T", "C")) == (13094, "T", "C"))
    check("4a key format", mt_key(13094, "T", "C") == "MT-13094-T-C")
    check("4a hgvs rejects nuclear string", parse_hgvs_m("NC_000012.12:g.100G>A") is None)
    check("4a hf 0.99 homoplasmic", hf_class(0.99) == "homoplasmic")
    check("4a hf 0.95 heteroplasmic edge", hf_class(0.95) == "heteroplasmic")
    check("4a hf 0.10 heteroplasmic edge", hf_class(0.10) == "heteroplasmic")
    check("4a hf 0.0999 below floor", hf_class(0.0999) == "below_floor")
    check("4a singleton passes PM2 (1/56434 < 1/50000)", 1 / 56434 < 0.00002)
    check("4a two carriers fail PM2 (2/56434 > 1/50000)", 2 / 56434 > 0.00002)
    check("4a PM2 for AC 1", pm2(1, 56434, "homoplasmic") == "PM2_Supporting")
    check("4a no PM2 for AC 2", pm2(2, 56434, "homoplasmic") == "none")
    check("4a PM2 withheld below floor", pm2(0, 56434, "below_floor") == "withheld_below_floor")
    check("4a PM2 withheld without frequency", pm2(0, None, "homoplasmic") == "withheld_no_frequency")
    check("4a BA1 above 1 percent", freq_benign(0.0101, False) == "BA1")
    check("4a BS1 at 0.99 percent", freq_benign(0.0099, False) == "BS1_Strong")
    check("4a BS1 sliver at 1 percent", freq_benign(0.01, False) == "BS1_Strong")
    check("4a no benign code at 0.4 percent", freq_benign(0.004, False) == "none")
    check("4a BA1 for own-haplogroup marker", freq_benign(0.0001, True) == "BA1")
    check("4a circular span wraps origin", span(16500, 20) == set(range(16500, 16570)) | set(range(1, 21)))
    check("4a PM3 not applicable", route("PM3") == "not_applicable")
    check("4a PP4 human entered", route("PP4") == "human_entered")
    check("4a PS4 human entered", route("PS4") == "human_entered")
    check("4a PM2 automated", route("PM2_Supporting") == "automated")
    check("4a homoplasmic deletion gets no PVS1", pvs1_del(5100, 6200, 0.99, {"G": (5200, 6100)})[0] == "none")
    check("4a low-HF deletion flagged", pvs1_del(5100, 6200, 0.05, {"G": (5200, 6100)})[1] == ["LOW_HF_UNCONFIRMED"])
    check("4a partial gene deletion no PVS1", pvs1_del(5300, 6200, 0.4, {"G": (5200, 6100)})[0] == "none")

    ex = load("sb3_4a_mt_case.json")
    got = run_4a(ex)
    check("4a example reference length ok", reference_state(ex["reference_length"]) == "OK")
    for cid, want in ex["expected"].items():
        check("4a example %s" % cid, got[cid] == want)
    sus = run_4a(ex, contamination="suspected")
    check("4a contamination gates heteroplasmic deletion", sus["DEL-5100-6200"]["gate"] == "MT_CONTAMINATION_SUSPECTED")
    check("4a contamination keeps homoplasmic call", sus["MT-3500-A-G"]["gate"] == "ok")

    # 4c unit checks
    check("4c term normaliser case", norm_term("  STRONG ") == "Strong")
    check("4c term Disputed maps to Disputed Evidence", norm_term("Disputed") == "Disputed Evidence")
    check("4c likelihood word not guessed", norm_term("Confirmed") == "UNMAPPED")
    check("4c Supportive kept as ungraded", norm_term("supportive") == "Supportive" and pair_state(["Supportive"]) == "UNGRADED")
    check("4c no rows is UNKNOWN", pair_state([]) == "UNKNOWN")
    check("4c Limited alone is LIMITED_OR_BELOW", pair_state(["Limited"]) == "LIMITED_OR_BELOW")
    check("4c Strong plus Limited is CONFLICT", pair_state(["Strong", "Limited"]) == "CONFLICT")
    check("4c headline is the lowest graded tier", headline(["Strong", "Limited", "Definitive"]) == "Limited")
    check("4c NKDR with Strong is CONFLICT (my extension)", pair_state(["No Known Disease Relationship", "Strong"]) == "CONFLICT")
    check("4c UNKNOWN does not hold", GATE["UNKNOWN"] == "PASS_WITH_NOTICE")
    check("4c CONFLICT holds", GATE["CONFLICT"] == "HOLD")

    vx = load("sb3_4c_validity_case.json")
    rows = [dict(r, term=norm_term(r["term"])) for r in vx["rows"]]
    by_gene = {}
    for r in rows:
        by_gene.setdefault(r["gene"], []).append(r)
    for gene, want in vx["expected_now"].items():
        grows = by_gene.get(gene, [])
        terms = [r["term"] for r in grows]
        if "levels" in want:
            check("4c example %s levels" % gene, conflict_levels(grows) == want["levels"])
        if "state" in want:
            st = pair_state(terms)
            check("4c example %s state" % gene, st == want["state"] and GATE[st] == want["gate_hint"])
            check("4c example %s headline" % gene, headline(terms) == want["headline"])
    for d_s, genes in vx["expected_asof"].items():
        d = date.fromisoformat(d_s)
        for gene, want in genes.items():
            q, kept = asof_view(by_gene[gene], d, vx["snapshot_pins"], vx["row_filter_admitted"])
            check("4c as-of %s %s quality" % (d_s, gene), q == want["quality"])
            if "state" in want:
                terms = [r["term"] for r in kept]
                check("4c as-of %s %s state" % (d_s, gene), pair_state(terms) == want["state"] and headline(terms) == want["headline"])
    q, _ = asof_view(by_gene["GENE_A"], date(2024, 6, 1), ["2024-01-01"])
    check("4c exact only with a pinned snapshot", q == "exact")
    q, _ = asof_view(by_gene["GENE_A"], date(2024, 6, 1), [], True)
    check("4c admitted row filter without a pin is approximate, never exact", q == "approximate")
    q, kept = asof_view(by_gene["GENE_A"], date(2023, 12, 31))
    check("4c default (filter not admitted, no pin) is refused with no rows", q == "refused" and kept == [])

    # 4d unit checks
    check("4d eligible both dates before", asof_eligible("2020-01-01", "2020-01-02", date(2021, 1, 1)) == "eligible")
    check("4d future index excluded", asof_eligible("2020-01-01", "2021-06-01", date(2021, 1, 1)) == "excluded:FUTURE_INDEX")
    check("4d future publication excluded", asof_eligible("2026-12-08", "2020-01-04", date(2021, 1, 1)) == "excluded:FUTURE_PUBLICATION")
    check("4d same-day boundary eligible", asof_eligible("2021-01-01", "2021-01-01", date(2021, 1, 1)) == "eligible")
    check("4d retraction counts at notice date", status([{"type": "retraction", "date": "2021-01-01"}], [], date(2021, 1, 1)) == "retracted")
    check("4d notice after as-of not yet retracted", status([{"type": "retraction", "date": "2021-01-02"}], [], date(2021, 1, 1)) == "clear")
    check("4d correction flagged", status([{"type": "correction", "date": "2020-01-01"}], []) == "corrected")
    check("4d failed lookup is unchecked not clear", status([], [], lookup_ok=False) == "unchecked")
    check("4d count digit", counts("We describe 3 unrelated probands.")[0]["n"] == 3)
    check("4d count word", counts("Five patients shared it.")[0]["n"] == 5)
    check("4d count unit plural family", counts("Two families were studied.")[0]["unit"] == "families")
    check("4d no number no count", counts("Patients were studied.") == [])
    check("4d every count unconfirmed", all(c["status"] == "unconfirmed" for c in counts("Of 12 patients, three individuals carried it.")))
    check("4d variant query is E2", egress_class({"gene": "G", "variant": "v"}) == "E2")
    check("4d gene query is E1", egress_class({"gene": "G"}) == "E1")
    check("4d HPO query is E3", egress_class({"gene": "G", "hpo": ["HP:0000001"]}) == "E3")
    check("4d phenotype never in request", "HP:" not in build_request({"gene": "G", "variant": "v"}, ["HP:0001250"]))

    lx = load("sb3_4d_literature_case.json")
    asof = date.fromisoformat(lx["as_of"])
    elig, excl = [], {}
    for r in lx["records"]:
        s = asof_eligible(r["first_pub"], r["first_index"], asof)
        (elig.append(r) if s == "eligible" else excl.__setitem__(r["id"], s))
    check("4d example eligible ids", [r["id"] for r in elig] == lx["expected"]["eligible_ids"])
    check("4d example excluded reasons", excl == lx["expected"]["excluded"])
    r4 = [r for r in lx["records"] if r["id"] == "SYN:1004"][0]
    check("4d example status as-of", status(r4["updated_by"], r4["pubtypes"], asof) == lx["expected"]["status_asof"]["SYN:1004"])
    check("4d example status now", status(r4["updated_by"], r4["pubtypes"]) == lx["expected"]["status_now"]["SYN:1004"])
    order = [r["id"] for r in sorted(elig, key=lambda r: triage_key(r, asof))]
    check("4d example reading order", order == lx["expected"]["reading_order_asof"])
    groups = {}
    for r in elig:
        if r["group"]:
            groups.setdefault(r["group"], []).append(r)
    check("4d example dedup groups", {g: [r["id"] for r in v] for g, v in groups.items()} == lx["expected"]["dedup_groups"])
    best = max(counts(r["sentence"])[0]["n"] for r in groups["G1"])
    check("4d group count is the max not the sum", best == lx["expected"]["group_count_G1"])

    # arithmetic quoted in the spec
    check("stat 29 error-free certifies 0.90 (S04 section 5)", clopper_pearson_upper(29) <= 0.10 < clopper_pearson_upper(28))
    check("stat 299 error-free certifies 0.99 (S04 section 5)", clopper_pearson_upper(299) <= 0.01 < clopper_pearson_upper(298))
    check("stat 100 error-free bound is 2.95 percent", abs(clopper_pearson_upper(100) - 0.0295) < 0.0005)
    check("stat ClinVar MT P and LP labels at most 191 (< 299)", 80 + 111 < 299)

    bad = [n for n, ok in RESULTS if not ok]
    for n, ok in RESULTS:
        print(("PASS  " if ok else "FAIL  ") + n)
    print("\n%d of %d checks pass" % (len(RESULTS) - len(bad), len(RESULTS)))
    return 0 if not bad else 1


if __name__ == "__main__":
    sys.exit(main())
