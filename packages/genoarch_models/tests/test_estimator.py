"""The cost and quota estimator: every number carries its source row, an unknown price stays unknown, the band runs from exact seconds to whole minutes."""
import json
from decimal import Decimal

import pytest
from genoarch_models import (
    EstimateError,
    check_caps,
    estimate_job,
    estimate_step,
    estimate_zerogpu,
    get_cost_table,
    hub_rate_limit,
)
from genoarch_models.errors import RegistryError
from genoarch_models.estimator import COSTS_FILE, TIERS, estimate_to_json, load_cost_table, parse_cost_table

from ._golden import check_golden
from ._helpers import secret_like

TABLE = get_cost_table()
PRICES = {
    "cpu-basic": "0.01", "cpu-upgrade": "0.03", "cpu-xl": "1.00", "cpu-performance": "1.90", "t4-small": "0.40", "t4-medium": "0.60", "l4x1": "0.80",
    "l4x4": "3.80", "l40sx1": "1.80", "l40sx4": "8.30", "l40sx8": "23.50", "a10g-small": "1.00", "a10g-largex2": "3.00", "a10g-largex4": "5.00",
    "a100-large": "2.50", "a100x4": "10.00", "a100x8": "20.00", "rtx-pro-6000": "2.75",
}


def raw_table():
    return json.loads(COSTS_FILE.read_text(encoding="utf-8"))


def source_is_cited(ref):
    return bool(ref.file) and bool(ref.row) and ref.date_read == "2026-12-23"


# ---- the table -----------------------------------------------------------------------------------------------------------------
def test_the_table_has_nineteen_flavors_and_twelve_step_routes():
    assert len(TABLE.flavors) == 19 and len(TABLE.steps) == 12 and TABLE.as_of == "2026-12-23"


@pytest.mark.parametrize("flavor", [item for item in TABLE.flavors], ids=lambda item: item.id)
def test_every_flavor_has_a_cited_source_and_the_price_the_files_state(flavor):
    assert source_is_cited(flavor.source)
    if flavor.id == "a10g-large":
        assert flavor.hourly_usd is None  # no file gives a single-GPU large price: it stays unknown
    else:
        assert flavor.hourly_usd == Decimal(PRICES[flavor.id])


def test_a10g_large_alone_has_no_price():
    assert [item.id for item in TABLE.flavors if item.hourly_usd is None] == ["a10g-large"]


@pytest.mark.parametrize("step", TABLE.steps, ids=lambda item: item.step)
def test_every_step_route_has_a_source_a_default_tier_among_its_allowed_tiers_and_known_tier_names(step):
    assert source_is_cited(step.source) and step.default_tier in step.allowed_tiers
    assert set(step.allowed_tiers) <= set(TIERS) and step.basis and step.placement_status


def test_the_twelve_steps_are_the_hf01_register_snapshot_rows():
    assert [item.step for item in TABLE.steps] == ["1", "1a", "4", "4b", "5", "6", "10", "10d", "10e", "12", "13", "15"]


def test_the_billing_conflict_is_recorded_not_resolved():
    assert "per minute" in TABLE.billing.conflict.lower() or "minute" in TABLE.billing.conflict.lower()
    assert source_is_cited(TABLE.billing.per_minute.source) and TABLE.billing.per_second.sources


def test_the_spend_caps_are_marked_assumption_with_the_eng01_row():
    caps = TABLE.spend_caps
    assert caps.status == "ASSUMPTION" and (caps.per_job_usd, caps.per_day_usd, caps.per_month_usd) == (Decimal("0.50"), Decimal("2.00"), Decimal("20.00"))
    assert "ENG01" in caps.source.file and "117" in caps.source.row


def test_the_table_text_carries_no_endpoint_secret_or_address():
    from genoarch_models.hygiene import scan_text

    assert scan_text(COSTS_FILE.read_text(encoding="utf-8")) == []


