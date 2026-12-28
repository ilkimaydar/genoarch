"""Property tests (hypothesis) of the hashes, the stamp, the estimator, the key container, the free-text screen and the adapters."""
import json
import string

import pytest
from genoarch_models import (
    AdapterInputError,
    ResponseEnvelope,
    SecretValue,
    estimate_job,
    get_adapter,
    verify_stamp,
)
from genoarch_models.adapters.base import check_free_text
from genoarch_models.envelope import compute_input_hash, compute_stamp, make_provenance
from genoarch_models.vocab import FORBIDDEN_REVISIONS, LicenceClass, revision_problem
from genoarch_schema.canonical import sha256_hex
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from ._helpers import FIXTURE_REVISION, TODAY, example, run_ready

SETTINGS = settings(max_examples=60, deadline=None, derandomize=True, suppress_health_check=[HealthCheck.too_slow, HealthCheck.function_scoped_fixture])
JSON_LEAF = st.one_of(st.integers(-1000, 1000), st.booleans(), st.none(), st.text(alphabet=string.ascii_letters + string.digits + " _-", max_size=12))
JSON_DICT = st.dictionaries(st.text(alphabet=string.ascii_lowercase, min_size=1, max_size=6), JSON_LEAF, min_size=1, max_size=6)
HEX40 = st.text(alphabet="0123456789abcdef", min_size=40, max_size=40)


@SETTINGS
@given(JSON_DICT, st.randoms(use_true_random=False))
def test_the_input_hash_ignores_key_order_and_changes_with_any_value(payload, rnd):
    items = list(payload.items())
    rnd.shuffle(items)
    assert compute_input_hash("m_one", "r", payload) == compute_input_hash("m_one", "r", dict(items))
    key = sorted(payload)[0]
    changed = dict(payload, **{key: ("changed" if payload[key] != "changed" else "other")})
    assert compute_input_hash("m_one", "r", changed) != compute_input_hash("m_one", "r", payload)


FIELDS = ["adapter", "adapter_version", "model_id", "model_revision", "licence_class", "registry_digest", "input_hash", "retrieval_date", "licence_read_date"]


@SETTINGS
@given(st.sampled_from(FIELDS), st.sampled_from(["x", "y"]))
def test_the_stamp_changes_when_any_one_field_changes(field, suffix):
    base = dict(adapter="a", adapter_version="1", model_id="m", model_revision="r", licence_class="OPEN_CC0", registry_digest="d", input_hash="h",
                retrieval_date="2026-12-23", licence_read_date="2026-12-23", synthetic=False)
    other = dict(base, **{field: base[field] + suffix})
    assert compute_stamp(**base) != compute_stamp(**other)


@SETTINGS
@given(HEX40, st.sampled_from(list(LicenceClass)), st.booleans())
def test_a_provenance_made_from_any_commit_hash_verifies_and_survives_a_json_round_trip(revision, klass, synthetic):
    prov = make_provenance(
        adapter="a_b", adapter_version="1", model_id="m_one", model_revision=revision, licence_class=klass, registry_digest="sha256:" + "a" * 64,
        input_hash="sha256:" + "b" * 64, retrieval_date=TODAY, licence_read_date=TODAY, synthetic=synthetic,
    )
    assert verify_stamp(prov) and type(prov).model_validate_json(prov.model_dump_json()) == prov


@SETTINGS
@given(st.sampled_from(sorted(FORBIDDEN_REVISIONS)), st.sampled_from(["lower", "upper", "title"]))
def test_a_branch_name_is_refused_in_any_letter_case(name, style):
    shown = {"lower": name.lower(), "upper": name.upper(), "title": name.title()}[style]
    assert revision_problem(shown) is not None


@SETTINGS
@given(HEX40)
def test_a_forty_character_commit_hash_is_always_an_acceptable_revision(revision):
    assert revision_problem(revision) is None


