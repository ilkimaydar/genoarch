"""Demo-case kinds B and C (SL11 backlog tasks B5 and B6; owner decisions D-SL11-1 and D-SL11-4).

Kind B is a real published individual in SL11 4.1: fetched from a pinned release, never committed, shown with its PMID, reviewed by a person. This package never
loads a real record. It reads only a SYNTHETIC STAND-IN with the same shape (`PMID_<pmid>_<individual>`, a release tag, a PMID line) whose PMID is the reserved
value `0000000`, so a fixture cannot be taken for a publication. The external validator named in SL11 (a GPL-3.0 tool) is not bundled: `run_external_validator`
takes a callable from the caller and says `NOT_RUN` when none is given.

Kind C is a made-up variant spiked into a made-up background VCF (default of D-SL11-4: a simulated toy VCF, `DEFAULT_ASSUMED`). The spiking is done here by a
small
deterministic function on toy data; the published tool for real spiking (PhEval, an external process, Apache-2.0 per SL11 section 3, terms UNVERIFIED) is only
described by `external_spiker_plan` and never run. VCF header lines are written from general knowledge of the format and are UNVERIFIED against the format
document.
The toy contig is `toyA`, the made-up gene is `SYNTHG1`; neither names a real place in a genome.
"""

from __future__ import annotations

import random
import re
from collections.abc import Callable, Mapping, Sequence
from typing import Any, Literal, Optional

from genoarch_review import Outcome
from genoarch_schema import sha256_hex
from genoarch_training import lint_envelope, spec_hash_of
from pydantic import Field, ValidationError, model_validator

from ._base import EXAMPLE_HEADER, Id, StrictModel
from .settings import ExtSettings
from .text import WORDING

__all__ = [
    "TOY_CONTIG",
    "TOY_GENE",
    "KindBCase",
    "ReviewRecord",
    "build_kind_c",
    "external_spiker_plan",
    "lint_kind_c",
    "load_kind_b_stand_in",
    "run_external_validator",
    "spike",
    "toy_background_vcf",
]

TOY_CONTIG = "toyA"
TOY_GENE = "SYNTHG1"
_HPO = r"^HP:\d{7}$"
_EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")


class ReviewRecord(StrictModel):
    """A person's review of a case. The fields are this package's pick (UNVERIFIED): SL11 names `human_review` and gives no inner shape. `signed` needs a
    reviewer reference and a date."""

    status: Literal["none", "signed"] = "none"
    reviewer_ref: Optional[Id] = None
    at: Optional[str] = None

    @model_validator(mode="after")
    def _signed_is_named(self) -> "ReviewRecord":
        if self.status == "signed" and not (self.reviewer_ref and self.at):
            raise ValueError("a signed review names the reviewer and the date")
        return self


class KindBCase(StrictModel):
    """A SYNTHETIC STAND-IN for a kind B case (SL11 2: `kind` B_published_phenopacket). Never a real individual: the PMID is the reserved value and `stand_in`
    is true."""

    synthetic_notice: Literal["SYNTHETIC, not a real person"]
    case_id: str = Field(pattern=r"^PMID_0000000_[A-Za-z0-9]{1,20}$")
    kind: Literal["B_published_phenopacket"]
    pmid: Literal["0000000"]
    present_phenotypes: tuple[str, ...] = Field(min_length=1)
    release_tag: str
    stand_in: Literal[True]
    use: Literal["workflow_demo_only"]
    accuracy_claims_allowed: Literal[False]
    human_review: ReviewRecord = ReviewRecord()

    @model_validator(mode="after")
    def _terms(self) -> "KindBCase":
        if not all(re.match(_HPO, t) for t in self.present_phenotypes):
            raise ValueError("every term is HP: and seven digits")
        return self

    def display_line(self) -> str:
        """The line shown beside the case (SL11 4.1: shown with its PMID) with the stand-in label."""
        return f"{WORDING['kind.B.stand_in'].text} PMID {self.pmid}; release {self.release_tag}."


