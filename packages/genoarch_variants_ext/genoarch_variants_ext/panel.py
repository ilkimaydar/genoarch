"""S02 task T-04 (flag LICENCE): the probe-panel builder, run on synthetic fixtures only.

S02 section 4.3 and section 5: the content test for the genome build needs, per build, a panel of sites where the builds disagree on the REF base (about
100,000 sites at 6 bytes, 600 kB per build, model-based), plus MANE exon slices for exomes (size UNVERIFIED), the hits a file of each assay gets on the panel,
the REF error rate eps0 measured on files of the true build, and the smallest hit count `n_min` from which the exact test is valid. The IMP22 package has
the test itself (`test_builds`, `n_min_table`) and a synthetic stand-in panel; this module builds a panel from site tables and reference slices.

What is not done here, and why: no real panel is built, because the real sources (1000 Genomes, GIAB; licence terms not read, decision D30) and the
gnomAD site list (terms conflict, decision D25: "gnomAD is not a panel source") are not read in this release. Every input must say SYNTHETIC; a source
on `settings.panel_source_denylist` is refused. Labels: `DEFAULT_ASSUMED:D30` for the source policy and `DEFAULT_ASSUMED:D25` for the denylist.

The rule that picks eps0 from a measurement is this package's own and UNVERIFIED (S02 says only that "real eps0 and hit counts per assay are measured"): the
exact one-sided upper bound at level `1 - EPS0_DELTA` of the observed mismatch rate on files of the true build, rounded up to the next value of the grid
of S02's table (0.005, 0.02, 0.05); beyond the grid the build test is not offered for that assay.
"""

from __future__ import annotations

import random
import statistics
from collections.abc import Callable, Mapping, Sequence
from typing import Any, Optional

from genoarch_variants import BuildPanel, ExonTable, QcThresholds, binom_cdf, n_min_table, test_builds
from genoarch_variants.build_check import PanelHit

from ._common import IngestError, require_marker, s02_build_label
from .assumptions import DEFAULTS, SYNTHETIC_NOTICE, Assumptions, label

PANEL_LABEL = label("D30")
DENYLIST_LABEL = label("D25")
EPS0_GRID = (0.005, 0.02, 0.05)  # the rows of the S02 section 5 table
EPS0_DELTA = 0.025  # one-sided level of the upper bound (this package's pick, UNVERIFIED)
BYTES_PER_SITE = 6  # S02 section 9: "100,000 sites at 6 bytes", model-based
VALID_FILE_ABSTENTION_MAX = {"WGS": 0.01, "WES": 0.05}  # S02 section 8 pass limits (the spec's own picks)
RULE_OF_THREE_TRIALS = 3000  # S02 section 8: 0 wrong builds in at least this many trials gives a 95% upper bound of 0.1%

SiteMap = dict[tuple[str, int], str]
Panel = dict[str, SiteMap]
Reference = Callable[[str, int], Optional[str]]


def check_source(source: str, settings: Assumptions = DEFAULTS) -> None:
    """Refuse a site source on the denylist (D25: gnomAD terms conflict, so it is not a panel source)."""
    if any(source.strip().lower() == banned.lower() for banned in settings.panel_source_denylist):
        raise IngestError("PANEL_SOURCE_REFUSED", "this source is not allowed to feed a probe panel")


def reference_from_slices(slices: Any) -> Reference:
    """A one-base reference lookup over `genoarch_variants.ReferenceSlices`; None where no slice holds the position."""

    def base(contig: str, pos: int) -> Optional[str]:
        try:
            return str(slices.fetch(contig, pos, pos))
        except KeyError:
            return None

    return base


def parse_sites(text: str) -> Panel:
    """A site table (`build contig pos ref_base`, SYNTHETIC header) in the shape of the IMP22 panel text; build names may be written `T2T_CHM13`."""
    require_marker(text)
    lines = [ln for ln in text.splitlines() if ln.strip() and not ln.startswith("SYNTHETIC") and not ln.startswith("#")]
    out: Panel = {}
    for build, sites in BuildPanel.from_text("# " + SYNTHETIC_NOTICE + "\n" + "\n".join(_spelled(ln) for ln in lines)).sites.items():
        out[build] = dict(sites)
    return out


def _spelled(line: str) -> str:
    cells = line.split("\t")
    if cells and cells[0] not in ("build", ""):
        try:
            cells[0] = s02_build_label(cells[0])
        except IngestError:
            pass  # BuildPanel.from_text keeps the unknown name; the build test never reads it
    return "\t".join(cells)


