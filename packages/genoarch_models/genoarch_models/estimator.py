"""Cost and quota estimator: compute class and cost bands per run, each number carrying the file and row it was read from.

The table (`data/compute_costs.json`) holds what HF01's mapping document (statements 4 to 12 and 22), A6 (sections 1, 3 and 4) and ENG01 (line 117)
say about prices, ZeroGPU quotas, spend caps and Hub rate limits, plus the routing row of twelve platform steps from HF01's register snapshot.

Rules this module keeps:

* a number that no file gives is `None` and stays `None`: it is never filled in, rounded to a guess or averaged (`a10g-large` alone has no price; the
  run time of a step is never assumed);
* where sources disagree (Jobs billed per minute in HF01 statement 11 against per second in A6 and L02B-058), the result is a band: the low end bills the
  exact seconds, the high end bills whole minutes with a one-minute minimum (ENG01 line 117);
* money is `Decimal` rounded half up to six places, so the same input always gives the same bytes;
* nothing here prices, buys or runs anything. The spend caps are the ENG01 ASSUMPTION defaults, not a setting.
"""
from __future__ import annotations

import json
import math
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Tuple

from pydantic import Field, ValidationError, model_validator

from ._base import IsoDate, ShortText, StrictModel, Text
from .errors import EstimateError, RegistryError
from .hygiene import scan_text
from .registry import EvidenceRef

COSTS_FILE = Path(__file__).resolve().parent / "data" / "compute_costs.json"
_SIX = Decimal("0.000001")
TIERS = ("browser_only", "thin_api", "cpu_worker", "gpu_job", "scheduled_batch")


def _money(value: Decimal) -> Decimal:
    return value.quantize(_SIX, rounding=ROUND_HALF_UP)


class Flavor(StrictModel):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]{1,31}$")
    name: ShortText
    family: Literal["cpu", "gpu"]
    hourly_usd: Optional[Decimal] = Field(default=None, ge=0)
    source: EvidenceRef
    note: Optional[Text] = None
    accelerators: Optional[ShortText] = None


class StepRoute(StrictModel):
    step: str = Field(pattern=r"^[0-9]{1,2}[a-z]?$")
    name: ShortText
    default_tier: str
    allowed_tiers: Tuple[str, ...] = Field(min_length=1)
    placement_status: ShortText
    basis: Text
    note: Optional[Text] = None
    flags: Tuple[Text, ...] = ()
    source: EvidenceRef

    @model_validator(mode="after")
    def _tiers_known(self) -> "StepRoute":
        if self.default_tier not in TIERS or any(tier not in TIERS for tier in self.allowed_tiers):
            raise ValueError("a tier name is not one of the HF01 tiers")
        if self.default_tier not in self.allowed_tiers:
            raise ValueError("the default tier must be among the allowed tiers")
        return self


class TierProduct(StrictModel):
    tier: str
    product: Text
    flavors: Tuple[str, ...] = ()
    source: EvidenceRef


class ZeroGpuSize(StrictModel):
    size: Literal["large", "xlarge"]
    gpu: ShortText
    memory_gb: int
    quota_multiplier: int
    source: EvidenceRef


class ZeroGpuAccountQuota(StrictModel):
    account: Literal["unauthenticated", "free", "pro", "team_member", "enterprise_member"]
    minutes: int
    extensible: bool = False
    source: EvidenceRef


class ZeroGpuExtension(StrictModel):
    usd_per_10_minutes: Decimal
    applies_to: Tuple[str, ...]
    source: EvidenceRef


class SourcedInt(StrictModel):
    value: int
    source: EvidenceRef


class SourcedText(StrictModel):
    text: Text
    source: EvidenceRef


class ZeroGpu(StrictModel):
    sizes: Tuple[ZeroGpuSize, ...]
    default_function_seconds: SourcedInt
    daily_quota_minutes: Tuple[ZeroGpuAccountQuota, ...]
    extension: ZeroGpuExtension
    charged_to: SourcedText
    multiplier_reading: Text


class BillingClaim(StrictModel):
    claim: Text
    source: Optional[EvidenceRef] = None
    sources: Tuple[EvidenceRef, ...] = ()


