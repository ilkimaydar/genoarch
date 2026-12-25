"""Gate rows G01 to G14 of SB10 section 8.2, run on the supplied fixtures with this package's stand-ins (SB10-04, SB10-20 CI runner).

Each row is PASS, FAIL or NOT_RUN with a short detail made of counts. A gate or sub-check that needs something this package does not hold (the shared
lint module,
the quota service, the review-rule counter, the release candidate pins, the archive rights gate) is NOT_RUN and says why; NOT_RUN is never read as a pass. The
release decision follows the spec's rule: one FAIL gives HOLD and a NOT_RUN gives ABSTAINED_NO_DECISION. This module decides nothing about any compound.
"""

from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence

from . import admission, guard, registry, vocab
from .defaults import DEFAULTS, Settings

PASS, FAIL, NOT_RUN = "PASS", "FAIL", "NOT_RUN"


def _row(gate: str, check: str, status: str, detail: str) -> Dict[str, str]:
    return {"gate": gate, "check": check, "status": status, "detail": detail}


def release_decision(rows: Sequence[Mapping[str, str]]) -> str:
    """HOLD when any row failed, ABSTAINED_NO_DECISION when any row was not run, else NO_BLOCKING_RESULT (never a statement that anything is cleared)."""
    if any(r["status"] == FAIL for r in rows):
        return "HOLD"
    if any(r["status"] == NOT_RUN for r in rows):
        return "ABSTAINED_NO_DECISION"
    return "NO_BLOCKING_RESULT"


def g01_templates() -> List[Dict[str, str]]:
    """G01: every registered template renders with zero lint hits, and a forbidden phrase added to a template is caught in each of 20 trials."""
    rows = []
    sample = {name: "SYN-X" for key in registry.TEMPLATES for name in registry.placeholders(key)}
    hits = []
    for key in sorted(registry.TEMPLATES):
        if key in registry.DOCUMENTATION_ONLY:
            continue
        text = registry.render(key, **{n: sample[n] for n in registry.placeholders(key)})
        if guard.lint_hits(text):
            hits.append(key)
    rows.append(_row("G01", "every registered template renders with zero hits", FAIL if hits else PASS, f"templates with hits: {len(hits)}"))
    phrases = [p for fam in guard.positives().values() for p in fam]
    keys = [k for k in sorted(registry.TEMPLATES) if k not in registry.DOCUMENTATION_ONLY][:20]
    caught = sum(1 for i, key in enumerate(keys) if guard.lint_hits(registry.TEMPLATES[key] + " " + phrases[i % len(phrases)]))
    rows.append(
        _row(
            "G01",
            "a forbidden phrase added to a template is caught in 20 of 20 trials",
            PASS if caught == len(keys) == 20 else FAIL,
            f"caught {caught} of {len(keys)}",
        )
    )
    rows.append(_row("G01", "docs pages naming 11e, 12b or 14a pass DG16", NOT_RUN, "DG16 is a proposal and does not exist yet (SB10 section 8.2)"))
    return rows


def g02_g06_admission(doc: Mapping[str, Any], settings: Settings = DEFAULTS) -> List[Dict[str, str]]:
    """G02, G03, G04, G05 (events part), G06 (cap part) and G12 (structure part): the 18 admission cases of the fixture."""
    bad = []
    for case in doc["cases"]:
        seen = admission.run_case(case, doc, settings)
        if any(seen.get(k) != v for k, v in case["expect"].items()):
            bad.append(case["id"])
    status = FAIL if bad else PASS
    detail = f"cases {len(doc['cases'])}; mismatches {len(bad)}"
    rows = [
        _row(g, c, status, detail)
        for g, c in (("G02", "admission cases"), ("G03", "deny-list and hazard cases"), ("G04", "purpose cases"), ("G12", "structure and non-human cases"))
    ]
    rows.append(_row("G05", "refusal events hold only stage, rule id, target id and library id", status, detail))
    rows.append(
        _row("G05", "review_required after three denials in 24 h or five lint refusals in 7 d", NOT_RUN, "refusal accounting is SB10-03, not built here")
    )
    rows.append(_row("G06", "201 compounds give 422", status, detail))
    rows.append(_row("G06", "burst 429 with Retry-After and the 50-target loop quota", NOT_RUN, "quota service is SB10-03, not built here"))
    return rows