def discriminating_sites(common: Mapping[str, Mapping[tuple[str, int], str]], reference: Mapping[str, Reference]) -> Panel:
    """Per build, the common sites where the REF base of every other build with a known base there differs (S02 section 4.3: "where builds disagree")."""
    panel: Panel = {}
    for build, sites in common.items():
        others = [(name, ref) for name, ref in reference.items() if name != build]
        kept: SiteMap = {}
        for (contig, pos), base in sites.items():
            known = [ref(contig, pos) for _, ref in others]
            known = [b for b in known if b is not None]
            if known and all(b != base for b in known):
                kept[(contig, pos)] = base
        panel[build] = kept
    return panel


def mane_slice_sites(table: ExonTable, genes: Sequence[str], reference: Mapping[str, Reference], build: str) -> Panel:
    """Coding positions of the given genes (first transcript of the table, as `exons_of` returns it) where `build` differs from every other build with a known
    base. One build per exon table: the table is GRCh38 only under D169, so only that build gets exome slices."""
    own = reference[build]
    others = [ref for name, ref in reference.items() if name != build]
    sites: SiteMap = {}
    for gene in genes:
        for exon in table.exons_of(gene):
            for pos in range(exon.cds_start + 1, exon.cds_end + 1):
                base = own(exon.contig, pos)
                known = [b for b in (ref(exon.contig, pos) for ref in others) if b is not None]
                if base is not None and known and all(b != base for b in known):
                    sites[(exon.contig, pos)] = base
    return {build: sites} if sites else {}


def merge_panels(*panels: Mapping[str, Mapping[tuple[str, int], str]]) -> Panel:
    merged: Panel = {}
    for panel in panels:
        for build, sites in panel.items():
            merged.setdefault(build, {}).update(sites)
    return merged


def panel_text(panel: Mapping[str, Mapping[tuple[str, int], str]]) -> str:
    """The panel as IMP22's `BuildPanel.from_text` reads it: a comment line with the SYNTHETIC notice (its reader skips lines that start with `#`),
    the header and rows."""
    rows = [f"{b}\t{c}\t{p}\t{base}" for b in sorted(panel) for (c, p), base in sorted(panel[b].items())]
    return "# " + SYNTHETIC_NOTICE + "\nbuild\tcontig\tpos\tref_base\n" + "\n".join(rows) + ("\n" if rows else "")


def panel_size_bytes(panel: Mapping[str, Mapping[tuple[str, int], str]]) -> dict[str, int]:
    """Per-build size from the S02 model of 6 bytes a site (a model, not a measured file)."""
    return {build: BYTES_PER_SITE * len(sites) for build, sites in sorted(panel.items())}


def wrong_build_match_rate(panel: Mapping[str, Mapping[tuple[str, int], str]], reference: Mapping[str, Reference]) -> dict[str, dict[str, Optional[float]]]:
    """For each build and each other build, the share of the panel's sites where the other build has the same REF base (the quantity `p_cap` bounds)."""
    out: dict[str, dict[str, Optional[float]]] = {}
    for build, sites in sorted(panel.items()):
        row: dict[str, Optional[float]] = {}
        for other, ref in sorted(reference.items()):
            if other == build:
                continue
            known = [(ref(c, p), base) for (c, p), base in sites.items()]
            known = [(o, b) for o, b in known if o is not None]
            row[other] = round(sum(1 for o, b in known if o == b) / len(known), 6) if known else None
        out[build] = row
    return out


def eps0_upper_bound(n: int, x: int, delta: float = EPS0_DELTA) -> float:
    """Exact one-sided upper bound for a mismatch rate after `x` mismatches in `n` hits: the p where P(Bin(n, p) <= x) falls to `delta` (bisection)."""
    if n <= 0:
        raise IngestError("NO_HITS", "an error rate needs at least one hit")
    if x >= n:
        return 1.0
    lo, hi = 0.0, 1.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if mid <= 0.0 or binom_cdf(n, x, mid) > delta:
            lo = mid
        else:
            hi = mid
    return hi


def choose_eps0(n: int, x: int, grid: Sequence[float] = EPS0_GRID, delta: float = EPS0_DELTA) -> dict[str, Any]:
    """The grid value at or above the measured upper bound. `offered` is False when the bound lies above the whole grid (no build test for that assay)."""
    upper = eps0_upper_bound(n, x, delta)
    chosen = next((g for g in sorted(grid) if g >= upper), None)
    return {"eps0": chosen, "hits": n, "mismatches": x, "offered": chosen is not None, "upper_bound": round(upper, 6)}


