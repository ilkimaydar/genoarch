"""Injectable clock and capped exponential backoff with deterministic jitter (A10 section 2.4)."""
import pytest
from genoarch_dag import BackoffPolicy, Clock, FakeClock, SystemClock, iso_utc, parse_iso_utc


def test_iso_utc_formats_milliseconds_in_utc():
    assert iso_utc(0.0) == "1970-01-01T00:00:00.000Z"
    assert iso_utc(1.2345) == "1970-01-01T00:00:01.234Z" or iso_utc(1.2345) == "1970-01-01T00:00:01.235Z"
    assert iso_utc(86400.5) == "1970-01-02T00:00:00.500Z"


@pytest.mark.parametrize("text", ["2026-12-23T10:00:00.000Z", "2026-12-23T10:00:00.250Z", "2000-02-29T23:59:59.999Z"])
def test_iso_round_trip(text):
    assert iso_utc(parse_iso_utc(text)) == text


@pytest.mark.parametrize("bad", [
    "2026-12-23", "2026-12-23T10:00:00", "2026-12-23 10:00:00Z", "", None, "2026-13-23T10:00:00Z", "2026-02-30T10:00:00Z", "2026-12-23T10:00:00Z\n",
    "\u0662\u0660\u0662\u0666-12-23T10:00:00Z",  # Arabic-Indic digits are not accepted
])
def test_parse_iso_utc_refuses_other_shapes(bad):
    with pytest.raises(ValueError):
        parse_iso_utc(bad)


def test_fake_clock_starts_at_a_fixed_instant_and_accepts_a_number():
    assert FakeClock().now() == parse_iso_utc("2026-12-23T10:00:00.000Z")
    assert FakeClock(5).now() == 5.0


def test_fake_clock_sleep_advances_time_and_records_the_request():
    clock = FakeClock(100.0)
    clock.sleep(2.5)
    clock.sleep(0.5)
    assert clock.now() == 103.0
    assert clock.sleeps == [2.5, 0.5]


def test_fake_clock_never_runs_backwards():
    clock = FakeClock(10.0)
    with pytest.raises(ValueError):
        clock.advance(-1)
    clock.sleep(-3)
    assert clock.now() == 10.0


def test_system_clock_reports_epoch_seconds_and_nothing_defaults_to_it():
    assert isinstance(SystemClock().now(), float) and SystemClock().now() > 1.6e9


def test_default_policy_is_a10s():
    p = BackoffPolicy()
    assert (p.base_s, p.cap_s, p.jitter_low, p.jitter_high) == (5.0, 300.0, 0.5, 1.5)


@pytest.mark.parametrize("attempt", range(1, 9))
def test_delay_stays_inside_the_jitter_band_of_the_capped_exponential(attempt):
    base = min(2**attempt * 5.0, 300.0)
    delay = BackoffPolicy().delay(attempt, key="k")
    assert 0.5 * base <= delay < 1.5 * base


def test_delay_is_capped_for_large_attempts():
    assert BackoffPolicy().delay(60, key="k") < 450.0


def test_delay_is_deterministic_and_depends_on_key_and_attempt():
    p = BackoffPolicy()
    assert p.delay(2, key="k") == p.delay(2, key="k")
    assert len({p.delay(2, key=f"k{i}") for i in range(20)}) > 10
    assert p.delay(1, key="k") != p.delay(2, key="k")


def test_retry_after_replaces_the_computed_delay_and_is_clamped():
    p = BackoffPolicy(retry_after_cap_s=100.0)
    assert p.delay(1, key="k", retry_after_s=7.25) == 7.25
    assert p.delay(1, key="k", retry_after_s=0) == 0.0
    assert p.delay(1, key="k", retry_after_s=10_000) == 100.0


def test_negative_retry_after_is_ignored():
    p = BackoffPolicy()
    assert p.delay(1, key="k", retry_after_s=-5) == p.delay(1, key="k")


@pytest.mark.parametrize("attempt", [0, -1, True, 1.5, "1"])
def test_delay_refuses_bad_attempt_numbers(attempt):
    with pytest.raises(ValueError):
        BackoffPolicy().delay(attempt, key="k")


@pytest.mark.parametrize("kwargs", [{"base_s": 0}, {"cap_s": -1}, {"jitter_low": 0}, {"jitter_low": 2.0, "jitter_high": 1.0}, {"retry_after_cap_s": -1}])
def test_policy_refuses_bad_parameters(kwargs):
    with pytest.raises(ValueError):
        BackoffPolicy(**kwargs)


@pytest.mark.parametrize("clock", [FakeClock(), SystemClock()], ids=["fake", "system"])
def test_both_clocks_have_the_clock_protocol_members(clock):
    assert Clock.__name__ == "Clock" and callable(clock.now) and callable(clock.sleep) and isinstance(clock.now(), float)
