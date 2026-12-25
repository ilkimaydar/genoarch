"""Synthetic evaluation harness skeleton (S20 §8, backlog S20-15): checks A1 to A8, one line each, PASS, FAIL or NOT_RUN, with the evidence.

No public ground truth supports an accuracy claim for CNV classes (S20 §8, Evaluation Protocol rule 7), so these checks test arithmetic, agreement with an
injected oracle,
stability, parsing, replay and abstention on SYNTHETIC inputs; none of them measures accuracy. Checks that need data or people this workspace does not have
are NOT_RUN with
the reason, never PASS: A2 needs 200 or more public ClinVar CNV records and ClassifyCNV, A5 needs the repeat module, A6 needs a public SV cohort
(UNVERIFIED), and the
human half of A1 needs the ClinGen calculator. A NOT_RUN line is not a failure and not a pass.
"""

from __future__ import annotations

import dataclasses
import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Optional

from genoarch_schema import sha256_hex

from .constants import GAIN_S2, LOSS_S2
from .example import ExampleBundle, run_example
from .inputs import S02Sex
from .merge import merge_calls
from .parse_vcf import parse_sv_vcf
from .pipeline import analyse
from .rubric import evaluate_config, score, tier

PASS, FAIL, NOT_RUN = "PASS", "FAIL", "NOT_RUN"
A2_PASS_FRACTION = 0.95  # S20 §8 A2 (my pick in the spec)
A2_MIN_RECORDS = 200  # S20 §8 A2
A3_MAX_MISS = 0.01  # S20 §8 A3 (my pick in the spec)
A4_FUZZ_LINES = 1000  # S20 §8 A4
SEED = 20261225


@dataclass(frozen=True)
class CheckResult:
    """One line of the self-test: id, the spec gate it answers, the invariant, the state and the evidence."""

    id: str
    gate: str
    invariant: str
    state: str
    evidence: str

    def line(self) -> str:
        """`STATE id [gate] invariant :: evidence`."""
        return f"{self.state} {self.id} [{self.gate}] {self.invariant} :: {self.evidence}"


def _result(check_id: str, gate: str, invariant: str, ok: Optional[bool], evidence: str) -> CheckResult:
    return CheckResult(check_id, gate, invariant, NOT_RUN if ok is None else PASS if ok else FAIL, evidence)


def check_a1(oracle: Optional[Any]) -> list[CheckResult]:
    """A1 arithmetic: the tier boundaries and the gene-count steps, and (with an oracle module that has `score`, `tier`, `LOSS_S2`, `GAIN_S2`) every table
    row."""
    from .rubric import gene_count_points

    points = (99, 98, 90, 89, -89, -90, -98, -99)
    expected = ["P", "LP", "LP", "VUS", "VUS", "LB", "LB", "B"]
    got = [tier(p) for p in points]
    steps_ok = [gene_count_points("loss", n) for n in (24, 25, 34, 35)] == [0, 45, 45, 90] and [gene_count_points("gain", n) for n in (34, 35, 49, 50)] == [
        0,
        45,
        45,
        90,
    ]
    out = [
        _result(
            "A1a",
            "S20 §8 A1",
            "tier boundaries and gene-count steps equal the spec's stated values",
            got == expected and steps_ok,
            f"tiers {got}; steps ok={steps_ok}",
        )
    ]
    if oracle is None:
        out.append(_result("A1b", "S20 §8 A1", "every row of Tables 1 and 2 equals the oracle", None, "no oracle injected"))
    else:
        bad = []
        tables = {"loss": (LOSS_S2, oracle.LOSS_S2), "gain": (GAIN_S2, oracle.GAIN_S2)}
        for kind, (mine, theirs) in tables.items():
            if mine != theirs:
                bad.append(f"{kind} table differs")
            for code in sorted(theirs):
                if code not in mine:
                    bad.append(f"{kind} {code} missing here")
                elif score(kind, [code], 10) != oracle.score(kind, [code], 10):
                    bad.append(f"{kind} {code}")
        for h in range(-250, 251):
            if tier(h) != oracle.tier(h):
                bad.append(f"tier {h}")
        out.append(
            _result(
                "A1b",
                "S20 §8 A1",
                "every row of Tables 1 and 2 and every tier boundary equals the oracle",
                not bad,
                f"{len(LOSS_S2) + len(GAIN_S2)} rows compared; mismatches {bad[:5]}",
            )
        )
    out.append(
        _result("A1c", "S20 §8 A1", "a human matches 30 synthetic scenarios to the ClinGen calculator", None, "needs a person and the calculator (not fetched)")
    )
    return out


