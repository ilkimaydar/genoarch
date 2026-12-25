"""SB1 sub-step 2a: the closed pipeline fingerprint (SB1 sections 2 and 4, tasks SB1-02, SB1-04 (flavour part), SB1-05 and SB1-07).

Classify, do not copy: each header line either matches a closed signature (role, tool, version kept as major.minor), is ignorable (definitions, dates, contigs),
or is counted by class (path-like, sample-like, command line, other) and dropped. The signature table is SYNTHETIC until the real header corpus of SB1-03 exists
(that task is flagged LICENCE and is not built); it holds only the invented tools of the specification's example headers. The contig-set check uses sorted
(name, length) pairs; a set that no table row matches gets a keyed 12-hex id from an injected key, never a plain digest (S02 section 4.1). The
registry of community
pipelines (SB1-06) is not built, so `recommendations` is always empty.
"""

from __future__ import annotations

import re
from typing import Any, Literal, Optional

from genoarch_interop.contigs import CONTIG_TABLE
from genoarch_schema import hmac_sha256_hex
from pydantic import BaseModel, ConfigDict, Field

from .models import Declared
from .vcf import ParsedVcf

SCHEMA = "sb1-pipeline-fingerprint/1.0"

# SYNTHETIC signature table: header key (lower case) -> (role, tool). Invented tools only (SB1 section 3: "signature table is synthetic until SB1-03").
SIGNATURES: dict[str, tuple[str, str]] = {
    "syn_alignerx": ("aligner", "SYN_ALIGNER_X"),
    "syn_mergeversion": ("merger", "SYN_MERGER"),
}
SOURCE_TOOLS: dict[str, str] = {"syncallera": "SYN_CALLER_A", "syncallerb": "SYN_CALLER_B"}
IGNORED_KEYS = frozenset({"fileformat", "filedate", "contig", "info", "format", "filter", "alt", "synthetic"})
_SOURCE = re.compile(r"^(?P<tool>[A-Za-z][A-Za-z0-9_]*)[ -]v?(?P<version>[0-9][0-9.]*)$")
_PATH_LIKE = re.compile(r"(/|\\|file:)")
# SYNTHETIC reference-flavour rows of the example headers (invented contig sets)
_SYN_FLAVOURS: dict[str, frozenset[tuple[str, int]]] = {
    "SYN_REF_FLAVOUR_1": frozenset({("chrSYN1", 1000000), ("chrSYN2", 800000), ("chrSYN3", 600000)}),
    "SYN_REF_FLAVOUR_2": frozenset({("SYN1", 1000000), ("SYN2", 800000), ("SYN3", 600000)}),
}


def _real_flavours() -> dict[str, frozenset[tuple[str, int]]]:
    out: dict[str, frozenset[tuple[str, int]]] = {}
    for build, table in CONTIG_TABLE.items():
        out[f"{build}_bare"] = frozenset((name, length) for name, (_, length) in table.items())
        out[f"{build}_chr"] = frozenset((f"chr{name}", length) for name, (_, length) in table.items())
    return out


FLAVOURS: dict[str, frozenset[tuple[str, int]]] = {**_SYN_FLAVOURS, **_real_flavours()}


