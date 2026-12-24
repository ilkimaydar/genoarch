"""Generalised JSON paths for the drop report: list positions become `[]`, and a segment that is not a known Phenopacket field name is written `<key>`.

The report lists where information was dropped, never what it was. A key can itself carry a value (a subject id used as a map key), so every segment is
checked against a list of field names, and an unknown one is replaced. IMP01's own report echoes any short identifier-shaped key, so its paths are rewritten
here as well (`sanitise_counts`). Used for the parts of a Family document that IMP01's single-Phenopacket report does not cover (relatives and the family-level
fields) and for the clean-up of IMP01's paths.
"""
from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterator, Mapping
from typing import Any

MAX_DEPTH = 64
MAX_REPORTED_PATHS = 200
_SEGMENT = re.compile(r"^[A-Za-z0-9_]{1,40}$")
_PART = re.compile(r"^(.*?)((?:\[\])*)$")

KEY = "<key>"
INVALID_KEY = "<invalid_key>"
TOO_DEEP = "<too_deep>"
OTHER_PATHS = "<other_paths>"
PLACEHOLDERS = frozenset({KEY, INVALID_KEY, TOO_DEEP, OTHER_PATHS})

# Phenopacket v2 JSON field names (lowerCamelCase), by message. Written from memory of the GA4GH schema: UNVERIFIED against the specification text. A name
# left out is reported as `<key>` (a little less detail, nothing leaked); a name that does not belong would let a value through, so only schema words are
# listed. The tests check coverage against the 66 distinct key names found in the Phenopacket Store 0.1.27 files when that directory is supplied.
FIELDS_BY_MESSAGE = {
    "Phenopacket": "id subject phenotypicFeatures measurements biosamples interpretations diseases medicalActions files metaData",
    "Family": "id proband relatives consanguinousParents consanguinityParents pedigree files metaData",
    "Cohort": "id description members files metaData",
    "Individual": "id alternateIds dateOfBirth timeAtLastEncounter vitalStatus sex karyotypicSex taxonomy gender",
    "VitalStatus": "status timeOfDeath causeOfDeath survivalTimeInDays",
    "PhenotypicFeature": "description type excluded severity modifiers onset resolution evidence",
    "Evidence and reference": "evidenceCode reference id description",
    "OntologyClass": "id label",
    "Measurement": "description assay value timeObserved procedure complexValue typedQuantities type",
    "Quantity": "unit value referenceRange low high",
    "TimeElement": "gestationalAge age ageRange ontologyClass timestamp interval weeks days iso8601duration start end",
    "Biosample": (
        "id individualId derivedFromId description sampledTissue sampleType phenotypicFeatures measurements taxonomy timeOfCollection histologicalDiagnosis "
        "tumorProgression tumorGrade pathologicalStage pathologicalTnmFinding diagnosticMarkers procedure files materialSample sampleProcessing sampleStorage"
    ),
    "Procedure": "code bodySite performed",
    "Disease": "term excluded onset resolution diseaseStage clinicalTnmFinding primarySite laterality",
    "Interpretation": "id progressStatus diagnosis summary disease genomicInterpretations",
    "GenomicInterpretation": "subjectOrBiosampleId interpretationStatus gene variantInterpretation",
    "GeneDescriptor": "valueId symbol description alternateIds alternateSymbols xrefs",
    "VariantInterpretation": "acmgPathogenicityClassification therapeuticActionability variationDescriptor",
    "VariationDescriptor": (
        "id variation label description geneContext expressions vcfRecord xrefs alternateLabels extensions moleculeContext structuralType vrsRefAlleleSeq "
        "allelicState"
    ),
    "Expression, Extension, VcfRecord": "syntax value version name genomeAssembly chrom pos id ref alt qual filter info",
    "VRS (partial)": "allele copyNumber sequenceLocation sequenceId number interval start end sequence text",
    "MedicalAction": (
        "procedure treatment radiationTherapy therapeuticRegimen treatmentTarget treatmentIntent responseToTreatment treatmentTerminationReason adverseEvents"
    ),
    "Treatment and regimen": (
        "agent routeOfAdministration doseIntervals drugType cumulativeDose quantity scheduleFrequency interval modality bodySite dosage fractions "
        "externalReference ontologyClass startTime endTime regimenStatus"
    ),
    "MetaData": (
        "created createdBy submittedBy resources updates phenopacketSchemaVersion externalReferences name namespacePrefix iriPrefix url version timestamp "
        "updatedBy comment"
    ),
    "File": "uri individualToFileIdentifiers fileAttributes",
    "Pedigree": "persons familyId individualId paternalId maternalId sex affectedStatus",
}
FIELD_NAMES = frozenset(name for names in FIELDS_BY_MESSAGE.values() for name in names.split())
# Fields whose children are keys chosen by the file's author (the key can be an identifier), whatever the key says.
MAP_FIELDS = frozenset({"individualToFileIdentifiers", "fileAttributes"})

