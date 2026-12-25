"""Recompute and audit (tasks B8, B13, B12 T5): check a stored output against the rules, and check that no local value left in a query.

`verify_landscape` and `verify_population` recompute every derived field from the stored components with the same rule modules the engine uses, as
`S21_examples/validate_examples.py` does for the spec example, so a stored value that the schema cannot see (a wrong stratum, a wrong message) is caught.
"""

from __future__ import annotations

from typing import Any, Iterable

from . import epidemiology, frame, maturity, stoprule, templates
from .models import LandscapeOutput, PopulationOutput
from .vocab import OUTBOUND_KEY_KINDS

# Keys that must never appear anywhere in an output. `name` is not listed: every resource and source entry carries a `name` (the resource, never a person).
FORBIDDEN_KEYS = frozenset(
    {"variants", "variant", "phenotypes", "phenotype", "hpo", "hpo_ids", "age", "age_years", "case_id", "dob", "email", "patient_name", "sex", "genotype"}
)


def verify_landscape(output: LandscapeOutput) -> list[tuple[str, bool]]:
    """(check name, passed) for every recomputation. An abstained output is checked for its stop rule and its message."""
    checks: list[tuple[str, bool]] = []
    outcome, reasons = stoprule.stop_rule(output.mapping.status, output.therapy_triage.status if output.therapy_triage else None)
    checks.append(("stop rule", (outcome, reasons) == (output.stop_rule.outcome, output.stop_rule.reasons)))
    label = output.candidate.disease.label
    if output.status == "ABSTAINED":
        message = output.abstentions[0].message
        ids = list(dict.fromkeys(output.mapping.orpha + output.mapping.mondo))
        if output.abstentions[0].reason == "ambiguous_mapping":
            want = templates.fill("ambiguous_mapping", label=label, n=len(ids), ids=", ".join(ids))
        else:
            want = templates.fill("out_of_domain", label=label, date=output.as_of, sources=", ".join(r.name for r in output.resources))
        checks.append(("abstention message equals template", message == want))
        checks.append(("abstained output has no stratum", output.risk_ledger.stratum is None))
        return checks
    assert output.maturity is not None and output.literature is not None and output.epidemiology is not None and output.therapy_triage is not None
    result = maturity.assess(maturity.facts_from_output(output))
    for key in ("stratum", "rule_id", "off_sequence", "floor_only"):
        checks.append((f"maturity.{key}", getattr(output.maturity, key) == result[key]))
    checks.append(("maturity.rungs", output.maturity.rungs.to_plain() == result["rungs"]))
    checks.append(("ledger stratum equals maturity stratum", output.risk_ledger.stratum == output.maturity.stratum))
    band = epidemiology.band([row.to_plain() for row in output.epidemiology.rows]) if output.epidemiology.rows else None
    stored = output.epidemiology.band_per_100k.to_plain() if output.epidemiology.band_per_100k is not None else None
    checks.append(("epidemiology band", stored == band))
    checks.append(
        (
            "literature discordance flag",
            output.literature.discordant == epidemiology.discordant(output.literature.n_pubmed_tiab, output.literature.n_open_targets),
        )
    )
    triage = output.therapy_triage
    want_statement = None
    if triage.status == "THERAPY_FOUND":
        want_statement = templates.fill(
            "therapy",
            n=len(triage.rows),
            label=label,
            sources=", ".join(sorted({r.source for r in triage.rows})),
            levels=", ".join(sorted({r.match_level for r in triage.rows})),
        )
    elif triage.status == "NO_THERAPY_FOUND_IN_SCOPE":
        want_statement = templates.fill("no_therapy", label=label, date=triage.scope.searched_on, sources=", ".join(triage.scope.sources))
    checks.append(("unmet-need statement equals template", output.unmet_need_statement == want_statement))
    return checks


def verify_population(output: PopulationOutput) -> list[tuple[str, bool]]:
    """Recompute the frame label and the message from the stored counts."""
    counts = output.counts
    label, rule_id, basis = frame.classify(output.group_definition, counts.n_variant_observations, counts.n_group_variants)
    checks = [("frame", (output.frame.label, output.frame.rule_id, output.frame.basis) == (label, rule_id, basis))]
    if label == "not_assessable":
        want = templates.fill("frame_not_assessable")
    else:
        n = counts.n_variant_observations if output.group_definition == "variant" else counts.n_group_variants
        want = templates.fill(
            "frame",
            label=label,
            rule_id=rule_id,
            group=templates.GROUP_PHRASE[output.group_definition or ""],
            n=n,
            sources=", ".join(s.name for s in counts.sources),
            date=counts.sources[0].retrieved_utc[:10],
        )
    checks.append(("message equals template", output.message == want))
    return checks


def failed(checks: Iterable[tuple[str, bool]]) -> list[str]:
    return [name for name, ok in checks if not ok]


def audit_outbound(outputs: Iterable[Any], local_values: Iterable[str]) -> list[str]:
    """Findings (never the value): a query with a key kind outside the closed list, or one that carries a case id or a local variant id."""
    secrets = [s for s in local_values if s]
    findings = []
    for output in outputs:
        for query in output.outbound_queries:
            if query.key_kind not in OUTBOUND_KEY_KINDS:
                findings.append("key kind outside the closed list")
            if any(secret in query.value for secret in secrets):
                findings.append(f"query to {query.resource} carries a local value")
    return findings


def forbidden_key_paths(value: Any, path: str = "$") -> list[str]:
    """Paths of forbidden keys anywhere in a plain structure, including inside lists (counting top-level keys alone misses nested ones)."""
    found: list[str] = []
    if isinstance(value, dict):
        for key, inner in value.items():
            if str(key).lower() in FORBIDDEN_KEYS:
                found.append(f"{path}.{key}")
            found += forbidden_key_paths(inner, f"{path}.{key}")
    elif isinstance(value, list):
        for index, inner in enumerate(value):
            found += forbidden_key_paths(inner, f"{path}[{index}]")
    return found