class WorkedExample(StrictModel):
    claim: Text
    source: EvidenceRef
    flavor: str
    minutes: int
    approx_usd: Decimal


class Billing(StrictModel):
    per_minute: BillingClaim
    per_second: BillingClaim
    minimum: BillingClaim
    conflict: Text
    worked_example: WorkedExample


class EndpointCpu(StrictModel):
    low_usd_per_hour: Decimal
    high_usd_per_hour: Decimal
    source: EvidenceRef
    note: Text


class EndpointGpu(StrictModel):
    id: str
    usd_per_hour: Decimal


class InferenceEndpoints(StrictModel):
    cpu_intel_spr: EndpointCpu
    gpu_usd_per_hour: Tuple[EndpointGpu, ...]
    gpu_source: EvidenceRef


class InferenceProviders(StrictModel):
    pro_monthly_credit_usd: Decimal
    source: EvidenceRef


class SpendCaps(StrictModel):
    status: Literal["ASSUMPTION"]
    per_job_usd: Decimal
    per_day_usd: Decimal
    per_month_usd: Decimal
    source: EvidenceRef


class RateLimit(StrictModel):
    tier: str
    api: int
    resolver: int
    page: int
    note: Optional[ShortText] = None


class CostTable(StrictModel):
    schema_version: Literal[1]
    as_of: IsoDate
    description: Text
    flavors: Tuple[Flavor, ...] = Field(min_length=1)
    flavor_notes: Tuple[Text, ...] = ()
    billing: Billing
    zerogpu: ZeroGpu
    inference_endpoints: InferenceEndpoints
    inference_providers: InferenceProviders
    spend_caps: SpendCaps
    hub_rate_limits_per_5_minutes: Tuple[RateLimit, ...]
    hub_rate_limits_source: EvidenceRef
    tier_products: Tuple[TierProduct, ...]
    steps: Tuple[StepRoute, ...] = Field(min_length=1)
    step_cost_notes: Text

    @model_validator(mode="after")
    def _unique(self) -> "CostTable":
        for label, keys in (("flavor", [f.id for f in self.flavors]), ("step", [s.step for s in self.steps])):
            if len(set(keys)) != len(keys):
                raise ValueError(f"{label} ids must be unique")
        return self

    def flavor(self, flavor_id: str) -> Flavor:
        for item in self.flavors:
            if item.id == flavor_id:
                return item
        raise EstimateError("the flavor id is not in the cost table")

    def route(self, step: str) -> StepRoute:
        for item in self.steps:
            if item.step == step:
                return item
        raise EstimateError("the step has no routing row in the cost table")


def parse_cost_table(raw: Any) -> CostTable:
    """Validate a parsed cost table; a string that trips a secret or endpoint screen is refused. Messages name field paths, never values."""
    def walk(item: Any, path: str) -> None:
        if isinstance(item, str) and scan_text(item):
            raise RegistryError(f"cost table text trips a hygiene screen at {path or '<root>'}")
        if isinstance(item, dict):
            for key, part in item.items():
                walk(part, f"{path}.{key}" if path else str(key))
        elif isinstance(item, list):
            for index, part in enumerate(item):
                walk(part, f"{path}[{index}]")

    walk(raw, "")
    try:
        return CostTable.model_validate(raw)
    except ValidationError as error:
        lines = sorted({f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in error.errors(include_input=False, include_url=False)})[:12]
        raise RegistryError("cost table validation failed: " + "; ".join(lines)) from None


def load_cost_table(path: Optional[Path] = None) -> CostTable:
    target = Path(path) if path is not None else COSTS_FILE
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except OSError:
        raise RegistryError("the cost table could not be read") from None
    except json.JSONDecodeError:
        raise RegistryError("the cost table is not valid JSON") from None
    return parse_cost_table(raw)


@lru_cache(maxsize=1)
def get_cost_table() -> CostTable:
    return load_cost_table()


# ---- estimates -----------------------------------------------------------------------------------------------------------------
class JobEstimate(StrictModel):
    """The cost band of one Job. `low_usd` bills exact seconds, `high_usd` bills whole minutes (at least one). Both are `None` when the price is unknown."""

    flavor_id: str
    run_seconds: int
    hourly_usd: Optional[Decimal]
    low_usd: Optional[Decimal]
    high_usd: Optional[Decimal]
    billed_minutes_high: int
    unknown_reason: Optional[Text] = None
    sources: Tuple[EvidenceRef, ...]


