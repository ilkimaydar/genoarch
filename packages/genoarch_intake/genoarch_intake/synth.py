"""Synthetic case generator for the S19 engine: operation lists, seeded random cases, pairwise rule combinations (S19 backlog task 14).

Every case built here is invented. Identifiers start with SYNTH, gene tokens are made up, and `SynthCase.envelope()` carries the label
`SYNTHETIC - not real patient data`. The shipped models forbid extra keys, so the label lives in the envelope around the two objects, not inside
them. No real person, report or note is read: the only inputs are `data/s19_synthetic_checks.yaml` and the seed.

The random generator uses only `random.Random(seed).random()`, so the same seed gives the same case on every Python 3 version (the algorithms behind
`choice` and `sample` have changed between versions; this one does not use them).
"""
from __future__ import annotations

import copy
import itertools
import random as _random
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any, Optional

from genoarch_schema import CaseIntake, CaseSpec, TriageResult, canonical_json, sha256_hex
from genoarch_schema.case import AnalysisScope, Build, Coverage, DataKind, Design, GeneCount, Method, Reanalysis, Result, Setting
from genoarch_schema.intake import FamilySummary, PhenotypingInfo, PriorVariant, SampleAvailability

from .table import DATA_DIR, literal_values, load_yaml_text

SYNTH_LABEL = "SYNTHETIC - not real patient data"
ENVELOPE_FORMAT = "genoarch.synthetic_intake_case"
CHECKS_PATH = DATA_DIR / "s19_synthetic_checks.yaml"
CHECK_KINDS = ("rule_case", "schema_rejection", "ledger", "prior_variant", "determinism", "hash_change")


class SynthError(ValueError):
    """An operation list or a data file entry that cannot be applied."""


@dataclass(frozen=True)
class SynthCase:
    """One synthetic case: a CaseSpec dictionary and a CaseIntake dictionary (or None for 'no intake supplied'), with a name."""

    name: str
    case: dict[str, Any]
    intake: Optional[dict[str, Any]]
    notes: tuple[str, ...] = field(default_factory=tuple)

    def envelope(self) -> dict[str, Any]:
        """The case wrapped with the SYNTHETIC label, ready to write as JSON."""
        return {"_label": SYNTH_LABEL, "format": ENVELOPE_FORMAT, "name": self.name, "case_spec": self.case, "case_intake": self.intake}

    def models(self) -> tuple[CaseSpec, Optional[CaseIntake]]:
        """Validate both halves with the shipped models (raises pydantic's ValidationError when a half is not valid)."""
        return CaseSpec.model_validate(self.case), (CaseIntake.model_validate(self.intake) if self.intake is not None else None)


