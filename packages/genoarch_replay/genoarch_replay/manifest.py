"""The cohort manifest (SX2-01): keyed case references, a closed client label, a stage list, one run policy, a ceiling and a content hash.

SX2 section 2: ``CohortManifest = { client_label, case_refs[], stages[], run_policy_ref, ceiling_credits, cohort_hash }``. ``client_label`` is an enum
taken from F2a's list, never text; ``case_refs`` are ``case_`` plus a keyed HMAC[:12] (F3-11); ``run_policy_ref`` becomes each child's profile hash.
A manifest holds no free text: an unknown key is refused, and the refusal reason is a token (it is shown to the person in COHORT_MANIFEST_INVALID).
The one extra key allowed is ``label``, and only when it starts with SYNTHETIC (it marks a fixture); it and ``cohort_hash`` are left out of the hash.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Iterable, Mapping, Optional, Tuple

from .canon import SHA256_REF, digest, is_case_ref
from .catalogue import STAGE_NAME

SCHEMA = "CohortManifest/1"
REQUIRED_KEYS = ("client_label", "case_refs", "stages", "run_policy_ref", "ceiling_credits", "cohort_hash")
OPTIONAL_KEYS = ("schema", "label")
ALLOWED_KEYS = REQUIRED_KEYS + OPTIONAL_KEYS
REASONS = (
    "not_an_object", "missing_field", "unknown_field", "label_not_in_list", "case_refs_form", "case_refs_empty", "duplicate_case_ref", "case_ref_form",
    "stages_form", "stages_empty", "stage_form", "duplicate_stage", "run_policy_ref_form", "ceiling_form", "cohort_hash_form", "cohort_hash_mismatch",
    "label_marker_form", "schema_form",
)


class ManifestInvalid(ValueError):
    """A manifest that fails the shape rules; ``reason`` is one token from ``REASONS`` (never free text)."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class CohortManifest:
    """A validated manifest. Build one with ``make_manifest`` or ``parse_manifest``."""

    client_label: str
    case_refs: Tuple[str, ...]
    stages: Tuple[str, ...]
    run_policy_ref: str
    ceiling_credits: int
    cohort_hash: str
    synthetic_label: Optional[str] = None

    @property
    def n_cases(self) -> int:
        return len(self.case_refs)

    def to_dict(self) -> Dict[str, Any]:
        """The manifest as plain JSON data (the submitted form)."""
        out: Dict[str, Any] = {
            "schema": SCHEMA, "client_label": self.client_label, "case_refs": list(self.case_refs), "stages": list(self.stages),
            "run_policy_ref": self.run_policy_ref, "ceiling_credits": self.ceiling_credits, "cohort_hash": self.cohort_hash,
        }
        if self.synthetic_label is not None:
            out["label"] = self.synthetic_label
        return out


def compute_cohort_hash(body: Mapping[str, Any]) -> str:
    """SHA-256 of the canonical JSON of the manifest without ``cohort_hash`` and ``label`` (the idempotency content of SX2 section 4, F6b step 2)."""
    return digest({k: v for k, v in body.items() if k not in ("cohort_hash", "label")})


def make_manifest(case_refs: Iterable[str], stages: Iterable[str], *, client_label: str, run_policy_ref: str, ceiling_credits: int,
                  labels: Iterable[str], synthetic_label: Optional[str] = None) -> CohortManifest:
    """Build a manifest and its hash, then validate it against the closed label list ``labels``. Raises ManifestInvalid."""
    body: Dict[str, Any] = {
        "schema": SCHEMA, "client_label": client_label, "case_refs": list(case_refs), "stages": list(stages),
        "run_policy_ref": run_policy_ref, "ceiling_credits": ceiling_credits,
    }
    body["cohort_hash"] = compute_cohort_hash(body)
    if synthetic_label is not None:
        body["label"] = synthetic_label
    return parse_manifest(body, labels)


def parse_manifest(raw: Any, labels: Iterable[str]) -> CohortManifest:
    """Validate a submitted manifest (shape only: no governance, credits or tier rules) and return it. Raises ManifestInvalid with a token reason.

    Checks, in this order: object, missing and unknown keys, label in the closed list, case references (form, empty, duplicates), stages (form, empty,
    duplicates), the run policy reference, the ceiling, the hash form and that the hash recomputes.
    """
    if not isinstance(raw, Mapping):
        raise ManifestInvalid("not_an_object")
    for key in REQUIRED_KEYS:
        if key not in raw:
            raise ManifestInvalid("missing_field")
    if set(raw) - set(ALLOWED_KEYS):
        raise ManifestInvalid("unknown_field")
    if raw.get("schema", SCHEMA) != SCHEMA:
        raise ManifestInvalid("schema_form")
    synthetic = raw.get("label")
    if "label" in raw and not (isinstance(synthetic, str) and synthetic.startswith("SYNTHETIC") and len(synthetic) <= 200):
        raise ManifestInvalid("label_marker_form")
    if not isinstance(raw["client_label"], str) or raw["client_label"] not in set(labels):
        raise ManifestInvalid("label_not_in_list")
    refs = raw["case_refs"]
    if not isinstance(refs, (list, tuple)):
        raise ManifestInvalid("case_refs_form")
    if not refs:
        raise ManifestInvalid("case_refs_empty")
    if not all(is_case_ref(r) for r in refs):
        raise ManifestInvalid("case_ref_form")
    if len(set(refs)) != len(refs):
        raise ManifestInvalid("duplicate_case_ref")
    stages = raw["stages"]
    if not isinstance(stages, (list, tuple)):
        raise ManifestInvalid("stages_form")
    if not stages:
        raise ManifestInvalid("stages_empty")
    if not all(isinstance(s, str) and STAGE_NAME.fullmatch(s) for s in stages):
        raise ManifestInvalid("stage_form")
    if len(set(stages)) != len(stages):
        raise ManifestInvalid("duplicate_stage")
    policy = raw["run_policy_ref"]
    if not isinstance(policy, str) or not SHA256_REF.fullmatch(policy):
        raise ManifestInvalid("run_policy_ref_form")
    ceiling = raw["ceiling_credits"]
    if isinstance(ceiling, bool) or not isinstance(ceiling, int) or ceiling < 0:
        raise ManifestInvalid("ceiling_form")
    given = raw["cohort_hash"]
    if not isinstance(given, str) or len(given) != 64:
        raise ManifestInvalid("cohort_hash_form")
    if compute_cohort_hash(raw) != given:
        raise ManifestInvalid("cohort_hash_mismatch")
    return CohortManifest(raw["client_label"], tuple(refs), tuple(stages), policy, ceiling, given, synthetic)