def check_a2(pairs: Optional[Sequence[tuple[Any, Any]]] = None) -> CheckResult:
    """A2 oracle agreement on injected (this package's section points, oracle's section points) pairs; NOT_RUN under 200 pairs, since the spec asks for 200
    or more."""
    if not pairs:
        return _result(
            "A2",
            "S20 §8 A2",
            "automated section points equal ClassifyCNV's on 200 or more public ClinVar records for 95% or more",
            None,
            "no records and no oracle offline",
        )
    agree = sum(1 for mine, theirs in pairs if mine == theirs)
    fraction = agree / len(pairs)
    if len(pairs) < A2_MIN_RECORDS:
        return _result("A2", "S20 §8 A2", "agreement on 200 or more records", None, f"only {len(pairs)} pairs; agreement {fraction:.3f} reported, not judged")
    return _result("A2", "S20 §8 A2", "agreement of at least 0.95", fraction >= A2_PASS_FRACTION, f"{agree} of {len(pairs)} agree ({fraction:.3f})")


def jitter_vcf(starts: Sequence[int], end: int = 2_090_000, cipos: int = 2500, ciend: int = 100) -> str:
    """A SYNTHETIC VCF of imprecise deletions on chromosome 5 whose starts sweep across the exons of GENE_D (used by A3)."""
    head = (
        "##fileformat=VCFv4.5\n##source=SYNTHETIC jitter grid, not a real person\n"
        "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tPROBAND\tFATHER\tMOTHER\n"
    )
    rows = [
        f"5\t{s}\tSYN_J{i}\tN\t<DEL>\t.\tPASS\t"
        f"IMPRECISE;SVTYPE=DEL;END={end};SVLEN={-(end - s)};CIPOS={-cipos},{cipos};CIEND={-ciend},{ciend}\tGT\t0/1\t0/0\t0/0"
        for i, s in enumerate(starts)
    ]
    return head + "\n".join(rows) + "\n"


def check_a3(bundle: ExampleBundle, steps: int = 7) -> CheckResult:
    """A3 stability: on a jitter grid, an event whose class changes at any grid point must be flagged unstable by the corner rule; the miss rate must be at
    most 1%."""
    starts = list(range(1_990_000, 2_014_000, 2_000))
    parsed = parse_sv_vcf(jitter_vcf(starts), caller="jitter")
    events, _ = merge_calls(parsed.calls, overlap_min=1.0)  # distinct starts stay distinct events
    snapshot = bundle.dosage[-1]
    misses, grid_unstable, corner_unstable = 0, 0, 0
    from .rubric import score_event

    for event in events:
        cnv = score_event(event, bundle.genes, snapshot)
        assert cnv is not None
        tiers = set()
        for i in range(steps):
            ds = event.ci_start[0] + (event.ci_start[1] - event.ci_start[0]) * i // (steps - 1)
            for j in range(steps):
                de = event.ci_end[0] + (event.ci_end[1] - event.ci_end[0]) * j // (steps - 1)
                tiers.add(evaluate_config("loss", event, "grid", event.start + ds, event.end + de, bundle.genes, snapshot, False, ()).scored["tier"])
        changed = len(tiers) > 1
        grid_unstable += changed
        corner_unstable += not cnv["tier_stable"]
        misses += changed and bool(cnv["tier_stable"])
    rate = misses / len(events)
    return _result(
        "A3",
        "S20 §8 A3",
        "instability is raised wherever any grid point changes class; the four-corner rule misses at most 1%",
        rate <= A3_MAX_MISS,
        f"{len(events)} synthetic events, {steps * steps} grid points each: grid-unstable {grid_unstable}, "
        f"corner-unstable {corner_unstable}, misses {misses} (rate {rate:.3f})",
    )


