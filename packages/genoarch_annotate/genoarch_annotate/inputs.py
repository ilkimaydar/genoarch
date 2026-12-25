"""The S03 input (S03 section 2) and the local model of Step 2's output: `S02Variant` and `S02Genotype` (INTEGRATION SHIM).

Step 2 is built in parallel as `genoarch_variants` (task IMP22) and cannot be imported here, so this module holds the minimum this package reads:
`variants: [{id, gt: {sample: {gt, dp, gq, ad}}}]` from S03 section 2, plus the optional `heteroplasmy` of a chrM call (S03 section 4.5 says "heteroplasmy
field" and names no key: the key name is UNVERIFIED) and an optional `sex_check` map standing in for Step 2's sex check (S03 section 4.5; the S02 shape is
UNVERIFIED). When `genoarch_variants` exists, replace this module with an import and keep `S03Input.from_dict` as the entry point.

Validation errors are `S03InputError` with a code and a path, never the rejected value.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, Mapping, Optional, Sequence, Tuple

from genoarch_interop import is_canonical_key

from .freq import ALPHA

BUILDS_SUPPORTED: Tuple[str, ...] = ("GRCh38", "GRCh37")  # S03 section 5: BUILD_UNSUPPORTED otherwise
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_ID_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,63}$")
_CHROMS = frozenset([str(n) for n in range(1, 23)] + ["X", "Y", "MT"])


class S03InputError(ValueError):
    """The input breaks a rule. `code` names the rule, `path` the field; the rejected value is never echoed."""

    def __init__(self, code: str, path: str) -> None:
        super().__init__("%s at %s" % (code, path))
        self.code = code
        self.path = path


@dataclass(frozen=True)
class S02Genotype:
    """One sample's call at one variant (S03 section 2: gt, dp, gq, ad as [ref, alt])."""

    gt: str
    dp: Optional[int] = None
    gq: Optional[int] = None
    ad: Optional[Tuple[int, int]] = None
    heteroplasmy: Optional[float] = None  # UNVERIFIED key name


@dataclass(frozen=True)
class S02Variant:
    """One normalised, biallelic variant with its genotypes (Step 2 output as S03 reads it)."""

    id: str
    genotypes: Mapping[str, S02Genotype]

    @property
    def chrom(self) -> str:
        return self.id.split("-", 1)[0]


@dataclass(frozen=True)
class Params:
    """S03 section 2 `params` plus the allele-balance range of section 4.5 (engineering defaults, UNVERIFIED) and one optional pedigree threshold."""

    alpha: float = ALPHA
    min_dp: int = 10
    min_gq: int = 20
    ab_min: float = 0.25
    ab_max: float = 0.75
    max_mendelian_error_fraction: Optional[float] = None  # the spec gives no threshold: None means the check is off


@dataclass(frozen=True)
class Ancestry:
    source: str  # "self" | "inferred" | "unknown" (S03 section 2)
    weights: Mapping[str, float] = field(default_factory=dict)


@dataclass(frozen=True)
class S03Input:
    case_id: str
    proband_id: str
    build: str
    variants: Tuple[S02Variant, ...]
    as_of: Optional[str] = None
    pedigree: Any = None  # PED rows, PED text or a Phenopacket Family; parsed by `pedigree.parse_pedigree`
    ancestry: Optional[Ancestry] = None
    priors: Tuple[Mapping[str, Any], ...] = ()
    params: Params = Params()
    calibration: Mapping[str, int] = field(default_factory=dict)  # stratum -> number of calibration cases (extension, see README)
    sex_check: Mapping[str, str] = field(default_factory=dict)  # sample -> "male" | "female" | "unknown" (Step 2 shim)

    @staticmethod
    def from_dict(raw: Mapping[str, Any]) -> "S03Input":
        """Validate a plain dictionary (the shape of S03_examples/synthetic_trio_input.json) and build the input. Unknown top-level keys are ignored."""
        if not isinstance(raw, Mapping):
            raise S03InputError("IN_NOT_OBJECT", "$")
        case_id = _ident(raw.get("case_id"), "case_id")
        proband_id = _ident(raw.get("proband_id"), "proband_id")
        build = raw.get("build")
        if not isinstance(build, str) or not build:
            raise S03InputError("IN_BAD_BUILD", "build")
        as_of = raw.get("as_of")
        if as_of is not None and (not isinstance(as_of, str) or not DATE_PATTERN.match(as_of)):
            raise S03InputError("IN_BAD_DATE", "as_of")
        variants = _variants(raw.get("variants"))
        ancestry = _ancestry(raw.get("ancestry"))
        priors = _priors(raw.get("priors"))
        params = _params(raw.get("params"))
        calibration = raw.get("calibration") or {}
        if not isinstance(calibration, Mapping) or any(isinstance(n, bool) or not isinstance(n, int) or n < 0 for n in calibration.values()):
            raise S03InputError("IN_BAD_CALIBRATION", "calibration")
        sex_check = raw.get("sex_check") or {}
        if not isinstance(sex_check, Mapping) or any(value not in ("male", "female", "unknown") for value in sex_check.values()):
            raise S03InputError("IN_BAD_SEX_CHECK", "sex_check")
        return S03Input(case_id, proband_id, build, variants, as_of, raw.get("pedigree"), ancestry, priors, params, dict(calibration), dict(sex_check))


