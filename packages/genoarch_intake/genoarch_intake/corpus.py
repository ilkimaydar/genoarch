"""Run the IMP06 reference corpus through the bridge and compare it with the S19 reference results (a check for the integration agent).

The corpus (`s19_reference_cases.synthetic.json`, SYNTHETIC, 177 cases) was built by IMP06 from the four S19 example inputs: each case is one example with a
few dotted paths set (`spec.` and `intake.` prefixes, `{"$delete": true}` removes a key), and `expected` holds the compact result of the S19 reference
engine. This module rebuilds each file, converts it with `bridge.convert`, triages the result with the rule-table engine and compares the compact forms.
It also runs the shipped `genoarch_schema.triage_raw` on the same raw files, to show what the bridge changes.

CLI: `python -m genoarch_intake.corpus CORPUS_JSON EXAMPLES_DIR` prints the report; exit status 1 when a converted case differs from S19 on anything but
the refusal field paths. Nothing here reads the network or the environment.
"""
from __future__ import annotations

import copy
import json
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from genoarch_schema import TriageResult
from genoarch_schema import triage_raw as schema_triage_raw
from genoarch_schema.intake import RULES

from .bridge import BridgeResult, convert
from .engine import RuleEngine

DELETE = {"$delete": True}
EXAMPLE_NAMES = ("complete", "incomplete", "hold", "schema_violation")
STATUS_LETTER = {"PRESENT": "P", "MISSING": "M", "NOT_APPLICABLE": "N", "ATTESTED_UNVERIFIED": "A"}
COMPARED = ("case_ref", "verdict", "abstention", "checklist", "ledger", "prior_variants", "requests")


def apply_sets(base_spec: Any, base_intake: Any, sets: dict[str, Any]) -> tuple[Any, Any]:
    """Set dotted paths on copies of the two halves. Same semantics as IMP06's corpus builder (`apply_sets`): a one-part path replaces a whole half."""
    roots = {"spec": copy.deepcopy(base_spec), "intake": copy.deepcopy(base_intake)}
    for path, value in sets.items():
        parts = path.split(".")
        if len(parts) == 1:
            roots[parts[0]] = value
            continue
        node = roots[parts[0]]
        for key in parts[1:-1]:
            node = node[int(key)] if isinstance(node, list) else node[key]
        last = parts[-1]
        if value == DELETE:
            del node[last]
        elif isinstance(node, list):
            node[int(last)] = value
        else:
            node[last] = value
    return roots["spec"], roots["intake"]


def compact(result: TriageResult) -> dict[str, Any]:
    """The comparable part of a triage result, in the compact text form of the corpus `expected` blocks (hashes and feeds are left out)."""
    items = []
    for item in result.checklist:
        code, severity = RULES[item.rule][0], RULES[item.rule][1]
        token = item.rule + ("." + item.subject if item.subject else "") + STATUS_LETTER[item.status]
        if item.code != code:
            token += "!c=" + item.code
        if item.severity != severity:
            token += "!s=" + item.severity
        items.append(token)
    ledger = []
    for row in result.ledger:
        rerun = ",".join(f"{x.reason}@{x.restart_stage}" for x in row.rerun)
        fields = (
            row.test_id, row.method, row.analysis_scope, row.result, row.report_year, row.years_elapsed, row.elapsed_class, row.strong_negative,
            row.basis, rerun
        )
        ledger.append("|".join(str(x) for x in fields))
    prior = ["|".join([p.variant_id, p.test_id, p.gene or "-", p.reported_class, p.priority, ",".join(p.flags)]) for p in result.prior_variants]
    abstention = result.abstention
    return {
        "verdict": result.verdict,
        "case_ref": result.f1_case_ref,
        "abstention": None if abstention is None else {"code": abstention.code, "fields": list(abstention.fields)},
        "checklist": " ".join(items),
        "ledger": ledger,
        "prior_variants": prior,
        "requests": ["|".join([r.item_code, r.rule, r.priority]) for r in result.requests],
    }


def _strip_prefix(path: str) -> str:
    for prefix in ("case_spec.", "case_intake.", "intake.", "spec."):
        if path.startswith(prefix):
            return path[len(prefix):]
    return path