def _valid_lines(n: int) -> list[str]:
    """`n` valid SYNTHETIC SV lines with distinct positions on chromosomes 1 to 22."""
    types = ("DEL", "DUP", "INV")
    lines = []
    for i in range(n):
        svtype, size, pos = types[i % 3], 100 + 137 * i, 1000 + 9973 * i
        svlen = f";SVLEN={-size if svtype == 'DEL' else size}" if svtype != "INV" else ""
        lines.append(f"{1 + i % 22}\t{pos}\tSYN{i}\tN\t<{svtype}>\t.\tPASS\tSVTYPE={svtype};END={pos + size}{svlen}\tGT\t0/1\t0/0\t0/0")
    return lines


def _mutate(line: str, rng: random.Random) -> str:
    """One random damage to a line: cut, delete, insert, swap a separator, duplicate a field, blank a field, or bloat a number."""
    cells = line.split("\t")
    choice = rng.randrange(8)
    if choice == 0:
        return line[: rng.randrange(len(line) + 1)]
    if choice == 1 and line:
        i = rng.randrange(len(line))
        return line[:i] + line[i + 1 :]
    if choice == 2:
        i = rng.randrange(len(line) + 1)
        return line[:i] + rng.choice(["\x00", "\u202e", "é", ";", "=", ",", "<", "[", "9" * 40]) + line[i:]
    if choice == 3:
        return line.replace("\t", " ", 1)
    if choice == 4:
        i = rng.randrange(len(cells))
        return "\t".join(cells[:i] + [cells[i]] + cells[i:])
    if choice == 5:
        cells[rng.randrange(len(cells))] = ""
        return "\t".join(cells)
    if choice == 6:
        cells[rng.randrange(len(cells))] = "9" * 30
        return "\t".join(cells)
    return "\t".join(reversed(cells))


def check_a4(seed: int = SEED, fuzz_lines: int = A4_FUZZ_LINES) -> list[CheckResult]:
    """A4 parsing: no valid synthetic record is lost, and `fuzz_lines` mutated lines never raise (the seed is a parameter, so the run is repeatable)."""
    valid = _valid_lines(300)
    text = "##fileformat=VCFv4.5\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tPROBAND\tFATHER\tMOTHER\n" + "\n".join(valid) + "\n"
    parsed = parse_sv_vcf(text, caller="gen", roles={"proband": "PROBAND", "father": "FATHER", "mother": "MOTHER"})
    rng = random.Random(seed)
    crashes, kept = 0, 0
    for _ in range(fuzz_lines):
        damaged = _mutate(rng.choice(valid), rng)
        try:
            kept += len(parse_sv_vcf(damaged, caller="fuzz").calls)
        except Exception:  # the check exists to count any exception from the parser
            crashes += 1
    return [
        _result(
            "A4a",
            "S20 §8 A4",
            "no valid synthetic record is lost",
            len(parsed.calls) == len(valid) and not parsed.drops,
            f"{len(parsed.calls)} of {len(valid)} kept, {len(parsed.drops)} dropped",
        ),
        _result(
            "A4b",
            "S20 §8 A4",
            f"{fuzz_lines} fuzzed lines never crash",
            crashes == 0,
            f"seed {seed}: {crashes} exceptions, {kept} damaged lines still parsed as calls",
        ),
    ]


