"""Property tests (hypothesis, fixed derivation, no database): tightening never loosens, the gate never raises or allows garbage, outputs are
deterministic, and every single-field tamper of a stored chain or a signed profile is detected.

"Monotonic tightening": a record or a deployment profile that permits less (a lower egress ceiling, fewer processors, fewer purposes, a lower
sharing level, a shorter or lower retention, a lower model level, E3 off, fewer server-side classes, more restrictive DUO terms or fewer approved
parties) never turns a deny into an allow, and never lowers the severity of any decision (allow < allow_with_conditions < needs_human < deny).
Removing a DUO restriction legitimately loosens; this file does not test that direction. One documented exception is pinned by name below: a DUO
term the gate does not know sends a case that has no research permission to a human instead of a flat denial.
"""

from __future__ import annotations

import copy
import functools
import json
from dataclasses import dataclass, replace
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

import genoarch_gov as gov
import pytest
from genoarch_gov import duo
from hypothesis import given, settings
from hypothesis import strategies as st

from ._helpers import ALL_ACTIONS, NOW, TEST_KEY_PLACEHOLDER, att, duo_item, finalize, load_example

OTHER_KEY_PLACEHOLDER = b"YOUR_OTHER_KEY_HERE_NOT_A_SECRET"
BASE = load_example("cgr_c1_institution_hosted")  # a valid hosted-by-institution C1 case: no hosted-public caps (INV-06, INV-07) apply
EGRESS = ("E0", "E1", "E2", "E3")
MODELS = ("none", "local_only", "platform_hosted", "third_party_hosted")
RETENTION = ("R0", "R1", "R2")
RETENTION_MAX = (0, 30, 365)
PROCESSORS = ("gnomad", "clinvar", "platform_worker")
MODIFIERS = ("PUB", "COL", "RTN", "MOR", "TS", "US", "PS", "IS", "GS", "IRB", "NCU", "NPU", "GSO", "RS", "NMDS", "NPOA", "NPUNCU")
PERMISSIONS = ("NRES", "GRU", "HMB", "DS")
USERS = ("usr_synth00001", "usr_synth00002")
PROJECTS = ("prj_synth00001", "prj_synth00002")
INSTITUTIONS = ("org_synth00001", "org_synth00002")
REGIONS = ("US", "EU")
DISEASES = ("SYNTH:0001", "SYNTH:0002")
SECTORS = ("academic_nonprofit", "unknown", "commercial_org")
CLASSES = ("C0", "C1", "C2", "C3")
VALID_TO_DATES = (None, "2026-12-01", "2026-12-22", "2026-12-30", "2027-06-30")


@dataclass(frozen=True)
class Spec:
    """The knobs of a synthetic C1 case that the gate reads. `ceiling` and `model` obey INV-16 (a hosted model needs E3) after `norm`."""

    ceiling: int = 3
    model: int = 3
    processors: tuple = PROCESSORS
    retention_class: int = 2
    purge_days: int = 365
    research: bool = True
    ancestry: bool = True
    drug: bool = True
    method: bool = True
    reanalysis: bool = True
    sharing: int = 2
    permission: str = "GRU"
    modifiers: tuple = ()
    users: tuple = USERS
    projects: tuple = PROJECTS
    institutions: tuple = INSTITUTIONS
    regions: tuple = REGIONS
    diseases: tuple = DISEASES
    valid_to: Optional[str] = None
    sector: str = "academic_nonprofit"
    commercial: bool = False
    genotype: bool = True
    basis: str = "irb_approved"


def norm(spec: Spec) -> Spec:
    """Make the spec a valid record: a hosted model carries E3 (INV-16); retention days sit inside the class range (INV-08); at most 12 modifiers."""
    spec = replace(spec, ceiling=3 if spec.model >= 2 else spec.ceiling, modifiers=spec.modifiers[:12])  # the schema allows 12 modifiers per DUO item
    days = 0 if spec.retention_class == 0 else min(max(spec.purge_days, 1), RETENTION_MAX[spec.retention_class])
    return replace(spec, purge_days=days)


