"""Kind A generator and overlap check (SL11 section 4.1; backlog B3 and B4, offline parts).

A kind A case is a seeded draw from one disease profile: 7 present terms drawn without replacement and weighted by annotation frequency, one distractor
from an unrelated ORPHA disease and one excluded term; sex unknown, no genotype. ORPHA rows only, and profiles of 30 or more terms (both are picks of the
spec, enforced from the policy file). The sampler is ported from the SL11 prototype (`sl11_checks.py`) and reproduces the shipped SYNTH-0001 byte for
byte from its seed (a test checks this against the repository's index).

The profile source is injected (`ProfileSource`), so the generator needs no index file: tests use a tiny SYNTHETIC source, and `IndexProfiles` reads the
repository's `web/data/index.json.gz`. What is NOT built: the overlap check against the pinned Phenopacket Store (a download; the licence of its Zenodo
record is UNVERIFIED, SL11 section 3), and the person who reviews each case (D-SL11-1). `check_overlap` takes the corpus as an argument.
"""

from __future__ import annotations

import gzip
import json
import random
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional, Protocol

from ._base import UI_BANNER
from ._version import __version__
from .policy import load_policy, spec_hash_of

CASE_LABEL = (
    "SYNTHETIC EXAMPLE (profile sample). Not a person, not a patient record, not a published case. Drawn at random "
    "from disease-level annotations by sl11_checks.py. Circular for Step 1 by construction: it can show the workflow "
    "but must never be used as accuracy evidence. Research use only."
)  # the label text of the shipped demo case (SL11_examples); it names the prototype tool, so `tool` below stays a parameter of the record, not of the label


class PolicyError(ValueError):
    """A request that breaks the generator policy (blocked prefix, profile too small, unknown disease)."""


@dataclass(frozen=True)
class ProfileTerm:
    """One annotation of a disease profile; `freq` is None when the frequency is unknown."""

    id: str
    label: str
    freq: Optional[float]


@dataclass(frozen=True)
class DiseaseProfile:
    """The annotated terms of one disease."""

    id: str
    label: str
    terms: tuple[ProfileTerm, ...]


class ProfileSource(Protocol):
    """Where profiles come from. `meta` carries `ontology_version`, `annotation_header.version` and `inputs['phenotype.hpoa'].sha256` (the index layout)."""

    meta: Mapping[str, Any]

    def disease_ids(self) -> Sequence[str]:
        """All disease ids, in the source's own order (the order is part of what a seed draws from)."""

    def profile(self, disease_id: str) -> DiseaseProfile:
        """One disease profile; raises `PolicyError` for an unknown id."""


def load_index(path: Path) -> dict[str, Any]:
    """Read the repository's gzip-compressed index (`web/data/index.json.gz`)."""
    with gzip.open(path, "rt", encoding="utf-8") as fh:
        return json.load(fh)


def _decode(delta: Iterable[int]) -> list[int]:
    out: list[int] = []
    total = 0
    for step in delta:
        total += step
        out.append(total)
    return out


class IndexProfiles:
    """`ProfileSource` over the repository's index dictionary (delta-coded annotation positions, frequency stored x 1e4 with -1 for unknown)."""

    def __init__(self, index: Mapping[str, Any]) -> None:
        self._index = index
        self.meta = index["meta"]

    def disease_ids(self) -> Sequence[str]:
        return self._index["diseases"]["id"]

    def profile(self, disease_id: str) -> DiseaseProfile:
        diseases, terms = self._index["diseases"], self._index["terms"]
        try:
            i = diseases["id"].index(disease_id)
        except ValueError as exc:
            raise PolicyError(f"unknown disease id {disease_id}") from exc
        rows = tuple(
            ProfileTerm("HP:%07d" % terms["hp"][pos], terms["name"][pos], None if f < 0 else f / 1e4)
            for pos, f in zip(_decode(diseases["ann"][i]), diseases["f4"][i])
        )
        return DiseaseProfile(disease_id, diseases["name"][i], rows)