def test_the_cost_table_loader_is_cached_and_equal_to_a_fresh_load():
    assert get_cost_table() is get_cost_table() and load_cost_table() == get_cost_table()


# ---- jobs ----------------------------------------------------------------------------------------------------------------------
def test_the_hf01_worked_example_ten_minutes_on_a10g_small_is_about_seventeen_cents():
    estimate = estimate_job("a10g-small", 600)
    assert estimate.low_usd == estimate.high_usd == Decimal("0.166667") and round(estimate.low_usd, 2) == Decimal("0.17")
    assert TABLE.billing.worked_example.approx_usd == Decimal("0.17") and TABLE.billing.worked_example.flavor == "a10g-small"


def test_a10g_large_gives_an_unknown_band_with_the_reason():
    estimate = estimate_job("a10g-large", 600)
    assert estimate.low_usd is None and estimate.high_usd is None and estimate.hourly_usd is None
    assert "no file gives an hourly price" in estimate.unknown_reason and estimate.billed_minutes_high == 10


def test_the_low_end_bills_exact_seconds_and_the_high_end_whole_minutes():
    estimate = estimate_job("a10g-small", 90)
    assert estimate.low_usd == Decimal("0.025000") and estimate.high_usd == Decimal("0.033333") and estimate.billed_minutes_high == 2


@pytest.mark.parametrize("seconds", [1, 30, 59, 60])
def test_a_job_is_billed_at_least_one_minute_at_the_high_end(seconds):
    assert estimate_job("t4-small", seconds).billed_minutes_high == 1
    assert estimate_job("t4-small", seconds).high_usd == Decimal("0.006667")


def test_sixty_one_seconds_is_two_minutes_at_the_high_end():
    assert estimate_job("t4-small", 61).billed_minutes_high == 2


@pytest.mark.parametrize("flavor", [item.id for item in TABLE.flavors if item.hourly_usd is not None])
@pytest.mark.parametrize("seconds", [1, 59, 600, 3600, 86_400])
def test_the_band_is_ordered_and_scales_with_the_hourly_price(flavor, seconds):
    estimate = estimate_job(flavor, seconds)
    assert estimate.low_usd <= estimate.high_usd and estimate.hourly_usd == Decimal(PRICES[flavor])
    assert estimate.low_usd == (estimate.hourly_usd * Decimal(seconds) / Decimal(3600)).quantize(Decimal("0.000001"), rounding="ROUND_HALF_UP")


def test_one_hour_costs_exactly_the_hourly_price_at_both_ends():
    estimate = estimate_job("a100-large", 3600)
    assert estimate.low_usd == estimate.high_usd == Decimal("2.500000")


@pytest.mark.parametrize("seconds", [0, -1, 1.5, True, "60", None])
def test_a_run_time_below_one_second_or_not_a_whole_number_is_refused(seconds):
    with pytest.raises(EstimateError):
        estimate_job("t4-small", seconds)


def test_an_unknown_flavor_is_refused_without_quoting_it():
    with pytest.raises(EstimateError) as raised:
        estimate_job("no-such-flavor", 60)
    assert "no-such-flavor" not in str(raised.value)


def test_a_job_estimate_names_the_sources_of_the_price_and_of_both_billing_readings():
    estimate = estimate_job("a10g-small", 600)
    assert estimate.sources and all(source_is_cited(ref) for ref in estimate.sources)
    assert TABLE.flavor("a10g-small").source in estimate.sources


def test_the_estimate_is_the_same_every_time_as_text():
    assert estimate_to_json(estimate_job("l4x1", 777)) == estimate_to_json(estimate_job("l4x1", 777))
    assert estimate_to_json(estimate_job("l4x1", 777)).endswith("}\n")


def test_the_golden_job_estimate_is_byte_stable():
    check_golden("estimate_job_a10g_small_600.json", estimate_to_json(estimate_job("a10g-small", 600)))


def test_the_golden_unknown_estimate_is_byte_stable():
    check_golden("estimate_job_a10g_large_600.json", estimate_to_json(estimate_job("a10g-large", 600)))


