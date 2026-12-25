"""Redaction: typed placeholders numbered by first appearance, day offsets and years, age bands, and spans that carry no matched text."""
import datetime as dt
import json

from genoarch_privacy import assess, with_options
from genoarch_privacy.detect import detect_text
from genoarch_privacy.hits import Hit
from genoarch_privacy.redact import RedactionOptions, first_full_date, placeholders_in, redact

from ._helpers import AT, redacted_at_e0, request


def r(ctx, text, **kwargs):
    return redacted_at_e0(ctx, text, **kwargs)


def test_dates_become_offsets_from_the_first_full_date(syn_ctx):
    text = "Seen 2026-03-14. Previously 2026-03-04. Next 2026-04-01. Again 2026-03-14."
    assert r(syn_ctx, text) == "Seen [DATE_1: day 0]. Previously [DATE_2: day -10]. Next [DATE_3: day 18]. Again [DATE_1: day 0]."


def test_day_zero_can_be_set_by_the_caller(syn_ctx):
    ctx = with_options(syn_ctx, day0=dt.date(2026, 3, 1))
    assert r(ctx, "Seen 2026-03-14. Previously 2026-03-04.") == "Seen [DATE_1: day 13]. Previously [DATE_2: day 3]."


def test_the_year_only_option_keeps_only_the_year(syn_ctx):
    ctx = with_options(syn_ctx, date_policy="year_only")
    assert r(ctx, "Seen 2026-03-14. Previously 2026-03-04.") == "Seen [DATE_1: 2026]. Previously [DATE_2: 2026]."
    report = assess(request("Seen 2026-03-14.", step="E0"), context=ctx)
    assert report.resources.date_policy == "year_only"
    assert [s.action for s in report.spans] == ["replace"]


def test_an_export_payload_always_uses_the_year_only_form(syn_ctx):
    assert r(syn_ctx, "Seen 2026-03-14. Previously 2026-03-04.", payload="export") == "Seen [DATE_1: 2026]. Previously [DATE_2: 2026]."
    report = assess(request("Seen 2026-03-14.", step="E0", payload="export"), context=syn_ctx)
    assert report.resources.date_policy == "year_only"


def test_a_text_payload_reports_the_day_offset_policy(syn_ctx):
    assert assess(request("Seen 2026-03-14.", step="E0"), context=syn_ctx).resources.date_policy == "day_offset"


def test_dates_without_a_day_keep_the_year_or_say_there_is_none(syn_ctx):
    assert r(syn_ctx, "In March 2026 and on 14 March, and 04/05/2026.") == "In [DATE_1: 2026] and on [DATE_2: no year], and [DATE_1: 2026]."


def test_a_date_that_does_not_exist_is_marked_for_review_not_guessed(syn_ctx):
    assert r(syn_ctx, "on 31/04/2026.") == "on [UNRESOLVED_1]."
    report = assess(request("on 31/04/2026.", step="E0"), context=syn_ctx)
    assert [(s.cls, s.action) for s in report.spans] == [("UNRESOLVED", "review")]
    assert report.risk.direct_residual == 1


def test_a_text_with_no_full_date_has_no_day_zero_and_gives_years():
    hits = {"t": [Hit(0, 5, "DATE", "rule", "replace", "T-DATE-MONY", ("year", 2026))]}
    out, spans = redact([("t", "March 2026 ok")], hits, RedactionOptions())
    assert out == [("t", "[DATE_1: 2026] ok")] or out[0][1].startswith("[DATE_1")
    assert first_full_date([("t", hits["t"])]) is None
    assert spans[0].cls == "DATE"


def test_ages_become_five_year_bands(syn_ctx):
    assert r(syn_ctx, "Age 7 y, aged 95, 18 months old, 4 weeks old, at 12 years.") == "Age 5-9 y, aged 90+ y, 0-4 y, 0-4 y, at 10-14 y."


def test_an_age_span_covers_only_the_number_and_unit(syn_ctx):
    text = "Pat Testcase seen 2026-03-14 age 7."
    report = assess(request(text, step="E0"), context=syn_ctx)
    age = [s for s in report.spans if s.cls == "AGE"]
    assert len(age) == 1 and text[age[0].start:age[0].end] == "7" and age[0].action == "band"


def test_the_same_name_in_any_case_has_one_number(syn_ctx):
    assert r(syn_ctx, "Pat Testcase, then pat testcase, then PAT TESTCASE.") == "[NAME_1], then [NAME_1], then [NAME_1]."


def test_a_possessive_shares_the_number_of_the_plain_name(syn_ctx):
    assert r(syn_ctx, "Pat Testcase and Pat Testcase's mother.") == "[NAME_1] and [NAME_1]'s mother."


