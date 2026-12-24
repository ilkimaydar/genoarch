"""Parity vectors for the browser Worker (ENG01 builds it; this package only says what it must reproduce).

`golden/js_vectors.json` holds texts, the spans the Python detectors find in them, and the redacted text, under the synthetic label table and the
default options. A port reads the file, replaces `{AT}` by the at sign in every text (the file never holds an email address), runs its detectors and
must produce the same spans (offsets in Unicode code points, and in UTF-16 code units for a JavaScript string), the same rule ids and the same
redacted text. Regenerate with `GENOARCH_UPDATE_GOLDEN=1 pytest tests/test_js_vectors.py` and review the diff: a change here changes what a port must do.
"""
import json
import re

import pytest
from genoarch_privacy import make_context, scoped_hmac, synthetic_label_table
from genoarch_privacy.constants import TAU_CHOICES
from genoarch_privacy.detect import detect_text, language_problem
from genoarch_privacy.redact import RedactionOptions, redact
from genoarch_privacy.rules import RULES
from genoarch_privacy.scoring import need_for, risk_score
from genoarch_privacy.temporal import temporal_manifest

from ._golden import GOLDEN_DIR, assert_golden
from ._helpers import AT

CTX = make_context(table=synthetic_label_table())
FILLER = " the child was seen with the mother and the notes say that"

