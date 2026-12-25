"""Property tests: hash invariance, guard totality, chain integrity and the exact floor."""
import string
from datetime import date
from fractions import Fraction

from genoarch_runpolicy import LocalAuditChain, RunPolicy, alpha_floor, check_output, check_text, verify_chain
from genoarch_runpolicy.budget import floor_text
from hypothesis import given
from hypothesis import strategies as st

IDS = st.from_regex(r"[A-Z][A-Z0-9_]{1,12}", fullmatch=True)
DATES = st.dates(min_value=date(1990, 1, 1), max_value=date(2060, 12, 31)).map(lambda d: d.isoformat())
ALPHAS = st.sampled_from(["0.05", "0.10", "0.20", "stage_default"])
LETTERS = st.lists(st.sampled_from(["A", "B", "C", "D", "U"]), max_size=5)


@st.composite
def policies(draw):
    resources = draw(st.lists(IDS, unique=True, max_size=5))
    required = draw(st.lists(st.booleans(), min_size=len(resources), max_size=len(resources)))
    excluded = draw(st.lists(IDS.filter(lambda x: x not in resources), max_size=4))
    body = {"alpha": draw(ALPHAS), "carry_forward": draw(st.booleans()), "exclude": {"resource_ids": excluded, "licence_classes": draw(LETTERS)}}
    if draw(st.booleans()):
        body["asof"] = {"knowledge_asof": draw(DATES), "rule": draw(st.sampled_from(["on_or_before", "strictly_before"])),
                        "resources": [{"resource_id": r, "required": q} for r, q in zip(resources, required)]}
    return body


@given(policies(), st.randoms(use_true_random=False), st.text(alphabet=string.ascii_letters + " -", min_size=1, max_size=40))
def test_the_policy_hash_ignores_the_name_the_order_and_duplicates(body, rnd, name):
    first = RunPolicy.model_validate(body)
    shuffled = {**body, "exclude": {k: list(v) for k, v in body["exclude"].items()}}
    rnd.shuffle(shuffled["exclude"]["resource_ids"])
    rnd.shuffle(shuffled["exclude"]["licence_classes"])
    shuffled["exclude"]["licence_classes"] = shuffled["exclude"]["licence_classes"] + shuffled["exclude"]["licence_classes"][:1]  # a duplicate
    if "asof" in shuffled:
        resources = list(shuffled["asof"]["resources"])
        rnd.shuffle(resources)
        shuffled["asof"] = {**shuffled["asof"], "resources": resources}
    named = {**shuffled, "policy_name": name.strip() or "x"}
    second = RunPolicy.model_validate(named)
    assert first.policy_hash == second.policy_hash and len(first.policy_hash) == 64
    assert first.canonical() == second.canonical()


@given(policies(), policies())
def test_two_policies_with_different_content_get_different_hashes(a, b):
    pa, pb = RunPolicy.model_validate(a), RunPolicy.model_validate(b)
    assert (pa.normalised() == pb.normalised()) == (pa.policy_hash == pb.policy_hash)


@given(st.text(max_size=300))
def test_the_guard_never_raises_on_any_text_and_repeats_itself(text):
    assert check_text(text) == check_text(text)


JSONISH = st.recursive(
    st.none() | st.booleans() | st.integers() | st.floats(allow_nan=False) | st.text(max_size=40),
    lambda children: st.lists(children, max_size=4) | st.dictionaries(st.text(max_size=12), children, max_size=4),
    max_leaves=20,
)


@given(JSONISH)
def test_check_output_is_total_on_json_like_values_and_never_repeats_a_value_in_a_hit(value):
    result = check_output(value)
    assert result.passed == (not result.hits)
    assert all(set(hit.__dict__) == {"rule_id", "path"} for hit in result.hits)


@given(st.integers(min_value=0, max_value=100000), st.integers(min_value=1, max_value=999))
def test_the_floor_is_exactly_one_over_n_plus_one_and_the_comparison_is_exact(n, thousandths):
    floor = alpha_floor(n)
    alpha = Fraction(thousandths, 1000)
    assert floor == Fraction(1, n + 1)
    assert (alpha >= floor) == (thousandths * (n + 1) >= 1000)
    assert floor_text(floor) == "%.3f" % float(floor)


ACTIONS = st.sampled_from([
    ("local.start", "denied", {"code": "LOCAL_NETWORK_REACHABLE"}),
    ("local.start", "allowed", {"network": "none"}),
    ("egress.attempt", "denied", {"guard": "egress_send", "dest_class": "external", "kind": "tcp"}),
    ("local.export", "allowed", {"files": "1", "level": "1"}),
])


@given(st.lists(ACTIONS, min_size=1, max_size=12), st.data())
def test_any_chain_built_through_the_api_verifies_and_any_single_edit_is_found_at_its_row(steps, data):
    chain = LocalAuditChain()
    for action, outcome, detail in steps:
        chain.append(action, outcome, **detail)
    rows = [dict(r, detail=dict(r["detail"])) for r in chain.rows]
    assert verify_chain(rows).ok
    index = data.draw(st.integers(min_value=0, max_value=len(rows) - 1))
    rows[index]["outcome"] = "error" if rows[index]["outcome"] != "error" else "allowed"
    result = verify_chain(rows)
    assert not result.ok and result.bad_seq == index + 1
