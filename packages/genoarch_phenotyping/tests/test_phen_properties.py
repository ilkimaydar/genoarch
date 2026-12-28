"""Property tests (hypothesis): invariants of the tokeniser, the proposer, the normaliser, the conformal arithmetic and the gate."""
import json
import random

from genoarch_phenotyping import Finding, Gate, RankedDisease, Ranking
from genoarch_phenotyping.conformal import conformal_set, in_set, q_hat, quantile_rank
from genoarch_phenotyping.models import Passthrough, S1aResult, S1bResult
from genoarch_phenotyping.selective import clopper_pearson_upper
from genoarch_phenotyping.text import WORD_RE, split_sentences, stem, tokenize
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from phen_synthetic import IC_CUTS, worked_example_calibration

SETTINGS = settings(max_examples=60, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture, HealthCheck.too_slow])
ANY_TEXT = st.text(max_size=240)
CUES = ["no", "denies", "without", "possible", "suspected", "mother has", "family history of", "monitor for", "but", "and", "or", ";", ".", ",", "\n", "?"]
MINI_WORDS = ["seizures", "febrile seizure", "myopia", "nearsightedness", "arachnodactyly", "intellectual disability", "focal seizure", "ectopia lentis"]
FILLER = ["the", "child", "has", "was", "seen", "with", "in", "clinic", "since", "age", "2", "months", "left", "eye", "again"]
SENTENCE = st.lists(st.sampled_from(CUES + MINI_WORDS + FILLER), min_size=1, max_size=14).map(" ".join)
MINI_PHENOTYPES = ["HP:0001250", "HP:0002373", "HP:0007359", "HP:0001249", "HP:0000545", "HP:0001083", "HP:0001166", "HP:0001519", "HP:0002616", "HP:0004970"]
POLARITY = st.booleans()


# ------------------------------------------------------------------------------------------------------------------------------- text
@SETTINGS
@given(ANY_TEXT)
def test_tokens_are_ordered_disjoint_and_slice_back_to_a_word(text):
    tokens = tokenize(text)
    assert all(WORD_RE.fullmatch(text[t.start:t.end]) for t in tokens)
    assert all(a.end <= b.start for a, b in zip(tokens, tokens[1:])) and all(t.lower and t.stem for t in tokens)


@SETTINGS
@given(ANY_TEXT)
def test_sentences_are_ordered_disjoint_and_hold_every_non_blank_character(text):
    ranges = split_sentences(text)
    assert all(a < b for a, b in ranges) and all(x[1] <= y[0] for x, y in zip(ranges, ranges[1:]))
    covered = {i for a, b in ranges for i in range(a, b)}
    assert all(i in covered for i, c in enumerate(text) if not c.isspace())


@SETTINGS
@given(st.text(alphabet=st.characters(whitelist_categories=("Ll", "Lu")), min_size=1, max_size=20))
def test_the_stemmer_never_returns_an_empty_word_or_a_longer_one(word):
    lower = word.lower()  # lower-casing itself can lengthen a word (U+0130 becomes two code points), so the bound is on the lower-case form
    out = stem(lower)
    assert 0 < len(out) <= len(lower)


# ---------------------------------------------------------------------------------------------------------------------------- proposer
@SETTINGS
@given(ANY_TEXT)
def test_any_text_gives_valid_spans_and_stable_json(mini_proposer, text):
    result = mini_proposer.propose(text)
    for term in result.terms:
        assert term.spans == sorted(set(term.spans)) and all(0 <= a < b <= len(text) for a, b in term.spans)
        assert term.needs_review == bool(term.review_reasons) and 0.1 <= term.conf <= 0.99
    one = json.dumps(result.to_dict(), sort_keys=True)
    assert one == json.dumps(mini_proposer.propose(text).to_dict(), sort_keys=True) and json.loads(one)["terms"] is not None


@SETTINGS
@given(SENTENCE)
def test_every_span_reads_as_a_dictionary_phrase(mini_proposer, text):
    lex = mini_proposer.lexicon
    for term in mini_proposer.propose(text).terms:
        for a, b in term.spans:
            words = tuple(t.stem for t in tokenize(text[a:b]))
            raw = text[a:b]
            assert words in lex.index or raw in lex.abbreviations


@SETTINGS
@given(SENTENCE)
def test_a_neutral_sentence_after_a_line_break_changes_nothing(mini_proposer, text):
    base = mini_proposer.propose(text)
    more = mini_proposer.propose(text + "\nThe weather was fine.")
    assert [(t.id, t.assertion, t.review_reasons, t.spans) for t in base.terms] == [(t.id, t.assertion, t.review_reasons, t.spans) for t in more.terms]


@SETTINGS
@given(SENTENCE, SENTENCE)
def test_sentences_are_read_independently(mini_proposer, first, second):
    both = {(t.id, t.assertion) for t in mini_proposer.propose(first + "\n" + second).terms}
    apart = {(t.id, t.assertion) for t in mini_proposer.propose(first).terms} | {(t.id, t.assertion) for t in mini_proposer.propose(second).terms}
    assert both == apart


# --------------------------------------------------------------------------------------------------------------------------- normaliser
FINDINGS = st.lists(st.tuples(st.sampled_from(MINI_PHENOTYPES), POLARITY), max_size=12)


@SETTINGS
@given(FINDINGS)
def test_the_profile_is_prepare_unless_a_term_is_both_present_and_excluded(mini_engine, mini_normaliser, findings):
    result = mini_normaliser.normalise([Finding(i, excluded=e) for i, e in findings])
    present = sorted({i for i, e in findings if not e})
    absent = sorted({i for i, e in findings if e})
    if set(present) & set(absent):
        assert result.abstain is not None and result.present == [] and result.absent == []
        return
    prepared = mini_engine.prepare(present, absent)
    ids = mini_engine.kb.term_ids
    assert result.abstain is None
    assert result.present == [ids[i] for i in prepared["present_used"]] and result.absent == [ids[i] for i in prepared["absent_used"]]
    assert not set(result.present) & set(result.absent)