# (id, text). `{AT}` stands for the at sign. The set is meant to touch every rule, every placeholder form and every kind of offset shift.
TEXTS = [
    ("email", "write to pat.testcase{AT}example.org now" + FILLER),
    ("email_upper", "Mail PAT.TESTCASE{AT}EXAMPLE.ORG." + FILLER),
    ("phone_us", "call (555) 010-0199 or 555-010-0198 or +1 555 010 0197 or 555.010.0196" + FILLER),
    ("phone_7", "phone 555-0100 tonight" + FILLER),
    ("phone_label", "tel: 5550100 and mobile 555 0101" + FILLER),
    ("phone_intl", "ring +44 20 7946 0958 now" + FILLER),
    ("phone_unit", "dose 300-1000 mg and 12-0100 units" + FILLER),
    ("url_scheme", "see https://portal.example.org/case/12?x=1 for details" + FILLER),
    ("url_www", "see www.example.org/page and WWW.EXAMPLE.COM" + FILLER),
    ("url_bare", "see portal.example.org/case and clinic.example.net" + FILLER),
    ("ipv4", "host 192.0.2.15 and 198.51.100.7" + FILLER),
    ("ipv6", "host 2001:db8::1 and 2001:0db8:0000:0000:0000:0000:0000:0002" + FILLER),
    ("id_mrn", "MRN 12345678 and MRN: SYN-0042 and patient id: SYN-77" + FILLER),
    ("id_ssn", "SSN 000-12-3456 on file and number 000-12-3457 here" + FILLER),
    ("id_long", "number 123456789012 on the form" + FILLER),
    ("id_account", "account number SYN9988 and record no. SYN-5" + FILLER),
    ("postal_label", "ZIP 12345 and postal code: AB1 2CD" + FILLER),
    ("postal_state", "lives in Exampleville, OH 43004" + FILLER),
    ("postal_uk", "post AB1 2CD today" + FILLER),
    ("postal_ca", "post A1A 1A1 today" + FILLER),
    ("street", "lives at 12 Mockfield Street and 400 Testburg Avenue" + FILLER),
    ("pobox", "send to PO Box 123 please" + FILLER),
    ("org_suffix", "seen at Mockfield Clinic and Testburg General Hospital" + FILLER),
    ("org_of", "from the University of Testburg team" + FILLER),
    ("date_iso", "seen 2026-03-14 and again 2026-03-20T10:00:00Z" + FILLER),
    ("date_mdy", "seen 03/14/2026 and 3/20/2026" + FILLER),
    ("date_dmy", "seen 14/03/2026 and 20.03.2026" + FILLER),
    ("date_ambiguous", "seen 03/04/2026" + FILLER),
    ("date_two_digit_year", "seen 14/03/26 and 14/03/99" + FILLER),
    ("date_month_names", "seen March 14, 2026 and 14 March 2026 and Mar 14 and 14 Mar" + FILLER),
    ("date_month_year", "since March 2026 and in 2019" + FILLER),
    ("date_invalid", "seen 31/02/2026 and 2026-13-45" + FILLER),
    ("age_forms", "aged 7 and age: 8 and 9 y and 10 yo and 11 years old and 12-year-old and 18 months old and 3 weeks old and 5 days old" + FILLER),
    ("age_context", "at 3 years of age, aged 12 months, onset at age 2" + FILLER),
    ("age_top", "a 91 y woman and 90+ y and 5-9 y" + FILLER),
    ("age_not", "dose 7 mg and 7 kg and 7 cm and IQ 65 and 7%" + FILLER),
    ("name_dict", "Pat Testcase and Quinn Sample were there" + FILLER),
    ("name_title", "Dr Canaryfield and Mrs. Oakmont spoke" + FILLER),
    ("name_label", "Patient: Zed Quillfeather. Name: Orinth Wexcombe" + FILLER),
    ("name_weak", "his mother Vexley came" + FILLER),
    ("name_family_words", "mother, father, sister and uncle came" + FILLER),
    ("place_org_dict", "at Mockfield Clinic in Exampleville and Testburg and Dummyton Family Practice" + FILLER),
    ("eponym", "features overlap Cornelia de Lange syndrome and Horner syndrome" + FILLER),
    ("eponym_surname", "Dr. Lange said the child was seen" + FILLER),
    ("gene", "a variant in SCN1A and KMT2D and scn1a" + FILLER),
    ("unresolved_word", "seen by Xylophonist Brandlewick today" + FILLER),
    ("unresolved_digits", "form 12345678 and 123456 and 1234567" + FILLER),
    ("accession", "see OMIM 607208 and PMID 12345678 and HP:0001250" + FILLER),
    ("placeholders", "[NAME_1] met [DATE_2: day 3] near [ID_1] and [UNRESOLVED_4]" + FILLER),
    ("fake_placeholder", "seen [NAME_1: Jane Smith] and [DATE_2: no year]" + FILLER),
    ("url_with_placeholder", "see http://clinic.example.org/[NAME_1]/chart.html now" + FILLER),
    ("astral_before", "\U0001f600\U0001f9ec pat.testcase{AT}example.org and 555-0100" + FILLER),
    ("astral_between", "Pat Testcase \U0001f600 saw 2026-03-14 \U0001f9ec at Mockfield Clinic" + FILLER),
    ("combining", "e\u0301 Pat Testcase 555-0100" + FILLER),
    ("nbsp_and_fullwidth", "call\u00a0555\u20130100 and \uff15\uff15\uff15-\uff10\uff11\uff10\uff10 and MRN\u00a012345678" + FILLER),
    ("dashes", "phone 555\u20110100 and 555\u22120100" + FILLER),
    ("newlines", "line one\nMRN 12345678\r\nline two pat.testcase{AT}example.org\n\nlast 555-0100" + FILLER),
    ("tabs", "a\tb\t2026-03-14\t555-0100" + FILLER),
    ("empty", ""),
    ("short", "ok"),
    ("only_identifier", "555-0100"),
    (
        "not_english",
        "Der Patient wurde gestern von Dr. Muster untersucht und die Mutter hat angerufen unter 555-0100 heute wegen der Ergebnisse der "
        "genetischen Untersuchung der Familie. " * 3,
    ),
    ("other_script", "\u60a3\u8005\u306f\u6628\u65e5\u75c5\u9662\u3067\u8a3a\u5bdf\u3092\u53d7\u3051\u307e\u3057\u305f\u3002" * 6),
]


def real(text):
    return text.replace("{AT}", AT)


def utf16(text, index):
    return len(text[:index].encode("utf-16-le")) // 2


