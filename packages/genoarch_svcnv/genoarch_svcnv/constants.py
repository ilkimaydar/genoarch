"""Names, codes, thresholds, fixed texts and the rubric tables, each with the place it comes from.

Source tags: `S20 §n` is a section of `plan/stages/S20 - Structural variant and copy-number analysis.md`; `S20 ref` is `S20_examples/s20_reference.py`
(the spec's own reference script); `S20 ex` is `S20_examples/S20_worked_example.synthetic.json`; `PICK` is a choice of this package where the spec is
silent (UNVERIFIED as a decision); `UNVERIFIED` is a value or wording that was not checked against a primary source. Nothing here was checked against
Riggs 2020 itself: the tables are the spec's transcription, and the 2021 correction was not read (S20 ref, docstring).
"""

from __future__ import annotations

STAGE = "S20"
STAGE_NAMES = ("sv_ingest", "sv_annotate", "cnv_score", "sv_rank", "repeat_assess")  # S20 §2 (names are the spec author's pick)
LABEL = "research triage"
RUO_NOTICE = (
    "Research use only. Research triage output from supplied calls: not a diagnosis, not clinical advice, and not a clinical classification. "
    "Every class shown is the published rubric class for the supplied call, with its points; no validated probability exists for CNV points."
)
RUBRIC_SENTENCE = "This is the published rubric class. No validated probability exists for CNV points, so none is shown."  # S20 §5

RULESET = "clingen_cnv2020"  # S20 §2 params
TABLE_VERSION = "Riggs 2020 tables, not reconciled with the 2021 correction"  # S20 ex, resources[1].version
OVERLAP_MIN = 0.8  # S20 §2 params.overlap_min; §4.2 (ClassifyCNV default)
COMMON_AF = 0.01  # S20 §4.2 (AnnotSV -benignAF)
MIN_SV_LEN = 50  # S20 §2 (AnnotSV -SVminSize default, GIAB floor)

BUILDS = ("GRCh38", "GRCh37")  # S20 §2; CHM13 abstains (no dosage track)
FILE_KINDS = ("sv_vcf", "cnv_bed", "cnv_vcf", "eh_json", "eh_vcf", "strling", "annotsv_tsv", "svanna_out")  # S20 §2 S20Input.files[].kind
BUILT_FILE_KINDS = ("sv_vcf", "cnv_vcf", "cnv_bed")  # the kinds this package parses; the others are reported as not built (README, backlog S20-12, S20-13)
SV_TYPES = ("DEL", "DUP", "INV", "INS", "BND", "CNV")  # PICK: the VCF symbolic types S20 §2 can meet; CNV needs a copy number to become a loss or a gain
LOSS_TYPES = ("DEL",)
GAIN_TYPES = ("DUP",)
SEX_VALUES = ("M", "F")
SEXCHROMS = ("X", "Y")

# Size bins and class bins. Only the 50 bp floor is from S20 §2; the other edges are a PICK (UNVERIFIED). No decision in this package depends on a bin.
SIZE_BIN_EDGES = (MIN_SV_LEN, 1_000, 10_000, 100_000, 1_000_000)

# --- the rubric tables (S20 ref, in integer hundredths) --------------------------------------------------------------------------------------------
LOSS_S2 = {
    "2A": 100,
    "2B": 0,
    "2C-1": 90,
    "2C-2": 0,
    "2D-1": 0,
    "2D-2": 90,
    "2D-3": 30,
    "2D-4": 90,
    "2E-PVS1": 90,
    "2E-STRONG": 45,
    "2E-MODERATE": 30,
    "2E-SUPPORTING": 15,
    "2E-NA": 0,
    "2F": -100,
    "2G": 0,
    "2H": 15,
}
GAIN_S2 = {
    "2A": 100,
    "2B": 0,
    "2C": -100,
    "2D": -100,
    "2E": 0,
    "2F": -100,
    "2G": 0,
    "2H": 0,
    "2I-PVS1": 90,
    "2I-STRONG": 45,
    "2I-NA": 0,
    "2J": 0,
    "2K": 45,
    "2L": 0,
}
BENIGN_CODES = {"loss": frozenset({"2F", "2G"}), "gain": frozenset({"2C", "2D", "2E", "2F", "2G"})}  # S20 ref: established-benign overlap codes
# user-entered evidence: allowed range per code in hundredths (S20 ref RANGE; "from the tables' range and max columns")
USER_RANGE = {
    "4A-4C": (0, 90),
    "4D": (-30, 0),
    "4E": (0, 30),
    "4F-4H": (0, 45),
    "4I": (-90, 0),
    "4J": (-90, 0),
    "4K": (-30, 0),
    "4L": (0, 45),
    "4M": (0, 45),
    "4N": (-90, 0),
    "5A": (0, 45),
    "5B": (-45, 0),
    "5C": (-30, 0),
    "5D": (0, 45),
    "5E": (-45, 0),
    "5F": (0, 0),
    "5G": (0, 15),
    "5H": (0, 30),
}
SECTION1_NO_CODING = -60  # S20 ref score(): Section 1 gives -0.60 when the interval holds no protein-coding gene
SECTION3_THRESHOLDS = {"loss": (25, 35), "gain": (35, 50)}  # S20 §4.3: loss 0.45 from 25 genes and 0.90 from 35; gain from 35 and 50
SECTION3_POINTS = (45, 90)
COMMON_4O = -100  # S20 ref score(): 4O is -1.00 for common population variation
TIER_ORDER = ("B", "LB", "VUS", "LP", "P")  # S20 §4.3 / ref tier(): P >= 99, LP 90..98, VUS -89..89, LB -98..-90, B <= -99
TIER_CUTS = ((99, "P"), (90, "LP"), (-89, "VUS"), (-98, "LB"))