def build(spec: Spec) -> dict[str, Any]:
    rec = copy.deepcopy(BASE)
    rec["egress_ceiling"] = EGRESS[spec.ceiling]
    rec["generative_model_use"] = MODELS[spec.model]
    rec["processors_allowed"] = sorted(spec.processors)
    rec["retention"] = {"class": RETENTION[spec.retention_class], "determination_ref": "SYNTH-RETDET-0009", "purge_after_days": spec.purge_days}
    uses = rec["platform_uses"]
    uses.update(research=spec.research, ancestry_stratification=spec.ancestry, drug_development_research=spec.drug, method_development=spec.method)
    uses.update(reanalysis_watch=spec.reanalysis, sharing_level=spec.sharing, operator_protocol_ref="SYNTH-PROTO-0001")
    rec["legal_basis"]["basis"] = spec.basis
    rec["legal_basis"]["consent_elements"]["data_sharing"] = "yes"
    rec["attestations"] = rec["attestations"] + [att(2, "level1_terms"), att(3, "level2_phenotype_variant")]
    rec["use_limits"]["duo"] = [duo_item(duo.ID_OF[spec.permission], *[duo.ID_OF[m] for m in spec.modifiers])]
    rec["use_limits"]["params"].update(
        users=list(spec.users),
        projects=list(spec.projects),
        institutions=list(spec.institutions),
        regions=list(spec.regions),
        disease_ids=list(spec.diseases),
        valid_to=spec.valid_to,
        moratorium_until="2027-01-31",
    )
    rec["licence"]["use_sector"] = spec.sector
    rec["operator"]["operator_profile"] = "commercial" if spec.commercial else "non_commercial_org"
    rec["contains"]["genotype_data"] = spec.genotype
    return finalize(rec)


@functools.lru_cache(maxsize=4096)
def built(spec: Spec) -> dict[str, Any]:
    """Cached; the gate never edits the record it is given, and no test edits what this returns."""
    return build(norm(spec))


def valid(raw: dict[str, Any]) -> bool:
    return gov.load_record(raw)[0] is not None


# ---- strategies ---------------------------------------------------------------------------------------------------------------------


def subset_of(items: tuple) -> st.SearchStrategy:
    return st.lists(st.sampled_from(items), unique=True, max_size=len(items)).map(lambda chosen: tuple(x for x in items if x in chosen))


@st.composite
def specs(draw) -> Spec:
    return norm(
        Spec(
            ceiling=draw(st.integers(0, 3)),
            model=draw(st.integers(0, 3)),
            processors=draw(subset_of(PROCESSORS)),
            retention_class=draw(st.integers(0, 2)),
            purge_days=draw(st.integers(0, 400)),
            research=draw(st.booleans()),
            ancestry=draw(st.booleans()),
            drug=draw(st.booleans()),
            method=draw(st.booleans()),
            reanalysis=draw(st.booleans()),
            sharing=draw(st.integers(0, 2)),
            permission=draw(st.sampled_from(PERMISSIONS)),
            modifiers=tuple(draw(st.lists(st.sampled_from(MODIFIERS), unique=True, max_size=4))),
            users=draw(subset_of(USERS)),
            projects=draw(subset_of(PROJECTS)),
            institutions=draw(subset_of(INSTITUTIONS)),
            regions=draw(subset_of(REGIONS)),
            diseases=draw(subset_of(DISEASES)),
            valid_to=draw(st.sampled_from(VALID_TO_DATES)),
            sector=draw(st.sampled_from(SECTORS)),
            commercial=draw(st.booleans()),
            genotype=draw(st.booleans()),
            basis=draw(st.sampled_from(("irb_approved", "irb_exempt_determination"))),
        )
    )


@st.composite
def profiles(draw) -> gov.DeploymentProfile:
    return gov.DeploymentProfile(
        name="property_profile",
        e3_enabled=draw(st.booleans()),
        server_side_classes=frozenset(draw(subset_of(CLASSES))),
        operator_submission_use=draw(st.sampled_from(("never_until_protocol_approved", "per_case_opt_in"))),
        retention_model=draw(st.sampled_from(("a", "b"))),
    )


