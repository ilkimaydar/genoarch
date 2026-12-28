"""Property tests (hypothesis). The conftest skips this module when hypothesis is not installed."""

from __future__ import annotations

import string

from genoarch_casebook import (
    STRATA,
    IcTable,
    Ledger,
    build_index,
    csv_rows,
    lint_families,
    nearest_rank_quantile,
    object_hash,
    score,
    shared_and_differing,
    small_cell,
    stratum_of,
    verify_chain,
)
from genoarch_casebook.worked_example import ledger_pin
from hypothesis import given
from hypothesis import strategies as st

from .helpers import DOSSIER, add_hypothesis, new_ledger

LEAVES = [f"L{i}" for i in range(1, 9)]
ONTOLOGY = IcTable(
    {
        "R": {"label": "root", "parent": None, "ic": 0.0},
        "A": {"label": "mid", "parent": "R", "ic": 1.0},
        "B": {"label": "mid b", "parent": "R", "ic": 0.5},
        **{f"L{i}": {"label": f"leaf {i}", "parent": "A" if i <= 4 else "B", "ic": 2.0 + i / 10} for i in range(1, 9)},
    }
)
term_sets = st.lists(st.sampled_from(LEAVES), min_size=1, max_size=8, unique=True)
keys = st.text(alphabet=string.ascii_letters + string.digits + "_", min_size=1, max_size=8)


@given(st.dictionaries(keys, st.one_of(st.integers(-5, 5), st.text(max_size=5), st.lists(st.integers(0, 3), max_size=3)), max_size=6), st.randoms())
def test_object_hash_ignores_key_order(mapping, rng):
    items = list(mapping.items())
    rng.shuffle(items)
    assert object_hash(mapping) == object_hash(dict(items))


@given(term_sets, term_sets)
def test_score_is_symmetric_and_bounded_by_the_largest_information_content(query, case):
    value = score(ONTOLOGY, query, case)
    assert value == score(ONTOLOGY, case, query)
    assert 0.0 <= value <= max(ONTOLOGY.ic(term) for term in query + case) + 1e-9


@given(term_sets)
def test_a_case_with_the_query_terms_scores_the_mean_information_content(terms):
    assert abs(score(ONTOLOGY, terms, terms) - sum(ONTOLOGY.ic(term) for term in terms) / len(terms)) < 1e-9


@given(term_sets, term_sets)
def test_shared_and_case_only_lists_stay_within_their_inputs_and_the_cap(query, case):
    shared, query_only, case_only = shared_and_differing(ONTOLOGY, query, case)
    assert len(shared) <= 5 and len(query_only) <= 5 and len(case_only) <= 5
    assert {item["query_term"] for item in shared} <= set(query) and set(query_only) <= set(query) and set(case_only) <= set(case)
    assert not {item["query_term"] for item in shared} & set(query_only)


@given(st.integers(4, 60), st.integers(0, 30))
def test_stratum_never_goes_back_as_terms_are_added(n, extra):
    assert STRATA.index(stratum_of(n)) <= STRATA.index(stratum_of(n + extra))


@given(st.integers(0, 10**6))
def test_small_cell_never_prints_one_to_four(count):
    cell = small_cell(count)
    assert cell not in {"1", "2", "3", "4"} and (cell == "<5") == (1 <= count <= 4)


@given(st.lists(st.integers(0, 12), min_size=5, max_size=5), st.lists(st.integers(0, 12), min_size=3, max_size=3))
def test_csv_cells_never_show_a_count_below_five(five, three):
    counts = {
        "n_active_hypotheses": five[0],
        "n_with_prospective_outcome": five[1],
        "n_pre_asof_only": five[2],
        "n_not_reported": five[3],
        "n_tombstoned": five[4],
        "by_kind": {"trial_result:met_endpoint": three[0]} if three[0] else {},
        "candidates": {"suggested": three[1], "accepted": three[2], "dismissed": 0},
    }
    for _, cell in csv_rows(counts):
        assert cell not in {"1", "2", "3", "4"}