def class_churn(before: Mapping[str, Any], after: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Events present in both outputs whose issued class differs (`withheld` when none was issued). Reported, with no pass line (S20 §8 A7)."""

    def classes(output: Mapping[str, Any]) -> dict[str, str]:
        return {e["id"]: (e["cnv"]["tier_rubric"] or "withheld") if e["cnv"] else "no_class" for e in output["events"]}

    a, b = classes(before), classes(after)
    return [{"event": k, "before": a[k], "after": b[k]} for k in sorted(set(a) & set(b)) if a[k] != b[k]]


def check_a7(bundle: ExampleBundle) -> list[CheckResult]:
    """A7 replay: the same inputs give byte-identical output; class churn between two dosage snapshots is reported."""
    first, second = run_example(bundle), run_example(bundle)
    same = sha256_hex(first) == sha256_hex(second)
    snap = bundle.dosage[-1]
    changed = dict(snap.genes)
    changed["GENE_D"] = dataclasses.replace(changed["GENE_D"], hi=0)
    later = type(snap)("synthetic-variant", "2026-12-02", changed, snap.regions, "0" * 64, True)
    churn = class_churn(first, analyse(bundle.inp, bundle.files, genes=bundle.genes, dosage=later))
    return [
        _result("A7a", "S20 §8 A7", "the same snapshot gives byte-identical output", same, f"output digest {sha256_hex(first)[:16]} twice"),
        CheckResult("A7b", "S20 §8 A7", "class churn between dosage snapshots is reported (no pass line)", "REPORTED", f"{len(churn)} events changed: {churn}"),
    ]


def check_a8(bundle: ExampleBundle) -> CheckResult:
    """A8 abstention: no class for an unresolved sex on X or Y, a rearrangement or an unstable event (100%)."""
    x_vcf = (
        "##fileformat=VCFv4.5\n##source=SYNTHETIC, not a real person\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tPROBAND\n"
        "X\t500000\tSYN_X1\tN\t<DEL>\t.\tPASS\tSVTYPE=DEL;END=520100;SVLEN=-20100\tGT\t0/1\n"
    )
    unresolved = dataclasses.replace(
        bundle.inp, files=(("sv_vcf", "x.vcf"),), pedigree={}, gene_posteriors={}, small_variant_models={}, sex=S02Sex(None, None, "unresolved")
    )
    resolved = dataclasses.replace(unresolved, sex=S02Sex("F", "F", "consistent"))
    outputs = [run_example(bundle)]
    for item in (unresolved, resolved):
        outputs.append(analyse(item, {"x.vcf": x_vcf}, genes=bundle.genes, dosage=bundle.dosage))
    cases, violations = 0, []
    for out in outputs:
        by_id = {e["id"]: e for e in out["events"]}
        for item in out["abstentions"]:
            if item.get("event") is None:
                continue
            cases += 1
            cnv = by_id[item["event"]]["cnv"]
            if item["code"] in ("SEX_UNRESOLVED", "COMPLEX_REARRANGEMENT") and cnv is not None:
                violations.append(item["event"])
            if item["code"] == "TIER_UNSTABLE" and (cnv is None or cnv["tier_rubric"] is not None):
                violations.append(item["event"])
    sex_codes = [a["code"] for a in outputs[1]["abstentions"]] + [a["code"] for a in outputs[2]["abstentions"]]
    contrast = sex_codes == ["SEX_UNRESOLVED"] and outputs[2]["events"][0]["cnv"] is not None
    return _result(
        "A8",
        "S20 §8 A8",
        "no class for unresolved sex, rearrangements or unstable events (100%)",
        not violations and contrast and cases >= 3,
        f"{cases} abstentions checked, violations {violations}, sex contrast {contrast}",
    )


def run_all(bundle: ExampleBundle, *, oracle: Optional[Any] = None, seed: int = SEED, fuzz_lines: int = A4_FUZZ_LINES) -> list[CheckResult]:
    """All checks in order A1 to A8. A5 and A6 are NOT_RUN: the repeat module is not built and no public SV cohort is named."""
    results = [*check_a1(oracle), check_a2(), check_a3(bundle), *check_a4(seed, fuzz_lines)]
    results.append(
        _result(
            "A5", "S20 §8 A5", "repeat threshold status equals STRchive's at the pinned tag", None, "the repeat module is not built (S20-13, LICENCE D-S20-4)"
        )
    )
    results.append(
        _result(
            "A6",
            "S20 §8 A6",
            "top-10 recovery on a public SV cohort beats S01's gene-only ranking",
            None,
            "cohort UNVERIFIED in the spec; not available offline",
        )
    )
    results.extend(check_a7(bundle))
    results.append(check_a8(bundle))
    return results


def summary(results: Sequence[CheckResult]) -> str:
    """The closing line of the self-test."""
    counts = {state: sum(1 for r in results if r.state == state) for state in (PASS, FAIL, NOT_RUN, "REPORTED")}
    return f"SUMMARY pass={counts[PASS]} fail={counts[FAIL]} not_run={counts[NOT_RUN]} reported={counts['REPORTED']}"


def exit_code(results: Sequence[CheckResult]) -> int:
    """1 when any check failed, else 0."""
    return 1 if any(r.state == FAIL for r in results) else 0
