"""DC-07 leaves a whole genomic change in case_spec.variants alone and still refuses every other long number (VER28A-007).

The eight-digit rule of V17-IMP49-002 reads a record-number-like id in free text. A genomic position of eight or more digits is most of the genome, and the
platform's own intake example is chr1:g.100000001A>G. case_spec.variants holds genomic changes (A10 section 2.1, the typed `HgvsG` field), so a whole change
there is not a record number. Everything else keeps the rule: free text, a variant string with anything beside the change, a full-width or zero-width copy of
a change, a list that sits elsewhere. The digit threshold itself is untouched (the owner's UNVERIFIED pick).

Every telephone-shaped positive is built from the 555-01xx range kept for fiction.
"""

import copy

import pytest
from genoarch_training import lint_envelope, spec_hash_of

from ._helpers import DEMO_DIR, REPO_ROOT, load

ZWSP = "\u200b"
BASE = load(sorted(DEMO_DIR.glob("demo_case_SYNTH-*.synthetic.json"))[0])
S19_DIR = REPO_ROOT / "tests" / "fixtures" / "intake" / "s19"
S19_EXAMPLES = sorted(S19_DIR.glob("example_*.input.json"))

VARIANTS = {
    "intake page example, nine digits": "chr1:g.100000001A>G",
    "typical position, nine digits": "chr7:g.117559590G>A",
    "eight digits": "chrX:g.12345678C>T",
    "no chr prefix": "7:g.117559590G>A",
    "longer alleles": "chr17:g.100000001ACG>T",
    "seven digits": "chr1:g.1234567A>G",
}


def with_variants(variants):
    env = copy.deepcopy(BASE)
    env["case_spec"]["variants"] = list(variants)
    env["spec_hash"] = spec_hash_of(env["case_spec"])
    return env


def with_basis(text):
    env = copy.deepcopy(BASE)
    env["known_answer"]["basis"] = text
    return env


def dc07_paths(env):
    return sorted(p.path for p in lint_envelope(env) if p.rule == "DC-07")


@pytest.mark.parametrize("name", sorted(VARIANTS))
def test_a_whole_genomic_change_in_case_spec_variants_lints_clean(name):
    assert lint_envelope(with_variants([VARIANTS[name]])) == [], name


def test_a_list_of_variants_lints_clean_whatever_the_position_length():
    assert lint_envelope(with_variants(VARIANTS.values())) == []


@pytest.mark.parametrize(
    "text",
    ["MRN 00481516", "ref 100000001", "chr1:g.100000001A>G", "seen at 12345678 and 7"],
)
def test_a_long_number_in_free_text_is_still_refused_even_when_it_reads_like_a_change(text):
    assert dc07_paths(with_basis(text)) == ["/known_answer/basis"], text


def test_a_long_number_in_another_case_spec_string_is_still_refused():
    env = copy.deepcopy(BASE)
    env["case_spec"]["requested_stages"] = ["S01", "00481516"]
    env["spec_hash"] = spec_hash_of(env["case_spec"])
    assert dc07_paths(env) == ["/case_spec/requested_stages[1]"]


def test_a_whole_genomic_change_in_another_case_spec_list_is_still_refused():
    """Only the one slot `case_spec.variants[n]` is exempt from the digit rule, not a list slot of any other key (VER30A-002)."""
    env = copy.deepcopy(BASE)
    env["case_spec"]["requested_stages"] = ["S01", "chr1:g.100000001A>G"]
    env["spec_hash"] = spec_hash_of(env["case_spec"])
    assert dc07_paths(env) == ["/case_spec/requested_stages[1]"]


BESIDE = {
    "number after the change": "chr1:g.100000001A>G 00481516",
    "phone beside a short change": "chr1:g.1A>G 202-555-0143",
    "number before the change": "00481516 chr1:g.1A>G",
    "full-width digits": "chr1:g." + "".join(chr(0xFF10 + int(c)) for c in "100000001") + "A>G",
    "zero-width split": "chr1:g.1000" + ZWSP + "00001A>G",
    "trailing newline and number": "chr1:g.100000001A>G\n12345678",
}


@pytest.mark.parametrize("name", sorted(BESIDE))
def test_a_variants_string_that_is_more_than_one_whole_change_keeps_the_number_rule(name):
    assert dc07_paths(with_variants([BESIDE[name]])) == ["/case_spec/variants[0]"], name


def test_only_the_offending_entry_of_a_variants_list_is_named():
    env = with_variants(["chr1:g.100000001A>G", BESIDE["number after the change"], "chr7:g.117559590G>A"])
    assert dc07_paths(env) == ["/case_spec/variants[1]"]


def test_variants_kept_anywhere_else_do_not_get_the_exemption():
    env = copy.deepcopy(BASE)
    env["case_spec"]["variants"] = {"first": "chr1:g.100000001A>G"}
    assert dc07_paths(env) == ["/case_spec/variants/first"]
    env["case_spec"]["variants"] = [["chr1:g.100000001A>G"]]
    assert dc07_paths(env) == ["/case_spec/variants[0][0]"]


def test_a_date_or_an_address_in_a_variants_string_is_still_refused():
    at = "@"
    for text in ("chr1:g.1A>G seen 2019-11-12", "chr1:g.1A>G a.b" + at + "clinic.example.org"):
        assert dc07_paths(with_variants([text])) == ["/case_spec/variants[0]"], text


def test_the_lint_pattern_is_the_typed_pattern_of_a_demo_case():
    from genoarch_training.democase import HgvsG
    from genoarch_training.policy import HGVS_G_RE

    assert f"^{HGVS_G_RE.pattern}$" == HgvsG.__metadata__[0].pattern


@pytest.mark.skipif(
    not S19_DIR.is_dir(),
    reason="the S19 fixture folder tests/fixtures/intake/s19 is not in this checkout (the package is run without the repository's tests)",
)
def test_the_platforms_own_synthetic_example_inputs_with_a_variant_lint_clean_of_dc_07():
    assert len(S19_EXAMPLES) >= 2
    carried = 0
    for path in S19_EXAMPLES:
        case_spec = load(path)["case_spec"]
        env = copy.deepcopy(BASE)
        env["case_spec"] = case_spec
        carried += len(case_spec.get("variants", []))
        assert dc07_paths(env) == [], path.name
    assert carried >= 2


def test_the_shipped_demo_cases_still_lint_clean():
    for path in sorted(DEMO_DIR.glob("demo_case_SYNTH-*.synthetic.json")):
        assert lint_envelope(load(path)) == [], path.name
