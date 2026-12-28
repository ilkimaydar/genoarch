"""R15 pins for three constants of the T1 runner (t1.py): the six exact-rate settings, the property-test thresholds and the S14 check count.

All three are read from stand-in example folders written for the tests (`_fake_spec`, SYNTHETIC, not a real person); no real spec folder is needed.
The source states none of the six settings or the seven thresholds (they come from the S03 reference rule the real spec ships), so those two tests pin
the current values: a change is a spec or owner decision, not a bug. The S14 count is the one the code comment attributes to S14 section 8
(UNVERIFIED here: the spec was not read in this session).
"""
import builtins

from genoarch_qa import t1

from . import _fake_spec as fake

# A stand-in S03 reference rule that writes every call it receives into lists on `builtins` (the rule is loaded in this process, not in a sandbox).
RECORDING_S03 = fake.S03.replace(
    "def exact_error_rates(an, t): return (0.0498, 0.0462)",
    "def exact_error_rates(an, t):\n    import builtins\n    builtins.R15_SETTINGS_SEEN.append((an, t))\n    return (0.0498, 0.0462)",
).replace(
    "def an_required(t): return int(3 / t)",
    "def an_required(t):\n    import builtins\n    builtins.R15_T_SEEN.append(t)\n    return int(3 / t)",
)
assert "R15_SETTINGS_SEEN" in RECORDING_S03 and "R15_T_SEEN" in RECORDING_S03

# A stand-in S14 checker that prints exactly `n` PASS lines.
S14_COUNTED = 'for n in range({n}):\n    print("PASS check", n)\nprint()\nprint("ALL CHECKS PASSED")\n'


def _record(tmp_path, monkeypatch, property_cases):
    monkeypatch.setattr(builtins, "R15_SETTINGS_SEEN", [], raising=False)
    monkeypatch.setattr(builtins, "R15_T_SEEN", [], raising=False)
    t1.run_t1(fake.build(tmp_path, s03=RECORDING_S03), property_cases=property_cases)
    return builtins.R15_SETTINGS_SEEN, builtins.R15_T_SEEN


def test_the_exact_error_rates_are_computed_at_the_six_settings_in_order(tmp_path, monkeypatch):
    """PIN15-qa-036: SIX_SETTINGS are the (allele number, threshold) pairs at which the S03-A1 exact part is evaluated.

    The maximum over them is what the criterion judges.
    """
    settings, _ = _record(tmp_path, monkeypatch, 20)
    assert settings == [(3000, 1e-3), (30000, 1e-3), (30000, 1e-4), (300000, 1e-4), (300000, 1e-5), (1200000, 1e-5)]


def test_the_random_cases_draw_their_threshold_from_the_seven_values(tmp_path, monkeypatch):
    """PIN15-qa-037: PROPERTY_T are the thresholds from which the S03-A2 random cases draw; with 700 cases and the fixed seed every value is drawn."""
    _, seen = _record(tmp_path, monkeypatch, 700)
    assert set(seen) == {2e-2, 1e-2, 2e-3, 1e-3, 1e-4, 5e-5, 1e-5}


def _s14_note(tmp_path, count):
    run = t1.run_t1(fake.build(tmp_path, s14=S14_COUNTED.format(n=count)), property_cases=10)
    return next(m for m in run.measurements if m.criterion_id == "S14-AT1").note


def test_exactly_51_pass_lines_match_the_stated_count_and_any_other_number_is_noted(tmp_path):
    """PIN15-qa-038: S14_STATED_CHECKS (51) is the number of checks S14 section 8 states for its validator.

    A run with another count carries a note that says so.
    """
    assert _s14_note(tmp_path / "a", 51) is None
    assert _s14_note(tmp_path / "b", 50) == "S14 section 8 says 51 checks; this run counted 50 PASS lines"
    assert _s14_note(tmp_path / "c", 52) == "S14 section 8 says 51 checks; this run counted 52 PASS lines"
