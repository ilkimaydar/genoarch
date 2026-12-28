"""S01-03: stamp every Step 1 result with what produced it, and write the run as events of the genoarch_prov log.

The stamp is the `provenance` block of S01 section 2: ontology release, annotation release, the SHA-256 of the index, the engine, the calibration
run, the model revisions, the as-of date and the number of releases behind. Section 6 adds, per run, extractor revisions, the Phenopacket Store
version and a prompt digest (`RunExtras` in models.py).

Dated knowledge (section 6): an index built from a release published after the as-of date would use knowledge that did not yet exist, so
`check_index_asof` refuses it. Without a release registry the check cannot be made and the run says `as_of_check: not_checked`.
The registry itself (S01-01) is not built here: `ReleaseInfo` rows are handed in by the caller, from a fixture or from that task.
"""
from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Optional

from genoarch_phenotyping import LEXICAL_RULES_VERSION, GateCalibration
from genoarch_prov import ProvenanceLog
from genoarch_resources.asof import ON_OR_BEFORE, qualifies
from genoarch_schema import sha256_hex

from . import constants as C
from ._version import STAGE_VERSION
from .models import Provenance, S01Output


class ProvenanceError(ValueError):
    """The stamp cannot be built from what was given (a missing release, a registry without the index's release)."""


class AsOfViolationError(ProvenanceError):
    """The index's release was published after the as-of date: using it would use knowledge that did not exist on that date."""


@dataclass(frozen=True)
class ReleaseInfo:
    """One HPO release of the registry: its tag (for example `v2026-09-01`) and the day it was published (they can differ by a day or two)."""

    tag: str
    published: date


def release_tag(ontology_version: str) -> str:
    """The release tag form of an index's ontology version: `2026-09-01` becomes `v2026-09-01` (the form of the S01 worked example)."""
    return ontology_version if ontology_version.startswith("v") else f"v{ontology_version}"


def file_sha256(path: str | Path) -> str:
    """SHA-256 of a file's bytes, read in blocks (the index digest of the stamp)."""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def index_releases(engine: Any, annotation_release: Optional[str] = None) -> tuple[str, str]:
    """(ontology release tag, annotation release) from the index's own metadata; `annotation_release` overrides a missing header value."""
    meta = engine.kb.meta
    ontology = meta.get("ontology_version")
    annotation = annotation_release or (meta.get("annotation_header") or {}).get("version")
    if not ontology:
        raise ProvenanceError("the index carries no ontology release")
    if not annotation:
        raise ProvenanceError("the index carries no annotation release; pass annotation_release")
    return release_tag(str(ontology)), str(annotation)


def _locate(registry: Sequence[ReleaseInfo], tag: str) -> ReleaseInfo:
    found = [r for r in registry if r.tag == tag]
    if len(found) != 1:
        raise ProvenanceError(f"the release registry holds {len(found)} rows for the index's release; it must hold exactly one")
    return found[0]


def releases_behind(registry: Sequence[ReleaseInfo], tag: str, reference: date) -> int:
    """How many registry releases were published after the index's release and on or before `reference` (this package's reading of the S01
    field `releases_behind`; the specification gives no formula)."""
    current = _locate(registry, tag)
    return sum(1 for r in registry if r.published > current.published and qualifies(r.published, reference, ON_OR_BEFORE))


def check_index_asof(registry: Sequence[ReleaseInfo], tag: str, as_of: date) -> None:
    """Raise `AsOfViolationError` when the index's release was published after `as_of` (S01 section 6)."""
    current = _locate(registry, tag)
    if not qualifies(current.published, as_of, ON_OR_BEFORE):
        raise AsOfViolationError("the index was built from a release published after the as-of date")


def build_provenance(
    engine: Any,
    *,
    index_sha256: str,
    as_of: date,
    calibration: Optional[GateCalibration] = None,
    registry: Optional[Sequence[ReleaseInfo]] = None,
    models: Optional[Mapping[str, str]] = None,
    annotation_release: Optional[str] = None,
) -> tuple[Provenance, str]:
    """The stamp, and `checked` or `not_checked` for the as-of test. `models` defaults to the lexical matcher at its rules version."""
    ontology, annotation = index_releases(engine, annotation_release)
    behind: Optional[int] = None
    check = "not_checked"
    if registry is not None:
        check_index_asof(registry, ontology, as_of)
        behind = releases_behind(registry, ontology, as_of)
        check = "checked"
    revisions = dict(models) if models is not None else {C.EXTRACTOR_LEXICAL: f"lexical-rules-{LEXICAL_RULES_VERSION}"}
    stamp = Provenance(
        ontology_release=ontology, annotation_release=annotation, index_sha256=index_sha256, engine=str(engine.version),
        calibration_run_id=calibration.run_id if calibration is not None else None, models=revisions, as_of_date=as_of.isoformat(),
        releases_behind=behind,
    )
    return stamp, check


def stage_event_calls(output: S01Output, *, run_id: str, started_at: str, finished_at: str) -> list[tuple[str, dict[str, Any]]]:
    """The two events of one run as (kind, keyword arguments of `ProvenanceLog.append`): `stage_started`, then `stage_succeeded` or
    `stage_abstained`. Times are passed in (the log never reads a clock); the hashes are the input and the output digests."""
    stamp = output.provenance
    used = [
        {"resource": "hpo_ontology", "release": stamp.ontology_release},
        {"resource": "hpo_annotations", "release": stamp.annotation_release},
        {"resource": "genoarch_index", "sha256": stamp.index_sha256},
    ]
    common: dict[str, Any] = {
        "run_id": run_id, "stage": C.STAGE_TOKEN, "activity": f"stage:{C.STAGE_TOKEN}@{STAGE_VERSION}",
        "agent": {"package": "genoarch_phenotyping_ext", "version": STAGE_VERSION}, "used": used, "params_hash": output.run.input_digest,
    }
    finished_kind = "stage_succeeded" if output.s1d.verdict == "proceed" else "stage_abstained"
    detail = {"verdict": output.s1d.verdict, "reason_code": output.s1d.reason_code, "provenance": stamp.to_dict(), "flags": list(output.run.flags)}
    return [
        ("stage_started", {**common, "at": started_at}),
        (finished_kind, {**common, "at": finished_at, "output_hash": sha256_hex(output.to_dict()), "detail": detail}),
    ]


def record_run(log: ProvenanceLog, output: S01Output, *, run_id: str, started_at: str, finished_at: str) -> list[dict[str, Any]]:
    """Append the run's events to `log` and return them as written (hash chain included)."""
    return [log.append(kind, **kwargs) for kind, kwargs in stage_event_calls(output, run_id=run_id, started_at=started_at, finished_at=finished_at)]