def jaccard(a: Iterable[str], b: Iterable[str]) -> float:
    """Jaccard similarity of two sets of ids; 0.0 when both are empty."""
    left, right = set(a), set(b)
    return len(left & right) / len(left | right) if (left or right) else 0.0


def check_source_allowed(profile: DiseaseProfile, policy: Mapping[str, Any]) -> None:
    """Refuse a profile the policy blocks: an OMIM or DECIPHER row, a prefix that is not allowed, or fewer than the minimum number of annotations."""
    kind = policy["kinds"]["A_profile_sample"]
    prefix = profile.id.split(":")[0]
    if prefix in kind["blocked_until_owner_clears"]:
        raise PolicyError(f"{prefix} rows are blocked until the owner clears them: {kind['blocked_until_owner_clears'][prefix]}")
    if prefix not in kind["allowed_disease_prefixes"]:
        raise PolicyError(f"disease prefix {prefix} is not allowed")
    if len(profile.terms) < kind["min_annotations"]:
        raise PolicyError(f"{profile.id} has {len(profile.terms)} annotations, below the minimum {kind['min_annotations']}")


def _pick(rng: random.Random, seq: Sequence[Any]) -> Any:
    return seq[int(rng.random() * len(seq))]


def _shuffled(rng: random.Random, seq: Sequence[Any]) -> list[Any]:
    keyed = sorted((rng.random(), i) for i in range(len(seq)))
    return [seq[i] for _, i in keyed]


def sample_case(source: ProfileSource, disease_id: str, seed: int, policy: Mapping[str, Any]) -> dict[str, Any]:
    """Frequency-weighted draw without replacement (Efraimidis-Spirakis keys), plus one distractor and one excluded term. Same seed, same draw."""
    profile = source.profile(disease_id)
    check_source_allowed(profile, policy)
    kind = policy["kinds"]["A_profile_sample"]
    params = kind["params"]
    rng = random.Random(f"sl11|{disease_id}|{seed}")  # string seeds hash with SHA-512; only random() is used because Python guarantees that sequence
    keyed = sorted(((rng.random() ** (1.0 / (t.freq if t.freq else 0.17)), t) for t in profile.terms), key=lambda x: -x[0])
    present = [t for _, t in keyed[: params["k_present"]]]
    present_ids = {t.id for t in present}
    target_ids = {t.id for t in profile.terms}
    occasional = [t for t in profile.terms if t.freq is not None and t.freq <= 0.17 and t.id not in present_ids]
    absent = [_pick(rng, occasional)] if (params["n_absent"] and occasional) else []
    pool = _shuffled(rng, [d for d in source.disease_ids() if d.startswith("ORPHA:") and d != disease_id])
    distractors: list[ProfileTerm] = []
    distractor_source: Optional[str] = None
    for other_id in pool:
        other = source.profile(other_id)
        if len(other.terms) < kind["min_annotations"] or jaccard(target_ids, {t.id for t in other.terms}) >= 0.2:
            continue
        cands = [t for t in other.terms if t.freq is not None and t.freq >= 0.545 and t.id not in target_ids]
        if cands:
            distractors = [_pick(rng, cands)]
            distractor_source = other.id
            break
    return {
        "disease": {"id": profile.id, "label": profile.label},
        "present": present,
        "absent": absent,
        "distractors": distractors,
        "distractor_source": distractor_source,
        "present_ids": sorted(present_ids | {t.id for t in distractors}),
    }