# ---- steps ---------------------------------------------------------------------------------------------------------------------
def test_a_step_without_a_flavor_and_a_run_time_has_no_cost_and_says_why():
    estimate = estimate_step("10d")
    assert estimate.job is None and estimate.tier == "gpu_job" and "no file gives the run time" in estimate.unknown_reason


def test_a_thin_api_step_is_billed_by_the_hour_of_the_space_not_per_run():
    estimate = estimate_step("1")
    assert estimate.tier == "thin_api" and "billed by the hour" in estimate.unknown_reason and estimate.product


def test_a_step_with_a_flavor_and_seconds_carries_the_job_band_and_all_sources():
    estimate = estimate_step("10d", flavor_id="a10g-small", run_seconds=600)
    assert estimate.job.low_usd == Decimal("0.166667") and len(estimate.sources) >= 3 and all(source_is_cited(ref) for ref in estimate.sources)


def test_a_gpu_step_priced_on_a_flavor_with_no_price_stays_unknown():
    estimate = estimate_step("10d", flavor_id="a10g-large", run_seconds=600)
    assert estimate.job.high_usd is None and estimate.unknown_reason == estimate.job.unknown_reason


def test_a_tier_that_the_step_does_not_allow_is_refused():
    with pytest.raises(EstimateError):
        estimate_step("15", tier="gpu_job")
    with pytest.raises(EstimateError):
        estimate_step("10d", tier="thin_api")


@pytest.mark.parametrize(("tier", "flavor"), [("gpu_job", "cpu-basic"), ("thin_api", "t4-small"), ("cpu_worker", "a100-large"), ("thin_api", "cpu-xl")])
def test_a_flavor_that_does_not_fit_the_tier_is_refused(tier, flavor):
    step = "10" if tier != "thin_api" else "1"
    with pytest.raises(EstimateError):
        estimate_step(step, tier=tier, flavor_id=flavor, run_seconds=60)


def test_an_unknown_step_is_refused():
    with pytest.raises(EstimateError):
        estimate_step("99")


@pytest.mark.parametrize("step", [item.step for item in TABLE.steps])
def test_every_step_resolves_to_its_default_tier(step):
    estimate = estimate_step(step)
    assert estimate.default_tier == estimate.tier and estimate.allowed_tiers and estimate.sources


# ---- ZeroGPU -------------------------------------------------------------------------------------------------------------------
def test_zerogpu_xlarge_charges_twice_the_seconds_against_the_daily_quota():
    estimate = estimate_zerogpu("xlarge", 60, "free")
    assert estimate.quota_seconds_charged == 120 and estimate.daily_quota_seconds == 300 and estimate.fits_in_daily_quota is True


def test_zerogpu_a_free_account_cannot_extend_and_the_call_that_exceeds_the_quota_says_so():
    estimate = estimate_zerogpu("large", 400, "free")
    assert estimate.fits_in_daily_quota is False and estimate.excess_quota_seconds == 100 and estimate.extension_usd_per_10_minutes is None
    assert "cannot extend" in estimate.unknown_reason


def test_zerogpu_a_pro_account_can_extend_but_the_block_size_is_unknown_so_no_total_is_given():
    estimate = estimate_zerogpu("xlarge", 2000, "pro")
    assert estimate.fits_in_daily_quota is False and estimate.extension_usd_per_10_minutes == Decimal("1.00") and estimate.extension_total_usd is None
    assert "do not say how extension credits are blocked" in estimate.unknown_reason


@pytest.mark.parametrize(("account", "minutes"), [("unauthenticated", 2), ("free", 5), ("pro", 40), ("team_member", 40), ("enterprise_member", 60)])
def test_zerogpu_daily_quotas_are_the_ones_in_the_table(account, minutes):
    assert estimate_zerogpu("large", 1, account).daily_quota_seconds == minutes * 60


