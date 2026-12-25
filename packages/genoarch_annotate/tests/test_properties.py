"""Property tests (hypothesis; skipped at collection when it is not installed): the statistics, the normaliser, the tiers and the batches."""

import copy
import json
import math
from pathlib import Path

from genoarch_annotate import ModelVariant, Params, S02Genotype, freq, infer_models, parse_pedigree, run_3c
from genoarch_annotate.hgvs3b import Reference, normalise, shift_edit, trim_edit
from genoarch_annotate.sources import batched
from hypothesis import given, settings
from hypothesis import strategies as st

DATA = Path(__file__).resolve().parent / "data"
REFERENCE = Reference(json.loads((DATA / "synthetic_reference.json").read_text(encoding="utf-8")))
GENES = json.loads((DATA / "synthetic_reference.json").read_text(encoding="utf-8"))["genes"]
SNAPSHOTS = json.loads((DATA / "synthetic_panels.json").read_text(encoding="utf-8"))["snapshots"]
CASE = json.loads((DATA / "case_3c_input.json").read_text(encoding="utf-8"))
FAST = settings(max_examples=60)


def binomial_cdf(k, n, p):
    total = 0.0
    for i in range(0, k + 1):
        total += math.exp(math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * math.log(p) + (n - i) * math.log1p(-p))
    return total


@FAST
@given(st.floats(min_value=1e-7, max_value=0.2, allow_nan=False))
def test_an_required_is_the_least_adequate_allele_count(threshold):
    n = freq.an_required(threshold)
    assert (1.0 - threshold) ** n <= 0.05 + 1e-12
    assert n == 1 or (1.0 - threshold) ** (n - 1) > 0.05 - 1e-12


@FAST
@given(st.integers(min_value=1, max_value=1500).flatmap(lambda an: st.tuples(st.integers(min_value=0, max_value=min(an, 60)), st.just(an))))
def test_the_upper_bound_hits_its_tail_and_brackets_the_estimate(pair):
    ac, an = pair
    upper = freq.upper_bound(ac, an)
    assert ac / an <= upper <= 1.0
    if upper < 1.0:
        assert abs(binomial_cdf(ac, an, upper) - 0.05) < 1e-7
    if ac > 0:
        assert 0.0 <= freq.lower_bound(ac, an) <= ac / an


@FAST
@given(st.integers(min_value=0, max_value=40), st.integers(min_value=50, max_value=5000), st.integers(min_value=1, max_value=5000))
def test_more_alleles_never_raise_the_upper_bound_for_the_same_count(ac, an, extra):
    assert freq.upper_bound(ac, an + extra) <= freq.upper_bound(ac, an)


@FAST
@given(st.integers(min_value=0, max_value=400), st.integers(min_value=0, max_value=400))
def test_the_state_never_claims_rarity_when_a_required_group_is_short(ac, an):
    result = freq.classify({"nfe": (min(ac, an), an)}, {"nfe": 1.0}, 1e-3)
    if an < 2995 and result.state != "COMMON":
        assert result.state == "UNRESOLVED_ANCESTRY"  # too few alleles to say rare, whatever the count


@st.composite
def edits(draw):
    contig = draw(st.sampled_from(sorted(REFERENCE.contigs)))
    sequence = REFERENCE.contigs[contig].sequence
    size = draw(st.integers(min_value=1, max_value=3))
    start = draw(st.integers(min_value=1, max_value=len(sequence) - size - 1))
    kind = draw(st.sampled_from(["del", "ins", "dup", "sub"]))
    if kind == "del":
        return sequence, start, start + size, ""
    if kind == "ins":
        return sequence, start, start, draw(st.text(alphabet="ACGT", min_size=size, max_size=size))
    if kind == "dup":
        return sequence, start + size, start + size, sequence[start : start + size]
    return sequence, start, start + 1, draw(st.sampled_from("ACGT"))