@given(st.lists(st.floats(-1e3, 1e3, allow_nan=False), min_size=1, max_size=40), st.floats(0.0, 1.0), st.floats(0.0, 1.0))
def test_nearest_rank_quantile_is_a_member_and_monotone(values, q1, q2):
    low, high = sorted((q1, q2))
    assert nearest_rank_quantile(values, low) in values and nearest_rank_quantile(values, low) <= nearest_rank_quantile(values, high)


@given(st.lists(st.integers(1, 6), min_size=1, max_size=12), st.randoms())
def test_ledger_chain_verifies_after_any_run_of_appends_and_replays_to_the_same_head(numbers, rng):
    ledger = new_ledger()
    unique = list(dict.fromkeys(numbers))
    rng.shuffle(unique)
    keys_ = [add_hypothesis(ledger, n)["hypothesis_hash"] for n in unique]
    for index, key in enumerate(keys_):
        ledger.record_outcome(
            entry_id=f"o{index}",
            hypothesis_hash=key,
            outcome_kind="approval",
            result=None,
            source={"type": "FDA_APPL", "id": f"SYN-APPL-{index}"},
            event_date="2025-07-01",
            recorded_at="2025-07-02",
        )
    assert ledger.verify() == [] and len(ledger) == 2 * len(unique)
    replay = Ledger([DOSSIER], ledger_pin=ledger_pin(), entries=list(ledger.entries))
    assert replay.head_hash == ledger.head_hash and replay.entries == ledger.entries


@given(st.integers(0, 5), st.sampled_from(["recorded_at", "entry_id", "case_ref", "tier"]))
def test_changing_any_field_of_any_entry_breaks_the_chain(position, field):
    ledger = new_ledger()
    for n in range(1, 7):
        add_hypothesis(ledger, n)
    entries = [dict(item) for item in ledger.entries]
    original = entries[position][field]
    entries[position][field] = {"recorded_at": "2025-06-03", "entry_id": "zz99", "case_ref": "cr_99", "tier": "T9"}[field]
    assert entries[position][field] != original
    assert verify_chain(entries) != []


@given(st.lists(st.integers(1, 6), min_size=2, max_size=6, unique=True))
def test_a_refused_append_changes_nothing(numbers):
    ledger = new_ledger()
    for n in numbers:
        add_hypothesis(ledger, n)
    before = (len(ledger), ledger.head_hash, ledger.entries)
    try:
        add_hypothesis(ledger, numbers[0])  # the same key again: refused
    except Exception:
        pass
    else:
        raise AssertionError("a second active hypothesis with the same key was accepted")
    assert (len(ledger), ledger.head_hash, ledger.entries) == before and ledger.verify() == []


@given(st.sampled_from(["This person is healthy.", "The change is ruled out.", "This gives a diagnosis.", "Take the dose daily."]), st.integers(0, 12))
def test_zero_width_characters_inside_a_word_do_not_hide_a_lint_family(sentence, position):
    split = min(position, len(sentence) - 1)
    hidden = sentence[:split] + "\u200b" + sentence[split:]
    assert lint_families(hidden) == lint_families(sentence) != []


@given(st.lists(st.integers(1, 40), min_size=1, max_size=12, unique=True), st.randoms())
def test_build_index_gives_one_pin_whatever_the_row_order(numbers, rng):
    rows = [
        {
            "case_id": f"c{n:03d}",
            "pub": f"p{n % 5}",
            "terms": [LEAVES[n % 8], LEAVES[(n + 3) % 8]],
            "genes": ["SYNGENE_A"],
            "disease": {"id": "SYN-D1", "label": "d"},
            "age": n,
        }
        for n in numbers
    ]
    kwargs = {
        "ontology": ONTOLOGY,
        "resource_id": "syn",
        "release_id": "SYN-1",
        "released_at": "2026-01-01",
        "date_quality": "release",
        "floor": {stratum: 1.0 for stratum in STRATA},
        "pub_id_type": "SYNTHETIC_PUB",
    }
    shuffled = rows[:]
    rng.shuffle(shuffled)
    assert build_index(rows, **kwargs).index.pin() == build_index(shuffled, **kwargs).index.pin()