def check_overlap(present_ids: Iterable[str], corpus: Mapping[str, Iterable[str]], threshold: float, own_id: Optional[str] = None) -> dict[str, Any]:
    """Near-duplicate check on present-phenotype sets: the largest Jaccard against any corpus case (own id skipped) and whether it is below the threshold.

    Prototype metric only (SL11 section 4.1: production adds ancestor closure and a semantic similarity). The corpus is the caller's; this package does
    not hold the Phenopacket Store. A case at or above the threshold is rejected, so the caller redraws with the next seed.
    """
    ids = sorted(set(present_ids))
    best, nearest = 0.0, None
    for cid in sorted(corpus):
        if cid == own_id:
            continue
        score = jaccard(ids, corpus[cid])
        if score > best:
            best, nearest = score, cid
    return {"max_jaccard": round(best, 3), "nearest": nearest, "passed": best < threshold}


def build_envelope(
    source: ProfileSource,
    disease_id: str,
    seed: int,
    case_number: int,
    policy: Optional[Mapping[str, Any]] = None,
    corpus: Optional[Mapping[str, Iterable[str]]] = None,
    review: Optional[Mapping[str, Any]] = None,
    tool: tuple[str, str] = ("genoarch_training.generator", __version__),
    overlap_against: Optional[str] = None,
) -> dict[str, Any]:
    """One kind A envelope as a plain dictionary in the file's key order. `review` defaults to status none (nobody has reviewed the case)."""
    policy = policy if policy is not None else load_policy()
    drawn = sample_case(source, disease_id, seed, policy)
    case_spec = {
        "schema_version": "1.0",
        "present_phenotypes": drawn["present_ids"],
        "absent_phenotypes": sorted(t.id for t in drawn["absent"]),
        "variants": [],
        "assembly": None,
        "inheritance": "unknown",
        "sex": "unknown",
        "onset_hpo": None,
        "requested_stages": ["phenotype_rank"],
        "engine_mode": "blended",
        "universe": ["OMIM", "ORPHA", "DECIPHER"],
    }
    meta = source.meta
    case_id = "SYNTH-%04d" % case_number
    threshold = policy["resemblance"]["overlap_check"]["max_jaccard"]
    overlap = check_overlap(case_spec["present_phenotypes"], corpus or {}, threshold, own_id=case_id)
    return {
        "_label": CASE_LABEL,
        "case_id": case_id,
        "kind": "A_profile_sample",
        "ui_banner": UI_BANNER,
        "case_spec": case_spec,
        "spec_hash": spec_hash_of(case_spec),
        "known_answer": {"disease": drawn["disease"], "basis": "the disease whose annotation profile was sampled"},
        "circularity": {"step1": "circular", "why": "terms were drawn from the same HPO annotations that the Step 1 index is built from"},
        "use": "workflow_demo_only",
        "accuracy_claims_allowed": False,
        "genotype": {"status": "none", "why": "owner decision D-SL11-4 (background VCF) is open; this case exercises Step 1 only"},
        "generator": {
            "tool": tool[0],
            "tool_version": tool[1],
            "policy_version": policy["policy_version"],
            "seed": seed,
            "params": policy["kinds"]["A_profile_sample"]["params"],
            "distractor_from": drawn["distractor_source"],
            "human_review": dict(review) if review else {"status": "none"},
            "source": {
                "index": "Genoarch web/data/index.json.gz",
                "hpo_release": meta["ontology_version"],
                "annotation_release": meta["annotation_header"]["version"],
                "phenotype_hpoa_sha256": meta["inputs"]["phenotype.hpoa"]["sha256"],
            },
        },
        "overlap_check": {
            "method": "jaccard on present-phenotype sets",
            "threshold": threshold,
            "against": overlap_against or "fixture corpus passed to build_envelope (selftest fixtures), NOT Phenopacket Store",
            "max_jaccard": overlap["max_jaccard"],
            "nearest": overlap["nearest"],
            "passed": overlap["passed"],
        },
        "attribution": [
            "This product uses the Human Phenotype Ontology (release %s)." % meta["ontology_version"],
            "Disease annotations: Orphadata (CC BY 4.0) via the HPO annotation file. Orphanet is not responsible for the output of this tool.",
        ],
    }
