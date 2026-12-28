import dataclasses
import typing

import genoarch_dossier.model as model
import pytest
from genoarch_dossier.errors import InputError
from genoarch_dossier.model import parse_input, safe_segment

from ._helpers import raw, step_of


def _s01_abstained(d):
    s01 = step_of(d, "S01")
    s01["status"] = "ABSTAINED"
    s01.pop("rows", None)
    s01.pop("summary", None)
    s01["gaps"] = [{"kind": "abstention", "code": "SET_TOO_LARGE", "detail": "The set is too large to answer."}]
    return s01


CASES = [
    # V01 type and schema
    ("V01", "schema id", lambda d: d.update(schema="genoarch.dossier.input/2")),
    ("V01", "steps not a list", lambda d: d.update(steps={})),
    ("V01", "synthetic not a boolean", lambda d: d.update(synthetic="yes")),
    ("V01", "label not text", lambda d: step_of(d, "S01")["rows"][0].update(label=5)),
    ("V01", "statistic not an object", lambda d: step_of(d, "S06")["gaps"][0].update(statistic=[1])),
    # V02 unknown field
    ("V02", "unknown top-level field", lambda d: d.update(extra=1)),
    ("V02", "unknown step field", lambda d: step_of(d, "S01").update(verdict="x")),
    ("V02", "unknown row field", lambda d: step_of(d, "S01")["rows"][0].update(rank=1)),
    ("V02", "unknown pin field", lambda d: d["pins"][0].update(licence="A")),
    ("V02", "unknown gap field", lambda d: step_of(d, "S06")["gaps"][0].update(severity="high")),
    # V03 missing field
    ("V03", "missing run", lambda d: d.pop("run")),
    ("V03", "missing row label", lambda d: step_of(d, "S01")["rows"][0].pop("label")),
    ("V03", "coverage gap without detail", lambda d: d["coverage"][1].pop("detail")),
    # V04 one result per stage
    ("V04", "stage missing", lambda d: d["steps"].remove(step_of(d, "S03"))),
    ("V04", "stage twice", lambda d: d["steps"].append(dict(step_of(d, "S03")))),
    (
        "V04",
        "blocked_by names no stage",
        lambda d: step_of(d, "S01").update(
            status="BLOCKED", gaps=[{"kind": "not_run", "code": "x", "detail": "d", "blocked_by": ["S99"]}], rows=[], summary=None
        ),
    ),
    (
        "V04",
        "blocked_by names itself",
        lambda d: step_of(d, "S01").update(
            status="BLOCKED", gaps=[{"kind": "not_run", "code": "x", "detail": "d", "blocked_by": ["S01"]}], rows=[], summary=None
        ),
    ),
    # V05 status and gaps agree
    (
        "V05",
        "abstained without an abstention gap",
        lambda d: (_s01_abstained(d), step_of(d, "S01").update(gaps=[{"kind": "limit", "code": "x", "detail": "d"}])),
    ),
    ("V05", "reported with a denial gap", lambda d: step_of(d, "S01")["gaps"].append({"kind": "denial", "code": "x", "detail": "d"})),
    ("V05", "reported with a not_run gap", lambda d: step_of(d, "S01")["gaps"].append({"kind": "not_run", "code": "x", "detail": "d"})),
    (
        "V05",
        "denied without a denial gap",
        lambda d: step_of(d, "S08").update(status="DENIED", rows=[], summary=None, gaps=[{"kind": "limit", "code": "x", "detail": "d"}]),
    ),
    ("V05", "blocked without a not_run gap", lambda d: step_of(d, "S08").update(status="BLOCKED", rows=[], summary=None, gaps=[])),
    ("V05", "blocked_by on an abstention", lambda d: step_of(d, "S06")["gaps"][0].update(blocked_by=["S05"])),
    # V06 dates
    ("V06", "row date in the wrong form", lambda d: step_of(d, "S01")["rows"][0].update(as_of="23/12/2026")),
    ("V06", "not a calendar date", lambda d: d["run"].update(knowledge_asof="2026-02-30")),
    # V07 numbers
    ("V07", "boolean row value", lambda d: step_of(d, "S01")["rows"][0].update(value=True)),
    ("V07", "boolean statistic", lambda d: step_of(d, "S06")["gaps"][0]["statistic"].update(min_families=True)),
    ("V07", "not a number statistic", lambda d: step_of(d, "S06")["gaps"][0]["statistic"].update(min_families="2")),
    ("V07", "NaN row value", lambda d: step_of(d, "S01")["rows"][0].update(value=float("nan"))),
    ("V07", "infinite statistic", lambda d: step_of(d, "S06")["gaps"][0]["statistic"].update(min_families=float("inf"))),
    # V08 dates in order
    ("V08", "pin published after the as-of date", lambda d: d["pins"][0].update(published_at="2026-12-24")),
    ("V08", "row after the as-of date", lambda d: step_of(d, "S01")["rows"][0].update(as_of="2026-12-24")),
    ("V08", "as-of after assembly", lambda d: d["run"].update(knowledge_asof="2026-12-24")),
    ("V08", "pin retrieved after assembly", lambda d: d["pins"][0].update(retrieved_at="2026-12-24")),
    ("V08", "coverage after the as-of date", lambda d: d["coverage"][0].update(as_of="2026-12-24")),
    # V09 pins
    ("V09", "duplicate pin ids", lambda d: d["pins"].append(dict(d["pins"][0]))),
    ("V09", "row cites an unknown pin", lambda d: step_of(d, "S03")["rows"][1].update(pin="pin-missing")),
    ("V09", "step cites an unknown pin", lambda d: step_of(d, "S03").update(pins=["pin-missing"])),
    # V10 calibrated labels
    ("V10", "calibrated without a guarantee", lambda d: step_of(d, "S05").update(guarantee="none")),
    # V11 text
    ("V11", "control character", lambda d: step_of(d, "S01").update(summary="bad\u0007text")),
    ("V11", "empty text", lambda d: step_of(d, "S01")["rows"][0].update(label="   ")),
    ("V11", "too long", lambda d: step_of(d, "S01").update(summary="x" * 2001)),
    ("V11", "identifier with a space", lambda d: d["pins"][0].update(pin_id="pin hpo")),
    ("V11", "zero-width character", lambda d: step_of(d, "S01").update(summary="zero\u200bwidth")),
    ("V11", "newline in text", lambda d: step_of(d, "S01").update(summary="two\nlines")),
    # V12 withheld licence classes
    ("V12", "row cites a class D pin", lambda d: step_of(d, "S03")["rows"][1].update(pin="pin-gtex")),
    # V13 nothing is filled for a step that did not report
    ("V13", "abstained step with rows", lambda d: (_s01_abstained(d), step_of(d, "S01").update(rows=[dict(step_of(full(), "S01")["rows"][0])]))),
    ("V13", "abstained step with a summary", lambda d: (_s01_abstained(d), step_of(d, "S01").update(summary="A summary."))),
    # V14 synthetic label
    ("V14", "synthetic without a label", lambda d: d.pop("synthetic_label")),
    # V15 coverage
    (
        "V15",
        "coverage with S02 not reported",
        lambda d: step_of(d, "S02").update(status="BLOCKED", rows=[], summary=None, gaps=[{"kind": "not_run", "code": "x", "detail": "d"}]),
    ),
    ("V15", "gene twice", lambda d: d["coverage"].append(dict(d["coverage"][0]))),
    # V16 reviews
    ("V16", "variant reviewed twice", lambda d: d["reviews"].append(dict(d["reviews"][0]))),
    ("V16", "decision after assembly", lambda d: d["reviews"][0].update(decided_at="2026-12-24")),
    # V17 vocabularies
    ("V17", "unknown status", lambda d: step_of(d, "S01").update(status="DONE")),
    ("V17", "unknown basis", lambda d: step_of(d, "S01")["rows"][0].update(basis="great")),
    ("V17", "unknown licence class", lambda d: d["pins"][0].update(licence_class="Z")),
    ("V17", "unknown gap kind", lambda d: step_of(d, "S06")["gaps"][0].update(kind="warning")),
    ("V17", "causative is not a decision", lambda d: d["reviews"][0].update(decision="causative")),
    ("V17", "unknown coverage state", lambda d: d["coverage"][0].update(state="fine")),
    ("V17", "unknown reason code", lambda d: d["reviews"][0].update(reason_code="because")),
    ("V17", "unknown version kind", lambda d: d["pins"][0].update(version_kind="guess")),
    ("V17", "unknown stage", lambda d: step_of(d, "S01").update(stage="S99")),
]