@dataclass
class CaseOutcome:
    """What happened to one corpus case."""

    name: str
    s19_verdict: str
    s19_hold_schema: bool
    shipped_hold_schema: bool
    converted: bool
    refusal_code: Optional[str] = None
    refusal_paths: list[str] = field(default_factory=list)
    verdict: Optional[str] = None
    differs: list[str] = field(default_factory=list)
    paths_equal: Optional[bool] = None


@dataclass
class CorpusReport:
    """Counts and per-case outcomes of one corpus run."""

    total: int
    outcomes: list[CaseOutcome]
    s19_verdicts: dict[str, int]
    counts: dict[str, int]
    refusal_codes: dict[str, int]
    s19_accepted_refused_codes: dict[str, int]
    differing: list[tuple[str, list[str]]]
    field_differences: dict[str, int]


def load_corpus(path: Path) -> dict[str, Any]:
    """The corpus file as a dict (keys `_label`, `config`, `messages`, `rules`, `ruleset_version`, `cases`)."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load_examples(folder: Path) -> dict[str, Any]:
    """The four S19 example inputs, by short name, from `example_<name>.input.json` files."""
    return {name: json.loads((Path(folder) / f"example_{name}.input.json").read_text(encoding="utf-8")) for name in EXAMPLE_NAMES}


def case_file(case: dict[str, Any], examples: dict[str, Any]) -> dict[str, Any]:
    """The bare `{case_spec, case_intake}` pair of one corpus case."""
    base = examples[case["base"]]
    spec, intake = apply_sets(base["case_spec"], base["case_intake"], case["set"])
    return {"case_spec": spec, "case_intake": intake}


def _expects_hold_schema(expected: dict[str, Any]) -> bool:
    return bool(expected["abstention"] and expected["abstention"]["code"] == "HOLD_SCHEMA")


def _hold_schema(result: TriageResult) -> bool:
    return result.abstention is not None and result.abstention.code == "HOLD_SCHEMA"


def run_corpus(corpus: dict[str, Any], examples: dict[str, Any], *, engine: Optional[RuleEngine] = None) -> CorpusReport:
    """Convert and triage every corpus case and compare with the S19 reference result stored in the corpus."""
    runner = engine if engine is not None else RuleEngine()
    outcomes: list[CaseOutcome] = []
    field_differences: Counter[str] = Counter()
    differing: list[tuple[str, list[str]]] = []
    for case in corpus["cases"]:
        expected = case["expected"]
        raw = case_file(case, examples)
        shipped = schema_triage_raw(raw["case_spec"], raw["case_intake"])
        bridged: BridgeResult = convert(raw)
        outcome = CaseOutcome(
            name=case["name"], s19_verdict=expected["verdict"], s19_hold_schema=_expects_hold_schema(expected), shipped_hold_schema=_hold_schema(shipped),
            converted=bridged.ok,
        )
        if bridged.ok:
            assert bridged.case is not None and bridged.intake is not None
            mine = compact(runner.triage(bridged.case, bridged.intake))
            outcome.verdict = mine["verdict"]
            for key in COMPARED:
                if key == "case_ref" and outcome.s19_hold_schema:
                    continue  # S19 writes the placeholder UNPARSED for a rejected input; the IMP01 engine knows the reference of a case-level refusal
                if key == "abstention":
                    left, right = mine["abstention"], expected["abstention"]
                    if (left and left["code"]) != (right and right["code"]):
                        outcome.differs.append("abstention")
                    elif left and right and left["fields"] != right["fields"]:
                        outcome.paths_equal = False
                elif mine[key] != expected[key]:
                    outcome.differs.append(key)
        else:
            assert bridged.refusal is not None
            outcome.refusal_code = bridged.refusal.code
            outcome.refusal_paths = list(bridged.refusal.paths)
            if outcome.s19_hold_schema:
                outcome.paths_equal = sorted(_strip_prefix(p) for p in bridged.refusal.paths) == sorted(expected["abstention"]["fields"])
        for key in outcome.differs:
            field_differences[key] += 1
        if outcome.differs:
            differing.append((outcome.name, list(outcome.differs)))
        outcomes.append(outcome)
    return _summarise(corpus, outcomes, field_differences, differing)


def _summarise(corpus: dict[str, Any], outcomes: list[CaseOutcome], field_differences: Counter[str], differing: list[tuple[str, list[str]]]) -> CorpusReport:
    accepted = [o for o in outcomes if not o.s19_hold_schema]
    rejected = [o for o in outcomes if o.s19_hold_schema]
    converted = [o for o in outcomes if o.converted]
    counts = {
        "cases": len(outcomes),
        "s19_hold_schema": len(rejected),
        "s19_accepted": len(accepted),
        "shipped_triage_raw_hold_schema": sum(o.shipped_hold_schema for o in outcomes),
        "converted": len(converted),
        "refused": len(outcomes) - len(converted),
        "s19_accepted_and_converted": sum(o.converted for o in accepted),
        "s19_accepted_and_refused": sum(not o.converted for o in accepted),
        "s19_hold_schema_and_refused": sum(not o.converted for o in rejected),
        "s19_hold_schema_but_converted": sum(o.converted for o in rejected),
        "s19_hold_schema_converted_and_hold_schema_by_engine": sum(o.converted and o.verdict == "HOLD" and not o.differs for o in rejected),
        "converted_all_compared_parts_equal": sum(o.converted and not o.differs for o in outcomes),
        "converted_with_a_difference": sum(o.converted and bool(o.differs) for o in outcomes),
        "converted_with_refusal_field_paths_different": sum(o.converted and o.paths_equal is False for o in outcomes),
        "refused_with_same_field_paths_as_s19": sum((not o.converted) and o.paths_equal is True for o in rejected),
        "refused_with_other_field_paths_than_s19": sum((not o.converted) and o.paths_equal is False for o in rejected),
    }
    return CorpusReport(
        total=len(outcomes), outcomes=outcomes, s19_verdicts=dict(sorted(Counter(o.s19_verdict for o in outcomes).items())), counts=counts,
        refusal_codes=dict(sorted(Counter(o.refusal_code for o in outcomes if o.refusal_code).items())),
        s19_accepted_refused_codes=dict(sorted(Counter(o.refusal_code for o in accepted if o.refusal_code).items())),
        differing=differing, field_differences=dict(sorted(field_differences.items())),
    )


def format_report(report: CorpusReport) -> str:
    """The report as plain text, one fact per line, in a fixed order."""
    lines = [f"corpus cases: {report.total}", "S19 reference verdicts: " + ", ".join(f"{k}={v}" for k, v in report.s19_verdicts.items())]
    lines += [f"{key}: {value}" for key, value in report.counts.items()]
    lines.append("refusal codes (all refused): " + (", ".join(f"{k}={v}" for k, v in report.refusal_codes.items()) or "none"))
    lines.append("refusal codes (S19 accepted the case): " + (", ".join(f"{k}={v}" for k, v in report.s19_accepted_refused_codes.items()) or "none"))
    lines.append("compared parts that differ: " + (", ".join(f"{k}={v}" for k, v in report.field_differences.items()) or "none"))
    for name, parts in report.differing:
        lines.append(f"  differs: {name}: {', '.join(parts)}")
    for outcome in report.outcomes:
        if (not outcome.converted) and not outcome.s19_hold_schema:
            lines.append(f"  refused although S19 accepts: {outcome.name}: {outcome.refusal_code} {','.join(outcome.refusal_paths)}")
        if outcome.converted and outcome.s19_hold_schema and not outcome.verdict == "HOLD":
            lines.append(f"  converted although S19 rejects: {outcome.name}: verdict {outcome.verdict}")
    return "\n".join(lines) + "\n"


def main(argv: Optional[list[str]] = None) -> int:
    """Command line entry: `python -m genoarch_intake.corpus CORPUS_JSON EXAMPLES_DIR`."""
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 2:
        print("usage: python -m genoarch_intake.corpus CORPUS_JSON EXAMPLES_DIR", file=sys.stderr)
        return 2
    report = run_corpus(load_corpus(Path(args[0])), load_examples(Path(args[1])))
    sys.stdout.write(format_report(report))
    return 1 if report.counts["converted_with_a_difference"] else 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = [
    "CaseOutcome", "CorpusReport", "DELETE", "EXAMPLE_NAMES", "apply_sets", "case_file", "compact", "format_report", "load_corpus", "load_examples", "main",
    "run_corpus",
]
