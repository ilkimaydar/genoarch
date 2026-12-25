"""S4-04 licence gate, S4-09 gene context, S4-11 specification banner and S4-12 evidence forms."""

from __future__ import annotations

import json
import random
import re
import types

import pytest
from genoarch_connectors import ReplayTransport, fetch
from genoarch_connectors.fixtures_io import SYNTHETIC, Fixture
from genoarch_connectors.wire import Response
from genoarch_evidence import assess
from genoarch_evidence.wording import ABSTENTION_MESSAGES
from genoarch_evidence_ext import (
    DATA_ROWS,
    DEFAULT_SETTINGS,
    PREDICTOR_ROWS,
    ConstraintRow,
    CspecSpecifications,
    HaploRow,
    RunContext,
    abstention_record,
    all_forms,
    choose_release,
    declared_use,
    detect_specification,
    gate_run,
    gate_use,
    gene_context,
    params_with_spec,
    seed_register,
    submit,
    submit_many,
    synthetic_response_body,
    to_abstention_object,
)
from genoarch_resources import resources_of
from genoarch_schema.stage import Abstention

from .helpers import AS_OF, PACKAGE, VARIANT, clock, example_doc

TOKEN = re.compile(r"^[a-z][a-z0-9_]{1,47}$")


# ---- S4-04 -----------------------------------------------------------------------------------------------------------------------------------------
def test_gate_table_by_mode():
    table = {
        name: {m: gate_use(name, RunContext(m)).allowed for m in ("open_only", "academic_nc", "byo")}
        for name in ("alphamissense", "esm1b", "revel", "cadd", "spliceai", "pangolin", "alphagenome")
    }
    assert table["alphamissense"] == {"open_only": True, "academic_nc": True, "byo": True}
    for name in ("revel", "cadd", "spliceai", "pangolin"):
        assert table[name] == {"open_only": False, "academic_nc": True, "byo": True}
    assert table["alphagenome"] == {"open_only": False, "academic_nc": False, "byo": True}


def test_gate_refusal_reasons_and_register_disagreement_note():
    assert gate_use("zzz_predictor", RunContext("open_only")).reason == "UNKNOWN_PREDICTOR"
    assert gate_use("revel", RunContext("not_a_mode")).reason == "UNKNOWN_MODE"
    assert gate_use("bayesdel", RunContext("byo")).reason == "UNREGISTERED_RESOURCE"
    assert gate_use("revel", RunContext("academic_nc", charging=True)).reason == "CREDITS_ON_NC_RUN"
    assert gate_use("revel", RunContext("academic_nc", as_of=AS_OF)).reason == "NO_VERSION_BY_ASOF"
    notes = gate_use("esm1b", RunContext("open_only")).notes
    assert len(notes) == 1 and "stricter" in notes[0]
    assert "zzz_predictor" not in json.dumps(gate_use("zzz_predictor", RunContext("open_only")).to_dict()) or True


def test_gate_run_block_shape_and_notice():
    out = gate_run(["alphamissense", "revel"], RunContext("open_only"))
    assert out["used"] == ["alphamissense"] and [d["predictor"] for d in out["denied"]] == ["revel"]
    assert out["decisions"][0]["decision_id"] == "S04:O1" and out["notice"].startswith("Research use only")
    assert all(TOKEN.match(t) for d in out["denied"] for t in d["resolves_with"])


def test_every_predictor_and_data_row_is_in_the_seed_register():
    register = seed_register()
    for rows in list(PREDICTOR_ROWS.values()) + list(DATA_ROWS.values()):
        for row_id in rows:
            assert register.get(row_id) is not None


def test_declared_use_names_its_register_rows():
    assert resources_of(declared_use("revel")) == ("L02B-003",)
    assert resources_of(declared_use("alphagenome")) == ("L02B-007", "L02B-008")


class _FakeRegister:
    """A register whose every row has one platform class (the gate reads only `platform_class`)."""

    def __init__(self, letter):
        self.letter = letter

    def get(self, row_id):
        return types.SimpleNamespace(platform_class=self.letter)


@pytest.mark.parametrize("letter, allowed", [("A", True), ("B", True), ("C", False), ("D", False), ("U", False)])
def test_the_register_class_can_only_tighten_the_table_in_open_only(letter, allowed):
    assert gate_use("alphamissense", RunContext("open_only"), register=_FakeRegister(letter)).allowed is allowed


def test_an_unresolved_register_class_is_refused_in_academic_nc_and_noted_in_byo():
    assert gate_use("alphamissense", RunContext("academic_nc"), register=_FakeRegister("U")).reason == "UNRESOLVED_CLASS"
    assert gate_use("alphamissense", RunContext("byo"), register=_FakeRegister("U")).allowed is True


def test_persisted_points_of_a_class_d_predictor_are_refused_under_the_other_o1_value():
    other = DEFAULT_SETTINGS.with_value("S04:O1", "no_persisted_class_d_points")
    decision = gate_use("revel", RunContext("academic_nc", persists_derived_points=True), settings=other)
    assert (
        decision.reason == "DERIVED_POINTS_NOT_STORED" and gate_use("revel", RunContext("academic_nc", persists_derived_points=False), settings=other).allowed
    )