@SETTINGS
@given(st.integers(1, 200_000), st.sampled_from(["cpu-basic", "t4-small", "l4x1", "a10g-small", "a100-large", "rtx-pro-6000"]))
def test_the_job_band_is_ordered_and_the_high_end_is_whole_minutes(seconds, flavor):
    estimate = estimate_job(flavor, seconds)
    assert 0 <= estimate.low_usd <= estimate.high_usd
    assert estimate.billed_minutes_high == max(1, -(-seconds // 60))
    assert estimate.high_usd >= estimate_job(flavor, max(1, seconds - 1)).high_usd


@SETTINGS
@given(st.integers(1, 100_000), st.integers(1, 100_000), st.sampled_from(["t4-small", "a10g-small", "l40sx8"]))
def test_a_longer_job_never_costs_less(first, second, flavor):
    low, high = sorted((first, second))
    assert estimate_job(flavor, low).low_usd <= estimate_job(flavor, high).low_usd
    assert estimate_job(flavor, low).high_usd <= estimate_job(flavor, high).high_usd


@SETTINGS
@given(st.integers(1, 100_000))
def test_a_job_with_no_price_never_gets_one(seconds):
    estimate = estimate_job("a10g-large", seconds)
    assert estimate.low_usd is None and estimate.high_usd is None and estimate.unknown_reason


@SETTINGS
@given(st.text(alphabet=string.ascii_letters + string.digits + "_-", min_size=12, max_size=64))
def test_a_secret_value_never_shows_its_secret_in_any_text_form(secret):
    box = SecretValue(secret)
    for text in (repr(box), str(box), format(box), f"{box}", "%s" % (box,), "%r" % (box,)):  # noqa: UP031
        assert secret not in text
    assert box.reveal() == secret


@SETTINGS
@given(
    st.text(alphabet=string.ascii_lowercase + string.digits, min_size=1, max_size=8),
    st.text(alphabet=string.ascii_lowercase, min_size=1, max_size=8),
    st.text(alphabet=string.ascii_lowercase, min_size=2, max_size=4),
    st.text(alphabet=string.ascii_letters + " ", max_size=20),
)
def test_free_text_with_an_address_inside_is_always_refused_and_never_quoted(local, domain, tld, around):
    address = local + "@" + domain + "." + tld
    with pytest.raises(AdapterInputError) as raised:
        check_free_text(around + " " + address + " " + around, "field_x")
    assert address not in str(raised.value)


@SETTINGS
@given(st.text(alphabet=string.ascii_letters + " ,.", max_size=80))
def test_plain_letters_and_punctuation_pass_the_free_text_screen(text):
    assert check_free_text(text, "field_x") == text


@SETTINGS
@given(st.randoms(use_true_random=False))
def test_the_cellgemma_request_does_not_depend_on_the_order_of_the_control_genes(rnd):
    adapter = get_adapter("cellgemma")
    raw = json.loads(json.dumps(example("cellgemma")))
    genes = list(raw["control_genes"])
    rnd.shuffle(genes)
    shuffled = dict(raw, control_genes=genes)
    first = adapter.prepare_request(adapter.validate_input(raw), retrieval_date=TODAY, model_revision=FIXTURE_REVISION, synthetic=True)
    second = adapter.prepare_request(adapter.validate_input(shuffled), retrieval_date=TODAY, model_revision=FIXTURE_REVISION, synthetic=True)
    assert first.model_dump_json() == second.model_dump_json()


@SETTINGS
@given(
    st.lists(st.sampled_from(sorted("ACDEFGHIKLMNPQRSTVWY")), min_size=1, max_size=60).map("".join),
    st.integers(1, 5),
    st.lists(st.integers(0, 10_000), max_size=3),
)
def test_the_alphafold_job_file_is_deterministic_and_hashes_to_its_record(sequence, copies, seeds):
    raw = {"name": "synthetic prop job", "entities": [{"type": "protein", "sequence": sequence, "copies": copies}], "seeds": seeds, "template_mode": "off"}
    first = run_ready("alphafold_server", raw_input=raw).result["handoff"]
    second = run_ready("alphafold_server", raw_input=raw).result["handoff"]
    assert first == second and first["job_file_sha256"] == "sha256:" + sha256_hex(json.loads(first["job_file_text"]))
    assert first["token_estimate_lower_bound"] == len(sequence) * copies and first["executed"] is False


@SETTINGS
@given(st.sampled_from(["cellgemma", "alphagenome", "medgemma", "alphamissense", "alphafold_server"]))
def test_every_ready_response_round_trips_through_json_unchanged(name):
    response = run_ready(name)
    again = ResponseEnvelope.model_validate_json(response.model_dump_json())
    assert again == response and verify_stamp(again.provenance)


@SETTINGS
@given(st.sampled_from(["cellgemma", "alphagenome", "medgemma", "alphamissense", "alphafold_server"]), st.integers(0, 1))
def test_a_ready_call_gives_the_same_bytes_every_time(name, _repeat):
    assert run_ready(name).model_dump_json() == run_ready(name).model_dump_json()
