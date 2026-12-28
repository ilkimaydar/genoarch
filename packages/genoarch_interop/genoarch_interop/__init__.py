"""genoarch_interop: the interchange layer of SF4's R1 slice (IMP16), built on top of IMP01's `genoarch_schema` without editing it.

* `variant_key`, `contigs`: `chrom-pos-ref-alt` keys from the many ways a variant is written, or a coded refusal; shared test vectors for a browser port.
* `hgvs_gate`: the HGVS policy as a gate (versioned accession and build, offline, no service); `c.` strings are returned unresolved, never converted.
* `abstention`: converter between the five abstention shapes of the stage specs, a status converter, and the cascade check.
* `phenopacket_in`, `phenopacket_out`: Phenopacket v2 importer (strict and report modes) and level-1 exporter with sidecar and loss manifest.
* `vcf`, `ped`, `assemble`: VCF, gVCF and PED intake on text, with a header allow-list, renamed samples, a build check and no genotypes by default.

Nothing here reads the network, the clock or the file system (the callers pass text), and every refusal is a code with a fixed message that holds no input.
"""
from ._version import __version__
from .abstention import (
    CODE_REASONS,
    FINDING,
    NO_ABSTENTION_STAGES,
    SHAPES,
    STAGE_SHAPE,
    ConversionError,
    check_cascade,
    detect_shape,
    entries_hash,
    export_stage_entries,
    normalise_status,
    positivity,
)
from .abstention import from_abstention as convert_from_abstention
from .abstention import to_abstention as convert_to_abstention
from .assemble import ASSEMBLE_CODES, AttachResult, attach_genotypes, link_members
from .contigs import build_from_lengths, build_status, contig_accession, contig_length, normalise_build, normalise_contig
from .hgvs_gate import A10_HGVS_G_PATTERN, HGVS_CODES, UNRESOLVED_CODES, HgvsGate, gate_hgvs
from .ped import PED_CODES, PedRead, read_ped
from .pedigree import MAX_PEDIGREE, PedigreeError, Person, build_pedigree
from .phenopacket_in import IMPORT_CODES, PROFILE_IN, InteropImport, import_phenopacket
from .phenopacket_out import PROFILE_OUT, RUO_NOTICE, ExportRefused, ExportResult, export_id, export_level1, lost_fields
from .variant_key import (
    KEY_CODES,
    KEY_PATTERN,
    KeyResult,
    MmeCoordinates,
    format_key,
    is_canonical_key,
    mme_coordinates,
    normalise_key_text,
    normalise_variant,
    parse_key,
    split_multiallelic,
    to_one_based,
    to_zero_based,
    unique_keys,
)
from .vcf import VCF_CODES, VcfRead, read_vcf

__all__ = [
    "A10_HGVS_G_PATTERN", "ASSEMBLE_CODES", "CODE_REASONS", "FINDING", "HGVS_CODES", "IMPORT_CODES", "KEY_CODES", "KEY_PATTERN", "MAX_PEDIGREE",
    "NO_ABSTENTION_STAGES", "PED_CODES", "PROFILE_IN", "PROFILE_OUT", "RUO_NOTICE", "SHAPES", "STAGE_SHAPE", "UNRESOLVED_CODES", "VCF_CODES",
    "AttachResult", "ConversionError", "ExportRefused", "ExportResult", "HgvsGate", "InteropImport", "KeyResult", "MmeCoordinates", "PedRead",
    "PedigreeError", "Person", "VcfRead",
    "__version__", "attach_genotypes", "build_from_lengths", "build_pedigree", "build_status", "check_cascade", "contig_accession", "contig_length",
    "convert_from_abstention", "convert_to_abstention", "detect_shape", "entries_hash", "export_id", "export_level1", "export_stage_entries",
    "format_key", "gate_hgvs", "import_phenopacket", "is_canonical_key", "link_members", "lost_fields", "mme_coordinates", "normalise_build",
    "normalise_contig", "normalise_key_text", "normalise_status", "normalise_variant", "parse_key", "positivity", "read_ped", "read_vcf",
    "split_multiallelic", "to_one_based", "to_zero_based", "unique_keys",
]