@FAST
@given(edits())
def test_normalisation_is_stable_and_leaves_the_sequence_unchanged(edit):
    sequence, a, b, alt = edit
    if sequence[a:b] == alt:
        return
    trimmed = trim_edit(sequence, a, b, alt)
    ref = sequence[trimmed[0] : trimmed[1]]
    assert not (ref and trimmed[2] and (ref[0] == trimmed[2][0] or ref[-1] == trimmed[2][-1]))  # nothing shared is left at either end
    left, right = shift_edit(sequence, *trimmed, "left"), shift_edit(sequence, *trimmed, "right")
    applied = [sequence[: e[0]] + e[2] + sequence[e[1] :] for e in (trimmed, left, right)]
    assert applied[0] == applied[1] == applied[2] == sequence[:a] + alt + sequence[b:]
    assert left[0] <= trimmed[0] <= right[0]
    assert shift_edit(sequence, *left, "left") == left and shift_edit(sequence, *right, "right") == right  # shifting twice changes nothing
    parts, _, _ = normalise(sequence, a, b, alt)
    assert parts[0] >= 1 and parts[1] and parts[2]


@FAST
@given(st.lists(st.sampled_from(["SYN-PA-100", "SYN-GC-0001", "SYN-USER-1"]), unique=True, max_size=3), st.sampled_from(["tier", "restrict"]),
       st.sampled_from(["not_evaluated", "low", "moderate", "high"]), st.booleans())  # fmt: skip
def test_tier_counts_conserve_and_every_variant_has_exactly_one_place(use, mode, floor, confirmed):
    snapshots = copy.deepcopy(SNAPSHOTS)
    for snapshot in snapshots:
        snapshot["terms_recorded"] = True
    result = run_3c(snapshots, GENES, CASE, use=use, run_utc="2026-12-23T00:00:00Z", mode=mode, min_entry_class=floor, confirmed=confirmed)
    counts = result["counts"]
    assert counts["in"] == len(CASE["shortlist"])
    if result["verdict"] != "abstained":  # an abstained run shows every variant untiered (counts of tiers stay 0)
        assert counts["in"] == counts["P1"] + counts["P2"] + counts["P3"] + counts["excluded"]
    placed = [row["id"] for row in result["variants"]] + [row["id"] for row in result["excluded"]]
    assert sorted(placed) == sorted(item["id"] for item in CASE["shortlist"])
    if mode == "tier":
        assert counts["excluded"] == 0  # tier mode never removes a variant
    if result["verdict"] == "abstained":
        assert all(row["panel_tier"] is None for row in result["variants"]) and counts["excluded"] == 0


@FAST
@given(st.integers(min_value=0, max_value=30), st.integers(min_value=0, max_value=30))
def test_a_parent_with_alternate_reads_never_yields_a_de_novo_call(father_alt, mother_alt):
    parsed = parse_pedigree(
        [
            {"FID": "F", "IID": "P", "PAT": "D", "MAT": "M", "SEX": 1, "PHENO": 2},
            {"FID": "F", "IID": "D", "PAT": "0", "MAT": "0", "SEX": 1, "PHENO": 1},
            {"FID": "F", "IID": "M", "PAT": "0", "MAT": "0", "SEX": 2, "PHENO": 1},
        ]
    )
    variant = ModelVariant(
        "1-100-A-G",
        "1",
        "G1",
        (),
        {
            "P": S02Genotype("0/1", 40, 99, (20, 20)),
            "D": S02Genotype("0/0", 40, 99, (40 - father_alt, father_alt)),
            "M": S02Genotype("0/0", 40, 99, (40 - mother_alt, mother_alt)),
        },
    )
    result = infer_models([variant], parsed.pedigree, "P", Params())
    if father_alt or mother_alt:
        assert result.models["de_novo"] == [] and result.withheld  # a reason is kept, nothing is dropped silently
    else:
        assert len(result.models["de_novo"]) == 1 and not result.withheld


@FAST
@given(st.lists(st.integers(), max_size=60), st.integers(min_value=1, max_value=25))
def test_batches_keep_order_and_never_exceed_the_size(items, size):
    pieces = list(batched([str(item) for item in items], size))
    assert [x for piece in pieces for x in piece] == [str(item) for item in items]
    assert all(0 < len(piece) <= size for piece in pieces)