def _ident(value: Any, path: str) -> str:
    if not isinstance(value, str) or not _ID_PATTERN.match(value):
        raise S03InputError("IN_BAD_ID", path)
    return value


def _int_or_none(value: Any, path: str) -> Optional[int]:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise S03InputError("IN_BAD_NUMBER", path)
    return value


def _genotype(raw: Any, path: str) -> S02Genotype:
    if not isinstance(raw, Mapping) or not isinstance(raw.get("gt"), str):
        raise S03InputError("IN_BAD_GENOTYPE", path)
    ad = raw.get("ad")
    ad_pair: Optional[Tuple[int, int]] = None
    if ad is not None:
        if not isinstance(ad, Sequence) or isinstance(ad, str) or len(ad) != 2:
            raise S03InputError("IN_BAD_AD", path + ".ad")
        ad_pair = (_int_or_none(ad[0], path + ".ad") or 0, _int_or_none(ad[1], path + ".ad") or 0)
    het = raw.get("heteroplasmy")
    if het is not None and (isinstance(het, bool) or not isinstance(het, (int, float)) or not 0.0 <= het <= 1.0):
        raise S03InputError("IN_BAD_HETEROPLASMY", path + ".heteroplasmy")
    return S02Genotype(raw["gt"], _int_or_none(raw.get("dp"), path + ".dp"), _int_or_none(raw.get("gq"), path + ".gq"), ad_pair, het)


def _variants(raw: Any) -> Tuple[S02Variant, ...]:
    if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)):
        raise S03InputError("IN_BAD_VARIANTS", "variants")
    seen = set()
    out = []
    for index, item in enumerate(raw):
        path = "variants[%d]" % index
        if not isinstance(item, Mapping) or not isinstance(item.get("id"), str):
            raise S03InputError("IN_BAD_VARIANT", path)
        vid = item["id"]
        if vid in seen:
            raise S03InputError("IN_DUPLICATE_VARIANT", path + ".id")
        seen.add(vid)
        gts = item.get("gt")
        if not isinstance(gts, Mapping) or not gts:
            raise S03InputError("IN_BAD_GENOTYPES", path + ".gt")
        out.append(S02Variant(vid, {sample: _genotype(call, path + ".gt") for sample, call in sorted(gts.items())}))
    return tuple(out)


def _ancestry(raw: Any) -> Optional[Ancestry]:
    if raw is None:
        return None
    if not isinstance(raw, Mapping) or raw.get("source") not in ("self", "inferred", "unknown"):
        raise S03InputError("IN_BAD_ANCESTRY", "ancestry")
    weights = raw.get("weights") or {}
    if not isinstance(weights, Mapping) or any(isinstance(w, bool) or not isinstance(w, (int, float)) or not 0.0 <= w <= 1.0 for w in weights.values()):
        raise S03InputError("IN_BAD_ANCESTRY", "ancestry.weights")
    return Ancestry(raw["source"], {str(name): float(w) for name, w in weights.items()})


def _priors(raw: Any) -> Tuple[Mapping[str, Any], ...]:
    if raw is None:
        return ()
    if (
        not isinstance(raw, Sequence)
        or isinstance(raw, (str, bytes))
        or any(not isinstance(item, Mapping) or not isinstance(item.get("gene"), str) for item in raw)
    ):
        raise S03InputError("IN_BAD_PRIORS", "priors")
    return tuple(dict(item) for item in raw)


def _params(raw: Any) -> Params:
    if raw is None:
        return Params()
    if not isinstance(raw, Mapping):
        raise S03InputError("IN_BAD_PARAMS", "params")
    base = Params()
    values: Dict[str, Any] = {}
    for name in ("alpha", "min_dp", "min_gq", "ab_min", "ab_max", "max_mendelian_error_fraction"):
        value = raw.get(name, getattr(base, name))
        if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float))):
            raise S03InputError("IN_BAD_PARAMS", "params." + name)
        values[name] = value
    if not 0.0 < values["alpha"] < 1.0 or values["min_dp"] < 0 or values["min_gq"] < 0 or not 0.0 <= values["ab_min"] < values["ab_max"] <= 1.0:
        raise S03InputError("IN_BAD_PARAMS", "params")
    return Params(
        float(values["alpha"]),
        int(values["min_dp"]),
        int(values["min_gq"]),
        float(values["ab_min"]),
        float(values["ab_max"]),
        values["max_mendelian_error_fraction"],
    )


def in_domain(variant_id: str) -> bool:
    """True for a normalised biallelic SNV or indel on a primary chromosome (the key shape of genoarch_interop). Anything else is `out_of_domain`
    (S03 section 7)."""
    return is_canonical_key(variant_id) and variant_id.split("-", 1)[0] in _CHROMS
