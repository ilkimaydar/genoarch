"""Evaluation harness skeleton (task B12, spec section 8): the tests that need no reference data (T5, and the rules of T3 and T4) on synthetic cases.

T1 (designation mapping precision, two reviewers), T2 (false "none" rate against the 116 seed disorders), T3 on real time slices, and T6 (the golden
set with a clinical
geneticist) need real data or people and are not built. What is here checks rules and invariants, not accuracy; no accuracy claim follows from any of it.
"""

from __future__ import annotations

from typing import Any, Callable, Iterable, Mapping, Sequence

from genoarch_schema import canonical_json

from . import templates
from .verify import audit_outbound, forbidden_key_paths


def t5_determinism(build: Callable[[], Sequence[Any]]) -> bool:
    """Two builds give byte-identical canonical JSON (spec T5)."""
    first = canonical_json([o.to_plain() for o in build()])
    second = canonical_json([o.to_plain() for o in build()])
    return first == second


def t5_privacy(outputs: Sequence[Any], local_values: Iterable[str]) -> list[str]:
    """Findings: a query outside the closed key list or carrying a local value, or a forbidden key anywhere in an output (spec T5: zero outbound
    queries outside the list)."""
    findings = audit_outbound(outputs, local_values)
    for output in outputs:
        findings += [f"forbidden key at {path}" for path in forbidden_key_paths(output.to_plain())]
    return findings


def user_facing_strings(outputs: Sequence[Any]) -> list[str]:
    """The sentences an output shows: the statement, the abstention messages and the frame message."""
    texts: list[str] = []
    for output in outputs:
        for name in ("unmet_need_statement", "message"):
            value = getattr(output, name, None)
            if value:
                texts.append(value)
        texts += [a.message for a in output.abstentions]
    return texts


def t5_wording(outputs: Sequence[Any]) -> list[str]:
    """Findings: a user-facing string that equals no template, lacks the research-use-only sentence, or trips the stand-in lint (spec T5)."""
    findings = []
    for text in user_facing_strings(outputs):
        if templates.which_template(text) is None:
            findings.append("a user-facing string equals no template")
        if not templates.ruo_present(text):
            findings.append("a user-facing string lacks the research-use-only sentence")
        findings += [f"lint: {rule}" for rule in templates.lint(text)]
    return findings


def t4_frame_stability(before: Mapping[str, int], after: Mapping[str, int]) -> dict[str, Any]:
    """Two ClinVar snapshots a year apart (spec T4): lower bounds never fall, and the share of changed counts is reported. No accuracy claim."""
    shared = sorted(set(before) & set(after))
    fell = [key for key in shared if after[key] < before[key]]
    changed = [key for key in shared if after[key] != before[key]]
    return {"n": len(shared), "fell": fell, "share_changed": (len(changed) / len(shared)) if shared else None, "pass": not fell}


def t3_monotone(rates: Mapping[str, float], order: Sequence[str] = ("K1", "K2", "K3")) -> bool:
    """Spec T3 pass rule: the approval rate after designation is non-decreasing from K1 to K3. A failure means the strata are redesigned, not tuned."""
    values = [rates[k] for k in order if k in rates]
    return all(a <= b for a, b in zip(values, values[1:]))