def estimate_job(flavor_id: str, run_seconds: int, *, table: Optional[CostTable] = None) -> JobEstimate:
    """Cost band for `run_seconds` of a Job on `flavor_id`. Raises `EstimateError` for an unknown flavor or a run time below one second."""
    cost = table if table is not None else get_cost_table()
    flavor = cost.flavor(flavor_id)
    if isinstance(run_seconds, bool) or not isinstance(run_seconds, int) or run_seconds < 1:
        raise EstimateError("run_seconds must be a whole number of seconds, at least 1")
    minutes = max(1, math.ceil(run_seconds / 60))
    sources = (flavor.source, cost.billing.per_minute.source or flavor.source, *cost.billing.per_second.sources, cost.billing.minimum.source or flavor.source)
    if flavor.hourly_usd is None:
        return JobEstimate(
            flavor_id=flavor.id, run_seconds=run_seconds, hourly_usd=None, low_usd=None, high_usd=None, billed_minutes_high=minutes,
            unknown_reason=f"no file gives an hourly price for {flavor.id}", sources=sources,
        )
    hourly = flavor.hourly_usd
    low = _money(hourly * Decimal(run_seconds) / Decimal(3600))
    high = _money(hourly * Decimal(minutes) / Decimal(60))
    return JobEstimate(
        flavor_id=flavor.id, run_seconds=run_seconds, hourly_usd=hourly, low_usd=low, high_usd=high, billed_minutes_high=minutes, sources=sources
    )


class StepEstimate(StrictModel):
    step: str
    name: ShortText
    tier: str
    default_tier: str
    allowed_tiers: Tuple[str, ...]
    product: Optional[Text]
    placement_status: ShortText
    basis: Text
    flags: Tuple[Text, ...]
    job: Optional[JobEstimate]
    unknown_reason: Optional[Text]
    sources: Tuple[EvidenceRef, ...]


def _flavor_fits_tier(cost: CostTable, tier: str, flavor: Flavor, product: Optional[TierProduct]) -> bool:
    if tier == "gpu_job":
        return flavor.family == "gpu"
    if tier in ("thin_api", "cpu_worker"):
        return flavor.family == "cpu" and (product is None or not product.flavors or flavor.id in product.flavors)
    return False


def estimate_step(
    step: str, *, tier: Optional[str] = None, flavor_id: Optional[str] = None, run_seconds: Optional[int] = None, table: Optional[CostTable] = None
) -> StepEstimate:
    """The routing row of a step and, when the caller gives a flavor and a run time, the cost band. Without them the cost stays unknown."""
    cost = table if table is not None else get_cost_table()
    route = cost.route(step)
    chosen = tier if tier is not None else route.default_tier
    if chosen not in route.allowed_tiers:
        raise EstimateError("the tier is not among the allowed tiers of this step")
    product = next((item for item in cost.tier_products if item.tier == chosen), None)
    sources: List[EvidenceRef] = [route.source]
    if product is not None:
        sources.append(product.source)
    job: Optional[JobEstimate] = None
    reason: Optional[str] = None
    if flavor_id is not None and not _flavor_fits_tier(cost, chosen, cost.flavor(flavor_id), product):
        raise EstimateError("the flavor does not fit the tier: a GPU flavor needs the gpu_job tier and a CPU flavor the thin_api or cpu_worker tier")
    if flavor_id is not None and run_seconds is not None:
        job = estimate_job(flavor_id, run_seconds, table=cost)
        sources.extend(job.sources)
        if job.unknown_reason:
            reason = job.unknown_reason
    elif chosen == "thin_api":
        reason = "a thin API step runs inside the always-on Space, whose hardware is billed by the hour, not per run (HF_MAPPING statements 4 and 8)"
    else:
        reason = "no file gives the run time of this step: supply a flavor and the seconds to get a band"
    return StepEstimate(
        step=route.step, name=route.name, tier=chosen, default_tier=route.default_tier, allowed_tiers=route.allowed_tiers,
        product=product.product if product is not None else None, placement_status=route.placement_status, basis=route.basis, flags=route.flags,
        job=job, unknown_reason=reason, sources=tuple(sources),
    )