@SETTINGS
@given(FINDINGS, st.integers(0, 10_000))
def test_the_profile_does_not_depend_on_the_order_of_the_findings(mini_normaliser, findings, seed):
    shuffled = list(findings)
    random.Random(seed).shuffle(shuffled)
    assert mini_normaliser.normalise([Finding(i, excluded=e) for i, e in findings]) == mini_normaliser.normalise([Finding(i, excluded=e) for i, e in shuffled])


@SETTINGS
@given(FINDINGS)
def test_normalising_the_profile_again_gives_the_same_profile(mini_normaliser, findings):
    first = mini_normaliser.normalise([Finding(i, excluded=e) for i, e in findings])
    again = mini_normaliser.normalise([Finding(i) for i in first.present] + [Finding(i, excluded=True) for i in first.absent])
    assert (again.present, again.absent) == (first.present, first.absent)


@SETTINGS
@given(st.lists(st.one_of(st.sampled_from(MINI_PHENOTYPES + ["HP:0000006", "HP:0003623", "HP:0001522", "HP:0009999", "HP:0000999", "HP:9999999", "junk"]),
                          st.text(max_size=30)), max_size=14))
def test_any_ids_give_sorted_unique_flags_and_a_valid_block(mini_normaliser, ids):
    result = mini_normaliser.normalise([Finding(i) for i in ids])
    assert S1bResult.model_validate(result.to_dict()) == result
    flags = [(f.id, f.code) for f in result.flags]
    assert flags == sorted(set(flags)) and result.unresolved == list(dict.fromkeys(result.unresolved))
    for values in (result.passthrough.inheritance, result.passthrough.onset, result.passthrough.modifier):
        assert values == sorted(set(values))


# ---------------------------------------------------------------------------------------------------------------------------- conformal
SCORES = st.lists(st.floats(min_value=0.0, max_value=1.0, allow_nan=False), min_size=1, max_size=300).map(sorted)
ALPHA = st.floats(min_value=0.01, max_value=0.99, allow_nan=False)


@SETTINGS
@given(SCORES, ALPHA)
def test_the_quantile_is_a_calibration_score_or_one_and_covers_the_calibration_cases(scores, alpha):
    n = len(scores)
    q = q_hat(scores, alpha)
    assert 1 <= quantile_rank(n, alpha) <= n + 1 and (q in scores or q == 1.0)
    if quantile_rank(n, alpha) <= n:
        assert sum(s <= q for s in scores) / n >= (1 - alpha) - 1e-9


@SETTINGS
@given(SCORES, ALPHA, ALPHA)
def test_a_smaller_alpha_gives_a_larger_or_equal_quantile(scores, a, b):
    low, high = sorted((a, b))
    assert q_hat(scores, low) >= q_hat(scores, high)


@SETTINGS
@given(st.lists(st.floats(min_value=0.0, max_value=1.0, allow_nan=False), max_size=60), st.floats(0, 1), st.floats(0, 1))
def test_the_conformal_set_grows_with_the_quantile(posteriors, q1, q2):
    low, high = sorted((q1, q2))
    rows = [(f"D{i}", p) for i, p in enumerate(posteriors)]
    assert set(conformal_set(rows, low)) <= set(conformal_set(rows, high))
    assert all(in_set(p, 1.0) for _, p in rows)


@SETTINGS
@given(st.integers(0, 300), st.integers(0, 300), st.integers(1, 300))
def test_the_clopper_pearson_bound_is_above_the_rate_and_grows_with_failures(f1, f2, n):
    a, b = sorted((min(f1, n), min(f2, n)))
    ua, ub = clopper_pearson_upper(a, n), clopper_pearson_upper(b, n)
    assert a / n - 1e-12 <= ua <= ub <= 1.0


# ------------------------------------------------------------------------------------------------------------------------------------ gate
@SETTINGS
@given(st.lists(st.floats(min_value=0.0, max_value=0.5, allow_nan=False), min_size=12, max_size=40), st.integers(1, 20), ALPHA)
def test_rule_a_proceeds_exactly_when_the_set_is_not_empty_and_within_k_max(posteriors, k_max, alpha):
    ordered = sorted(posteriors, reverse=True) + [0.0]
    ranking = Ranking(tuple(RankedDisease(f"SYNTH:D{i}", p, ("GENE_A",)) for i, p in enumerate(ordered)), n_universe=len(ordered))
    present = ["HP:0000252", "HP:0001250", "HP:0001263", "HP:0001290"]
    s1b = S1bResult(present=present, absent=[], passthrough=Passthrough(inheritance=[], onset=[], modifier=[]), folded=[], flags=[], unresolved=[])
    out = Gate(worked_example_calibration(), k_max=k_max).decide(s1b, s1a=S1aResult(terms=[]), ranking=ranking, alpha=alpha, ic_mass=sum(IC_CUTS) // 2)
    size = out.conformal_set.size
    assert (out.verdict == "proceed") == (0 < size <= k_max)
    if out.verdict == "proceed":
        assert len(out.conformal_set.diseases) == size and out.selection_record.alpha_spent == alpha
    assert out == Gate(worked_example_calibration(), k_max=k_max).decide(s1b, s1a=S1aResult(terms=[]), ranking=ranking, alpha=alpha, ic_mass=sum(IC_CUTS) // 2)
