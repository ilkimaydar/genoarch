"""Property tests (hypothesis): redaction run again on its own output changes nothing, offsets are valid, the same request gives the same bytes, and what
the field policy releases has the shape of a code. Every generated string is SYNTHETIC; email addresses are built with `chr(64)`."""
from __future__ import annotations

import copy
import json
import os
import re
from pathlib import Path

from genoarch_privacy import PrivacyReport, assess, load_fixture_corpus, make_context, synthetic_label_table
from genoarch_privacy.constants import PLACEHOLDER_PATTERN, TAU_CHOICES
from genoarch_privacy.data import default_dictionaries
from genoarch_privacy.detect import FILL, detect_text, fold_text, resolve
from genoarch_privacy.fields import PAYLOAD_FLAGS, apply_fields, plan_fields
from genoarch_privacy.hits import CLASS_PRIORITY, Hit
from genoarch_privacy.keys import derive_account_key, new_case_id, scoped_hmac
from genoarch_privacy.scoring import need_for
from genoarch_privacy.temporal import band_text
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from jsonschema import Draft202012Validator

from ._helpers import AT, TERMS_A, phenopacket_fields, request

CTX = make_context(table=synthetic_label_table())
CORPUS = load_fixture_corpus()
SCHEMA_DIR = Path(__file__).resolve().parent.parent / "schemas"
REPORT_VALIDATOR = Draft202012Validator(json.loads((SCHEMA_DIR / "PrivacyReport.schema.json").read_text(encoding="utf-8")))
EXAMPLES = int(os.environ.get("GENOARCH_HYPOTHESIS_EXAMPLES", "120"))  # more examples for a deeper one-off search; the default keeps the suite fast
SETTINGS = settings(
    max_examples=EXAMPLES, deadline=None, database=None, derandomize=True,
    suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large, HealthCheck.filter_too_much],
)
FEWER = settings(SETTINGS, max_examples=max(10, EXAMPLES // 3))
BAND = r"(?:[0-9]{1,2}-[0-9]{1,2}|[0-9]{2}\+) y"
REPLACEMENT = "(?:" + PLACEHOLDER_PATTERN + "|" + BAND + ")"
CLASS_ORDER = {"C0": 0, "C1": 1, "C2": 2, "C3": 3}

# --- strategies -------------------------------------------------------------------------------------------------------------------------------------

_DICT = default_dictionaries()
ORDINARY = (
    "the child was seen with seizures and delay mother reports since infancy no history of hearing loss at clinic follow up planned after testing "
    "results are in notes a to"
).split()
SEPARATORS = (" ", " ", ", ", ". ", "\n", "; ", " - ", "\t", "  ", " \U0001f600 ", "\u00a0")
FILLER = "the child was seen in clinic with the mother and the notes say that "

prose = st.lists(st.sampled_from(ORDINARY), min_size=1, max_size=6).map(" ".join)
names = st.builds(
    lambda given, surname: ("", f"{given.title()} {surname.title()}"), st.sampled_from(sorted(_DICT.given_names)), st.sampled_from(sorted(_DICT.surnames)),
)
phones = st.sampled_from(["555-0100", "(555) 010-0199", "+1 555 010 0199", "555.010.0199", "555-010-0199"]).map(lambda s: ("mother ", s))
emails = st.builds(
    lambda local, domain: ("", f"{local}{AT}{domain}"),
    st.sampled_from(["pat.testcase", "j.doe", "family_contact"]), st.sampled_from(["example.org", "clinic.example.net", "mail.example.com"]),
)
urls = st.sampled_from(["https://portal.example.org/case/12", "http://clinic.example.net/p?id=7", "www.example.org/page", "192.0.2.15"]).map(lambda s: ("", s))
record_ids = st.sampled_from([("MRN ", "12345678"), ("MRN: ", "SYN-0042"), ("Account no. ", "99887766"), ("", "000-12-3456")])
dates = st.sampled_from(["2026-03-14", "03/14/2026", "14 March 2026", "March 14, 2026", "2025-12-01", "1/2/2024"]).map(lambda s: ("seen ", s))
places = st.sampled_from(sorted(p[0].title() for p in _DICT.places if len(p) == 1)).map(lambda s: ("in ", s))
streets = st.sampled_from(["12 Mockfield Street", "400 Testburg Avenue"]).map(lambda s: ("lives at ", s))
secret_fragments = st.one_of(names, phones, emails, urls, record_ids, dates, places, streets)


@st.composite
def constructed(draw):
    """(text, secrets): ordinary prose with identifiers of known form dropped in. A secret is (start, end, surface) in code points."""
    parts = [FILLER]
    secrets: list[tuple[int, int, str]] = []
    pos = len(FILLER)
    for _ in range(draw(st.integers(min_value=1, max_value=5))):
        lead = draw(prose) + draw(st.sampled_from(SEPARATORS))
        label, secret = draw(secret_fragments)
        tail = draw(st.sampled_from(SEPARATORS))
        parts.extend([lead, label, secret, tail])
        start = pos + len(lead) + len(label)
        secrets.append((start, start + len(secret), secret))
        pos = start + len(secret) + len(tail)
    return "".join(parts), secrets


arbitrary_text = st.text(alphabet=st.characters(blacklist_categories=("Cs",)), max_size=160)
mixed_text = st.one_of(constructed().map(lambda c: c[0]), arbitrary_text, st.tuples(prose, arbitrary_text).map(lambda t: FILLER + t[0] + " " + t[1]))


def e0(text: str, ctx=CTX, **kwargs):
    return assess(request(text, step="E0", **kwargs), context=ctx)


def spans_of(report, text_id: str = "note_1"):
    return [s for s in report.spans if s.text_id == text_id]


# --- offsets ----------------------------------------------------------------------------------------------------------------------------------------


@SETTINGS
@given(mixed_text)
def test_spans_are_ordered_inside_the_text_and_do_not_overlap(text):
    report = e0(text)
    cursor = 0
    for span in spans_of(report):
        assert 0 <= cursor <= span.start < span.end <= len(text)
        cursor = span.end


@SETTINGS
@given(mixed_text)
def test_the_redacted_text_is_the_original_with_each_replaced_span_swapped_for_a_placeholder_or_a_band(text):
    report = e0(text)
    if not report.redacted:  # a text the detectors cannot read is left out of the output
        return
    pieces, cursor = [], 0
    for span in spans_of(report):
        if span.action == "keep":
            continue
        pieces.append(re.escape(text[cursor:span.start]))
        cursor = span.end
    pieces.append(re.escape(text[cursor:]))
    pattern = ("(" + REPLACEMENT + ")").join(pieces)
    assert re.fullmatch(pattern, report.redacted[0].text, flags=re.DOTALL) is not None


@SETTINGS
@given(constructed())
def test_every_secret_lies_inside_one_span_and_is_gone_from_the_output(built):
    text, secrets = built
    report = e0(text)
    assert report.redacted, "the constructed text is English prose and must be scanned"
    covering = spans_of(report)
    for start, end, surface in secrets:
        assert any(s.start <= start and end <= s.end and s.action != "keep" for s in covering), (surface, [(s.start, s.end, s.cls) for s in covering])
        assert surface not in report.redacted[0].text


@SETTINGS
@given(st.text(alphabet=st.sampled_from("\U0001f600\U0001f9ec\u00e9\u0301 "), max_size=12), constructed())
def test_astral_characters_before_a_secret_do_not_shift_its_offsets(lead, built):
    text, secrets = built
    shifted = lead + text
    report = e0(shifted)
    covering = spans_of(report)
    for start, end, surface in secrets:
        assert any(s.start <= start + len(lead) and end + len(lead) <= s.end for s in covering), surface


@SETTINGS
@given(arbitrary_text)
def test_folding_keeps_the_length_and_is_idempotent(text):
    folded = fold_text(text)
    assert len(folded) == len(text)
    assert fold_text(folded) == folded


@SETTINGS
@given(arbitrary_text)
def test_detection_gives_ordered_disjoint_hits_inside_the_text(text):
    cursor = 0
    for hit in detect_text(text, CTX.detect):
        assert cursor <= hit.start < hit.end <= len(text)
        cursor = hit.end


# --- idempotence -----------------------------------------------------------------------------------------------------------------------------------


@SETTINGS
@given(mixed_text)
def test_redacting_the_output_changes_nothing(text):
    first = e0(text)
    if not first.redacted:
        return
    second = e0(first.redacted[0].text)
    assert second.redacted[0].text == first.redacted[0].text


@SETTINGS
@given(constructed())
def test_the_second_pass_over_a_redacted_text_replaces_nothing(built):
    first = e0(built[0])
    second = e0(first.redacted[0].text)
    assert [s for s in second.spans if s.action != "keep"] == []


@FEWER
@given(mixed_text)
def test_redacting_the_output_changes_nothing_under_the_repository_label_table(real_ctx, text):
    first = e0(text, ctx=real_ctx)
    if not first.redacted:
        return
    assert e0(first.redacted[0].text, ctx=real_ctx).redacted[0].text == first.redacted[0].text


@SETTINGS
@given(st.integers(min_value=0, max_value=140))
def test_an_age_band_is_not_read_as_an_age_again(years):
    band = band_text(years)
    low, high = (int(band.split("+")[0]), 10**6) if "+" in band else tuple(int(x) for x in band[:-2].split("-"))
    assert low <= years <= high
    assert [h for h in detect_text(band, CTX.detect) if h.action != "keep"] == []
    assert [h for h in detect_text(f"the child was seen at age {band}", CTX.detect) if h.action != "keep" and h.cls == "AGE"] == []


@SETTINGS
@given(st.integers(min_value=0, max_value=300))
def test_age_bands_are_five_years_wide_and_one_band_covers_90_and_above(years):
    band = band_text(years)
    assert (band == "90+ y") == (years >= 90)
    if years < 90:
        low, high = (int(x) for x in band[:-2].split("-"))
        assert low % 5 == 0 and high == low + 4


@SETTINGS
@given(st.lists(st.sampled_from(["[NAME_1]", "[DATE_2: day 3]", "[ID_9]", "[DATE_4: no year]", "[DATE_5: 2026]", "[UNRESOLVED_1]"]), max_size=5), prose)
def test_text_made_of_placeholders_and_plain_words_is_left_alone(items, words):
    text = FILLER + " ".join(items + [words])
    report = e0(text)
    assert report.redacted[0].text == text and [x for x in report.spans if x.action != "keep"] == []


@SETTINGS
@given(
    st.sampled_from(["http://clinic.example.org/", "www.example.org/p/", "https://portal.example.org/a/b/"]),
    st.sampled_from(["[NAME_1]", "[ID_2]", "[DATE_3: day 4]"]), st.sampled_from(["/chart.html", "x", ""]),
)
def test_a_placeholder_inside_a_url_is_not_a_way_around_redaction(head, placeholder, tail):
    report = e0(FILLER + "see " + head + placeholder + tail + " now")
    assert "example.org" not in report.redacted[0].text
    assert placeholder in report.redacted[0].text


# --- resolution of overlapping hits ---------------------------------------------------------------------------------------------------------


RULE_NAMES = ("R-EMAIL", "T-DATE-ISO", "N-TITLE", "G-EPONYM", "D-NAME", "U-UNKNOWN", "F-FAMILY", "R-ID-LABEL", "M-MERGED")


@st.composite
def hit_lists(draw):
    out = []
    for _ in range(draw(st.integers(min_value=0, max_value=8))):
        start = draw(st.integers(min_value=0, max_value=30))
        length = draw(st.integers(min_value=1, max_value=12))
        rule = draw(st.sampled_from(RULE_NAMES))
        cls = draw(st.sampled_from(sorted(CLASS_PRIORITY)))
        keep = rule.startswith(("G-", "F-"))
        action = "keep" if keep else draw(st.sampled_from(["replace", "review"]))
        out.append(Hit(start, start + length, cls, "rule" if rule[0] in "RTN" else "dict", action, rule))
    return out


@SETTINGS
@given(hit_lists(), st.randoms(use_true_random=False))
def test_resolution_gives_ordered_disjoint_hits_whatever_the_input_order(hits, rnd):
    kept = resolve(list(hits))
    for left, right in zip(kept, kept[1:]):
        assert left.end <= right.start
    shuffled = list(hits)
    rnd.shuffle(shuffled)
    assert resolve(shuffled) == kept


@SETTINGS
@given(hit_lists())
def test_resolution_loses_no_character_that_a_replacing_hit_covered_unless_a_keep_hit_overlaps_it(hits):
    kept = resolve(list(hits))
    covered = {i for h in kept if h.action != "keep" for i in range(h.start, h.end)}
    keeps = {i for h in hits if h.action == "keep" for i in range(h.start, h.end)}
    for hit in hits:
        if hit.action != "keep":
            missing = {i for i in range(hit.start, hit.end) if i not in covered}
            assert missing <= keeps


# --- determinism, purity and the shape of every report --------------------------------------------------------------------------------------


STEPS = ("E0", "E1", "E2", "E3")
PAYLOADS = tuple(PAYLOAD_FLAGS)
json_leaf = st.one_of(
    st.none(), st.booleans(), st.integers(-(10**6), 10**6), st.text(max_size=24),
    st.sampled_from(["HP:0001250", "P7Y", "FEMALE", "NCBITaxon:9606", "SCN1A", "c.1A>G"]),
)
json_tree = st.recursive(
    json_leaf,
    lambda children: st.one_of(st.lists(children, max_size=3), st.dictionaries(st.text(max_size=10), children, max_size=3)),
    max_leaves=10,
)
field_keys = st.sampled_from(["phenopacket", "casespec", "variants", "other"])
random_fields = st.one_of(st.none(), st.dictionaries(field_keys, json_tree, max_size=3))
term_sets = st.lists(st.sampled_from([*TERMS_A, "HP:0004322", "HP:0001629", "HP:0001252", "HP:0000365", "HP:0001251", "HP:0000639"]), max_size=5, unique=True)


@st.composite
def requests(draw):
    step = draw(st.sampled_from(STEPS))
    payload = draw(st.sampled_from(PAYLOADS))
    fields = draw(random_fields)
    if draw(st.booleans()):
        genes = tuple(draw(st.lists(st.sampled_from(["SYNTHGENE1", "SYNTHGENE2", "SCN1A"]), max_size=2)))
        fields = phenopacket_fields(tuple(draw(term_sets)), genes=genes, sex=draw(st.sampled_from([None, "FEMALE", "MALE"])))
    text = draw(st.one_of(st.none(), mixed_text))
    tau = draw(st.sampled_from(TAU_CHOICES))
    data_class = draw(st.sampled_from(["C0", "C1", "C2", "C3"]))
    return request(text, step=step, payload=payload, fields=fields, reid_tau=tau, data_class=data_class)


@SETTINGS
@given(requests(), st.booleans())
def test_assess_always_returns_a_report_that_fits_its_schema_and_round_trips(req, with_corpus):
    report = assess(req, corpus=CORPUS if with_corpus else None, context=CTX)
    document = json.loads(report.model_dump_json())
    assert list(REPORT_VALIDATOR.iter_errors(document)) == []
    assert PrivacyReport.model_validate_json(report.model_dump_json()) == report


@SETTINGS
@given(requests(), st.booleans())
def test_the_same_request_gives_the_same_bytes_and_a_fresh_context_does_too(req, with_corpus):
    corpus = CORPUS if with_corpus else None
    first = assess(req, corpus=corpus, context=CTX).model_dump_json()
    assert assess(copy.deepcopy(req), corpus=corpus, context=CTX).model_dump_json() == first
    assert assess(req, corpus=corpus, context=make_context(table=synthetic_label_table())).model_dump_json() == first


@SETTINGS
@given(requests(), requests())
def test_another_request_in_between_changes_nothing(first, other):
    before = assess(first, corpus=CORPUS, context=CTX).model_dump_json()
    assess(other, corpus=CORPUS, context=CTX)
    assert assess(first, corpus=CORPUS, context=CTX).model_dump_json() == before


@SETTINGS
@given(requests(), st.booleans())
def test_assess_does_not_change_the_request(req, with_corpus):
    before = json.dumps(req, sort_keys=True, default=str)
    assess(req, corpus=CORPUS if with_corpus else None, context=CTX)
    assert json.dumps(req, sort_keys=True, default=str) == before


@SETTINGS
@given(requests(), st.booleans())
def test_the_effective_class_is_never_below_the_record_class_and_the_verdict_fits_the_abstention(req, with_corpus):
    report = assess(req, corpus=CORPUS if with_corpus else None, context=CTX)
    assert CLASS_ORDER[report.effective_class] >= CLASS_ORDER[req["gov"]["data_class"]]
    assert (report.verdict == "abstain") == (report.abstain is not None)
    if req["dest"]["step"] == "E0":
        assert report.abstain is None or report.abstain.code == "PRIV_BLOCKED"
    assert report.label in ("identifiable", "reduced")


@SETTINGS
@given(requests(), st.booleans())
def test_the_reduced_label_needs_every_one_of_its_conditions(req, with_corpus):
    report = assess(req, corpus=CORPUS if with_corpus else None, context=CTX)
    if report.label == "reduced":
        assert req["dest"]["step"] != "E0" and report.verdict == "pass"
        assert report.risk.k_hat is not None and report.risk.k_hat >= need_for(req["gov"]["reid_tau"])
        assert report.risk.public_match is False and report.risk.direct_residual == 0 and report.contradictions == []
        assert report.effective_class == req["gov"]["data_class"]


# --- the field policy -----------------------------------------------------------------------------------------------------------------------


RICH = {
    "phenopacket": {
        "id": "PP-1", "subject": {"id": "S-1", "alternateIds": ["x"], "dateOfBirth": "2019-01-01", "timeAtLastEncounter": {"age": {"iso8601duration": "P7Y"}},
                                  "sex": "FEMALE", "taxonomy": {"id": "NCBITaxon:9606", "label": "Homo sapiens"}, "vitalStatus": {"status": "ALIVE"}},
        "phenotypicFeatures": [{"type": {"id": "HP:0001250", "label": "Seizure"}}, {"type": {"id": "HP:0001263"}, "excluded": True}],
        "interpretations": [{"diagnosis": {"genomicInterpretations": [{"gene": {"symbol": "SCN1A"}, "variantInterpretation": {
            "variationDescriptor": {"expressions": [{"value": "NM_000001.3:c.100del"}], "geneContext": {"symbol": "KMT2D"}}}}]}}],
        "metaData": {"created": "2026-03-14T10:00:00Z", "createdBy": "x", "phenopacketSchemaVersion": "2.0",
                     "resources": [{"id": "hp", "name": "human phenotype ontology", "url": "http://purl.example.org/hp.owl", "namespacePrefix": "HP",
                                    "version": "2026-01-01"}]},
        "files": [], "biosamples": [], "diseases": [],
    },
    "casespec": {
        "schema_version": "2.0", "case_id": "c1", "created_year": 2026, "knowledge_asof": "2026-03-01", "f1_case_ref": "x", "assembly": "GRCh38",
        "phenotype_terms": [{"hpo_id": "HP:0001250", "status": "present"}, {"hpo_id": "HP:0001263", "status": "excluded"}], "sex": "M",
        "inheritance_models": ["AD", "AR"], "variants": [{"key": "k1", "calls": {"P": "het"}}], "pedigree": {}, "prior_tests": [], "engine_mode": "blended",
        "universe": ["OMIM"],
    },
    "variants": [{"gene": "KMT2D", "hgvs": "c.1A>G", "zygosity": "het"}],
}


def _paths(node, prefix=()):
    """Every path to a leaf or an empty container of a JSON-like tree."""
    if isinstance(node, dict) and node:
        for key, value in node.items():
            yield from _paths(value, (*prefix, key))
    elif isinstance(node, list) and node:
        for index, value in enumerate(node):
            yield from _paths(value, (*prefix, index))
    else:
        yield prefix


RICH_PATHS = sorted(set(_paths(RICH)), key=repr)
replacements = st.one_of(json_tree, st.text(min_size=1, max_size=40), st.sampled_from(["Pat Testcase", "see the chart", "pat" + AT + "example.org"]))
mutations = st.lists(st.tuples(st.sampled_from(RICH_PATHS), replacements), max_size=5)


def mutated(changes):
    tree = copy.deepcopy(RICH)
    for path, value in changes:
        node = tree
        for step in path[:-1]:
            node = node[step]
        node[path[-1]] = value
    return tree


def _strings(node, path=()):
    if isinstance(node, str):
        yield path, node
    elif isinstance(node, dict):
        for key, value in node.items():
            yield from _strings(key, (*path, "<key>"))
            yield from _strings(value, (*path, key))
    elif isinstance(node, list):
        for value in node:
            yield from _strings(value, (*path, "<item>"))


def _ids():
    source = iter(f"case_{chr(97 + i % 26) * 12}" for i in range(10_000))
    return lambda: next(source)


@SETTINGS
@given(mutations, st.sampled_from(PAYLOADS))
def test_no_released_string_holds_a_space_unless_it_is_a_resource_name(changes, payload):
    cleaned = apply_fields(mutated(changes), payload, _ids())
    for path, value in _strings(cleaned):
        if path[-1] == "name" and "resources" in path:
            assert re.fullmatch(r"[A-Za-z0-9 ().,_-]{1,120}", value)
        else:
            assert re.fullmatch(r"[^\s]{0,200}", value), (path, value)


@SETTINGS
@given(mutations, st.sampled_from(PAYLOADS))
def test_planning_and_applying_are_pure_and_the_input_is_not_changed(changes, payload):
    tree = mutated(changes)
    before = json.dumps(tree, sort_keys=True)
    plan = plan_fields(tree, payload)
    assert plan == plan_fields(copy.deepcopy(tree), payload)
    assert apply_fields(tree, payload, _ids()) == apply_fields(copy.deepcopy(tree), payload, _ids())
    assert json.dumps(tree, sort_keys=True) == before
    paths = [row.path for row in plan.rows]
    assert len(paths) == len(set(paths)) and all(p.startswith("/") for p in paths)


@SETTINGS
@given(random_fields, st.sampled_from(PAYLOADS))
def test_the_field_policy_never_raises_on_any_json_shape(fields, payload):
    plan_fields(fields, payload)
    json.dumps(apply_fields(fields, payload, _ids()))


def _keys(node):
    if isinstance(node, dict):
        for key, value in node.items():
            yield key
            yield from _keys(value)
    elif isinstance(node, list):
        for value in node:
            yield from _keys(value)


TEXT_PAYLOAD_NEVER_CARRIES = {
    "phenotypicFeatures", "phenotype_terms", "interpretations", "variants", "sex", "timeAtLastEncounter", "taxonomy", "created", "metaData", "hgvs", "gene",
    "key",
}


@SETTINGS
@given(mutations)
def test_the_text_payload_releases_no_term_gene_variant_sex_age_or_date_of_a_field(changes):
    cleaned = apply_fields(mutated(changes), "text", _ids())
    assert TEXT_PAYLOAD_NEVER_CARRIES.isdisjoint(_keys(cleaned))


# --- keys and case ids ----------------------------------------------------------------------------------------------------------------------


KEY = bytes(range(32))
json_values = st.one_of(st.integers(-1000, 1000), st.text(max_size=12), st.lists(st.integers(0, 9), max_size=3))
json_objects = st.dictionaries(st.text(max_size=8), json_values, max_size=4)


@SETTINGS
@given(json_objects)
def test_a_keyed_hash_is_stable_and_separates_purpose_scope_key_and_value(obj):
    token = scoped_hmac(obj, KEY, "spec_hash")
    assert token == scoped_hmac(copy.deepcopy(obj), KEY, "spec_hash") and re.fullmatch(r"hmac-sha256:[0-9a-f]{64}", token)
    assert token != scoped_hmac(obj, KEY, "params_hash")
    assert token != scoped_hmac(obj, bytes(reversed(KEY)), "spec_hash")
    assert token != scoped_hmac({"wrapped": obj}, KEY, "spec_hash")


@SETTINGS
@given(st.text(min_size=1, max_size=20), st.text(min_size=1, max_size=20))
def test_two_accounts_get_two_keys_and_one_account_always_gets_the_same_key(first, second):
    deployment = bytes(range(32))
    assert derive_account_key(deployment, first) == derive_account_key(deployment, first)
    assert (derive_account_key(deployment, first) == derive_account_key(deployment, second)) == (first == second)


@SETTINGS
@given(st.binary(min_size=16, max_size=16))
def test_a_case_id_made_from_any_bytes_has_the_form_and_is_not_an_identifier(raw):
    try:
        ident = new_case_id(lambda n: raw)
    except ValueError:
        return  # the same bytes cannot be drawn again; only an input that looks like an identifier gets here
    assert re.fullmatch(r"case_[0-9a-z]{16}", ident)
    assert re.search(r"[0-9]{4}", ident) is None
    assert ident == new_case_id(lambda n: raw)


def test_the_filler_character_is_not_part_of_any_placeholder():
    assert FILL not in PLACEHOLDER_PATTERN
    assert re.compile(PLACEHOLDER_PATTERN).search("[NAME_1]" + FILL + "[ID_2]").group(0) == "[NAME_1]"