def build():
    vectors = []
    for vector_id, template in TEXTS:
        text = real(template)
        hits = detect_text(text, CTX.detect)
        out, spans = redact([("v", text)], {"v": hits}, RedactionOptions())
        rules = {(h.start, h.end): h.rule for h in hits}
        vectors.append({
            "id": vector_id,
            "text": template,
            "gate": language_problem(text, "en"),
            "spans": [
                {
                    "start": s.start, "end": s.end, "start16": utf16(text, s.start), "end16": utf16(text, s.end), "cls": s.cls, "detector": s.detector,
                    "action": s.action, "rule": rules[(s.start, s.end)], "replacement": s.replacement,
                }
                for s in spans
            ],
            "redacted": out[0][1],
        })
    key = bytes(range(32))
    objects = [{}, {"a": 1}, {"b": [1, 2, {"c": None}], "a": "x"}, {"n": "\u00e9\U0001f600", "f": 0.5, "t": True}, {"deep": {"z": 1, "y": [[], {}]}}]
    return {
        "what_this_is": (
            "Parity vectors for a port of the genoarch_privacy detectors. Texts hold {AT} where the at sign goes. Offsets are in Unicode code points "
            "(start, end) and in UTF-16 code units (start16, end16). The label table is the synthetic one; options are the defaults (day offsets from the "
            "first full date). Content is SYNTHETIC."
        ),
        "label_table": "synthetic",
        "options": {"date_policy": "day_offset", "day0": None},
        "vectors": vectors,
        "scores": {
            "note": "risk_score(k_hat) = round(1/k_hat, 4) with Python's round (half to even on the exact binary value), and 1.0 for 0. k = 32 gives 0.0312.",
            "values": {str(k): risk_score(k) for k in [*range(0, 131), 200, 412, 1000, 4096]},
            "required_k": {str(tau): need_for(tau) for tau in TAU_CHOICES},
        },
        "keyed_hashes": {
            "note": (
                "scoped_hmac(object, key, purpose) = 'hmac-sha256:' + hex HMAC-SHA-256 of the canonical JSON of {purpose, value}. "
                "The key is a throwaway test key."
            ),
            "throwaway_test_key_hex": key.hex(),
            "values": [
                {"object": obj, "spec_hash": scoped_hmac(obj, key, "spec_hash"), "params_hash": scoped_hmac(obj, key, "params_hash")} for obj in objects
            ],
        },
    }


DOCUMENT = build()
VECTORS = DOCUMENT["vectors"]


def document_text():
    return json.dumps(DOCUMENT, indent=1, sort_keys=True, ensure_ascii=True) + "\n"


# --- the file ----------------------------------------------------------------------------------------------------------------------------------------


def test_the_vector_file_matches_what_the_detectors_do_now():
    assert_golden("js_vectors.json", document_text())