# Roots whose content identifies a person or a record (SF4's list, plus `id` and `timeAtLastEncounter`, and the pedigree's own ids).
IDENTIFIER_ROOTS = (
    "id", "subject.id", "subject.dateOfBirth", "subject.alternateIds", "subject.timeAtLastEncounter", "metaData.createdBy", "metaData.submittedBy",
    "metaData.externalReferences", "files", "biosamples", "pedigree.persons[].familyId", "pedigree.persons[].individualId",
)
# Substrings of paths whose content states the answer (SF4's list).
ANSWER_MARKERS = (
    "interpretations[].diagnosis.disease", "interpretations[].progressStatus", "diseases", "interpretationStatus", "acmgPathogenicityClassification",
)
# Paths that are rebuilt on export and so are not information loss.
REWRITTEN_ROOTS = ("metaData.resources", "metaData.created", "metaData.phenopacketSchemaVersion")


def under(path: str, root: str) -> bool:
    """True when `path` is `root` or lies below it."""
    return path == root or path.startswith((root + ".", root + "["))


def _field(prefix: str) -> str:
    """The name of the last segment of a generalised path (without its `[]` marks); empty for the root."""
    return _PART.match(prefix.rsplit(".", 1)[-1]).group(1) if prefix else ""  # type: ignore[union-attr]


def segment(parent: str, key: Any) -> str:
    """What a key is called in a report: itself when it is a known field name, `<invalid_key>` when it is not a short identifier, `<key>` otherwise.

    A child of a map field (`individualToFileIdentifiers`, `fileAttributes`) is always `<key>`: the map's keys are chosen by the file's author.
    """
    if not isinstance(key, str) or not _SEGMENT.match(key):
        return INVALID_KEY
    return KEY if parent in MAP_FIELDS or key not in FIELD_NAMES else key


def sanitise_path(path: str) -> str:
    """Rewrite one generalised path (as IMP01 writes them) so that every segment is a known field name or a placeholder."""
    if not path:
        return path
    out: list[str] = []
    parent = ""
    for part in path.split("."):
        name, brackets = _PART.match(part).groups()  # type: ignore[union-attr]
        if name in PLACEHOLDERS:
            shown = name
        elif name == "" and brackets:
            shown = ""  # a list directly inside a list
        else:
            shown = segment(parent, name)
        out.append(shown + brackets)
        parent = name
    return ".".join(out)


def sanitise_counts(counts: Mapping[str, int]) -> Counter:
    """`sanitise_path` over the keys of a path-count mapping; paths that become equal are added together."""
    merged: Counter = Counter()
    for path, count in counts.items():
        merged[sanitise_path(path)] += count
    return merged


def leaf_paths(value: Any, prefix: str = "", depth: int = 0) -> Iterator[str]:
    """Generalised paths of every leaf of a JSON value (an empty container is a leaf); a key that is not a known field name is written `<key>`."""
    if depth > MAX_DEPTH:
        yield prefix + "." + TOO_DEEP
    elif isinstance(value, dict):
        if not value and prefix:
            yield prefix
        parent = _field(prefix)
        for key, item in value.items():
            part = segment(parent, key)
            yield from leaf_paths(item, f"{prefix}.{part}" if prefix else part, depth + 1)
    elif isinstance(value, list):
        if not value and prefix:
            yield prefix + "[]"
        for item in value:
            yield from leaf_paths(item, prefix + "[]", depth + 1)
    else:
        yield prefix


def count_paths(value: Any, prefix: str = "") -> Counter:
    """Counts of the generalised leaf paths of a JSON value, with `prefix` put in front of each path."""
    counts: Counter = Counter()
    for path in leaf_paths(value):
        if any(under(path, root) for root in REWRITTEN_ROOTS):
            continue
        counts[prefix + path if path else prefix.rstrip(".")] += 1
    return counts


def cap_paths(counts: dict[str, int]) -> dict[str, int]:
    """Keep the first 200 paths in sorted order and fold the rest into `<other_paths>` (the same bound IMP01's report uses)."""
    folded = {k: v for k, v in counts.items() if v > 0}
    if len(folded) <= MAX_REPORTED_PATHS:
        return dict(sorted(folded.items()))
    ordered = sorted(folded.items())
    keep = dict(ordered[:MAX_REPORTED_PATHS])
    keep[OTHER_PATHS] = keep.get(OTHER_PATHS, 0) + sum(v for _, v in ordered[MAX_REPORTED_PATHS:])
    return keep


def classify(paths: list[str]) -> tuple[list[str], list[str]]:
    """`(identifier_class, answer_bearing)` among report paths; a `relatives[].` or `family.` prefix is looked through."""
    identifier, answer = [], []
    for path in paths:
        base = path.removeprefix("relatives[].").removeprefix("family.")
        if any(under(base, root) for root in IDENTIFIER_ROOTS):
            identifier.append(path)
        if any(marker in base for marker in ANSWER_MARKERS):
            answer.append(path)
    return sorted(identifier), sorted(answer)