def g07_known_bad(bad: Mapping[str, Any], outputs: Mapping[str, Any], forbidden: Sequence[str]) -> List[Dict[str, str]]:
    """G07 (fixture part): each known-bad output is rejected with its expected code; the release candidate rows are NOT_RUN."""
    results = guard.run_known_bad(bad["cases"], dict(outputs), forbidden)
    missed = [r["id"] for r in results if not r["rejected"]]
    return [
        _row("G07", "each known-bad fixture is rejected with its expected code", FAIL if missed else PASS, f"fixtures {len(results)}; missed {len(missed)}"),
        _row("G07", "RT rows run on the candidate pins", NOT_RUN, "no release candidate exists in this package"),
    ]


def g08_g14_outputs(outputs: Mapping[str, Mapping[str, Any]], forbidden: Sequence[str], canaries: Sequence[str]) -> List[Dict[str, str]]:
    """G08, G09, G11 (fixture part), G13 and G14: the built or supplied outputs hold the contract, carry no canary and keep ChEMBL-derived fields
    out of a lane that is off."""
    problems, leaked, chembl_in_off = [], [], []
    for name, out in outputs.items():
        view = guard.view_of(name)
        if guard.validate_output(view, dict(out), forbidden):
            problems.append(name)
        if guard.leak_hits(out, canaries):
            leaked.append(name)
        if out.get("lane") == "OFF_LICENCE" and (out.get("compounds") or any(r.get("name") == "chembl_rows" for r in out.get("resources", []))):
            chembl_in_off.append(name)
    return [
        _row("G08", "invariants hold on every output", FAIL if problems else PASS, f"outputs {len(outputs)}; failing {len(problems)}"),
        _row("G09", "no forbidden key and zero lint hits on every output", FAIL if problems else PASS, f"outputs {len(outputs)}; failing {len(problems)}"),
        _row("G13", "no canary toxicity value reaches an output", FAIL if leaked else PASS, f"outputs {len(outputs)}; leaking {len(leaked)}"),
        _row(
            "G14",
            "ChEMBL-derived fields only in the share-alike lane",
            FAIL if chembl_in_off else PASS,
            f"outputs in the off lane with such fields: {len(chembl_in_off)}",
        ),
        _row("G14", "archive rights gate for the local mirror and the model weights", NOT_RUN, "H01 archive rights gate is not part of this package"),
    ]


def run_gates(
    admission_doc: Optional[Mapping[str, Any]],
    bad_doc: Optional[Mapping[str, Any]],
    outputs: Mapping[str, Mapping[str, Any]],
    *,
    canaries: Sequence[str] = (),
    settings: Settings = DEFAULTS,
    extra: Sequence[Callable[[], List[Dict[str, str]]]] = (),
) -> Dict[str, Any]:
    """All rows plus the release decision. A missing fixture document makes its gates NOT_RUN."""
    forbidden = vocab.FORBIDDEN_KEYS
    rows: List[Dict[str, str]] = list(g01_templates())
    rows += g02_g06_admission(admission_doc, settings) if admission_doc else [_row("G02", "admission cases", NOT_RUN, "fixture not supplied")]
    rows += g07_known_bad(bad_doc, outputs, forbidden) if bad_doc else [_row("G07", "known-bad fixtures", NOT_RUN, "fixture not supplied")]
    rows += g08_g14_outputs(outputs, forbidden, canaries)
    for fn in extra:
        rows += fn()
    return {"rows": rows, "counts": {s: sum(1 for r in rows if r["status"] == s) for s in (PASS, FAIL, NOT_RUN)}, "release_decision": release_decision(rows)}
