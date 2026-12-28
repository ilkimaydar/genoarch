"""Build `genoarch_qa/data/criteria.json` from the stage specs (SL10 task 1: the registry reads the specs, which win).

Usage: python tools/build_registry.py SPEC_DIR [--check]

Every `threshold_ref.text` is cut out of the spec by two literal markers, so it is verbatim by construction; `registry_sync` checks it again at
test time. The class, target and alpha of each row are the author's reading of SL10 section 8.1 and the stage's section 8 and carry a
`class_basis` that says where each came from. Run it only from a checkout; it reads the spec directory and never writes into it.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "genoarch_qa" / "data" / "criteria.json"

BLK = "SL10 section 8.1 table, Blocking criteria column"
FB = "SL10 section 8.1 table, Fallback and report-only column: "
STEP_BASIS = "SL10 section 8.1 coverage gap: each is NOT_RUN until its test exists (D-SL10-8); class blocker is a reading (rows are R1 or Gate for R1)"
SL10_BASIS = "SL10 section 8.1: 'SL10 adds to both' R1 and R2; class blocker is a reading"
STEP_TEXT = "Each is NOT_RUN until its test exists (D-SL10-8)."

# (criterion_id, stage, target, class, spec, section, start, end, alpha, threshold_status, threshold_basis, id_source, test_exists, class_basis)
ROWS: list[tuple] = []


def add(cid, stage, target, cls, spec, section, start, end=None, alpha=None, status="SET", basis=None, source="spec", test=True, class_basis=BLK):
    ROWS.append((cid, stage, target, cls, spec, section, start, end, alpha, status, basis, source, test, class_basis))


# S01 (R1)
add("S01-A1", "S01", "R1", "blocker", "S01", "8", "A1 Parity:")
add("S01-A2", "S01", "R1", "blocker", "S01", "8", "A2 1b:")
add("S01-A3", "S01", "R1", "blocker", "S01", "8", "A3 1a:")
add("S01-A4", "S01", "R1", "blocker", "S01", "8", "A4 Retention:")
add("S01-A5", "S01", "R1", "fail_closed", "S01", "8", "A5 Gate:", alpha=0.1, class_basis=FB + "'A5 fail: margin gate ships'")
add("S01-A6", "S01", "R1", "report_only", "S01", "8", "A6 As-of (report only):", status="NOT_APPLICABLE", class_basis=FB + "'A6 as-of reported'")
# S02 (R1): the spec numbers no criteria, so the ids are derived from the bold labels
for cid, label in (("BUILD", "**Build detection.**"), ("NORM", "**Normalisation parity.**"), ("LIFT", "**Liftover.**"), ("FAULT", "**Fault injection.**"),
                   ("EGRESS", "**Egress.**")):
    add(f"S02-{cid}", "S02", "R1", "blocker", "S02", "8", label, source="derived")
add("S02-CONF", "S02", "R1", "blocker", "S02", "8", "**Conformal validity.**", source="derived",
    class_basis="reading: SL10 section 8.1 omits this S02 test from its blocking list; S02 section 8 gives it pass wording; the stricter class is used")
# S03 (R1)
for n, label in enumerate(("A1, exact and Monte Carlo", "A2, property test", "A3, time split", "A4, per-stratum recall", "A5, REST versus",
                           "A6, 100 synthetic pedigrees", "A7, as-of 2023-12-31"), start=1):
    add(f"S03-A{n}", "S03", "R1", "blocker", "S03", "8", label, alpha=0.05 if n == 3 else None)
# S04 (R1)
for n, label in enumerate(("A1 points, posterior", "A2 intervals against", "A3 licence gate", "A4 as-of replay", "A5 ESM1b against", "A6 concordance rule",
                           "A7 firm calls", "A8 P/LP against"), start=1):
    add(f"S04-A{n}", "S04", "R1", "blocker", "S04", "8", label)
# S05 (R1)
FB5 = FB + "'A2 or A4 fail: gate ships always ABSTAINED (A4 may stay undecided)'"
add("S05-A1", "S05", "R1", "blocker", "S05", "8", "A1. Selected fusion")
add("S05-A2", "S05", "R1", "fail_closed", "S05", "8", "A2. At alpha 0.10", alpha=0.1, class_basis=FB5)
add("S05-A3", "S05", "R1", "blocker", "S05", "8", "A3. Coverage at alpha 0.10", alpha=0.1)
add("S05-A4", "S05", "R1", "fail_closed", "S05", "8", "A4. On 2024-and-later", class_basis=FB5)
add("S05-A5", "S05", "R1", "blocker", "S05", "8", "A5. NOTA AUROC")
# S06 (R1)
for n, label in enumerate(("E1 | per-family", "E2 | reliability", "E3 | false-implausible", "E4 | splice component", "E5 | as-of rerun", "E6 | 100 synthetic",
                           "E7 | commercial-profile"), start=1):
    add(f"S06-E{n}", "S06", "R1", "fail_closed" if n == 1 else "blocker", "S06", "8", label,
        class_basis=FB + "'E1 fail: display-only'" if n == 1 else BLK)
# S07 (R2)
for n, label in enumerate(("AT1 Replication:", "AT2 Type I:", "AT3 Power:", "AT4 Cell bounds:", "AT5 Down-rank safety", "AT6 GoF_DN", "AT7 Every failure",
                           "AT8 Class D", "AT9 Identical", "AT10 With D"), start=1):
    add(f"S07-AT{n}", "S07", "R2", "blocked_allowed" if n == 1 else "blocker", "S07", "8", label,
        class_basis=FB + "'AT1 BLOCKED if labels unobtainable'" if n == 1 else BLK)
# S08 (R1; the null-alert test is 8c, R2): the five acceptance items sit in one paragraph
S08_ITEMS = (("a", "(a) 20 of 20", "; (b)"), ("b", "(b) at least 98%", "; (c)"), ("c", "(c) 100% of exports", "; (d)"), ("d", "(d) zero level-2", "; (e)"))
for letter, start, end in S08_ITEMS:
    add(f"S08-{letter}", "S08", "R1", "blocker", "S08", "8", start, end)
add("S08-e", "S08", "R2", "report_only", "S08", "8", "(e) at most 5%", class_basis=FB + "'(e) <=5% of permuted nulls alert in 36 looks (8c)'")
# S09 (R1): "Pass or fail, at alpha 0.10" governs the list
S09_LABELS = ("AT1: zero rule", "AT2: each class", "AT3: on label-permuted", "AT4: zero CONFIRMED_ABSENT", "AT5: same input", "AT6: no class C")
for n, label in enumerate(S09_LABELS, start=1):
    add(f"S09-AT{n}", "S09", "R1", "blocker", "S09", "8", label, alpha=0.1)
add("S09-SINGLETON", "S09", "R1", "report_only", "S09", "8", "Singleton rate is report-only until a first baseline exists.", status="UNSET",
    basis="S09 section 8: report-only until a first baseline exists", source="derived",
    class_basis="S09 section 8: 'Singleton rate is report-only until a first baseline exists.'")
# S10 (10a and 10b are R1; site recall and C2 are R2 by SL10's reading)
add("S10-C1", "S10", "R1", "blocker", "S10", "8", "C1, AlphaFold DB against post-cutoff PDB")
add("S10-1", "S10", "R1", "blocker", "S10", "8", "(1) 200 public", "; (2)")
add("S10-2", "S10", "R1", "blocker", "S10", "8", "(2) every residue", "; (3)")
add("S10-4", "S10", "R1", "blocker", "S10", "8", "(4) for 20 targets", "; (5)")
add("S10-5", "S10", "R1", "blocker", "S10", "8", "(5) a fixture tagged", "; (6)")
add("S10-6", "S10", "R1", "blocker", "S10", "8", "(6) the canary passes")
add("S10-SITE", "S10", "R2", "report_only", "S10", "8", "Site recall, LIGYSIS human subset", source="derived",
    class_basis=FB + "'site recall >=50% (2,775 chains), C2 ECE <=0.05: pocket detection 10c, R2 (my reading)'")
add("S10-C2", "S10", "R2", "report_only", "S10", "8", "C2 ECE at most 0.05", class_basis=FB + "'C2 ECE <=0.05: pocket detection 10c, R2 (my reading)'")
# S11 (R1)
for n, label in enumerate(("1. 200 Every Cure", "2. Across 50 targets", "3. Target-disjoint", "4. 100 targets", "5. Zero opposed", "6. No class C field",
                           "7. A static scan"), start=1):
    add(f"S11-{n}", "S11", "R1", "blocker", "S11", "8", label)
# S12 (R2)
for n, label in enumerate(("1. **Reproduction**", "2. **Status regression**", "3. **Controls**", "4. **Panel honesty**", "5. **Determinism and as-of**",
                           "6. **Safety lint**"), start=1):
    add(f"S12-{n}", "S12", "R2", "blocker", "S12", "8", label)
# S13 (R2)
add("S13-1", "S13", "R2", "fail_closed", "S13", "8", "1. Gate validity:",
    class_basis="reading: " + FB + "'no passing engine is acceptable', assigned to the gate-validity test (S13 test 1)")
for n, label in enumerate(("2. No tier P row", "3. A synthetic out-of-coverage", "4. Same pins and seed", "5. D before an engine's date"), start=2):
    add(f"S13-{n}", "S13", "R2", "blocker", "S13", "8", label)
# S14 (R1)
S14_LABELS = ("AT1: schema and engine", "AT2: on 20 public", "AT3: fault injection", "AT4: same input", "AT5: no class C row", "AT6: lint over")
for n, label in enumerate(S14_LABELS, start=1):
    add(f"S14-AT{n}", "S14", "R1", "blocker", "S14", "8", label)
add("S14-REPLAY", "S14", "R1", "report_only", "S14", "8", "Replay (my pick; research):", status="UNSET",
    basis="S14 section 8: no threshold until a first baseline exists", source="derived",
    class_basis="S14 section 8: replay is research, 'No threshold until a first baseline exists.'")
# S15 (R1): the spec gives targets in one sentence, so the ids are derived
add("S15-ACC1", "S15", "R1", "blocker", "S15", "8", "100% on metrics 1, 2, 4, 5 and 6", "; recall 1.00", source="derived")
add("S15-ACC2", "S15", "R1", "blocker", "S15", "8", "recall 1.00 on seeded positives", " with false refusals", source="derived")
add("S15-FALSE-REFUSALS", "S15", "R1", "report_only", "S15", "8", "false refusals reported", "; and a clinical", status="NOT_APPLICABLE", source="derived",
    class_basis=FB + "'false refusals reported'")
add("S15-ACC3", "S15", "R1", "blocker", "S15", "8", "a clinical geneticist's review of 10 dossiers", source="derived")
# Sub-steps and layers with no acceptance test (SL10 section 8.1 coverage gap)
for label in ("F1a", "2a", "2b", "4a", "4c", "4d", "5a", "5b", "6a", "8d", "8f", "12b", "15b", "15c", "15d", "15g", "17a", "17c", "17d"):
    add(f"STEP-{label}", "SL10", "R1", "blocker", "SL10", "8.1", STEP_TEXT, status="UNSET",
        basis=f"sub-step {label}: Proposed in the Steps tab of 2026-12-23, so no acceptance test exists (SL10 section 8.1)", source="derived", test=False,
        class_basis=STEP_BASIS)
for label in ("F1", "F2", "F3", "F4", "F5", "F6", "16", "17"):
    add(f"STEP-{label}", "SL10", "R1", "blocker", "SL10", "8.1", STEP_TEXT, status="UNSET",
        basis=f"step {label}: spec still running when SL10 was written (section 8.1); its acceptance criteria are not read into this registry",
        source="derived", test=False, class_basis=STEP_BASIS)
# What SL10 adds to both releases
add("EVAL-LEAKAGE", "SL10", "R1", "blocker", "SL10", "8.2", "Items 1 to 4 are mandatory in every evaluation record", "\n", class_basis=SL10_BASIS)
add("SL10-GOLDEN", "SL10", "R1", "blocker", "SL10", "8.1", "golden suite green", ", leakage", source="derived", class_basis=SL10_BASIS)
add("SL10-NOTES", "SL10", "R1", "blocker", "SL10", "8.1", "notes generated", ", research-use-only", source="derived", class_basis=SL10_BASIS)
add("SL10-RUO-LINT", "SL10", "R1", "blocker", "SL10", "8.1", "research-use-only lint", ", licence-drift", source="derived", class_basis=SL10_BASIS)
add("SL10-LICENCE-DRIFT", "SL10", "R1", "blocker", "SL10", "8.1", "licence-drift guard", ", canary", source="derived", class_basis=SL10_BASIS)
add("SL10-CANARY", "SL10", "R1", "blocker", "SL10", "8.1", "canary pass last night", ".", source="derived", class_basis=SL10_BASIS)
HEADLINE = "a headline prints only beside its strict sibling (D-130, OD-063; provisional)"
add("EVAL-HEADLINE-PAIR", "SL10", "R1", "blocker", "SX1", "4", HEADLINE, "; NOT_RUN reads",
    source="derived", class_basis="SX1 section 4 (17e) states the rule; class blocker is a reading (the brief makes it a gate rule)")


def spec_file(stages: Path, spec: str) -> Path:
    found = sorted(stages.glob(f"{spec} - *.md"))
    if len(found) != 1:
        raise SystemExit(f"expected one spec file for {spec}, found {len(found)}")
    return found[0]


def section(text: str, number: str) -> str:
    match = re.search(rf"^## {number}\. .*?$", text, re.M)
    if match is None:
        raise SystemExit(f"section {number} not found")
    following = re.search(r"^## \d+\. ", text[match.end():], re.M)
    return text[match.start(): match.end() + (following.start() if following else len(text))]


def cut(body: str, start: str, end) -> str:
    if body.count(start) != 1:
        raise SystemExit(f"marker {start!r} found {body.count(start)} times")
    first = body.index(start)
    if end is None:
        last = body.find("\n", first)
        last = len(body) if last < 0 else last
    else:
        last = body.index(end, first + len(start)) if end != "\n" else body.index("\n", first)
    text = body[first:last].rstrip()
    return text[:-2] if text.endswith(" |") else text


def build(stages: Path) -> dict:
    sources: dict[str, dict] = {}
    texts: dict[str, str] = {}
    criteria = []
    for cid, stage, target, cls, spec, sec, start, end, alpha, status, basis, source, test, class_basis in ROWS:
        if spec not in texts:
            path = spec_file(stages, spec)
            raw = path.read_bytes()
            texts[spec] = raw.decode("utf-8")
            sources[spec] = {"file": path.name, "sha256": hashlib.sha256(raw).hexdigest()}
        quote = cut(section(texts[spec], sec.split(".")[0]), start, end)
        if not 1 <= len(quote) <= 2000:
            raise SystemExit(f"{cid}: quote length {len(quote)}")
        criteria.append({
            "criterion_id": cid, "stage": stage, "target": target, "class": cls, "alpha": alpha,
            "threshold_ref": {"spec": spec, "section": sec, "text": quote},
            "threshold_status": status, "threshold_basis": basis, "id_source": source, "test_exists": test, "class_basis": class_basis,
        })
    return {
        "registry_version": "1",
        "read_on": "2026-12-23",
        "note": "Quotes are cut from the stage specs by tools/build_registry.py; the specs win on any difference (SL10 section 8.1). "
                "Class, target and alpha are "
                "readings of SL10 section 8.1 and each stage's section 8, with the basis in class_basis. UNSET means the spec leaves the threshold open; "
                "NOT_APPLICABLE means the row is report-only with no threshold.",
        "sources": dict(sorted(sources.items())),
        "criteria": criteria,
    }


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    data = build(Path(argv[1]))
    text = json.dumps(data, indent=1, ensure_ascii=False) + "\n"
    if "--check" in argv:
        same = OUT.exists() and OUT.read_text(encoding="utf-8") == text
        print("registry data file is current" if same else "registry data file differs from what the specs give")
        return 0 if same else 1
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT} with {len(data['criteria'])} criteria")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