def load_kind_b_stand_in(doc: Mapping[str, Any], settings: ExtSettings = ExtSettings()) -> Outcome:
    """Read a stand-in record. Refused: a record without the synthetic notice or with a PMID other than the reserved one (so a real record is refused), and a
    release tag that is not the pin."""
    try:
        case = KindBCase.model_validate(dict(doc))
    except ValidationError:
        return Outcome(False, "KIND_B_REFUSED", "The record is not a stand-in of the allowed shape. Real records are never loaded by this package.")
    if case.release_tag != settings.store_pin:
        return Outcome(False, "KIND_B_PIN_MISMATCH", "The record names a release other than the pinned one.")
    return Outcome(True, "OK", "Stand-in read.", record=case)


def run_external_validator(doc: Mapping[str, Any], validator: Optional[Callable[[Mapping[str, Any]], Sequence[str]]] = None) -> dict[str, Any]:
    """Run the validator the caller supplies. With none, the answer is `NOT_RUN`: the published tool is GPL-3.0 and is not bundled."""
    if validator is None:
        return {"status": "NOT_RUN", "problems": [], "why": "no external validator was supplied; the published tool is not bundled (SL11 section 3)"}
    problems = [str(p) for p in validator(doc)]
    return {"status": "FAIL" if problems else "PASS", "problems": problems, "why": "validator supplied by the caller"}


def toy_background_vcf(seed: int, n_sites: int = 12, contig_length: int = 100000) -> str:
    """A simulated background file: toy contig, seeded sites, one made-up sample. Same seed, same text. Contains the synthetic notice as a header line."""
    rng = random.Random(f"sl11c|{seed}")  # only random() is used, whose sequence Python guarantees across versions
    positions = sorted({1 + int(rng.random() * contig_length) for _ in range(n_sites)})
    lines = [
        "##fileformat=VCFv4.2",
        f"##synthetic_notice={EXAMPLE_HEADER}",
        f"##contig=<ID={TOY_CONTIG},length={contig_length}>",
        '##INFO=<ID=SYNTHGENE,Number=1,Type=String,Description="made-up gene label">',
        '##FORMAT=<ID=GT,Number=1,Type=String,Description="genotype">',
        "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tSYNTH_SAMPLE",
    ]
    for pos in positions:
        ref = "ACGT"[int(rng.random() * 4)]
        alt = "ACGT".replace(ref, "")[int(rng.random() * 3)]
        lines.append(f"{TOY_CONTIG}\t{pos}\t.\t{ref}\t{alt}\t.\tPASS\t.\tGT\t0/1")
    return "\n".join(lines) + "\n"


def spike(vcf_text: str, *, pos: int, ref: str, alt: str, gene: str = TOY_GENE) -> str:
    """Insert one made-up causal site into a toy background at its sorted place. Refused on a position that is already used or a base that is not A, C, G or
    T."""
    if ref not in "ACGT" or alt not in "ACGT" or ref == alt or len(ref) != 1 or len(alt) != 1:
        raise ValueError("ref and alt are two different single bases")
    if not re.match(r"^[A-Za-z][A-Za-z0-9-]{0,24}$", gene):
        raise ValueError("the gene label is a symbol shape")
    head = [ln for ln in vcf_text.splitlines() if ln.startswith("#")]
    body = [ln for ln in vcf_text.splitlines() if ln and not ln.startswith("#")]
    if any(int(ln.split("\t")[1]) == pos for ln in body):
        raise ValueError("the position is already used in the background")
    body.append(f"{TOY_CONTIG}\t{pos}\tsynth_causal\t{ref}\t{alt}\t.\tPASS\tSYNTHGENE={gene}\tGT\t0/1")
    body.sort(key=lambda ln: int(ln.split("\t")[1]))
    return "\n".join(head + body) + "\n"


def external_spiker_plan() -> dict[str, str]:
    """What the published spiking tool would do, as text only. Nothing is run: SL11 names it an external process; its licence reading stays UNVERIFIED."""
    return {
        "tool": "pheval-utils create-spiked-vcfs",
        "status": "NOT_RUN",
        "licence_status": "UNVERIFIED",
        "why": "an external process that needs its own template file; the origin of that file is not stated in SL11 section 3",
    }