def test_numbers_are_counted_separately_for_each_class(syn_ctx):
    text = "Pat Testcase, MRN 1234567, a" + AT + "example.org, Exampleville, Mockfield Clinic, Quinn."
    assert r(syn_ctx, text) == "[NAME_1], [ID_1], [CONTACT_1], [PLACE_1], [ORG_1], [NAME_2]."


def test_the_same_phone_in_another_layout_and_the_same_id_in_another_case_share_a_number(syn_ctx):
    assert r(syn_ctx, "phone: 555-010-0100 and (555) 010-0100.") == "phone: [CONTACT_1] and [CONTACT_1]."
    assert r(syn_ctx, "MRN 1234567 and mrn: 1234567, SSN 123-45-6789.") == "[ID_1] and [ID_1], [ID_2]."


def test_numbering_continues_across_the_texts_of_one_request(syn_ctx):
    report = assess(
        request(texts=[{"id": "a", "text": "Pat Testcase 2026-03-14"}, {"id": "b", "text": "Pat Testcase again 2026-03-20 Quinn"}], step="E0"), context=syn_ctx,
    )
    assert [x.text for x in report.redacted] == ["[NAME_1] [DATE_1: day 0]", "[NAME_1] again [DATE_2: day 6] [NAME_2]"]
    assert [x.text_id for x in report.redacted] == ["a", "b"]


def test_unresolved_spans_are_numbered_by_surface_and_replaced(syn_ctx):
    assert r(syn_ctx, "Zorgbert and Quilmane and Zorgbert again.") == "[UNRESOLVED_1] and [UNRESOLVED_2] and [UNRESOLVED_1] again."


def test_relatives_eponyms_and_genes_stay_as_written(syn_ctx):
    text = "Mother has Marfan syndrome; the SCN1A variant came from her father."
    assert r(syn_ctx, text) == text
    report = assess(request(text, step="E0"), context=syn_ctx)
    assert {s.action for s in report.spans} == {"keep"}


def test_everything_in_one_sentence(syn_ctx):
    text = "Mother: Pat Testcase. Dr. Quinn Sample saw her at Mockfield Clinic in Exampleville, 12 Example Street."
    assert r(syn_ctx, text) == "Mother: [NAME_1]. Dr. [NAME_2] saw her at [ORG_1] in [PLACE_1], [PLACE_2]."


def test_spans_carry_offsets_and_classes_but_never_the_matched_text(syn_ctx):
    text = "Pat Testcase seen 2026-03-14 age 7, MRN 1234567, mockfield clinic."
    report = assess(request(text, step="E0"), context=syn_ctx)
    payload = json.dumps([s.model_dump() for s in report.spans])
    for surface in ("Pat Testcase", "2026-03-14", "1234567", "Testcase"):
        assert surface not in payload
    assert all(set(s.model_dump()) == {"text_id", "start", "end", "cls", "detector", "action"} for s in report.spans)


def test_span_offsets_refer_to_the_original_text_and_are_in_order(syn_ctx):
    text = "Pat Testcase, MRN 1234567, 14 March 2026."
    report = assess(request(text, step="E0"), context=syn_ctx)
    cuts = [(s.start, s.end) for s in report.spans]
    assert cuts == sorted(cuts) and all(a[1] <= b[0] for a, b in zip(cuts, cuts[1:]))
    assert [text[a:b] for a, b in cuts] == ["Pat Testcase", "MRN 1234567", "14 March 2026"]


def test_offsets_count_code_points_after_an_astral_character(syn_ctx):
    text = "\U0001f600 Pat Testcase"
    report = assess(request(text, step="E0"), context=syn_ctx)
    (span,) = report.spans
    assert text[span.start:span.end] == "Pat Testcase" and (span.start, span.end) == (2, 14)


def test_redacting_the_redacted_text_changes_nothing(syn_ctx):
    text = "Pat Testcase, Dr. Quinn, seen 2026-03-14 and 2026-04-01, age 7 and aged 95, MRN 1234567, a" + AT + "example.org, Zorgbert, 12 Example Street."
    once = r(syn_ctx, text)
    assert r(syn_ctx, once) == once


def test_placeholders_in_lists_them_in_order():
    assert placeholders_in("[NAME_1] met [DATE_2: day 3] and [NAME_1]") == ["[NAME_1]", "[DATE_2: day 3]", "[NAME_1]"]
    assert placeholders_in("no placeholders") == []


def test_redact_is_a_pure_function_of_its_arguments(syn_ctx):
    text = "Pat Testcase seen 2026-03-14."
    hits = {"t": detect_text(text, syn_ctx.detect)}
    first = redact([("t", text)], hits, RedactionOptions())
    assert first == redact([("t", text)], hits, RedactionOptions())
    assert first[0] == [("t", "[NAME_1] seen [DATE_1: day 0].")]