@st.composite
def requests(draw) -> dict[str, Any]:
    """One bag of request facts; the gate reads only the fields its action needs, and each of them is drawn from values near the record's."""
    ctx = {
        "level": draw(st.sampled_from(EGRESS)),
        "processor": draw(st.sampled_from(PROCESSORS + ("unlisted_api",))),
        "where": draw(st.sampled_from(("local", "server"))),
        "ttl_days": draw(st.one_of(st.none(), st.integers(0, 400))),
        "tier_cap_days": draw(st.one_of(st.none(), st.integers(0, 400))),
        "kind": draw(st.sampled_from(("local_only", "platform_hosted", "third_party_hosted"))),
        "purpose": draw(st.sampled_from(gov.PURPOSES)),
        "licence_class": draw(st.sampled_from(("A", "B", "C", "D"))),
        "noncommercial_only": draw(st.booleans()),
        "human_accepted_terms": draw(st.booleans()),
        "sharing_level": draw(st.integers(0, 3)),
        "to_class": draw(st.sampled_from(CLASSES)),
        "fresh_attestation": draw(st.booleans()),
        "disease_ids": draw(subset_of(DISEASES)),
        "user_id": draw(st.one_of(st.none(), st.sampled_from(USERS))),
        "project_id": draw(st.one_of(st.none(), st.sampled_from(PROJECTS))),
        "institution_id": draw(st.one_of(st.none(), st.sampled_from(INSTITUTIONS))),
        "processing_region": draw(st.one_of(st.none(), st.sampled_from(REGIONS + ("JP",)))),
    }
    return {key: value for key, value in ctx.items() if value is not None}


# ---- tightening operations: (spec, profile, k) -> (spec, profile); k is a drawn integer that picks how much to tighten ----------------------


def _keep(items: tuple, k: int) -> tuple:
    """The items whose bit is set in k (k = 0 keeps nothing; an all-ones k keeps everything)."""
    return tuple(item for index, item in enumerate(items) if (k >> index) & 1)


def op_ceiling(s: Spec, p: gov.DeploymentProfile, k: int):
    new = k % (s.ceiling + 1)
    return replace(s, ceiling=new, model=s.model if new == 3 else min(s.model, 1)), p


def op_model(s, p, k):
    return replace(s, model=k % (s.model + 1)), p


def op_processors(s, p, k):
    return replace(s, processors=_keep(s.processors, k)), p


def op_purposes(s, p, k):
    flags = (s.research, s.ancestry, s.drug, s.method, s.reanalysis)
    kept = [flag and bool((k >> index) & 1) for index, flag in enumerate(flags)]
    return replace(s, research=kept[0], ancestry=kept[1], drug=kept[2], method=kept[3], reanalysis=kept[4]), p


def op_sharing(s, p, k):
    return replace(s, sharing=k % (s.sharing + 1)), p