# --- codes (S20 §5) -----------------------------------------------------------------------------------------------------------------------------
TIER_UNSTABLE = "TIER_UNSTABLE"
COMPLEX_REARRANGEMENT = "COMPLEX_REARRANGEMENT"
SEX_UNRESOLVED = "SEX_UNRESOLVED"
LICENCE_DENIED = "LICENCE_DENIED"
BUILD_UNDETERMINED = "BUILD_UNDETERMINED"  # S02 §7 ("S02's BUILD_UNDETERMINED also applies", S20 §5); its A10 reason is a PICK
ASOF_UNSATISFIABLE = "ASOF_UNSATISFIABLE"  # S13's code (genoarch_interop.CODE_REASONS); S20 §6 only says the resolver refuses: reuse, UNVERIFIED
NO_CALLS = "NO_CALLS"  # PICK (VER11-013): S20 §5 names no code for a file set that yields no call; A10 §2.3 lists the reason no_evidence_found
# code -> (A10 reason, source). The first four are S20 §5's table; the others are PICKs that reuse an existing reason.
CODE_REASONS = {
    TIER_UNSTABLE: ("below_threshold", "S20 §5"),
    COMPLEX_REARRANGEMENT: ("input_out_of_domain", "S20 §5"),
    SEX_UNRESOLVED: ("input_out_of_domain", "S20 §5"),
    LICENCE_DENIED: ("licence_forbids", "S20 §5"),
    BUILD_UNDETERMINED: ("input_out_of_domain", "PICK (S02 §7 states no A10 reason)"),
    ASOF_UNSATISFIABLE: ("input_out_of_domain", "genoarch_interop CODE_REASONS (S13 §6); S20 §6 names no code"),
    NO_CALLS: ("no_evidence_found", "PICK (VER11-013; A10 §2.3 reason list, UNVERIFIED as a decision)"),
}
MESSAGES = {  # S20 §5 (verbatim wording, placeholders in braces) and S02 §7 for BUILD_UNDETERMINED
    TIER_UNSTABLE: "The class changes within this call's breakpoint uncertainty ({tiers}), so no single class was issued. Points range from {lo} to {hi}.",
    COMPLEX_REARRANGEMENT: (
        "This is a balanced or complex rearrangement. The 2020 CNV standard scores copy-number loss and gain only, "
        "so no class was issued; gene overlap is listed."
    ),
    SEX_UNRESOLVED: "Copy state on chrX or chrY needs the sample's sex, which was not resolved, so no class was issued.",
    LICENCE_DENIED: "{resource} was not used: {reason}.",
    BUILD_UNDETERMINED: "The genome build of this file could not be established: {reason}. No variants were passed to the next step.",
    ASOF_UNSATISFIABLE: "No dosage snapshot dated on or before {as_of} exists, so no class was issued for this date.",
    NO_CALLS: (
        "No structural-variant or copy-number call reached scoring, so no event was assessed. This is not evidence that the sample has no structural variant: "
        "the file may be empty, filtered, or of a kind this step does not read."
    ),
}
# resolves_with actions are lower-case tokens (genoarch_schema.ResolveWith); the closed list was not read (UNVERIFIED), the tokens are PICKs.
RESOLVES = {
    TIER_UNSTABLE: ({"action": "junction_resolving_assay", "text": "junction-resolving assay or a caller with a tighter CIPOS"},),  # S20 §5 table
    COMPLEX_REARRANGEMENT: ({"action": "long_read_or_optical_mapping", "text": "long-read or optical mapping"},),  # S20 §5 table
    SEX_UNRESOLVED: ({"action": "declared_sex_or_karyotype", "text": "declared sex or karyotype"},),  # S20 §5 table
    LICENCE_DENIED: ({"action": "licence_decision", "text": "a licence decision"},),  # S20 §5 table
    BUILD_UNDETERMINED: ({"action": "declare_build", "text": "declare the build (tier capped at B)"},),  # S02 §7 table
    ASOF_UNSATISFIABLE: ({"action": "choose_later_asof", "text": "choose a later as-of date"},),  # token appears in genoarch_schema KNOWN_RESOLVE_ACTIONS
    # NO_CALLS: both the token and the sentence are PICKs (VER11-013)
    NO_CALLS: ({"action": "supply_calls", "text": "supply a call file with at least one structural-variant or copy-number record that passes the filters"},),
}

