"""Property tests for the variant key library (hypothesis, derandomised so a run is repeatable)."""

from genoarch_interop import variant_key as vk
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

SETTINGS = settings(max_examples=250, deadline=None, derandomize=True, suppress_health_check=[HealthCheck.too_slow])
CONTIGS = st.sampled_from(["1", "7", "22", "X", "Y", "MT", "chr1", "chr7", "chrX", "chrY", "chrM", "M", "chrMT", "CHR2", "x"])
POS = st.integers(min_value=1, max_value=16000)
BASES = st.text(alphabet="ACGT", min_size=1, max_size=8)
MIXED = st.text(alphabet="ACGTacgt", min_size=1, max_size=8)
BUILDS = st.sampled_from([None, "GRCh37", "GRCh38", "hg19", "hg38", "grch38", "GRCh38.p14"])


@SETTINGS
@given(CONTIGS, POS, MIXED, MIXED, BUILDS)
def test_normalising_is_idempotent(contig, pos, ref, alt, build):
    first = vk.normalise_variant(contig, pos, ref, alt, build=build, assume_left_aligned=True)
    if not first.ok:
        return
    again = vk.normalise_variant(first.contig, first.pos, first.ref, first.alt, build=build, assume_left_aligned=True)
    assert again.ok and again.key == first.key and again.alignment in ("not_needed", "asserted")
    assert vk.normalise_key_text(first.key, assume_left_aligned=True).key == first.key and vk.parse_key(first.key).key == first.key
    if first.alignment == "not_needed":  # provably left-aligned keys are fixed points with no help at all
        assert vk.normalise_key_text(first.key).key == first.key


@SETTINGS
@given(CONTIGS, POS, MIXED, MIXED)
def test_an_ok_key_always_fits_the_casespec_pattern_and_its_parts(contig, pos, ref, alt):
    r = vk.normalise_variant(contig, pos, ref, alt, assume_left_aligned=True)
    if r.ok:
        assert vk.KEY_PATTERN.match(r.key) and r.key == f"{r.contig}-{r.pos}-{r.ref}-{r.alt}"
        assert r.ref != r.alt and (len(r.ref) == 1 or len(r.alt) == 1 or len(r.ref) == len(r.alt) or r.ref[-1] != r.alt[-1])
        assert r.pos >= pos  # trimming only moves the start to the right


@SETTINGS
@given(CONTIGS, POS, MIXED, MIXED)
def test_chr_prefix_case_and_mt_alias_do_not_change_the_key(contig, pos, ref, alt):
    base = vk.normalise_variant(contig, pos, ref, alt, assume_left_aligned=True)
    bare = contig[3:] if contig.lower().startswith("chr") else contig
    for spelling in (bare, "chr" + bare, bare.upper(), "chr" + bare.upper()):
        other = vk.normalise_variant(spelling, pos, ref, alt, assume_left_aligned=True)
        assert (other.ok, other.key, other.code) == (base.ok, base.key, base.code)
    flipped = vk.normalise_variant(contig, pos, ref.swapcase(), alt.swapcase(), assume_left_aligned=True)
    assert (flipped.ok, flipped.key, flipped.code) == (base.ok, base.key, base.code)


@SETTINGS
@given(CONTIGS, POS, BASES, BASES, BUILDS)
def test_zero_based_input_equals_one_based_input(contig, pos, ref, alt, build):
    one = vk.normalise_variant(contig, pos, ref, alt, build=build, assume_left_aligned=True)
    zero = vk.normalise_variant(contig, pos - 1, ref, alt, build=build, zero_based=True, assume_left_aligned=True)
    assert (one.ok, one.key, one.code) == (zero.ok, zero.key, zero.code)
    assert vk.to_one_based(vk.to_zero_based(pos)) == pos


@SETTINGS
@given(CONTIGS, POS, BASES, st.lists(BASES, min_size=1, max_size=4), BUILDS)
def test_split_equals_normalising_each_allele_alone(contig, pos, ref, alts, build):
    together = vk.split_multiallelic(contig, pos, ref, ",".join(alts), build=build, assume_left_aligned=True)
    alone = [vk.normalise_variant(contig, pos, ref, alt, build=build, assume_left_aligned=True) for alt in alts]
    assert [(r.ok, r.key, r.code) for r in together] == [(r.ok, r.key, r.code) for r in alone]
    assert vk.unique_keys(together) == sorted({r.key for r in alone if r.ok})


@SETTINGS
@given(CONTIGS, POS, BASES, BASES, st.sampled_from(["-", ":", "_"]))
def test_one_string_forms_agree_with_the_four_part_form(contig, pos, ref, alt, sep):
    text = sep.join([contig, str(pos), ref, alt])
    a = vk.normalise_key_text(text, assume_left_aligned=True)
    b = vk.normalise_variant(contig, pos, ref, alt, assume_left_aligned=True)
    assert (a.ok, a.key, a.code) == (b.ok, b.key, b.code)