def build_kind_c(
    base: Mapping[str, Any], *, case_number: int, seed: int, spike_pos: int, spike_ref: str, spike_alt: str, settings: ExtSettings = ExtSettings()
) -> Outcome:
    """A kind C envelope built on a kind A envelope's phenotype side. Refused when the background option is `none` (D-SL11-4) or the base is not a kind A
    case."""
    if settings.kind_c_background != "toy_vcf":
        return Outcome(False, "KIND_C_OFF", "Kind C is off: the background option of D-SL11-4 is none.")
    if base.get("kind") != "A_profile_sample" or "case_spec" not in base:
        return Outcome(False, "BASE_NOT_KIND_A", "A kind C case is built on a kind A case.")
    if lint_envelope(dict(base)):
        return Outcome(False, "BASE_FAILS_LINT", "The kind A base case does not pass its own lint, so no kind C case was built on it.")
    try:
        text = spike(toy_background_vcf(seed), pos=spike_pos, ref=spike_ref, alt=spike_alt)
    except ValueError:
        return Outcome(False, "BAD_SPIKE", "The spiked site is not allowed (a base, a gene label or a used position).")
    envelope = {
        "_label": WORDING["kind.C.label"].text,
        "synthetic_notice": EXAMPLE_HEADER,
        "case_id": "SYNTH-%04d" % case_number,
        "kind": "C_spiked_genotype",
        "case_spec": dict(base["case_spec"]),
        "spec_hash": spec_hash_of(dict(base["case_spec"])),
        "known_answer": dict(base["known_answer"]),
        "use": "workflow_demo_only",
        "accuracy_claims_allowed": False,
        "genotype": {
            "status": "spiked_toy",
            "background": settings.kind_c_background,
            "vcf_text": text,
            "vcf_digest": sha256_hex({"vcf_text": text}),
            "spiked_site": {"contig": TOY_CONTIG, "pos": spike_pos, "ref": spike_ref, "alt": spike_alt, "gene": TOY_GENE},
            "spiker": external_spiker_plan() | {"used": "built-in toy spiker"},
        },
        "human_review": {"status": "none"},
        "attribution": ["Built on a kind A case: see its attribution lines."],
    }
    return Outcome(True, "OK", "Kind C envelope built.", record=envelope)


def lint_kind_c(envelope: Mapping[str, Any], settings: ExtSettings = ExtSettings()) -> list[str]:
    """Problems with a kind C envelope, as `KC-nn: rule` lines (never the offending value). Empty means none found."""
    problems: list[str] = []
    geno = envelope.get("genotype") if isinstance(envelope.get("genotype"), Mapping) else {}
    text = geno.get("vcf_text", "")
    checks = (
        ("KC-01", str(envelope.get("_label", "")).startswith("SYNTHETIC"), "the label starts with SYNTHETIC"),
        ("KC-02", envelope.get("synthetic_notice") == EXAMPLE_HEADER, "the envelope carries the synthetic notice"),
        ("KC-03", re.match(r"^SYNTH-\d{4}$", str(envelope.get("case_id", ""))) is not None, "case_id has the form SYNTH-nnnn"),
        ("KC-04", envelope.get("kind") == "C_spiked_genotype", "the kind is C_spiked_genotype"),
        ("KC-05", envelope.get("use") == "workflow_demo_only" and envelope.get("accuracy_claims_allowed") is False, "workflow demo only, no accuracy claim"),
        ("KC-06", geno.get("status") == "spiked_toy" and geno.get("background") == settings.kind_c_background, "the background is the toy file of D-SL11-4"),
        ("KC-07", isinstance(text, str) and geno.get("vcf_digest") == sha256_hex({"vcf_text": text}), "the VCF digest matches the text"),
        (
            "KC-08",
            isinstance(text, str)
            and all(ln.split("\t")[0] == TOY_CONTIG for ln in text.splitlines() if ln and not ln.startswith("#"))
            and "synthetic_notice" in text,
            "every site is on the toy contig and the file carries the notice",
        ),
        ("KC-09", not _EMAIL.search(str(envelope)), "no email-like string anywhere"),
        (
            "KC-10",
            "spec_hash" in envelope and isinstance(envelope.get("case_spec"), Mapping) and envelope["spec_hash"] == spec_hash_of(dict(envelope["case_spec"])),
            "spec_hash equals the hash of case_spec",
        ),
    )
    for rule, ok, wording in checks:
        if not ok:
            problems.append(f"{rule}: {wording}")
    return problems