# ---- data file ----------------------------------------------------------------------------------------------------------------------
@lru_cache(maxsize=1)
def _data() -> dict[str, Any]:
    data = load_yaml_text(CHECKS_PATH.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("label") != "SYNTHETIC - invented to exercise one rule each; not real patient data":
        raise SynthError("the synthetic data file is missing its SYNTHETIC label")
    return data


def synthetic_data() -> dict[str, Any]:
    """A deep copy of the parsed `s19_synthetic_checks.yaml` (base case and intake, fragments, the 42 checks, pairwise triggers and exclusions)."""
    return copy.deepcopy(_data())


def _resolve(value: Any, fragments: Mapping[str, Any]) -> Any:
    if isinstance(value, dict):
        if set(value) == {"$ref"}:
            name = value["$ref"]
            if name not in fragments:
                raise SynthError(f"unknown fragment '{name}'")
            return copy.deepcopy(fragments[name])
        return {key: _resolve(item, fragments) for key, item in value.items()}
    if isinstance(value, list):
        return [_resolve(item, fragments) for item in value]
    return value


def expand_ops(ops: Sequence[Any], data: Optional[Mapping[str, Any]] = None) -> list[list[Any]]:
    """Splice `{"$ops": name}` entries, resolve `{"$ref": name}` values, and return a flat list of [op, path, value] lists."""
    source = data if data is not None else _data()
    flat: list[list[Any]] = []
    for entry in ops:
        if isinstance(entry, dict) and set(entry) == {"$ops"}:
            name = entry["$ops"]
            if name not in source["op_sets"]:
                raise SynthError(f"unknown operation set '{name}'")
            flat.extend(expand_ops(source["op_sets"][name], source))
        elif isinstance(entry, (list, tuple)) and entry and entry[0] in ("set", "delete"):
            flat.append([_resolve(part, source["fragments"]) if index == 2 else part for index, part in enumerate(entry)])
        else:
            raise SynthError("an operation is ['set', path, value] or ['delete', path]")
    return flat


def _walk(root: Any, parts: list[str]) -> tuple[Any, str]:
    node = root
    for part in parts[:-1]:
        try:
            node = node[int(part)] if isinstance(node, list) else node[part]
        except (KeyError, IndexError, ValueError, TypeError) as exc:
            raise SynthError(f"the path has no element '{part}'") from exc
    return node, parts[-1]


def apply_ops(case: Mapping[str, Any], intake: Optional[Mapping[str, Any]], ops: Sequence[Sequence[Any]]) -> tuple[dict[str, Any], Optional[dict[str, Any]]]:
    """Apply `[op, path, value]` operations to deep copies of a case and an intake dictionary. Paths start with `case.` or `intake.`."""
    roots: dict[str, Any] = {"case": copy.deepcopy(dict(case)), "intake": copy.deepcopy(dict(intake)) if intake is not None else None}
    for entry in ops:
        op, path = entry[0], entry[1]
        root_name, _, rest = str(path).partition(".")
        if root_name not in roots or not rest:
            raise SynthError("a path starts with 'case.' or 'intake.' and names a field")
        if roots[root_name] is None:
            raise SynthError(f"there is no {root_name} to change")
        parent, last = _walk(roots[root_name], rest.split("."))
        try:
            if op == "set":
                if isinstance(parent, list):
                    parent[int(last)] = copy.deepcopy(entry[2])
                else:
                    parent[last] = copy.deepcopy(entry[2])
            else:
                del parent[last]
        except (KeyError, IndexError, ValueError, TypeError) as exc:
            raise SynthError(f"the operation on '{path}' cannot be applied") from exc
    return roots["case"], roots["intake"]


def base_pair() -> tuple[dict[str, Any], dict[str, Any]]:
    """Deep copies of the base case and intake, which trigger no rule."""
    data = synthetic_data()
    return data["base"]["case"], data["base"]["intake"]


def build_case(name: str, ops: Sequence[Any]) -> SynthCase:
    """The base case with the operations applied (`$ops` and `$ref` entries are expanded first)."""
    case, intake = base_pair()
    case, intake = apply_ops(case, intake, expand_ops(ops))
    return SynthCase(name=name, case=case, intake=intake)


def check_cases(kind: Optional[str] = None) -> list[tuple[dict[str, Any], SynthCase]]:
    """The 42 ported self-test checks as (check entry, built case) pairs, optionally only one kind."""
    out: list[tuple[dict[str, Any], SynthCase]] = []
    for entry in synthetic_data()["checks"]:
        if entry["kind"] not in CHECK_KINDS:
            raise SynthError(f"unknown check kind '{entry['kind']}'")
        if kind is None or entry["kind"] == kind:
            out.append((entry, build_case(f"{entry['id']}_{entry['s19_label']}", entry["ops"])))
    return out


# ---- reading results ---------------------------------------------------------------------------------------------------------------
def flagged(result: TriageResult) -> list[tuple[str, Optional[str]]]:
    """(rule, subject) of every MISSING or ATTESTED_UNVERIFIED checklist item, in checklist order."""
    return [(item.rule, item.subject) for item in result.checklist if item.status in ("MISSING", "ATTESTED_UNVERIFIED")]


def flagged_text(result: TriageResult) -> str:
    """Flagged items as `R12:T02,R13:V01` (a rule alone when it has no subject); `-` when there are none."""
    parts = [rule if subject is None else f"{rule}:{subject}" for rule, subject in flagged(result)]
    return ",".join(parts) if parts else "-"


def result_digest(result: TriageResult) -> str:
    """`sha256:` of the canonical JSON of the whole result: one number that changes when any byte of the output changes."""
    return "sha256:" + sha256_hex(result)


# ---- seeded random cases -----------------------------------------------------------------------------------------------------------
class _Rng:
    """A random source built on `random()` alone, so a seed means the same cases on every Python 3 version."""

    def __init__(self, seed: int) -> None:
        self._random = _random.Random(seed)

    def below(self, n: int) -> int:
        return int(self._random.random() * n)

    def between(self, low: int, high: int) -> int:
        return low + self.below(high - low + 1)

    def chance(self, p: float) -> bool:
        return self._random.random() < p

    def pick(self, items: Sequence[Any]) -> Any:
        return items[self.below(len(items))]

    def sample(self, items: Sequence[Any], k: int) -> list[Any]:
        pool = list(items)
        out: list[Any] = []
        for _ in range(min(k, len(pool))):
            out.append(pool.pop(self.below(len(pool))))
        return out


def _values(annotation: Any) -> list[Any]:
    return list(literal_values(annotation))


def _random_test(rng: _Rng, number: int, year: int) -> dict[str, Any]:
    kinds = [k for k in _values(DataKind) if rng.chance(0.4)]
    return {
        "test_id": f"T{number:02d}", "method": rng.pick(_values(Method)), "analysis_scope": rng.pick(_values(AnalysisScope)),
        "gene_count": rng.pick(_values(GeneCount)), "setting": rng.pick(_values(Setting)),
        "report_year": None if rng.chance(0.15) else rng.between(2008, max(2008, min(2100, year))),
        "result": rng.pick(_values(Result)), "genome_build": rng.pick(_values(Build)), "design": rng.pick(_values(Design)),
        "reanalysis": rng.pick(_values(Reanalysis)), "data_available": kinds, "coverage": rng.pick(_values(Coverage)),
    }


def _random_variant_key(rng: _Rng) -> str:
    bases = "ACGT"
    ref = bases[rng.below(4)]
    alt = bases[(bases.index(ref) + 1 + rng.below(3)) % 4]
    return f"{rng.pick([str(n) for n in range(1, 23)] + ['X', 'Y', 'MT'])}-{rng.between(1000, 99_999_999)}-{ref}-{alt}"


def _random_prior_variant(rng: _Rng, number: int, test_id: str, genes: Sequence[str], prefix: str) -> dict[str, Any]:
    has_g, has_c = rng.chance(0.5), rng.chance(0.5)
    gene = rng.pick(genes) if (rng.chance(0.8) or not (has_g or has_c)) else None
    return {
        "variant_id": f"V{number:02d}", "test_id": test_id, "gene": gene,
        "hgvs_g": f"chr{rng.between(1, 22)}:g.{rng.between(1000, 99_999_999)}C>T" if has_g else None,
        "hgvs_c": f"{prefix.split('.')[0]}.{rng.between(1, 3)}:c.{rng.between(1, 9999)}A>G" if has_c else None,
        "assembly": rng.pick(_values(PriorVariant.model_fields["assembly"].annotation)),
        "reported_class": rng.pick(_values(PriorVariant.model_fields["reported_class"].annotation)),
        "zygosity": rng.pick(_values(PriorVariant.model_fields["zygosity"].annotation)),
        "origin": rng.pick(_values(PriorVariant.model_fields["origin"].annotation)),
        "reported_gene_moi": rng.pick(_values(PriorVariant.model_fields["reported_gene_moi"].annotation)),
        "lab_phenotype_fit": rng.pick(_values(PriorVariant.model_fields["lab_phenotype_fit"].annotation)),
    }


def _perturbed_base(rng: _Rng, seed: int) -> SynthCase:
    """The complete base case with up to three rule triggers applied: these are the cases that come out READY or nearly so."""
    triggers = _data()["pairwise"]["triggers"]
    chosen = sorted(rng.sample(sorted(triggers), rng.pick([0, 1, 1, 2, 3])))
    case, intake = base_pair()
    case["case_id"], case["f1_case_ref"] = f"case_synth{seed:08d}", f"SYNTH-{seed:08d}"
    applied: list[str] = []
    for rule in chosen:
        try:
            case, intake = apply_ops(case, intake, expand_ops(triggers[rule]["ops"]))
            applied.append(rule)
        except SynthError:
            continue
    return SynthCase(name=f"RANDOM_{seed:08d}", case=case, intake=intake, notes=(f"base with triggers {','.join(applied) or 'none'}",))


def random_case(seed: int) -> SynthCase:
    """A valid synthetic (case, intake) pair drawn from `seed`: every field of the S19 rules takes every value with some probability.

    About 30% start from the complete base case and apply up to three rule triggers; of the rest about 5% carry no intake, about 4% of those with
    prior variants have one that names a test the ledger lacks (the engine must answer HOLD_SCHEMA), and all others validate with the shipped models.
    """
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise SynthError("a seed is a non-negative integer")
    rng = _Rng(seed)
    if rng.chance(0.3):
        return _perturbed_base(rng, seed)
    pools = _data()["pools"]
    year = rng.between(2018, 2030)
    intake_year = min(2100, max(2000, year + rng.between(-1, 2)))
    n_present = rng.pick([0, 0, 1, 2, 3, 3, 4, 5, 7])
    chosen = rng.sample(pools["phenotypes"], n_present + rng.pick([0, 1, 2, 3]))
    terms = [{"hpo_id": t, "status": "present" if i < n_present else "excluded"} for i, t in enumerate(chosen)]
    variants: list[dict[str, Any]] = []
    for _ in range(rng.pick([0, 0, 1, 1, 2, 3])):
        key = _random_variant_key(rng)
        if all(v["key"] != key for v in variants):
            variants.append({"key": key, "calls": {"P": rng.pick(["het", "hom", "ref", "nocall"])}})
    n_tests = rng.pick([0, 0, 1, 2, 2, 3, 4])
    tests = [_random_test(rng, number, year) for number in range(1, n_tests + 1)]
    case = {
        "schema_version": "2.0", "case_id": f"case_synth{seed:08d}", "created_year": year, "knowledge_asof": None if rng.chance(0.5) else "2026-12-23",
        "f1_case_ref": None if rng.chance(0.1) else f"SYNTH-{seed:08d}", "phenotype_terms": terms,
        "onset_hpo": None if rng.chance(0.3) else rng.pick(pools["onsets"]), "sex": rng.pick(["F", "M", "unknown"]),
        "assembly": rng.pick([None, "GRCh37", "GRCh38"]), "inheritance_models": rng.pick([["unknown"], ["AD"], ["AR"], ["AD", "AR"], ["XLR"]]),
        "variants": variants, "prior_tests_status": "LISTED" if tests else rng.pick(["NONE_DONE", "UNKNOWN", "UNKNOWN"]), "prior_tests": tests,
        "requested_stages": ["case_intake"],
    }
    if rng.chance(0.05):
        return SynthCase(name=f"RANDOM_{seed:08d}", case=case, intake=None, notes=("no intake supplied",))
    status = rng.pick(["LISTED", "LISTED", "NONE_REPORTED", "UNKNOWN"]) if tests else rng.pick(["NONE_REPORTED", "UNKNOWN", "UNKNOWN"])
    prior_variants: list[dict[str, Any]] = []
    notes: list[str] = []
    if status == "LISTED":
        for number in range(1, rng.between(1, 3) + 1):
            test_id = rng.pick([t["test_id"] for t in tests])
            prior_variants.append(_random_prior_variant(rng, number, test_id, pools["genes"], pools["transcript_prefix"]))
        if rng.chance(0.04):
            prior_variants[0]["test_id"] = "T99"
            notes.append("a prior variant names a test the ledger lacks")
    elif not tests and rng.chance(0.02):
        status = "LISTED"
        prior_variants = [_random_prior_variant(rng, 1, "T01", pools["genes"], pools["transcript_prefix"])]
        notes.append("a prior variant names a test the ledger lacks")
    family = {name: rng.pick(_values(FamilySummary.model_fields[name].annotation)) for name in FamilySummary.model_fields}
    samples = {name: rng.pick(_values(SampleAvailability.model_fields[name].annotation)) for name in SampleAvailability.model_fields}
    intake = {
        "schema_version": "1.0", "f1_gate": rng.pick(["OPEN"] * 8 + ["CLOSED", "UNKNOWN"]), "intake_year": intake_year,
        "phenotyping": {
            "source": rng.pick(_values(PhenotypingInfo.model_fields["source"].annotation)),
            "last_review_year": None if rng.chance(0.2) else max(1990, intake_year - rng.pick([0, 0, 1, 2, 3])),
        },
        "prior_variants_status": status, "prior_variants": prior_variants, "family": family, "samples": samples,
        "ancestry_status": rng.pick(_values(CaseIntake.model_fields["ancestry_status"].annotation)),
    }
    return SynthCase(name=f"RANDOM_{seed:08d}", case=case, intake=intake, notes=tuple(notes))


def random_cases(first_seed: int, count: int) -> list[SynthCase]:
    """`count` cases from the consecutive seeds `first_seed`, `first_seed + 1`, ..."""
    if count < 0:
        raise SynthError("count is not negative")
    return [random_case(first_seed + offset) for offset in range(count)]


_INVALIDATIONS = (
    ("an extra key in the intake", lambda c, i: (i if i is not None else c).update(patient_name="SYNTHETIC-NOT-A-NAME")),
    ("an unknown gate value", lambda c, i: i.update(f1_gate="MAYBE") if i is not None else c.update(sex="other")),
    ("a year given as text", lambda c, i: c.update(created_year="2026")),
    ("a year outside the allowed range", lambda c, i: i.update(intake_year=1999) if i is not None else c.update(created_year=1999)),
    ("a reference with spaces", lambda c, i: c.update(f1_case_ref="SYNTH has spaces")),
    ("a status that contradicts its list", lambda c, i: c.update(prior_tests_status="NONE_DONE" if c["prior_tests"] else "LISTED")),
    ("an identifier-like field name", lambda c, i: c.update(email_note="SYNTHETIC-NOT-A-VALUE")),
)


def random_raw_case(seed: int) -> SynthCase:
    """Like `random_case`, but about one case in four is made schema-invalid in one named way (the note says how)."""
    base = random_case(seed)
    rng = _Rng(seed + 10_000_019)
    if not rng.chance(0.25):
        return base
    label, mutate = _INVALIDATIONS[rng.below(len(_INVALIDATIONS))]
    case, intake = copy.deepcopy(base.case), copy.deepcopy(base.intake)
    mutate(case, intake)
    return SynthCase(name=f"RAW_{seed:08d}", case=case, intake=intake, notes=(*base.notes, f"invalid on purpose: {label}"))


# ---- pairwise rule combinations ----------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class PairCase:
    """Two rules' trigger operations applied to the base case. `case` is None when the second list could not be applied after the first."""

    pair: tuple[str, str]
    case: Optional[SynthCase]
    note: str = ""

    @property
    def name(self) -> str:
        return f"PAIR_{self.pair[0]}_{self.pair[1]}"


def trigger_rules() -> list[str]:
    """The rule ids that have a trigger, in rule order."""
    return sorted(synthetic_data()["pairwise"]["triggers"])


def single_trigger_cases() -> list[SynthCase]:
    """One case per rule: the base case with only that rule's trigger applied."""
    triggers = synthetic_data()["pairwise"]["triggers"]
    return [build_case(f"SINGLE_{rule}", triggers[rule]["ops"]) for rule in sorted(triggers)]


def pairwise_cases() -> list[PairCase]:
    """Every pair of rules (a before b in rule order): a's trigger operations, then b's, applied to the base case."""
    data = synthetic_data()
    triggers = data["pairwise"]["triggers"]
    out: list[PairCase] = []
    for a, b in itertools.combinations(sorted(triggers), 2):
        try:
            out.append(PairCase((a, b), build_case(f"PAIR_{a}_{b}", [*triggers[a]["ops"], *triggers[b]["ops"]])))
        except SynthError as exc:
            out.append(PairCase((a, b), None, f"operations of {b} cannot be applied after those of {a}: {exc}"))
    return out


def trigger_flag(rule: str) -> tuple[str, Optional[str]]:
    """The (rule, subject) a rule's trigger is expected to flag."""
    rule_id, subject = synthetic_data()["pairwise"]["triggers"][rule]["flagged"]
    return rule_id, subject


def documented_incompatible() -> dict[tuple[str, str], str]:
    """Pairs the data file says cannot be set at once, with the reason."""
    return {tuple(item["pair"]): item["reason"] for item in synthetic_data()["pairwise"]["incompatible"]}  # type: ignore[misc]


def pairwise_golden_text(triage_raw_fn: Callable[[Mapping[str, Any], Optional[Mapping[str, Any]]], TriageResult]) -> str:
    """The golden text for the pairwise cases: one line per pair with whether both triggers were flagged, the verdict, the flagged items and a digest.

    `triage_raw_fn(case_dict, intake_dict)` is the implementation under test. A pair whose second operation list could not be applied is
    written as `not_built`.
    """
    lines = ["# SYNTHETIC pairwise rule combinations (S19 task 14). Columns: case, composed, verdict, flagged items, result digest"]
    for pair in pairwise_cases():
        if pair.case is None:
            lines.append(f"{pair.name}\tnot_built\t-\t-\t-")
            continue
        result = triage_raw_fn(pair.case.case, pair.case.intake)
        both = {trigger_flag(pair.pair[0]), trigger_flag(pair.pair[1])} <= set(flagged(result))
        lines.append(f"{pair.name}\t{'composed' if both else 'masked'}\t{result.verdict}\t{flagged_text(result)}\t{result_digest(result)}")
    return "\n".join(lines) + "\n"


def random_golden_text(
    triage_raw_fn: Callable[[Mapping[str, Any], Optional[Mapping[str, Any]]], TriageResult], first_seed: int, count: int
) -> str:
    """The golden text for seeded random cases: one line per case with the verdict, abstention, flagged items and a digest."""
    lines = [f"# SYNTHETIC seeded random cases, seeds {first_seed} to {first_seed + count - 1}. Columns: case, verdict, abstention, flagged items, digest"]
    for built in random_cases(first_seed, count):
        result = triage_raw_fn(built.case, built.intake)
        code = result.abstention.code if result.abstention else "-"
        lines.append(f"{built.name}\t{result.verdict}\t{code}\t{flagged_text(result)}\t{result_digest(result)}")
    return "\n".join(lines) + "\n"


def envelope_text(cases: Sequence[SynthCase]) -> str:
    """One canonical-JSON envelope per line (JSON Lines), newline at the end."""
    return "".join(canonical_json(case.envelope()) + "\n" for case in cases)


def main(argv: Optional[Sequence[str]] = None) -> int:
    """`python -m genoarch_intake.synth random SEED COUNT` or `... pairwise`: write SYNTHETIC cases as JSON Lines to standard output."""
    import sys

    args = list(argv if argv is not None else sys.argv[1:])
    if args[:1] == ["pairwise"] and len(args) == 1:
        cases = [p.case for p in pairwise_cases() if p.case is not None]
    elif args[:1] == ["random"] and len(args) == 3 and args[1].isdigit() and args[2].isdigit():
        cases = random_cases(int(args[1]), int(args[2]))
    else:
        print("usage: python -m genoarch_intake.synth random SEED COUNT | pairwise", file=sys.stderr)
        return 2
    sys.stdout.write(envelope_text(cases))
    return 0


__all__ = [
    "CHECK_KINDS", "ENVELOPE_FORMAT", "PairCase", "SYNTH_LABEL", "SynthCase", "SynthError", "apply_ops", "base_pair", "build_case", "check_cases",
    "documented_incompatible", "envelope_text", "expand_ops", "flagged", "flagged_text", "main", "pairwise_cases", "pairwise_golden_text", "random_case",
    "random_cases", "random_golden_text", "random_raw_case", "result_digest", "single_trigger_cases", "synthetic_data", "trigger_flag", "trigger_rules",
]


if __name__ == "__main__":
    raise SystemExit(main())