@SETTINGS
@given(
    st.one_of(st.text(max_size=12), st.integers(), st.none()),
    st.one_of(st.integers(min_value=-5, max_value=10**11), st.text(max_size=4), st.none(), st.booleans()),
    st.one_of(st.text(max_size=12), st.none()),
    st.one_of(st.text(max_size=12), st.none()),
)
def test_any_input_gives_a_result_and_never_raises(contig, pos, ref, alt):
    r = vk.normalise_variant(contig, pos, ref, alt)
    assert r.ok or r.code in vk.KEY_CODES
    if not r.ok:
        assert r.to_abstention().code == r.code


SECRETS = st.text(alphabet="QWZJKVXqwzjkvx", min_size=7, max_size=12)


@SETTINGS
@given(SECRETS, SECRETS)
def test_refusals_never_contain_the_text_that_was_refused(contig, allele):
    r = vk.normalise_variant(contig, 100, "C", allele)
    assert not r.ok
    shown = repr(r) + str(r.to_dict()) + r.to_abstention().detail
    assert contig not in shown and allele not in shown


def brute_force(seq, kind, index, bases):
    """The leftmost equal-haplotype representation of an indel on `seq` (1-based positions), independent of the library's algorithm."""
    if kind == "del":
        hap = seq[: index - 1] + seq[index - 1 + len(bases) :]
        left = min(i for i in range(1, len(seq) - len(bases) + 2) if seq[: i - 1] + seq[i - 1 + len(bases) :] == hap)
        return hap, left
    hap = seq[:index] + bases + seq[index:]
    left = min(p for p in range(0, len(seq) + 1) if seq[:p] + hap[p : p + len(bases)] + seq[p:] == hap)
    return hap, left


def apply_variant(seq, pos, ref, alt):
    assert seq[pos - 1 : pos - 1 + len(ref)] == ref
    return seq[: pos - 1] + alt + seq[pos - 1 + len(ref) :]


UNITS = st.lists(st.sampled_from(["A", "C", "G", "T", "CA", "TTA", "GA"]), min_size=6, max_size=14).map("".join)


@SETTINGS
@given(UNITS, st.data())
def test_reference_alignment_matches_an_independent_oracle(seq, data):
    kind = data.draw(st.sampled_from(["del", "ins"]))
    length = data.draw(st.integers(1, 3))
    if kind == "del":
        start = data.draw(st.integers(2, len(seq) - length))  # at least one base to the left to anchor on
        pos, ref, alt = start - 1, seq[start - 2 : start - 1 + length], seq[start - 2]
        _hap, left = brute_force(seq, "del", start, seq[start - 1 : start - 1 + length])
        index_for_oracle = start
    else:
        after = data.draw(st.integers(1, len(seq)))
        inserted = data.draw(st.text(alphabet="ACGT", min_size=length, max_size=length))
        pos, ref, alt = after, seq[after - 1], seq[after - 1] + inserted
        _hap, left = brute_force(seq, "ins", after, inserted)
        index_for_oracle = after
    result = vk.normalise_variant(
        "1", pos, ref, alt, reference=lambda c, s, e: seq[s - 1 : e] if 1 <= s and e <= len(seq) else (_ for _ in ()).throw(IndexError())
    )
    original = apply_variant(seq, pos, ref, alt)
    assert index_for_oracle >= 1
    if kind == "del" and left == 1 or kind == "ins" and left == 0:
        assert result.code == "E_LEFT_ALIGNMENT_LIMIT" or result.ok  # nothing to anchor on to the left of the first base
        if not result.ok:
            return
    assert result.ok, result.code
    assert apply_variant(seq, result.pos, result.ref, result.alt) == original  # the same haplotype
    if kind == "del":
        assert result.pos == left - 1 or left == 1  # leftmost: anchored on the base just before the leftmost deleted segment
    else:
        assert result.pos == left or left == 0


CANON_CONTIGS = [str(n) for n in range(1, 23)] + ["X", "Y"]


@SETTINGS
@given(
    st.sampled_from(["GRCh37", "GRCh38"]),
    st.sampled_from(CANON_CONTIGS),
    st.integers(min_value=1, max_value=10**7),
    st.sampled_from("ACGT"),
    st.sampled_from("ACGT"),
)
def test_a_key_written_as_hgvs_g_comes_back_as_the_same_key(build, contig, pos, ref, alt):
    from genoarch_interop import contigs as c
    from genoarch_interop.hgvs_gate import gate_hgvs

    if ref == alt:
        return
    text = f"{c.contig_accession(build, contig)}:g.{pos}{ref}>{alt}"
    gate = gate_hgvs(text)
    assert gate.status == "keyed" and gate.key == f"{contig}-{pos}-{ref}-{alt}" and gate.build == build
    assert vk.normalise_variant(f"chr{contig}", pos, ref, alt, build=build).key == gate.key