def full():
    return raw("full_reported")


@pytest.mark.parametrize(("rule", "name", "mutate"), CASES, ids=[f"{rule}-{name}" for rule, name, _ in CASES])
def test_each_validation_rule_refuses_its_violation(rule, name, mutate):
    data = full()
    mutate(data)
    with pytest.raises(InputError) as caught:
        parse_input(data)
    assert caught.value.rule == rule, caught.value
    assert caught.value.code == "INPUT" and caught.value.exit_code == 3


def test_every_rule_from_v01_to_v17_has_a_negative_case():
    assert {rule for rule, _, _ in CASES} == {f"V{n:02d}" for n in range(1, 18)}


def test_a_top_level_list_is_refused():
    with pytest.raises(InputError) as caught:
        parse_input([])
    assert caught.value.rule == "V01"


@pytest.mark.parametrize("name", ["full_reported", "abstained_ranking", "denied_stage"])
def test_the_synthetic_inputs_are_valid_and_come_back_in_registry_order(name):
    parsed = parse_input(raw(name))
    assert [step.stage for step in parsed.steps] == [f"S{n:02d}" for n in range(1, 17)]
    assert [pin.pin_id for pin in parsed.pins] == sorted(pin.pin_id for pin in parsed.pins)
    assert parsed.synthetic and parsed.synthetic_label.startswith("SYNTHETIC")