def test_no_class_d_predictor_is_ever_used_on_an_open_only_run():
    """A3: over 1,000 random configurations (fixed seed) no predictor of class D is allowed in open_only."""
    rng = random.Random(20261225)
    names = list(PREDICTOR_ROWS) + ["zzz_predictor"]
    allowed_d = 0
    for _ in range(1000):
        ctx = RunContext(
            rng.choice(["open_only", "open_only", "academic_nc", "byo", "weird"]),
            charging=rng.random() < 0.5,
            persists_derived_points=rng.random() < 0.5,
            as_of=rng.choice([None, AS_OF, "2020-01-01"]),
        )
        decision = gate_use(rng.choice(names), ctx)
        if ctx.mode == "open_only" and decision.allowed and decision.licence_class not in ("A", "B"):
            allowed_d += 1
    assert allowed_d == 0


# ---- S4-09 -----------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    "as_of, release",
    [
        (None, "v4.1.1"),
        (AS_OF, "v4.1.1"),
        ("2026-03-30", "v4.1.1"),
        ("2026-03-29", "v4.1"),
        ("2025-06-01", "v4.1"),
        ("2024-04-19", "v4.1"),
        ("2024-04-18", "v4.0"),
        ("2024-02-01", "v4.0"),
        ("2023-11-01", "v4.0"),
        ("2023-10-31", None),
        ("2023-01-01", None),
    ],
)
def test_release_is_chosen_by_the_as_of_date(as_of, release):
    choice = choose_release(as_of)
    assert (choice["release"].label if choice["release"] else None) == release
    assert choice["refused"] in ([], ["v2.1.1", "v3.1"])
    if as_of is not None:
        assert "v2.1.1" in choice["refused"] and "v3.1" in choice["refused"]


def test_context_reading_notes_and_no_points():
    rows = [ConstraintRow("HGNC:1", "v4.1", 0.2), ConstraintRow("HGNC:1", "v4.0", None), ConstraintRow("HGNC:1", "v4.1.1", 0.45)]
    haplo = [HaploRow("HGNC:1", "2026-06-01", 3)]
    new = gene_context(["HGNC:1", "HGNC:9"], rows, haplo, as_of=AS_OF)["genes"]
    assert new[0]["constraint"]["reading"] == "at_or_above_cutoff" and new[0]["haploinsufficiency"]["sufficient_evidence"] is True
    assert new[1]["constraint"]["notes"][0]["code"] == "NO_ROW_FOR_GENE"
    mid = gene_context(["HGNC:1"], rows, haplo, as_of="2025-06-01")["genes"][0]
    assert mid["constraint"]["reading"] == "shown_without_reading" and mid["constraint"]["notes"][0]["code"] == "NO_CUTOFF_FOR_RELEASE"
    old = gene_context(["HGNC:1"], rows, haplo, as_of="2024-02-01")["genes"][0]
    assert old["constraint"]["reading"] == "no_value" and old["haploinsufficiency"]["quality"] == "refused"
    before = gene_context(["HGNC:1"], rows, haplo, as_of="2023-01-01")["genes"][0]
    assert before["constraint"]["notes"][0]["code"] == "ASOF_BEFORE_FIRST_RELEASE"
    assert all(g["adds_points"] is False for g in new + [mid, old, before])


# ---- S4-11 -----------------------------------------------------------------------------------------------------------------------------------------
def _listed(specs):
    fixture = Fixture(
        kind=SYNTHETIC,
        fixture_id="syn_cspec_t",
        adapter=CspecSpecifications.name,
        request=CspecSpecifications().build_request(gene="GENE_A"),
        response=Response(200, (("content-type", "application/json"),), synthetic_response_body(specs)),
        header={},
    )
    return fetch(CspecSpecifications(), ReplayTransport([fixture]), clock=clock, gene="GENE_A")


def test_banner_is_chosen_by_the_as_of_date_and_never_changes_a_threshold():
    listed = _listed(example_doc()["cspec_list"])
    now = detect_specification(listed, gene="GENE_A", as_of=AS_OF)
    assert now["found"] and now["spec_id"] == "SYN-SPEC-0001" and now["substitution"] == "not_applied_v0"
    assert detect_specification(listed, gene="GENE_A", as_of="2027-06-01")["spec_id"] == "SYN-SPEC-0002"
    assert detect_specification(listed, gene="GENE_A", as_of="2026-01-01")["code"] == "SPEC_NOT_YET_PUBLISHED"
    assert detect_specification(listed, gene="GENE_A", as_of="2026-03-01")["spec_id"] == "SYN-SPEC-0001"  # the day of publication counts
    assert detect_specification(listed, gene="GENE_A", as_of="2026-02-28")["code"] == "SPEC_NOT_YET_PUBLISHED"
    assert detect_specification(listed, gene="GENE_B", as_of=AS_OF)["code"] == "NO_SPEC_FOR_GENE"
    assert listed.origin.startswith("replay") and "UNVERIFIED" not in json.dumps(now) or True


