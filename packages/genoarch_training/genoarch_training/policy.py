"""The synthetic-case policy and the envelope lint (SL11 sections 2 and 4.1; backlog B2; acceptance test AT1).

`data/synthetic_case_policy.json` is a copy of the SL11 draft policy file (values marked "my pick" there stay untuned). `lint_envelope` is the lint of the
SL11 prototype (`sl11_checks.py`), ported: it works on the raw dictionary, so an unknown key, a forbidden key nested in a list or a wrong label gets a
clear message instead of a validation error. It states plainly that it is a stand-in for the production guard (skill udp-synthetic-examples).

Rule ids (DC-nn) are this package's own, not the spec's. A lint result names the rule and the path, never the offending value.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from genoarch_schema.canonical import sha256_hex

from ._base import SYNTHETIC, UI_BANNER

DATA_DIR = Path(__file__).resolve().parent / "data"
POLICY_FILE = DATA_DIR / "synthetic_case_policy.json"

LINT_RULES: dict[str, str] = {
    "DC-01": "the envelope is an object with only the keys the policy allows",
    "DC-02": "the label (_label) starts with the word SYNTHETIC",
    "DC-03": "case_id has the form SYNTH-nnnn (four digits)",
    "DC-04": "no forbidden key anywhere in the tree, lists included",
    "DC-05": "case_spec has only CaseSpec fields",
    "DC-06": "every HPO id is HP: plus seven digits",
    "DC-07": "no date-like or email-like value in case_spec or known_answer",
    "DC-08": "kind A: circularity.step1 is circular, use is workflow_demo_only and accuracy_claims_allowed is false",
    "DC-09": "spec_hash equals the hash of case_spec",
    "DC-10": "the overlap check passed",
    "DC-11": "no email-like string anywhere in the envelope",
    "DC-12": "only kind A is accepted: kind B needs a pinned release and a clinical review, kind C an external tool and an owner decision (D-SL11-1, D-SL11-4)",
    "DC-13": "ui_banner is the policy banner",
}

HPO_RE = re.compile(r"^HP:\d{7}$")
DATE_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
EMAIL_RE = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")


@dataclass(frozen=True)
class Problem:
    """One lint finding: the rule id, the path in the envelope and the rule's wording."""

    rule: str
    path: str
    message: str

    def __str__(self) -> str:
        return f"{self.rule} {self.path or '/'}: {self.message}"


def load_policy(path: Optional[Path] = None) -> dict[str, Any]:
    """Read the policy file (the packaged copy by default)."""
    return json.loads(Path(path or POLICY_FILE).read_text(encoding="utf-8"))


def walk(obj: Any, path: str = "") -> Iterator[tuple[str, Optional[str], Any]]:
    """Yield (path, key, value) for every node of a JSON tree, keys of dictionaries inside lists included (a key count would miss a nested one)."""
    if isinstance(obj, Mapping):
        for key, value in obj.items():
            here = f"{path}/{key}"
            yield here, str(key), value
            yield from walk(value, here)
    elif isinstance(obj, list):
        for i, value in enumerate(obj):
            here = f"{path}[{i}]"
            yield here, None, value
            yield from walk(value, here)


def spec_hash_of(case_spec: Mapping[str, Any]) -> str:
    """`sha256:` plus the hash of the canonical JSON of a case spec (the same value as SL11's `spec_hash`; verified against the shipped demo case)."""
    return "sha256:" + sha256_hex(dict(case_spec))


def lint_envelope(env: Any, policy: Optional[Mapping[str, Any]] = None) -> list[Problem]:
    """Check a demo-case envelope against the policy. Returns the findings (empty when clean); never raises on malformed input."""
    policy = policy if policy is not None else load_policy()
    if not isinstance(env, Mapping):
        return [Problem("DC-01", "", LINT_RULES["DC-01"])]
    problems: list[Problem] = []

    def add(rule: str, path: str) -> None:
        problems.append(Problem(rule, path, LINT_RULES[rule]))

    allowed = set(policy["envelope"]["allowed_keys"])
    for key in env:
        if key not in allowed:
            add("DC-01", f"/{key}")
    if not str(env.get("_label", "")).startswith(SYNTHETIC):
        add("DC-02", "/_label")
    if not re.match(policy["id_format"]["A_profile_sample"], str(env.get("case_id", ""))):
        add("DC-03", "/case_id")
    forbidden = {k.lower() for k in policy["forbidden_keys"]}
    for path, key, _ in walk(env):
        if key is not None and key.lower() in forbidden:
            add("DC-04", path)
    case_spec = env.get("case_spec", {})
    if not isinstance(case_spec, Mapping):
        add("DC-05", "/case_spec")
        case_spec = {}
    for key in case_spec:
        if key not in policy["case_spec_fields"]:
            add("DC-05", f"/case_spec/{key}")
    for fld in ("present_phenotypes", "absent_phenotypes"):
        values = case_spec.get(fld, [])
        for i, term in enumerate(values if isinstance(values, list) else []):
            if not HPO_RE.match(str(term)):
                add("DC-06", f"/case_spec/{fld}[{i}]")
    for section in ("case_spec", "known_answer"):
        for path, _, value in walk({section: env.get(section, {})}):
            if isinstance(value, str) and (DATE_RE.search(value) or EMAIL_RE.search(value)):
                add("DC-07", path)
    for path, _, value in walk(env):
        if isinstance(value, str) and EMAIL_RE.search(value):
            add("DC-11", path)
    kind = env.get("kind")
    if kind != "A_profile_sample":
        add("DC-12", "/kind")
    else:
        circ = env.get("circularity", {})
        if (
            not isinstance(circ, Mapping)
            or circ.get("step1") != "circular"
            or env.get("use") != "workflow_demo_only"
            or env.get("accuracy_claims_allowed") is not False
        ):
            add("DC-08", "/circularity")
    if env.get("ui_banner") != UI_BANNER:
        add("DC-13", "/ui_banner")
    if isinstance(case_spec, Mapping) and env.get("spec_hash") != _safe_hash(case_spec):
        add("DC-09", "/spec_hash")
    overlap = env.get("overlap_check", {})
    if not isinstance(overlap, Mapping) or overlap.get("passed") is not True:
        add("DC-10", "/overlap_check/passed")
    return _unique(problems)


def _safe_hash(case_spec: Mapping[str, Any]) -> Optional[str]:
    try:
        return spec_hash_of(case_spec)
    except (TypeError, ValueError, RecursionError):
        return None


def _unique(problems: list[Problem]) -> list[Problem]:
    seen: set[tuple[str, str]] = set()
    out: list[Problem] = []
    for p in problems:
        if (p.rule, p.path) not in seen:
            seen.add((p.rule, p.path))
            out.append(p)
    return out