def test_the_upstream_status_maps_to_the_dossier_state():
    data = raw("abstained_ranking")
    parsed = parse_input(data)
    states = {step.stage: (step.upstream_status, step.status) for step in parsed.steps}
    assert states["S01"] == ("ABSTAINED", "ABSTAINED") and states["S05"] == ("BLOCKED", "NOT_RUN") and states["S07"] == ("SKIPPED", "NOT_RUN")
    assert states["S02"] == ("SUCCEEDED", "REPORTED")


@pytest.mark.parametrize("status", ["PENDING", "READY", "RUNNING", "SKIPPED", "BLOCKED", "FAILED", "CANCELLING", "CANCELLED"])
def test_every_not_run_status_needs_a_not_run_gap_and_carries_its_note(status):
    data = raw()
    step_of(data, "S08").update(status=status, rows=[], summary=None, gaps=[{"kind": "not_run", "code": "x", "detail": "The step did not finish."}])
    step = next(item for item in parse_input(data).steps if item.stage == "S08")
    assert step.status == "NOT_RUN" and step.upstream_status == status and step.note


def test_a_reported_step_may_carry_nested_abstentions_and_limits():
    parsed = parse_input(raw())
    s06 = next(step for step in parsed.steps if step.stage == "S06")
    assert s06.status == "REPORTED" and [gap.kind for gap in s06.gaps] == ["abstention", "abstention"]


def test_an_unknown_key_that_looks_like_personal_data_is_not_echoed_in_the_pointer():
    data = raw()
    key = "user" + "@" + "example.invalid"
    data[key] = 1
    with pytest.raises(InputError) as caught:
        parse_input(data)
    assert key not in str(caught.value) and "<key>" in caught.value.pointer


@pytest.mark.parametrize(
    ("key", "shown"), [("fine_key-1", "fine_key-1"), ("has space", "<key>"), ("x" * 41, "<key>"), ("a" + "@" + "b.c", "<key>"), (5, "<key>")]
)
def test_safe_segment(key, shown):
    assert safe_segment(key) == shown


def test_every_text_field_of_every_record_has_a_registered_kind():
    records = [obj for name, obj in vars(model).items() if dataclasses.is_dataclass(obj) and isinstance(obj, type) and name != "TextField"]
    assert len(records) == 12
    for record in records:
        hints = typing.get_type_hints(record)
        for field in dataclasses.fields(record):
            if "str" in str(hints[field.name]) and "dict" not in str(hints[field.name]).lower():
                assert field.metadata.get("kind") in ("prose", "structural"), f"{record.__name__}.{field.name}"


def test_iter_text_refuses_a_text_field_without_a_kind():
    @dataclasses.dataclass(frozen=True)
    class Loose:
        text: str

    with pytest.raises(TypeError):
        list(model.iter_text(Loose("x")))


def test_iter_text_reports_pointer_kind_and_text():
    parsed = parse_input(raw())
    found = {item.pointer: item for item in model.iter_text(parsed)}
    assert found["/steps/0/summary"].kind == "prose" and found["/steps/0/stage"].kind == "structural"
    assert found["/steps/5/gaps/0/resolves_with/0/action"].kind == "prose"
    assert found["/synthetic_label"].text.startswith("SYNTHETIC")
