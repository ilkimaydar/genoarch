"""The egress screen for the S02 report (S02 sections 2, 4.1 and 8, task T-12 without the browser part): only a schema-checked aggregate may leave.

Three layers, all offline:

1. a structural lint of the report tree: no coordinate-like, genotype-like or name-like key, no variant key text, no 64-character digest outside
   `resources[].sha256` (S02 section 2: "no coordinates, names, digests or per-sample vectors"), and none of the caller's forbidden strings (original
   sample names,
   canary text) anywhere in the canonical text;
2. `genoarch_privacy.assess` over the report's free text at the step E0 (nothing leaves the device): any name, id, date, contact, organisation or
place span fails
   the screen. The detector's own `UNRESOLVED` class is ignored because it fires on build names such as GRCh38;
3. `genoarch_gov.check(record, "egress", {"level": "E0"})` when a governance record is given: anything but allow fails closed.

The lint is a stand-in for the production guard that the browser build would carry (the specs' egress test, S02 section 8, needs browser automation: not built).
It reports classes and paths, never the offending string.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Optional

import genoarch_gov as gov
from genoarch_privacy import assess, load_fixture_corpus, make_context, synthetic_label_table
from genoarch_schema import canonical_json

FORBIDDEN_KEYS = frozenset(
    {
        "chrom",
        "contig",
        "pos",
        "position",
        "ref",
        "alt",
        "orig",
        "gt",
        "ad",
        "dp",
        "gq",
        "variants",
        "sample_map",
        "samples_original",
        "filename",
        "path",
        "sample_name",
        "genotype",
        "genotypes",
    }
)
_VARIANT_KEY = re.compile(r"(?<![A-Za-z0-9])(?:[1-9]|1[0-9]|2[0-2]|X|Y|MT)-[1-9][0-9]{0,9}-[ACGT]{1,50}-[ACGT]{1,50}(?![A-Za-z0-9])")
_CHR_POS = re.compile(r"(?i)\bchr[0-9XYM]{1,2}[:_-][0-9]{3,}")
_HEX64 = re.compile(r"(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])")
_IGNORED_SPAN_CLASSES = frozenset({"UNRESOLVED"})
# the only places a 64-character digest may stand: the pin digest of a public reference asset, and the hash of the (public) threshold values
_ALLOWED_DIGEST_PATH = re.compile(r"\.resources\[[0-9]+\]\.sha256|\.record_qc\.thresholds_hash")


class EgressViolation(Exception):
    """The report did not pass the egress screen. The message lists classes and paths, never the offending text."""


@dataclass(frozen=True)
class EgressOutcome:
    ok: bool
    problems: tuple[str, ...]
    gov_verdict: Optional[str] = None
    privacy_classes: tuple[str, ...] = ()


def _walk(node: Any, path: str = "") -> Iterator[tuple[str, Any, Optional[str]]]:
    """Yield (path, value, key) for every leaf and every key, so a forbidden key nested in a list is found too."""
    if isinstance(node, Mapping):
        for key, value in node.items():
            yield f"{path}.{key}", None, str(key)
            yield from _walk(value, f"{path}.{key}")
    elif isinstance(node, (list, tuple)):
        for i, value in enumerate(node):
            yield from _walk(value, f"{path}[{i}]")
    else:
        yield path, node, None


def lint_report(report: Mapping[str, Any], forbidden: Sequence[str] = ()) -> list[str]:
    """Structural problems as `CLASS at path` strings; empty when the report is clean."""
    problems: list[str] = []
    for path, value, key in _walk(report):
        if key is not None and key.lower() in FORBIDDEN_KEYS:
            problems.append(f"FORBIDDEN_KEY at {path}")
        if isinstance(value, str):
            if _VARIANT_KEY.search(value) or _CHR_POS.search(value):
                problems.append(f"VARIANT_TEXT at {path}")
            if _HEX64.search(value) and not _ALLOWED_DIGEST_PATH.fullmatch(path):
                problems.append(f"DIGEST at {path}")
    text = canonical_json(report)
    for item in forbidden:
        if item and item in text:
            problems.append("FORBIDDEN_STRING in report")
    return problems


def _texts(report: Mapping[str, Any]) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for i, item in enumerate(report.get("abstentions", [])):
        out.append({"id": f"abstention_{i}", "lang": "en", "text": str(item.get("message", ""))})
    for i, item in enumerate(report.get("findings", [])):
        out.append({"id": f"finding_{i}", "lang": "en", "text": str(item.get("text", ""))})
    for i, item in enumerate(report.get("degraded", [])):
        out.append({"id": f"degraded_{i}", "lang": "en", "text": str(item.get("text", ""))})
    return out


def privacy_request(record: Mapping[str, Any], texts: list[dict[str, str]], as_of: str) -> dict[str, Any]:
    """A `genoarch_privacy` request at step E0 built from a governance record (the fields the request asks for are the record's own)."""
    view = gov.project(record)
    contains = record.get("contains", {})
    return {
        "case_id": "case_synth00201",
        "texts": texts,
        "fields": {},
        "dest": {"step": "E0", "service": "local", "payload": "hpo"},
        "gov": {
            "governance_id": record["governance_id"],
            "record_version": record["record_version"],
            "data_class": record["data_class"],
            "deid_method": record["deid_method"],
            "governance_hash": view.governance_hash,
            "deployment_kind": record["deployment_kind"],
            "egress_ceiling": record["egress_ceiling"],
            "processors_allowed": list(record.get("processors_allowed", [])),
            "generative_model_use": record["generative_model_use"],
            "contains": {
                key: bool(contains.get(key, False))
                for key in ("genotype_data", "phenotype_terms", "free_text", "dates", "images", "family_members", "includes_minors")
            },
            "reid_tau": 0.05,
        },
        "as_of": as_of,
    }


def screen_report(
    report: Mapping[str, Any],
    *,
    forbidden: Sequence[str] = (),
    governance_record: Optional[Mapping[str, Any]] = None,
    now: Optional[datetime] = None,
    as_of: str = "2026-12-25",
) -> EgressOutcome:
    """Run the three layers. Without a governance record only the lint and, with no record to build a request from, nothing else is checked: the outcome then
    says so by an empty `gov_verdict`; callers that must pass the gates give the record."""
    problems = lint_report(report, forbidden)
    gov_verdict: Optional[str] = None
    classes: tuple[str, ...] = ()
    if governance_record is not None:
        try:
            decision = gov.check(governance_record, "egress", {"level": "E0"}, now=now)
            gov_verdict = decision.verdict.value
            if not gov_verdict.startswith("allow"):
                problems.append("GOVERNANCE_GATE did not allow level E0")
            texts = _texts(report)
            if texts:
                result = assess(
                    privacy_request(governance_record, texts, as_of), corpus=load_fixture_corpus(), context=make_context(table=synthetic_label_table())
                )
                classes = tuple(sorted({s.cls for s in result.spans if s.cls not in _IGNORED_SPAN_CLASSES}))
                if result.verdict != "pass":
                    problems.append("PRIVACY_GATE did not pass the report text")
                if classes:
                    problems.append("PRIVACY_SPANS in report text: " + ",".join(classes))
        except Exception as exc:  # fail closed: any error inside a gate is a refusal, and the message holds the class name only
            problems.append(f"GATE_ERROR {type(exc).__name__}")
    return EgressOutcome(ok=not problems, problems=tuple(problems), gov_verdict=gov_verdict, privacy_classes=classes)


def assert_egress_safe(report: Mapping[str, Any], **kwargs: Any) -> EgressOutcome:
    """`screen_report`, raising `EgressViolation` on any problem."""
    outcome = screen_report(report, **kwargs)
    if not outcome.ok:
        raise EgressViolation("; ".join(outcome.problems))
    return outcome