def test_zerogpu_refuses_an_unknown_size_account_or_run_time():
    for args in (("huge", 10, "free"), ("large", 10, "gold"), ("large", 0, "free"), ("large", True, "free")):
        with pytest.raises(EstimateError):
            estimate_zerogpu(*args)


def test_zerogpu_names_the_reading_of_the_multiplier_and_its_sources():
    estimate = estimate_zerogpu("large", 10, "free")
    assert estimate.reading and len(estimate.sources) == 4 and all(source_is_cited(ref) for ref in estimate.sources)


# ---- spend caps and rate limits ------------------------------------------------------------------------------------------------
def test_a_job_within_every_cap_is_within():
    caps = check_caps(Decimal("0.10"))
    assert (caps.per_job, caps.per_day, caps.per_month, caps.status) == ("within", "within", "within", "ASSUMPTION")


def test_an_unknown_cost_is_unknown_never_within():
    caps = check_caps(None)
    assert (caps.per_job, caps.per_day, caps.per_month) == ("unknown", "unknown", "unknown")


def test_each_cap_is_judged_on_its_own_total():
    assert check_caps(Decimal("0.60")).per_job == "exceeds"
    assert check_caps(Decimal("0.40"), spent_today_usd=Decimal("1.70")).per_day == "exceeds"
    assert check_caps(Decimal("0.40"), spent_today_usd=Decimal("1.60")).per_day == "within"
    assert check_caps(Decimal("0.40"), spent_month_usd=Decimal("19.70")).per_month == "exceeds"
    assert check_caps(Decimal("0.50")).per_job == "within"  # the cap itself is allowed


def test_a_spend_cap_check_carries_the_eng01_source():
    assert "ENG01" in check_caps(Decimal("0")).source.file


@pytest.mark.parametrize(("tier", "api"), [("anonymous_per_ip", 500), ("free_user", 1000), ("pro", 2500), ("team", 3000), ("enterprise", 6000)])
def test_hub_rate_limits_per_five_minutes_are_the_ones_in_the_table(tier, api):
    assert hub_rate_limit(tier).api == api and source_is_cited(TABLE.hub_rate_limits_source)


def test_an_unknown_rate_limit_tier_is_refused():
    with pytest.raises(EstimateError):
        hub_rate_limit("platinum")


# ---- the loader refuses a bad table --------------------------------------------------------------------------------------------
def test_a_table_with_a_duplicate_flavor_is_refused():
    raw = raw_table()
    raw["flavors"].append(raw["flavors"][0])
    with pytest.raises(RegistryError):
        parse_cost_table(raw)


def test_a_table_with_a_secret_like_string_is_refused_without_quoting_it():
    raw = raw_table()
    raw["description"] = "note " + secret_like()["hub_token"]
    with pytest.raises(RegistryError) as raised:
        parse_cost_table(raw)
    assert secret_like()["hub_token"] not in str(raised.value)


def test_a_table_with_an_endpoint_url_is_refused():
    raw = raw_table()
    raw["description"] = "see " + "https" + "://" + "example.invalid/path"
    with pytest.raises(RegistryError):
        parse_cost_table(raw)


def test_a_step_with_a_default_tier_outside_its_allowed_tiers_is_refused():
    raw = raw_table()
    raw["steps"][0]["default_tier"] = "scheduled_batch"
    with pytest.raises(RegistryError):
        parse_cost_table(raw)


def test_a_negative_price_is_refused():
    raw = raw_table()
    raw["flavors"][0]["hourly_usd"] = "-1"
    with pytest.raises(RegistryError):
        parse_cost_table(raw)


def test_a_table_that_is_not_json_or_missing_is_refused(tmp_path):
    (tmp_path / "bad.json").write_text("{nope", encoding="utf-8")
    with pytest.raises(RegistryError):
        load_cost_table(tmp_path / "bad.json")
    with pytest.raises(RegistryError):
        load_cost_table(tmp_path / "missing.json")
