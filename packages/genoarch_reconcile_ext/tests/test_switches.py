"""One test per switchable decision: the other value must change the output. A new decision with `switch_tested` must add its row here (the last test
checks the two lists agree)."""

from datetime import date

import pytest
from _ext_util import EXAMPLES, certificate, load, s05_input, s05_resources
from genoarch_reconcile import S5bInput, reconcile
from genoarch_reconcile.models_sb5 import Attestations
from genoarch_reconcile_ext import amendments, contract, defaults, gateplan, handoff, intake6a, looks, mavedb, sidecar, wording

D = defaults.DEFAULT_SETTINGS


def other(**changes):
    return D.model_copy(update=changes)


def t1(s):
    return contract.registration_text(contract.a10_registration(s))


def t8(s):
    from genoarch_reconcile_ext.walkthrough import synthetic_cases

    r = gateplan.resplit_check(synthetic_cases(120, 2), 0.1, [0.7, 0.8, 0.9], settings=s.model_copy(update={"n_resplits": min(s.n_resplits, 10)}))
    return (gateplan.plan_digest(gateplan.default_plan(s)), r.default_assumed)


def t10(s):
    base = reconcile(s05_input(), s05_resources(), certificate())
    forced = base.model_copy(
        update={
            "output": base.output.model_copy(update={"mode": "phenotype_only"}),
            "flags": [*base.flags, "NO_VCF_ASK_FOR_ONE"],
            "message": "Ranked list of candidate diseases.",
        }
    )
    return wording.with_vcf_ask(forced, s).text


def d1(s):
    rows = sidecar.parse_hpoa((EXAMPLES / "hpoa_slice.synthetic.tsv").read_text(encoding="utf-8"))
    return sidecar.build_sidecar(rows, annotation_release="R", settings=s).counts["kept"]


def d2(s):
    out = handoff.rank_with_defaults(S5bInput(**load("s5b.input.synthetic.json"))).output
    return [(x.gain, x.gain_basis) for x in amendments.from_5b(out, s)]


def d4(s):
    inp = S5bInput(**load("s5b.input.synthetic.json")).model_copy(update={"cost_weights": {"C0": 1.0, "C1": 100.0, "C2": 5.0, "C3": 1.0, "C4": 100.0}})
    return [x.id for x in handoff.rank_with_defaults(inp, s).output.ranked]


def d5(s):
    rows, _ = intake6a.parse_upload((EXAMPLES / "assay_upload.synthetic.csv").read_text(encoding="utf-8"))
    ok = Attestations(human_confirmed=True, mechanism_match=True, assay_class_applicable=True, controls_independent=True)
    inp = intake6a.build_input(
        rows,
        case_id="C",
        knowledge_asof=date(2026, 12, 23),
        case_transcript="NM_SYNTH0002.1",
        case_hgvs_p="p.Arg123Cys",
        attestations={"SYNTH-U1": ok},
        all_results_entered=True,
    )
    return len(intake6a.run_intake(inp, s).pending)


def d6(s):
    snap = mavedb.parse_snapshot(
        (EXAMPLES / "score_snapshot.synthetic.json").read_text(encoding="utf-8").replace("{", '{"x_marker": 1,', 1).replace('"x_marker": 1,', "")
    )
    return mavedb.gate(snap.model_copy(update={"fixture": True}), s).allowed


def d7(s):
    g = reconcile(s05_input(), s05_resources(), certificate()).output.gate
    led = looks.record_run(looks.record_run(looks.new_ledger("C", s), g, "run-1"), g, "run-2")
    return (len(led.runs), looks.looks_report(led, s).warning)


SWITCHES = {
    "S05-T1": (t1, other(propose_inseparable_reason=False)),
    "S05-T8": (t8, other(delta=0.2)),
    "S05-T10": (t10, other(append_vcf_ask=False)),
    "SB5-D1": (d1, other(iea_policy_local="exclude")),
    "SB5-D2": (d2, other(gain_basis="bayes_bits")),
    "SB5-D4": (d4, other(ordering="gain_per_cost")),
    "SB5-D5": (d5, other(draft_lane="none")),
    "SB5-D6": (d6, other(mavedb_path="snapshot")),
    "SB5-D7": (d7, other(looks_policy="off")),
}


@pytest.mark.parametrize("decision_id", sorted(SWITCHES))
def test_the_other_value_changes_the_output(decision_id):
    fn, alt = SWITCHES[decision_id]
    assert fn(D) != fn(alt), decision_id
    assert fn(D) == fn(D), decision_id  # and the default is stable


def test_the_switch_table_covers_exactly_the_decisions_that_claim_a_switch():
    assert set(SWITCHES) == {d.decision_id for d in defaults.DECISIONS if d.switch_tested}
    structural = {d.decision_id for d in defaults.DECISIONS if not d.switch_tested}
    assert structural == {"S05-T2", "SB5-D3", "SB5-D8"}
    for sid in structural:
        assert defaults.assumed(sid)[0]["setting"] is None


def test_every_setting_belongs_to_a_decision_that_has_a_switch_row_or_a_reason():
    covered = {s for d in defaults.DECISIONS if d.switch_tested for s in d.settings}
    assert covered == set(defaults.ExtSettings.model_fields)