def op_retention(s, p, k):
    new_class = k % (s.retention_class + 1)
    if new_class == s.retention_class:
        return replace(s, purge_days=1 + (k // 3) % max(s.purge_days, 1)), p
    return replace(s, retention_class=new_class, purge_days=min(s.purge_days, RETENTION_MAX[new_class])), p


def op_duo_terms(s, p, k):
    added = tuple(m for index, m in enumerate(MODIFIERS) if m not in s.modifiers and (k >> index) & 1)
    return replace(s, modifiers=s.modifiers + added), p


def _earlier(valid_to: Optional[str], k: int) -> Optional[str]:
    """An end date no later than `valid_to` (None stays None: moving from no date to a date would send a human decision to an allow)."""
    if valid_to is None:
        return None
    options = [day for day in VALID_TO_DATES[1:] if day <= valid_to]
    return options[k % len(options)]


def op_duo_parties(s, p, k):
    return replace(
        s,
        users=_keep(s.users, k),
        projects=_keep(s.projects, k >> 2),
        institutions=_keep(s.institutions, k >> 4),
        regions=_keep(s.regions, k >> 6),
        diseases=_keep(s.diseases, k >> 8),
        valid_to=_earlier(s.valid_to, k >> 10),
    ), p


def op_sector(s, p, k):
    return replace(s, sector=SECTORS[max(SECTORS.index(s.sector), k % 3)]), p


def op_operator_commercial(s, p, k):
    return replace(s, commercial=True), p


def op_genotype(s, p, k):
    return replace(s, genotype=False), p


def op_basis(s, p, k):
    return (replace(s, basis="irb_exempt_determination") if k % 2 else s), p


def op_e3_off(s, p, k):
    return s, p.with_changes(e3_enabled=False)


def op_server_classes(s, p, k):
    return s, p.with_changes(server_side_classes=frozenset(_keep(tuple(sorted(p.server_side_classes)), k)))


def op_submission_use(s, p, k):
    return s, p.with_changes(operator_submission_use="never" if k % 2 else "aggregate_counts_only")


def op_retention_model(s, p, k):
    return s, p.with_changes(retention_model="b")


def op_deployment_operator(s, p, k):
    operator = gov.default_operator_profile("usr_synth00001", "2026-12-01T09:00:00Z")
    return s, p.with_changes(operator=operator.model_copy(update={"operator_profile": "commercial", "charged": True}))


OPS = {
    "ceiling": op_ceiling,
    "model": op_model,
    "processors": op_processors,
    "purposes": op_purposes,
    "sharing": op_sharing,
    "retention": op_retention,
    "duo_terms": op_duo_terms,
    "duo_parties": op_duo_parties,
    "sector": op_sector,
    "operator_commercial": op_operator_commercial,
    "genotype": op_genotype,
    "basis": op_basis,
    "e3_off": op_e3_off,
    "server_classes": op_server_classes,
    "submission_use": op_submission_use,
    "retention_model": op_retention_model,
    "deployment_operator": op_deployment_operator,
}
RECORD_OPS = (
    "ceiling",
    "model",
    "processors",
    "purposes",
    "sharing",
    "retention",
    "duo_terms",
    "duo_parties",
    "sector",
    "operator_commercial",
    "genotype",
    "basis",
)
NO_DUO_RECORD_OPS = tuple(name for name in RECORD_OPS if not name.startswith("duo_"))


def apply_ops(spec: Spec, profile: gov.DeploymentProfile, ops) -> tuple[Spec, gov.DeploymentProfile]:
    for name, k in ops:
        spec, profile = OPS[name](spec, profile, k)
        spec = norm(spec)
    return spec, profile


def decide_all(raw: dict[str, Any], ctx: dict[str, Any], profile: gov.DeploymentProfile) -> dict[str, gov.Decision]:
    return {action: gov.check(raw, action, ctx, profile, now=NOW) for action in ALL_ACTIONS}


def assert_not_looser(loose: dict[str, gov.Decision], tight: dict[str, gov.Decision]) -> None:
    for action in ALL_ACTIONS:
        assert tight[action].rank >= loose[action].rank, (action, loose[action].verdict, tight[action].verdict)
        if loose[action].denied:
            assert tight[action].denied, action


op_lists = st.lists(st.tuples(st.sampled_from(sorted(OPS)), st.integers(0, 2**17 - 1)), min_size=1, max_size=4)


# ---- the records the strategies build are valid, so the properties below are not vacuous ------------------------------------------


@settings(max_examples=120)
@given(spec=specs())
def test_every_generated_record_is_a_valid_record(spec):
    assert valid(built(spec))


@settings(max_examples=80)
@given(spec=specs(), profile=profiles(), ops=op_lists)
def test_every_tightened_record_and_profile_is_still_valid(spec, profile, ops):
    tight_spec, tight_profile = apply_ops(spec, profile, ops)
    assert valid(built(tight_spec)) and isinstance(tight_profile, gov.DeploymentProfile)


# ---- monotonic tightening -------------------------------------------------------------------------------------------------------------


@settings(max_examples=150)
@given(spec=specs(), profile=profiles(), ops=op_lists, ctx=requests())
def test_tightening_never_loosens_any_decision(spec, profile, ops, ctx):
    tight_spec, tight_profile = apply_ops(spec, profile, ops)
    assert_not_looser(decide_all(built(spec), ctx, profile), decide_all(built(tight_spec), ctx, tight_profile))


@pytest.mark.parametrize("name", sorted(OPS))
@settings(max_examples=25)
@given(spec=specs(), profile=profiles(), k=st.integers(0, 2**17 - 1), ctx=requests())
def test_each_tightening_on_its_own_never_loosens(name, spec, profile, k, ctx):
    tight_spec, tight_profile = apply_ops(spec, profile, [(name, k)])
    assert_not_looser(decide_all(built(spec), ctx, profile), decide_all(built(tight_spec), ctx, tight_profile))


@settings(max_examples=60)
@given(spec=specs(), profile=profiles(), ops=op_lists, ctx=requests())
def test_a_denied_request_stays_denied_under_any_further_tightening(spec, profile, ops, ctx):
    middle_spec, middle_profile = apply_ops(spec, profile, ops[:1])
    final_spec, final_profile = apply_ops(middle_spec, middle_profile, ops[1:])
    first = decide_all(built(middle_spec), ctx, middle_profile)
    last = decide_all(built(final_spec), ctx, final_profile)
    assert_not_looser(first, last)


# A deterministic grid that proves the properties above are not vacuous: for each tightening there is a request that goes from permitted to refused.
RICH_OPEN = norm(Spec())
RICH_DUO = norm(Spec(permission="NRES", modifiers=("US", "PS", "IS", "GS", "TS", "NPU", "NCU", "GSO", "IRB"), valid_to="2027-06-30"))
PARTY = {
    "user_id": "usr_synth00001",
    "project_id": "prj_synth00001",
    "institution_id": "org_synth00001",
    "processing_region": "US",
    "disease_ids": ["SYNTH:0001"],
}
GRID: list[tuple[str, dict[str, Any]]] = (
    [("egress", dict(PARTY, level=level, processor=p)) for level in EGRESS for p in ("gnomad", "unlisted_api")]
    + [("persistence", dict(PARTY, where="server", ttl_days=ttl)) for ttl in (None, 20, 200)]
    + [("model_call", dict(PARTY, kind=kind)) for kind in ("local_only", "platform_hosted", "third_party_hosted")]
    + [("purpose", dict(PARTY, purpose=name)) for name in gov.PURPOSES]
    + [("licence_use", dict(PARTY, licence_class=c, noncommercial_only=True, human_accepted_terms=True)) for c in ("A", "B", "D")]
    + [("export", dict(PARTY, sharing_level=level)) for level in (1, 2)]
)


@pytest.mark.parametrize("name", sorted(OPS))
def test_every_tightening_makes_some_permitted_request_stricter_and_none_looser(name):
    flips = 0
    open_profile = gov.DeploymentProfile(name="grid_profile", e3_enabled=True, server_side_classes=frozenset(CLASSES), retention_model="a")
    for spec in (RICH_OPEN, RICH_DUO):
        for k in (0, 1, 2**17 - 1):
            tight_spec, tight_profile = apply_ops(spec, open_profile, [(name, k)])
            assert valid(built(tight_spec))
            for action, ctx in GRID:
                before = gov.check(built(spec), action, ctx, open_profile, now=NOW)
                after = gov.check(built(tight_spec), action, ctx, tight_profile, now=NOW)
                assert after.rank >= before.rank, (name, k, action)
                flips += after.rank > before.rank
    assert flips > 0, "this tightening never changed a decision in the grid, so the properties would pass without testing it"


def test_the_rich_cases_start_with_permitted_requests_so_the_grid_has_something_to_tighten():
    open_profile = gov.DeploymentProfile(name="grid_profile", e3_enabled=True, server_side_classes=frozenset(CLASSES), retention_model="a")
    for spec in (RICH_OPEN, RICH_DUO):
        decisions = [gov.check(built(spec), action, ctx, open_profile, now=NOW) for action, ctx in GRID]
        assert sum(d.allowed for d in decisions) >= 12


def test_an_unknown_duo_term_may_turn_a_flat_denial_into_a_human_review_but_never_into_an_allow():
    """The one documented exception to "adding a term never loosens": with no research permission an unknown term may be that permission."""
    only_other = build(norm(replace(RICH_OPEN, permission="GRU")))
    only_other["use_limits"]["duo"] = [duo_item(duo.ID_OF["POA"])]
    finalize(only_other)
    flat = gov.check(only_other, "purpose", {"purpose": "research"}, gov.INSTITUTION_PROFILE, now=NOW)
    assert flat.denied and flat.code is not None and flat.code.value == "GOV_DUO_NO_PERMISSION"
    with_unknown = copy.deepcopy(only_other)
    with_unknown["use_limits"]["duo"][0]["modifiers"].append({"id": "DUO:0009999"})
    finalize(with_unknown)
    reviewed = gov.check(with_unknown, "purpose", {"purpose": "research"}, gov.INSTITUTION_PROFILE, now=NOW)
    assert reviewed.needs_human and not reviewed.allowed


@settings(max_examples=60)
@given(spec=specs(), profile=profiles(), ops=op_lists)
def test_a_tightened_version_is_a_narrowing_amendment_unless_it_changes_the_use_limits(spec, profile, ops):
    tight_spec, _ = apply_ops(spec, profile, [(name, k) for name, k in ops if name in RECORD_OPS])
    old, new = built(spec), copy.deepcopy(built(tight_spec))
    new["record_version"], new["audit"]["prev_hash"] = 2, old["audit"]["entry_hash"]
    finalize(new)
    found = gov.widened(old, new)
    if old["use_limits"] != new["use_limits"]:
        assert "use_limits_changed" in found
    if not found:
        decision = gov.check_amendment(old, new, now=NOW)
        assert decision.allowed and decision.conditions == ("narrowing_takes_effect_immediately",)
    elif old["use_limits"] == new["use_limits"]:
        raise AssertionError("a tightening that leaves the use limits alone was reported as a widening: " + ",".join(found))


@settings(max_examples=80)
@given(spec=specs())
def test_a_version_never_widens_itself(spec):
    raw = built(spec)
    assert gov.widened(raw, raw) == []


# ---- the time window and the record status come before everything else ------------------------------------------------------------------


@settings(max_examples=100)
@given(spec=specs(), day=st.integers(-400, 1200), action=st.sampled_from(ALL_ACTIONS), ctx=requests())
def test_outside_the_ethics_window_every_action_is_denied_for_the_window(spec, day, action, ctx):
    now = datetime(2025, 1, 1, 12, 0, 0, tzinfo=timezone.utc) + timedelta(days=day)
    decision = gov.check(built(spec), action, ctx, gov.INSTITUTION_PROFILE, now=now)
    window = BASE["legal_basis"]
    code = decision.code.value if decision.code else None
    if now.date().isoformat() < window["valid_from"]:
        assert code == "GOV_NOT_YET_VALID"
    elif now.date().isoformat() > window["valid_to"]:
        assert code == "GOV_EXPIRED" and decision.reason.startswith("ethics determination")
    else:
        assert code != "GOV_NOT_YET_VALID" and (code != "GOV_EXPIRED" or decision.reason == "time limit on use has passed")


# ---- the gate never raises and never allows what it cannot read --------------------------------------------------------------------------

json_values = st.recursive(
    st.none() | st.booleans() | st.integers() | st.floats() | st.text(max_size=20),
    lambda children: st.lists(children, max_size=3) | st.dictionaries(st.text(max_size=8), children, max_size=4),
    max_leaves=12,
)


@settings(max_examples=200)
@given(record=json_values, action=json_values, ctx=json_values, profile=json_values)
def test_arbitrary_input_is_denied_and_never_raises(record, action, ctx, profile):
    decision = gov.check(record, action, ctx, profile, now=NOW)
    assert isinstance(decision, gov.Decision) and decision.denied and decision.code is not None
    json.loads(decision.to_json())


@settings(max_examples=150)
@given(action=json_values, ctx=json_values, profile=json_values)
def test_arbitrary_action_context_and_profile_never_raise_and_an_unknown_action_is_never_allowed(action, ctx, profile):
    decision = gov.check(built(RICH_OPEN), action, ctx, profile, now=NOW)
    assert isinstance(decision, gov.Decision)
    if not (isinstance(action, str) and action in ALL_ACTIONS):
        assert decision.denied and decision.code is not None and decision.code.value in ("GOV_UNKNOWN_ACTION", "GOV_DEPLOYMENT_OFF")


@settings(max_examples=100)
@given(now=st.one_of(st.integers(), st.text(max_size=12), st.datetimes()))
def test_a_clock_that_is_not_timezone_aware_is_refused(now):
    decision = gov.check(built(RICH_OPEN), "purpose", {"purpose": "research"}, gov.INSTITUTION_PROFILE, now=now)
    assert decision.denied and decision.code is not None and decision.code.value == "GOV_UNKNOWN_ACTION"


@settings(max_examples=100)
@given(spec=specs(), field=st.sampled_from(("egress_ceiling", "status", "data_class", "generative_model_use", "record_version", "case_id", "created_at")))
def test_changing_a_field_without_resealing_is_a_hash_mismatch_for_every_action(spec, field):
    raw = copy.deepcopy(built(spec))
    raw[field] = {
        "egress_ceiling": "E0",
        "status": "closed",
        "data_class": "C0",
        "generative_model_use": "none",
        "record_version": 77,
        "case_id": "case_synth99999",
        "created_at": "2030-01-01T00:00:00Z",
    }[field]
    if raw[field] == built(spec)[field]:
        return
    for action in ALL_ACTIONS:
        decision = gov.check(raw, action, {}, gov.INSTITUTION_PROFILE, now=NOW)
        assert decision.denied and decision.code is not None and decision.code.value == "GOV_HASH_MISMATCH"


# ---- determinism --------------------------------------------------------------------------------------------------------------------


def reverse_keys(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: reverse_keys(value[key]) for key in reversed(list(value))}
    if isinstance(value, list):
        return [reverse_keys(item) for item in value]
    return value


@settings(max_examples=100)
@given(spec=specs(), profile=profiles(), ctx=requests(), action=st.sampled_from(ALL_ACTIONS))
def test_a_decision_is_the_same_every_time_and_does_not_depend_on_key_order(spec, profile, ctx, action):
    raw = built(spec)
    first = gov.check(raw, action, ctx, profile, now=NOW)
    again = gov.check(copy.deepcopy(raw), action, dict(ctx), profile, now=NOW)
    shuffled = gov.check(reverse_keys(raw), action, reverse_keys(ctx), profile, now=NOW)
    assert first == again == shuffled
    assert first.to_json() == again.to_json() == shuffled.to_json()
    assert json.loads(first.to_json()) == first.as_dict()


@settings(max_examples=100)
@given(spec=specs(), profile=profiles(), ctx=requests(), action=st.sampled_from(ALL_ACTIONS))
def test_a_decision_is_internally_consistent(spec, profile, ctx, action):
    decision = gov.check(built(spec), action, ctx, profile, now=NOW)
    assert decision.governance_hash == built(spec)["audit"]["entry_hash"] and decision.action is gov.Action(action)
    if decision.allowed:
        assert decision.code is None and decision.resolves_with is None and decision.message.startswith("Allowed")
    else:
        assert decision.code is not None and decision.message and decision.reason
    assert (decision.verdict is gov.Verdict.ALLOW) == (decision.allowed and not decision.conditions)


@settings(max_examples=60)
@given(spec=specs())
def test_the_stage_projection_holds_only_closed_values_and_the_record_hash(spec):
    raw = built(spec)
    view = gov.project(raw).as_dict()
    assert tuple(view) == gov.PROJECTION_FIELDS and view["governance_hash"] == raw["audit"]["entry_hash"]
    for name, value in view.items():
        if name == "governance_hash":
            assert isinstance(value, str) and len(value) == 64
        else:
            assert isinstance(value, (bool, int)) or value in {
                "active",
                "C0",
                "C1",
                "C2",
                "C3",
                "institution_hosted",
                "hosted_public",
                "local_only",
                "E0",
                "E1",
                "E2",
                "E3",
                "none",
                "platform_hosted",
                "third_party_hosted",
                "R0",
                "R1",
                "R2",
                "R3",
                "academic_nc",
                "byo",
                "open_only",
                "non_commercial_org",
                "commercial",
            }, (name, value)


# ---- the append-only chain: any single change is seen ---------------------------------------------------------------------------------


def leaf_paths(value: Any, path: tuple = ()) -> list[tuple]:
    if isinstance(value, dict):
        return [p for key in sorted(value) for p in leaf_paths(value[key], path + (key,))]
    if isinstance(value, list):
        return [p for index, item in enumerate(value) for p in leaf_paths(item, path + (index,))]
    return [path]


def change_leaf(raw: dict[str, Any], path: tuple) -> dict[str, Any]:
    out = copy.deepcopy(raw)
    holder = out
    for step in path[:-1]:
        holder = holder[step]
    old = holder[path[-1]]
    holder[path[-1]] = (not old) if isinstance(old, bool) else old + 1 if isinstance(old, int) else (old + "x") if isinstance(old, str) else "x"
    return out


def make_chain() -> list[dict[str, Any]]:
    from .test_chain import build_chain

    return build_chain()


CHAIN = make_chain()
CHAIN_PATHS = leaf_paths(CHAIN[0])


@settings(max_examples=200)
@given(index=st.integers(0, len(CHAIN) - 1), pick=st.integers(0, len(CHAIN_PATHS) - 1))
def test_changing_any_single_field_of_any_stored_version_breaks_the_chain(index, pick):
    paths = leaf_paths(CHAIN[index])
    path = paths[pick % len(paths)]
    forged = list(CHAIN)
    forged[index] = change_leaf(CHAIN[index], path)
    assert not gov.verify_chain(forged).ok


@settings(max_examples=200)
@given(index=st.integers(0, len(CHAIN) - 2), pick=st.integers(0, len(CHAIN_PATHS) - 1))
def test_a_forger_who_recomputes_the_hash_of_a_middle_version_still_breaks_the_link_to_the_next(index, pick):
    paths = [p for p in leaf_paths(CHAIN[index]) if p != ("audit", "entry_hash")]
    forged = list(CHAIN)
    forged[index] = finalize(change_leaf(CHAIN[index], paths[pick % len(paths)]))
    assert not gov.verify_chain(forged).ok


@settings(max_examples=100)
@given(pick=st.integers(0, len(CHAIN_PATHS) - 1))
def test_a_forged_last_version_is_caught_by_an_anchor_taken_earlier(pick):
    paths = [p for p in leaf_paths(CHAIN[-1]) if p != ("audit", "entry_hash")]
    forged = list(CHAIN[:-1]) + [finalize(change_leaf(CHAIN[-1], paths[pick % len(paths)]))]
    assert not gov.verify_chain(forged, anchor=gov.anchor_of(CHAIN)).ok


@settings(max_examples=60)
@given(cut=st.integers(1, len(CHAIN) - 1))
def test_cutting_versions_off_the_end_is_seen_with_an_anchor_and_not_without_one(cut):
    kept = CHAIN[:-cut]
    assert gov.verify_chain(kept).ok  # a shorter valid chain looks valid: that is why the anchor exists
    report = gov.verify_chain(kept, anchor=gov.anchor_of(CHAIN))
    assert not report.ok and [p.kind for p in report.problems] == ["truncated"]


@settings(max_examples=60)
@given(order=st.permutations(range(len(CHAIN))))
def test_any_other_order_of_the_versions_breaks_the_chain(order):
    if list(order) == list(range(len(CHAIN))):
        assert gov.verify_chain([CHAIN[i] for i in order]).ok
    else:
        assert not gov.verify_chain([CHAIN[i] for i in order]).ok


# ---- the signed operator profile -----------------------------------------------------------------------------------------------------

signed_times = st.datetimes(min_value=datetime(2020, 1, 1), max_value=datetime(2035, 1, 1)).map(lambda d: d.strftime("%Y-%m-%dT%H:%M:%SZ"))
operator_profiles = st.builds(
    gov.OperatorProfile,
    operator_profile=st.sampled_from(("non_commercial_org", "commercial")),
    charged=st.booleans(),
    profile_version=st.integers(1, 10000),
    signed_by=st.sampled_from(USERS),
    signed_at=signed_times,
)


@settings(max_examples=100)
@given(profile=operator_profiles)
def test_a_signed_profile_verifies_under_its_key_and_under_no_other(profile):
    signed = gov.sign_operator_profile(profile, TEST_KEY_PLACEHOLDER)
    assert gov.verify_operator_profile(signed, TEST_KEY_PLACEHOLDER) and gov.verify_operator_profile(signed.model_dump(mode="json"), TEST_KEY_PLACEHOLDER)
    assert not gov.verify_operator_profile(signed, OTHER_KEY_PLACEHOLDER)
    assert gov.operator_matches_record(profile, signed.profile_hash)


@settings(max_examples=150)
@given(profile=operator_profiles, field=st.sampled_from(("operator_profile", "charged", "profile_version", "signed_by", "signed_at")), spot=st.integers(0, 71))
def test_changing_any_signed_field_or_any_character_of_the_hash_or_signature_is_detected(profile, field, spot):
    data = gov.sign_operator_profile(profile, TEST_KEY_PLACEHOLDER).model_dump(mode="json")
    forged = copy.deepcopy(data)
    current = forged["profile"][field]
    replacements = {
        "operator_profile": lambda: "commercial" if current == "non_commercial_org" else "non_commercial_org",
        "charged": lambda: not current,
        "profile_version": lambda: current % 10000 + 1,
        "signed_by": lambda: USERS[1] if current == USERS[0] else USERS[0],
        "signed_at": lambda: "2036-01-01T00:00:00Z",
    }
    forged["profile"][field] = replacements[field]()
    assert not gov.verify_operator_profile(forged, TEST_KEY_PLACEHOLDER)
    for place in ("profile_hash", "signature"):
        text = data[place]
        index = spot % len(text)
        flipped = text[:index] + ("0" if text[index] != "0" else "1") + text[index + 1 :]
        assert not gov.verify_operator_profile(dict(data, **{place: flipped}), TEST_KEY_PLACEHOLDER)


@settings(max_examples=50)
@given(profile=operator_profiles)
def test_signing_is_deterministic_and_the_json_is_canonical(profile):
    first = gov.sign_operator_profile(profile, TEST_KEY_PLACEHOLDER)
    second = gov.sign_operator_profile(profile, TEST_KEY_PLACEHOLDER)
    assert first == second and first.to_json() == second.to_json()
    assert json.loads(first.to_json()) == first.model_dump(mode="json")