# --- licence policy (S20 §3), used by the gate in licence.py -------------------------------------------------------------------------------------
# id -> (class, where it may run as read, owner decision that would change it, usable without a recorded decision)
RESOURCE_POLICY = {
    "clingen_dosage": ("D", "browser, pinned snapshot; terms not read by a human (CC0 only second-hand)", "D-S20-1", False),
    "gnomad_sv": ("C", "ODbL share-alike (O3); SV terms UNVERIFIED", "D-S20-1", False),
    "strchive": ("B", "data CC BY 4.0 (README as read)", None, True),
    "mane_genes": ("UNVERIFIED", "MANE terms and build path UNVERIFIED", None, False),
    "decipher": ("D", "bulk needs a signed agreement (L02A-12, BLOCKER)", "D-S20-5", False),
    "dgv": ("UNVERIFIED", "DGV terms UNVERIFIED", None, False),
    "annotsv": ("GPL-3.0", "user's machine or a separate E3 worker; never in the browser", "D-S20-2", False),
    "svanna": ("non-commercial", "JAX non-commercial licence; hg38 only", "D-S20-3", False),
    "classifycnv": ("research-only", "developer CI oracle on public or synthetic inputs; never bundled", "D-S20-1", False),
    "expansionhunter": ("Apache-2.0 at v5.0.0; PolyForm Strict on main", "import output files; a v5.0.0 worker needs counsel", "D-S20-4", False),
}
SYNTHETIC_RESOURCE_PREFIX = "synthetic"  # a resource whose id starts with this is a SYNTHETIC replay fixture and passes the gate

# --- failure modes (S20 §7) as codes carried in qc.checks and event flags -----------------------------------------------------------------------
DROP_CODES = {
    "CONTIG_UNKNOWN": "contig is not one of 1 to 22, X, Y, MT",
    "POS_INVALID": "POS is not a positive integer",
    "FIELD_COUNT": "fewer than eight tab-separated fields",
    "FILTER_NOT_PASS": "FILTER is not PASS (pass_only is on)",
    "ALT_UNSUPPORTED": "ALT is empty, a gVCF block or a multi-allelic list",
    "NOT_SV": "a small variant: no symbolic ALT, no breakend and a length difference under 50 bp",
    "SVTYPE_UNSUPPORTED": "SVTYPE is missing or not one of the supported types",
    "END_MISSING": "END is missing and cannot be derived",
    "END_BEFORE_POS": "END is before POS",
    "SVLEN_MISMATCH": "SVLEN disagrees with END minus POS",
    "CI_INVALID": "CIPOS or CIEND is not two integers with the first not above the second",
    "IMPRECISE_NO_CIPOS": "an IMPRECISE record with a precise ALT has no CIPOS",
    "MATE_UNPAIRED": "a breakend has no mate record in the file",
    "RECORD_TOO_LONG": "a line is longer than the cap",
    "DUPLICATE_CALL": "the same caller lists the same call twice",
    "CNV_FIELDS": "a CNV table row has too few columns or a non-integer coordinate",
    "CNV_TYPE_UNSUPPORTED": "a CNV table row has no DEL or DUP type and no copy number",
}
MAX_LINE_BYTES = 100_000  # PICK: S20 §7 asks for size caps without a figure (UNVERIFIED)
MAX_RECORDS = 200_000  # PICK, same