def test_the_vector_file_never_holds_an_email_address():
    text = (GOLDEN_DIR / "js_vectors.json").read_text(encoding="utf-8")
    assert re.search(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+", text) is None and "{AT}" in text


def test_the_set_is_large_and_its_ids_are_unique():
    ids = [v["id"] for v in VECTORS]
    assert len(ids) >= 60 and len(set(ids)) == len(ids)


def test_the_file_is_ascii_so_that_no_tool_changes_a_character_on_the_way():
    text = (GOLDEN_DIR / "js_vectors.json").read_text(encoding="utf-8")
    assert text.isascii()
    assert json.loads(text)["vectors"][0]["text"] == VECTORS[0]["text"]


# --- offsets -----------------------------------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("vector", VECTORS, ids=lambda v: v["id"])
def test_the_code_point_offsets_slice_the_text_and_the_utf16_offsets_slice_the_same_characters(vector):
    text = real(vector["text"])
    encoded = text.encode("utf-16-le")
    for span in vector["spans"]:
        assert 0 <= span["start"] < span["end"] <= len(text)
        assert encoded[span["start16"] * 2:span["end16"] * 2].decode("utf-16-le") == text[span["start"]:span["end"]]
        assert span["start16"] <= span["end16"] <= len(encoded) // 2


@pytest.mark.parametrize("vector", VECTORS, ids=lambda v: v["id"])
def test_the_redacted_text_is_the_text_with_each_replaced_span_swapped_for_its_replacement(vector):
    text = real(vector["text"])
    pieces, cursor = [], 0
    for span in vector["spans"]:
        if span["replacement"] is None:
            continue
        pieces.append(text[cursor:span["start"]])
        pieces.append(span["replacement"])
        cursor = span["end"]
    pieces.append(text[cursor:])
    assert "".join(pieces) == vector["redacted"]


def test_astral_characters_make_the_two_offset_kinds_differ():
    shifted = next(v for v in VECTORS if v["id"] == "astral_before")
    first = shifted["spans"][0]
    assert first["start16"] - first["start"] == 2 and first["end16"] - first["end"] == 2
    assert all(s["start16"] == s["start"] for s in next(v for v in VECTORS if v["id"] == "email")["spans"])


def test_a_combining_mark_and_a_no_break_space_do_not_shift_the_offsets_between_the_two_kinds():
    for vector_id in ("combining", "nbsp_and_fullwidth", "dashes"):
        assert all(s["start16"] == s["start"] and s["end16"] == s["end"] for s in next(v for v in VECTORS if v["id"] == vector_id)["spans"])


# --- coverage ----------------------------------------------------------------------------------------------------------------------------------------


def test_every_rule_fires_in_at_least_one_vector():
    fired = {s["rule"] for v in VECTORS for s in v["spans"]}
    expected = {rule.id for rule in RULES}
    manifest = temporal_manifest()
    expected |= {rule["id"] for rule in manifest["date_rules"]} | {rule["id"] for rule in manifest["age_rules"]}
    expected |= {"N-TITLE", "N-LABEL", "N-WEAK", "D-NAME", "D-PLACE", "D-ORG", "F-FAMILY", "G-EPONYM", "G-GENE", "U-UNKNOWN", "U-DIGITS"}
    assert expected - fired == set(), sorted(expected - fired)


def test_every_action_class_and_gate_result_is_present():
    spans = [s for v in VECTORS for s in v["spans"]]
    assert {s["action"] for s in spans} == {"replace", "offset", "band", "review", "keep"}
    assert {s["cls"] for s in spans} >= {"NAME", "CONTACT", "ID", "DATE", "AGE", "PLACE", "ORG", "URL_IP", "UNRESOLVED", "FAMILY"}
    assert {v["gate"] for v in VECTORS} >= {None, "language_ratio", "script"}


def test_every_placeholder_form_appears_in_a_redacted_text():
    redacted = " ".join(v["redacted"] for v in VECTORS)
    forms = [rf"\[{cls}_[0-9]+\]" for cls in ("NAME", "CONTACT", "ID", "PLACE", "ORG", "URL_IP", "UNRESOLVED")]
    forms += [r"\[DATE_[0-9]+: day -?[0-9]+\]", r"\[DATE_[0-9]+: [0-9]{4}\]", r"\[DATE_[0-9]+: no year\]", r"[0-9]+-[0-9]+ y", r"90\+ y"]
    for form in forms:
        assert re.search(form, redacted), form


def test_the_day_zero_is_the_first_full_date_of_each_vector():
    vector = next(v for v in VECTORS if v["id"] == "date_iso")
    assert "[DATE_1: day 0]" in vector["redacted"] and "[DATE_2: day 6]" in vector["redacted"]


# --- scores and hashes -------------------------------------------------------------------------------------------------------------------------------


def test_the_score_table_has_the_half_to_even_case_a_port_gets_wrong():
    scores = DOCUMENT["scores"]["values"]
    assert scores["0"] == 1.0 and scores["1"] == 1.0 and scores["412"] == 0.0024 and scores["32"] == 0.0312 and scores["20"] == 0.05
    assert DOCUMENT["scores"]["required_k"] == {"0.02": 50, "0.05": 20, "0.1": 10}


def test_a_keyed_hash_vector_is_a_canonical_json_hash_and_depends_on_the_purpose():
    vectors = DOCUMENT["keyed_hashes"]["values"]
    assert len(vectors) == 5
    for vector in vectors:
        assert re.fullmatch(r"hmac-sha256:[0-9a-f]{64}", vector["spec_hash"]) and vector["spec_hash"] != vector["params_hash"]
    assert len({v["spec_hash"] for v in vectors}) == len(vectors)