class ZeroGpuEstimate(StrictModel):
    size: str
    account: str
    run_seconds: int
    quota_seconds_charged: int
    daily_quota_seconds: int
    fits_in_daily_quota: bool
    excess_quota_seconds: int
    extension_usd_per_10_minutes: Optional[Decimal]
    extension_total_usd: Optional[Decimal]
    unknown_reason: Optional[Text]
    reading: Text
    sources: Tuple[EvidenceRef, ...]


def estimate_zerogpu(size: str, run_seconds: int, account: str, *, table: Optional[CostTable] = None) -> ZeroGpuEstimate:
    """Quota charged by one ZeroGPU call against a daily quota. The extension total is unknown: the files do not say how extension credits are blocked."""
    cost = table if table is not None else get_cost_table()
    zero = cost.zerogpu
    size_row = next((item for item in zero.sizes if item.size == size), None)
    quota_row = next((item for item in zero.daily_quota_minutes if item.account == account), None)
    if size_row is None or quota_row is None:
        raise EstimateError("the ZeroGPU size or account kind is not in the cost table")
    if isinstance(run_seconds, bool) or not isinstance(run_seconds, int) or run_seconds < 1:
        raise EstimateError("run_seconds must be a whole number of seconds, at least 1")
    charged = run_seconds * size_row.quota_multiplier
    daily = quota_row.minutes * 60
    excess = max(0, charged - daily)
    can_extend = quota_row.extensible and account in zero.extension.applies_to
    reason = None
    if excess:
        reason = (
            "the call exceeds the daily quota and the files do not say how extension credits are blocked, so no total is given"
            if can_extend
            else "the call exceeds the daily quota and this account kind cannot extend it"
        )
    return ZeroGpuEstimate(
        size=size, account=account, run_seconds=run_seconds, quota_seconds_charged=charged, daily_quota_seconds=daily, fits_in_daily_quota=excess == 0,
        excess_quota_seconds=excess, extension_usd_per_10_minutes=zero.extension.usd_per_10_minutes if can_extend else None, extension_total_usd=None,
        unknown_reason=reason, reading=zero.multiplier_reading, sources=(size_row.source, quota_row.source, zero.extension.source, zero.charged_to.source),
    )


class CapCheck(StrictModel):
    status: Literal["ASSUMPTION"]
    per_job: Literal["within", "exceeds", "unknown"]
    per_day: Literal["within", "exceeds", "unknown"]
    per_month: Literal["within", "exceeds", "unknown"]
    source: EvidenceRef


def check_caps(
    job_high_usd: Optional[Decimal], *, spent_today_usd: Decimal = Decimal(0), spent_month_usd: Decimal = Decimal(0), table: Optional[CostTable] = None
) -> CapCheck:
    """Compare a job's high cost with the proposed caps. An unknown cost gives `unknown`, never `within`."""
    caps = (table if table is not None else get_cost_table()).spend_caps

    def judge(total: Optional[Decimal], limit: Decimal) -> Literal["within", "exceeds", "unknown"]:
        if total is None:
            return "unknown"
        return "within" if total <= limit else "exceeds"

    today = None if job_high_usd is None else spent_today_usd + job_high_usd
    month = None if job_high_usd is None else spent_month_usd + job_high_usd
    return CapCheck(
        status="ASSUMPTION", per_job=judge(job_high_usd, caps.per_job_usd), per_day=judge(today, caps.per_day_usd), per_month=judge(month, caps.per_month_usd),
        source=caps.source,
    )


def hub_rate_limit(tier: str, *, table: Optional[CostTable] = None) -> RateLimit:
    for item in (table if table is not None else get_cost_table()).hub_rate_limits_per_5_minutes:
        if item.tier == tier:
            return item
    raise EstimateError("the rate limit tier is not in the cost table")


def estimate_to_json(model: StrictModel) -> str:
    """Stable JSON text of an estimate (sorted keys, two-space indent, trailing newline)."""
    data: Dict[str, Any] = model.model_dump(mode="json")
    return json.dumps(data, sort_keys=True, indent=2, ensure_ascii=True) + "\n"
