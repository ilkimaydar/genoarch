"""S01-12: the latency benchmark takes its clock from the caller."""
import pytest
from genoarch_phenotyping_ext import time_calls


class FakeClock:
    """Each reading advances by the next step (seconds). SYNTHETIC."""

    def __init__(self, steps):
        self.now, self.steps = 0.0, iter(steps)

    def __call__(self):
        self.now += next(self.steps)
        return self.now


def test_per_call_milliseconds_come_from_the_injected_clock():
    # readings: start1, end1 (+0.010), start2, end2 (+0.030), start3, end3 (+0.020)
    clock = FakeClock([0.0, 0.010, 0.0, 0.030, 0.0, 0.020])
    report = time_calls(lambda: None, label="synthetic", repeats=3, clock=clock)
    assert [round(s, 6) for s in report.samples_ms] == [10.0, 30.0, 20.0] and report.median_ms == pytest.approx(20.0) and report.max_ms == pytest.approx(30.0)


def test_the_median_of_an_even_count_and_the_nearest_rank_95th_percentile():
    clock = FakeClock([0, 0.001, 0, 0.002, 0, 0.003, 0, 0.004])
    report = time_calls(lambda: None, label="synthetic", repeats=4, clock=clock)
    assert report.median_ms == pytest.approx(2.5) and report.p95_ms == pytest.approx(4.0)


def test_warmup_calls_are_not_timed():
    calls = []
    time_calls(lambda: calls.append(1), label="synthetic", repeats=2, clock=FakeClock([0, 0.001, 0, 0.001]), warmup=3)
    assert len(calls) == 5


def test_the_dict_form_is_rounded_and_labelled():
    report = time_calls(lambda: None, label="synthetic", repeats=1, clock=FakeClock([0, 0.0025]))
    assert report.to_dict() == {"label": "synthetic", "repeats": 1, "median_ms": 2.5, "p95_ms": 2.5, "max_ms": 2.5, "samples_ms": [2.5]}


def test_at_least_one_repeat_is_needed():
    with pytest.raises(ValueError):
        time_calls(lambda: None, label="synthetic", repeats=0, clock=lambda: 0.0)
