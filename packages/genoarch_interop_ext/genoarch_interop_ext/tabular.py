"""Tab-separated summary tables (SF4 task 14, section 4.2 "CSV, TSV"): phenotypes, optional variant keys, optional genotype calls, a column dictionary.

Default output holds the phenotype table only: no variant and no genotype, as the spec says ("no genotypes by default"). Variant keys are level-2 content and
need a live attestation (the same rule as the MME serialiser); genotype calls need that and a second choice, `include_genotypes`. The column names are this
package's own (UNVERIFIED against the S01 task 4 table that the spec names, which was not read). Every file starts with `#` header lines (notice,
hash, versions);
cells that could be read as a spreadsheet formula get a leading apostrophe; tabs and line breaks inside a cell become spaces. Deterministic, no clock.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any, Optional

from genoarch_interop import lost_fields
from genoarch_schema import CaseSpec

from .common import RUO_NOTICE_EXT, digest, dump_json
from .settings import DEFAULT_SETTINGS, Settings

PROFILE = "tsv/out/1"
_FORMULA_START = ("=", "+", "-", "@", "\t", "\r")
COLUMNS = {
    "phenotypes.tsv": (("hpo_id", "text", "HPO term id"), ("status", "text", "present or excluded")),
    "variants.tsv": (("variant_key", "text", "chromosome-position-reference-alternate on the stated assembly"), ("assembly", "text", "GRCh37 or GRCh38")),
    "genotypes.tsv": (
        ("variant_key", "text", "key as in variants.tsv"),
        ("member", "text", "pseudonymous member id"),
        ("call", "text", "ref, het, hom, hemi or nocall"),
    ),
}


class TabularRefused(ValueError):
    """A table that is not built: `code` is stable and the message holds no input."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class TabularExport:
    """SF4's `ExportResult` for the `tsv` target; `files` maps a file name to its text."""

    artefact: dict[str, Any]
    sidecar: dict[str, Any]
    loss_manifest: list[dict[str, str]]
    ruo_notice: str
    content_sha256: str
    files: dict[str, str]

    def to_dict(self) -> dict[str, Any]:
        """The five SF4 parts as one JSON-like dict."""
        return {
            "artefact": self.artefact,
            "sidecar": self.sidecar,
            "loss_manifest": self.loss_manifest,
            "ruo_notice": self.ruo_notice,
            "content_sha256": self.content_sha256,
        }


def cell(value: Any) -> str:
    """One inert cell: text with tabs and line breaks turned into spaces and a leading apostrophe where a spreadsheet would read a formula."""
    text = str(value).replace("\t", " ").replace("\r", " ").replace("\n", " ")
    return "'" + text if text.startswith(_FORMULA_START) else text


def render_table(name: str, rows: Sequence[Sequence[Any]], header_lines: Sequence[str]) -> str:
    """A table: `#` header lines, the column row from `COLUMNS`, then the rows, tab-separated, ending with a newline."""
    columns = [c[0] for c in COLUMNS[name]]
    lines = [f"# {line}" for line in header_lines] + ["\t".join(columns)]
    lines += ["\t".join(cell(v) for v in row) for row in rows]
    return "\n".join(lines) + "\n"


def render_tables(
    case: CaseSpec,
    *,
    hpo_version: str,
    include_variants: bool = False,
    include_genotypes: bool = False,
    attestation: Any = None,
    on: Optional[date] = None,
    settings: Settings = DEFAULT_SETTINGS,
) -> TabularExport:
    """Tables for one case. Variant or genotype tables need `attestation` and `on`; genotypes also need `include_variants`. Raises `TabularRefused`."""
    if include_genotypes and not include_variants:
        raise TabularRefused("E_TSV_GENOTYPES_NEED_VARIANTS")
    if include_variants:
        from genoarch_routing.consent import attestation_is_live

        if on is None or not attestation_is_live(attestation, scope="level2_phenotype_variant", on=on):
            raise TabularRefused("E_TSV_ATTESTATION")
    settings.require("D-SF4-3")
    header = [RUO_NOTICE_EXT, f"spec_hash {case.spec_hash()}", f"hpo_resource_version {hpo_version}", f"profile {PROFILE}"]
    files = {"phenotypes.tsv": render_table("phenotypes.tsv", [(t.hpo_id, t.status) for t in case.phenotype_terms], header)}
    if include_variants:
        files["variants.tsv"] = render_table("variants.tsv", [(v.key, case.assembly or "") for v in case.variants], header)
    if include_genotypes:
        files["genotypes.tsv"] = render_table("genotypes.tsv", [(v.key, m, c) for v in case.variants for m, c in sorted(v.calls.items())], header)
    dictionary = {name: [{"name": n, "type": t, "description": d} for n, t, d in COLUMNS[name]] for name in sorted(files)}
    files["dictionary.json"] = dump_json(dictionary)
    left_out = [n for n in lost_fields(case) if not (include_variants and n in ("variants", "assembly")) and not (include_genotypes and n == "pedigree")]
    manifest = [{"field": n, "reason": "no_column"} for n in left_out]
    if include_variants and not include_genotypes and case.variants:
        manifest.append({"field": "genotype_calls", "reason": "default_no_genotypes"})
    manifest.sort(key=lambda m: (m["field"], m["reason"]))
    sidecar = {
        "profile": PROFILE,
        "ruo": True,
        "spec_hash": case.spec_hash(),
        "hpo_resource_version": hpo_version,
        "includes_variants": include_variants,
        "includes_genotypes": include_genotypes,
        "files": [{"name": n, "sha256": digest(files[n])} for n in sorted(files)],
    }
    body = {"artefact": {"files": files}, "sidecar": sidecar, "loss_manifest": manifest, "ruo_notice": RUO_NOTICE_EXT}
    return TabularExport({"files": dict(sorted(files.items()))}, sidecar, manifest, RUO_NOTICE_EXT, digest(body), files)


__all__ = ["COLUMNS", "PROFILE", "TabularExport", "TabularRefused", "cell", "render_table", "render_tables"]