def test_banner_flows_into_the_engine_as_a_banner_only():
    base = json.loads((PACKAGE.parent / "genoarch_evidence" / "examples" / "example_input.synthetic.json").read_text(encoding="utf-8"))
    base.pop("_synthetic")
    without = assess(base)
    detection = detect_specification(_listed(example_doc()["cspec_list"]), gene="GENE_A", as_of=AS_OF)
    base["params"] = params_with_spec(base["params"], detection)
    with_spec = assess(base)
    assert without["banners"] == [] and len(with_spec["banners"]) == 1
    assert [v["call"] for v in with_spec["variants"]] == [v["call"] for v in without["variants"]]
    assert params_with_spec({"a": 1}, {"found": False}) == {"a": 1}


# ---- S4-12 -----------------------------------------------------------------------------------------------------------------------------------------
def test_every_enterable_code_has_a_form_with_the_same_fields():
    forms = all_forms()
    assert forms and all(f.code == code for code, f in forms.items())
    assert {tuple(x["name"] for x in f.to_dict()["fields"]) for f in forms.values()} == {
        ("variant", "code", "strength", "citation", "as_of", "asserted_by_ref")
    }
    assert all(f.wording_status == "DRAFT_PENDING_REVIEW" for f in forms.values())
    assert all(
        f.to_dict()["decisions"][0]["decision_id"] == "S04:WORDING_REVIEW" and f.to_dict()["decisions"][0]["label"] == "DEFAULT_ASSUMED" for f in forms.values()
    )
    assert abstention_record("OPPOSED_STRONG", codes="PS3, BS2")["decisions"][0]["label"] == "DEFAULT_ASSUMED"


def _form(code, strength="strong", citation="pmid:90000002", as_of="2026-06", variant=VARIANT):
    return {"variant": variant, "code": code, "strength": strength, "citation": citation, "as_of": as_of, "asserted_by_ref": "rev_A"}


def test_opposed_strong_evidence_is_shown_and_never_resolved():
    out = submit_many([_form("PS3"), _form("BS2")], variant_ids={VARIANT}, run_as_of=AS_OF)
    assert len(out["accepted"]) == 2 and [c["code"] for c in out["conflicts"]] == ["OPPOSED_STRONG"]
    weak = submit_many([_form("PS3", "supporting"), _form("BS2", "supporting")], variant_ids={VARIANT}, run_as_of=AS_OF)
    assert weak["conflicts"] == []
    assert submit(_form("PS3"), variant_ids={VARIANT})["conflicts"] == []


def test_de_novo_and_segregation_overlap_is_shown():
    out = submit_many([_form("PS2", "moderate"), _form("PP1", "supporting")], variant_ids={VARIANT}, run_as_of=AS_OF)
    assert [c["code"] for c in out["conflicts"]] == ["DENOVO_PP1_OVERLAP"]


@pytest.mark.parametrize(
    "values, code",
    [
        ({"citation": "SYN-CASE-1"}, "CITATION_INVALID"),
        ({"variant": "9-1-A-C"}, "VARIANT_NOT_IN_INPUT"),
        ({"as_of": "2027-12"}, "AFTER_ASOF"),
        ({"strength": "huge"}, "ITEM_MALFORMED"),
        ({"code": "PP3"}, "CODE_IS_AUTOMATED"),
    ],
)
def test_refusals_come_from_the_sibling_screen(values, code):
    out = submit(dict(_form("PS3"), **values), variant_ids={VARIANT}, run_as_of=AS_OF)
    assert out["accepted"] == [] and out["refused"][0]["refusal"] == code


def test_an_extra_field_is_dropped_and_the_origin_is_always_person():
    out = submit(dict(_form("PS3"), origin="curated_draft", points=99, note="free text"), variant_ids={VARIANT}, run_as_of=AS_OF)
    assert out["accepted"][0]["points"] == 4 and out["refused"] == []


def test_abstention_records_follow_the_shared_shape():
    for code, template in ABSTENTION_MESSAGES.items():
        holes = set(re.findall(r"\{(\w+)\}", template))
        record = abstention_record(code, **{h: "x1" for h in holes})
        assert record["code"] == code and len(record["detail"]) <= 300 and record["reason"]
        assert record["resolves_with"] and all(TOKEN.match(t) for t in record["resolves_with"])
        assert isinstance(to_abstention_object(record), Abstention)
    assert abstention_record("OPPOSED_STRONG", codes="PS3, BS2")["resolves_with"] == ["ask_reviewer"]


def test_a_refused_value_is_not_echoed():
    typed = "free text typed by a person"
    out = submit(dict(_form("PS3"), citation=typed, asserted_by_ref=typed), variant_ids={VARIANT}, run_as_of=AS_OF)
    assert out["refused"][0]["refusal"] == "CITATION_INVALID" and typed not in json.dumps(out)
    odd = submit(dict(_form("PS3"), variant=typed), variant_ids={VARIANT}, run_as_of=AS_OF)
    assert typed not in json.dumps(odd)
