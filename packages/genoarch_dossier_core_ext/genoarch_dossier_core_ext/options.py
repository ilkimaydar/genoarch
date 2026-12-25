"""Registry and expert-centre options from Orphadata, and the matchmaking panel from S08 artefacts (S15 task 12; flag LICENCE; label DEFAULT_ASSUMED, S15-T12).

* Expert centres: a fixture of the Orphadata expert-centre product is read into the ``OrphaFile`` shape that the 15c block of ``genoarch_translation``
  already reads. The register row L02A-05 gives CC BY 4.0 (attribution) for the downloads and notes conditions on AI-related use that were paraphrased,
  not quoted: the wording is UNVERIFIED here and the attribution line is carried with every file. The API route (row L02A-06) needs an agreement and
  is not used. The release date of the file, not the retrieval date, dates it (an unreleased file is refused).
* Matchmaking panel: S08 prepared the exports and stopped there. This module lists the artefact ids that S08 reports, each ``prepared_not_sent`` (the
  state S08 holds before a person submits anything), and a catalogue lookup option that is ``not_prepared``. No node is called and nothing is sent
  (S15 section 3). The attestation level that a level-2 export needs is S08's, reused in ``redaction``.

Fixture shapes are SYNTHETIC; real product field names are UNVERIFIED.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from genoarch_translation.dossier import MatchOption
from genoarch_translation.inputs import OrphaCentre, OrphaFile

from .assumptions import DEFAULTS, Assumptions
from .flags import format_flag

ATTRIBUTION = "Orphadata expert-centre file, CC BY 4.0 (register row L02A-05); changes are indicated; AI-related use conditions UNVERIFIED."
S08_TARGETS: Tuple[str, ...] = ("phenopacket", "mme", "genematcher")  # the targets S08 can prepare
# The two words below are the ones the S15 example input uses for a prepared export; the specification names no closed list.
REQUIRES_PREPARED = ("human_submission", "consent_attestation_if_level2")
REQUIRES_LOOKUP = ("human_submission",)


class OptionsRefused(Exception):
    """A fixture that cannot be used: carries a code and a short reason, never the fixture."""

    def __init__(self, code: str, reason: str) -> None:
        super().__init__(f"{code}: {reason}")
        self.code, self.reason = code, reason


def read_expert_centres(fixture: Mapping[str, Any], *, pin_id: int, assumptions: Assumptions = DEFAULTS) -> Dict[str, Any]:
    """The Orphadata expert-centre fixture as an ``OrphaFile`` plus the attribution line, the licence class and the UNVERIFIED flags.

    The fixture is ``{"release", "retrieved_at", "rows": [{"id", "name", "disease_ids", "link"?}]}`` (SYNTHETIC shape). A file with no release label or no
    retrieval time is refused; rows are sorted by id so the output is stable.
    """
    release = fixture.get("release")
    retrieved = fixture.get("retrieved_at")
    if not isinstance(release, str) or not release.strip():
        raise OptionsRefused("OPTIONS-RELEASE", "the file names no release; a file is dated by its release")
    if not isinstance(retrieved, str):
        raise OptionsRefused("OPTIONS-TIME", "the file has no retrieval time")
    rows: List[OrphaCentre] = []
    for item in fixture.get("rows") or []:
        rows.append(
            OrphaCentre(id=str(item["id"]), name=str(item["name"]), disease_ids=sorted(str(d) for d in item.get("disease_ids") or []), link=item.get("link"))
        )
    file = OrphaFile(
        pin_id=pin_id, release=release, retrieved_at=datetime.fromisoformat(retrieved.replace("Z", "+00:00")), rows=sorted(rows, key=lambda r: r.id)
    )
    return {
        "file": file,
        "attribution": ATTRIBUTION,
        "licence_class": assumptions.orphadata_licence_class,
        "unverified": (
            format_flag("orphadata_terms", "ai related use conditions paraphrased not quoted"),
            format_flag("orphadata_fields", "product field names not read from the files"),
        ),
        "assumed": assumptions.stamp("orphadata_licence_class"),
    }


def centres_for(file: OrphaFile, disease_ids: Sequence[str]) -> List[OrphaCentre]:
    """The centres that list at least one of the disease ids, in id order. An empty list is not a statement that no centre exists."""
    wanted = set(disease_ids)
    return sorted((c for c in file.rows if wanted & set(c.disease_ids)), key=lambda c: c.id)


def _field(output: Any, name: str) -> Any:
    if isinstance(output, Mapping):
        return output.get(name)
    return getattr(output, name, None)


def matchmaking_panel(s08_output: Any, *, level2_attested: bool = False) -> List[MatchOption]:
    """The options panel from an S08 output (a mapping or a model with ``exports`` and ``status``): one option per S08 target, then the lookup option.

    An option is ``prepared_not_sent`` when S08 reports an artefact id for the target and its status is not a stop (ABSTAINED, DENIED or SKIPPED); every
    other option is ``not_prepared`` and has no id. A level-2 export keeps the attestation requirement in its ``requires`` list whether or not an
    attestation is live now: the panel states what a person must still do.
    """
    exports = _field(s08_output, "exports") or {}
    status = _field(s08_output, "status")
    stopped = status in ("ABSTAINED", "DENIED", "SKIPPED")
    options: List[MatchOption] = []
    for target in S08_TARGETS:
        artefact: Optional[str] = exports.get(target) if isinstance(exports, Mapping) else None
        prepared = bool(artefact) and not stopped
        options.append(
            MatchOption(
                kind=target,
                artefact_id=artefact if prepared else None,
                status="prepared_not_sent" if prepared else "not_prepared",
                requires=list(REQUIRES_PREPARED if (prepared or level2_attested) else REQUIRES_LOOKUP),
            )
        )
    options.append(MatchOption(kind="registry_catalogue_lookup", artefact_id=None, status="not_prepared", requires=list(REQUIRES_LOOKUP)))
    return options