def hits_per_assay(files_by_assay: Mapping[str, Sequence[Sequence[PanelHit]]], panel: Panel, th: Optional[QcThresholds] = None) -> dict[str, Any]:
    """Per assay: the hits each file gets on every build's panel (min, median, max), the `n_min` in force and the share of files below it."""
    th = th or QcThresholds()
    n_min = n_min_table(th.eps0, th.p_cap, th.alpha_build, th.beta_build)[0]
    out: dict[str, Any] = {}
    for assay, files in sorted(files_by_assay.items()):
        per_build: dict[str, list[int]] = {b: [] for b in sorted(panel)}
        for records in files:
            for build, evidence in test_builds(records, panel, th).evidence.items():
                if build in per_build:
                    per_build[build].append(evidence.hits)
        out[assay] = {
            "files": len(files),
            "hits": {b: {"max": max(v), "median": statistics.median(v), "min": min(v)} for b, v in per_build.items() if v},
            "n_min": n_min,
            "share_below_n_min": {b: round(sum(1 for h in v if h < n_min) / len(v), 6) for b, v in per_build.items() if v},
        }
    return out


def simulate_valid_files(
    panel: Panel, true_build: str, *, assay: str, n_files: int, hits_per_file: int, eps_true: float, seed: int, th: Optional[QcThresholds] = None
) -> dict[str, Any]:
    """The S02 section 8 self-check on synthetic files: files of the true build with REF errors at `eps_true`, header stripped, thinned to `hits_per_file`.

    Counts files where exactly the true build is supported (`determined`), where a wrong build is the one supported (`wrong`, must be 0) and where the test
    abstains (none or more than one supported). `within_limit` compares the abstention share with the assay's limit (1% WGS, 5% WES). Synthetic: it says
    nothing about real files.
    """
    th = th or QcThresholds()
    if assay not in VALID_FILE_ABSTENTION_MAX:
        raise IngestError("ASSAY_UNKNOWN", "the self-check knows the assays WGS and WES")
    sites = sorted(panel[true_build].items())
    if len(sites) < hits_per_file:
        raise IngestError("PANEL_TOO_SMALL", "the panel has fewer sites than the hits asked for")
    rng = random.Random(seed)
    determined = wrong = abstained = 0
    for _ in range(n_files):
        records = []
        for (contig, pos), base in rng.sample(sites, hits_per_file):
            ref = base if rng.random() >= eps_true else rng.choice([b for b in "ACGT" if b != base])
            records.append(PanelHit(contig, pos, ref))
        supported = test_builds(records, panel, th).supported
        if supported == (true_build,):
            determined += 1
        elif len(supported) == 1:
            wrong += 1
        else:
            abstained += 1
    share = abstained / n_files
    return {
        "abstained": abstained,
        "abstention_share": round(share, 6),
        "assay": assay,
        "determined": determined,
        "enough_trials_for_rule_of_three": n_files >= RULE_OF_THREE_TRIALS,
        "limit": VALID_FILE_ABSTENTION_MAX[assay],
        "synthetic": True,
        "within_limit": share <= VALID_FILE_ABSTENTION_MAX[assay] and wrong == 0,
        "wrong": wrong,
    }


def build_panel_report(
    common_text: str,
    reference: Mapping[str, Reference],
    *,
    source: str,
    settings: Assumptions = DEFAULTS,
    exons: Optional[ExonTable] = None,
    genes: Sequence[str] = (),
) -> dict[str, Any]:
    """Orchestrate: refuse a denied source, keep discriminating sites, add MANE slices, report sizes and wrong-build match rates. The panel text is
    in `text`."""
    check_source(source, settings)
    panel = discriminating_sites(parse_sites(common_text), reference)
    if exons is not None and genes:
        panel = merge_panels(panel, mane_slice_sites(exons, genes, reference, "GRCh38"))
    return {
        "default_labels": [PANEL_LABEL, DENYLIST_LABEL],
        "panel": panel,
        "size_bytes": panel_size_bytes(panel),
        "sites": {b: len(s) for b, s in sorted(panel.items())},
        "synthetic": True,
        "text": panel_text(panel),
        "wrong_build_match_rate": wrong_build_match_rate(panel, reference),
    }


__all__ = [
    "BYTES_PER_SITE",
    "DENYLIST_LABEL",
    "EPS0_GRID",
    "PANEL_LABEL",
    "RULE_OF_THREE_TRIALS",
    "VALID_FILE_ABSTENTION_MAX",
    "build_panel_report",
    "check_source",
    "choose_eps0",
    "discriminating_sites",
    "eps0_upper_bound",
    "hits_per_assay",
    "mane_slice_sites",
    "merge_panels",
    "panel_size_bytes",
    "panel_text",
    "parse_sites",
    "reference_from_slices",
    "simulate_valid_files",
    "wrong_build_match_rate",
]