class _M(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Pointer(_M):
    kind: Literal["VCF", "GVCF", "CRAM_OR_BAM", "FASTQ"]
    held_by: Literal["user", "lab", "repository", "unknown"]
    user_text: Optional[str] = None  # accepted and dropped (SB1 section 2: a link or path is never kept)


class PipelineDeclared(_M):
    platform: Optional[Literal["short_read", "long_read"]] = None
    caller_family: Optional[str] = None
    pointers: list[Pointer] = Field(default_factory=list)


class Stamp(_M):
    role: Literal["caller", "aligner", "merger"]
    tool: str
    version: str
    evidence: str


class PipelineFingerprint(_M):
    schema_: str = Field(default=SCHEMA, alias="schema")
    synthetic: Optional[bool] = None
    state: Literal["complete", "partial", "absent"]
    file_format: str
    platform: dict[str, str]
    reference_flavour: dict[str, Optional[str]]
    stamps: list[Stamp]
    caller_family: str
    calling_mode: Literal["single_sample", "joint_called", "merged_single_sample", "unknown"]
    n_sample_columns: int
    gvcf: dict[str, bool]
    ref_call_support: dict[str, Any]
    raw_data_pointers: list[dict[str, str]]
    discarded: dict[str, int]
    recommendations: list[dict[str, Any]] = Field(default_factory=list)
    consequences: dict[str, str]

    model_config = ConfigDict(frozen=True, extra="forbid", populate_by_name=True)


class HeaderClassifier:
    """Feed it every header line (as `parse_vcf(header_hook=...)` does); it keeps only classes, counts and closed stamps, never a line."""

    def __init__(self) -> None:
        self.stamps: list[Stamp] = []
        self.counts = {"path_like": 0, "sample_like": 0, "command_line": 0, "other_unlisted": 0}
        self.banded = False
        self.alt_non_ref = False
        self._file_format = "unknown"

    def feed(self, line: str) -> None:
        if not line.startswith("##"):
            return
        key, _, value = line[2:].partition("=")
        low = key.strip().lower()
        if low == "fileformat":
            self._file_format = value.strip()
            return
        if low.startswith("gvcfblock"):
            self.banded = True
            return
        if low == "alt" and "NON_REF" in value:
            self.alt_non_ref = True
            return
        if low in IGNORED_KEYS:
            return
        if low in ("sample", "pedigree"):
            self.counts["sample_like"] += 1
            return
        if "command" in low:
            self.counts["command_line"] += 1
            return
        if low == "source":
            match = _SOURCE.match(value.strip())
            tool = SOURCE_TOOLS.get(match.group("tool").lower()) if match else None
            if match and tool:
                self.stamps.append(Stamp(role="caller", tool=tool, version=_major_minor(match.group("version")), evidence="file_header"))
                return
        if low in SIGNATURES:
            role, tool = SIGNATURES[low]
            self.stamps.append(Stamp(role=role, tool=tool, version=_major_minor(value.strip()), evidence="file_header"))  # type: ignore[arg-type]
            return
        if _PATH_LIKE.search(value):
            self.counts["path_like"] += 1
            return
        self.counts["other_unlisted"] += 1

    @property
    def file_format(self) -> str:
        return self._file_format


def _major_minor(version: str) -> str:
    parts = version.split(".")
    return ".".join(parts[:2])


def flavour_of(contigs: dict[str, int], *, hmac_key: Optional[bytes]) -> tuple[str, Optional[str], str]:
    """`(value, contig_set_id, evidence)`: a table name, `unlisted` with a keyed id (None without a key), or `unknown` with no contig lines."""
    if not contigs:
        return "unknown", None, "none"
    pairs = frozenset(contigs.items())
    for name, row in FLAVOURS.items():
        if pairs == row:
            return name, None, "file_header"
    if hmac_key is None:
        return "unlisted", None, "file_header"
    digest = hmac_sha256_hex(sorted([name, length] for name, length in contigs.items()), hmac_key)
    return "unlisted", f"hmac12:{digest[:12]}", "file_header"


def read_support(parsed: ParsedVcf, th_min_calls: int) -> tuple[Optional[float], int]:
    """Share of homozygous-reference calls with DP above 0, and how many such calls there were (SB1 section 4, 2a)."""
    total = with_depth = 0
    for record in parsed.records:
        for call in record.calls:
            if call.gt and len(call.gt) == 2 and call.gt == (0, 0):
                total += 1
                with_depth += call.dp is not None and call.dp > 0
    if total < th_min_calls:
        return None, total
    return with_depth / total, total


def build_fingerprint(
    classifier: HeaderClassifier,
    parsed: ParsedVcf,
    declared: Optional[Declared],
    pipeline_declared: Optional[PipelineDeclared],
    *,
    hmac_key: Optional[bytes],
    read_support_min: float,
    read_support_min_calls: int,
) -> PipelineFingerprint:
    """The closed fingerprint (SB1 section 2). The state is `complete` with a caller and an aligner stamp and a listed flavour, `absent` with nothing
    found, else `partial`."""
    stamps = list(classifier.stamps)
    pdecl = pipeline_declared or PipelineDeclared()
    caller = next((s.tool for s in stamps if s.role == "caller"), None)
    if caller is None and (pdecl.caller_family or (declared and declared.caller_family)):
        caller = pdecl.caller_family or (declared.caller_family if declared else None)
    flavour, contig_id, flavour_evidence = flavour_of(parsed.contigs, hmac_key=hmac_key)
    n_samples = len(parsed.sample_map)
    has_merger = any(s.role == "merger" for s in stamps)
    mode = "merged_single_sample" if has_merger else "joint_called" if n_samples > 1 else "single_sample" if n_samples == 1 else "unknown"
    support, n_hom_ref = read_support(parsed, read_support_min_calls)
    roles = {s.role for s in stamps}
    if not stamps and flavour in ("unknown",):
        state = "absent"
    elif {"caller", "aligner"} <= roles and flavour not in ("unknown", "unlisted"):
        state = "complete"
    else:
        state = "partial"
    if support is None:
        denovo = "not_assessed"
    elif mode == "merged_single_sample" or support < read_support_min:
        denovo = "limited"
    else:
        denovo = "ok"
    caller_family = caller or "unknown"
    pointers = [{"kind": p.kind, "held_by": p.held_by, "handle": f"R{i}"} for i, p in enumerate(pdecl.pointers, start=1)]
    return PipelineFingerprint(
        synthetic=parsed.synthetic or None,
        state=state,
        file_format=classifier.file_format,
        platform={"value": pdecl.platform or "unknown", "evidence": "declared" if pdecl.platform else "none"},
        reference_flavour={"value": flavour, "evidence": flavour_evidence, "contig_set_id": contig_id},
        stamps=sorted(stamps, key=lambda s: (s.role, s.tool)),
        caller_family=caller_family,
        calling_mode=mode,
        n_sample_columns=n_samples,
        gvcf={"present": parsed.has_ref_blocks or classifier.alt_non_ref, "banded": classifier.banded},
        ref_call_support={
            "value": None if support is None else round(support, 4),
            "n_hom_ref": n_hom_ref,
            "basis": "not_computed" if support is None else "share_with_dp_gt_0",
        },
        raw_data_pointers=pointers,
        discarded={**classifier.counts, "sample_like": classifier.counts["sample_like"] + (1 if n_samples else 0)},
        consequences={"stratum_caller_family": caller_family, "denovo_permit": denovo},
    )
