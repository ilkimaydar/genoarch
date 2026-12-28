"""15n (aggregate registry-extract intake): SB13 tests N01 to N08 in spirit. Refusals keep codes and positions only, never a cell value."""

import datetime as dt
import importlib

import genoarch_translation_ext as T
import pytest

from .helpers import EXAMPLES, dumps, example

E = importlib.import_module("genoarch_translation_ext.extract")

BAD = (EXAMPLES / "extract_bad.synthetic.csv").read_text(encoding="utf-8")


def run(text, **schema_changes):
    ex = example()
    schema = ex.schema.model_copy(update=schema_changes) if schema_changes else ex.schema
    return T.intake_extract(text, schema, pin_id=131, run_date=dt.date(2026, 12, 23), case=ex.case)


def table(rows, extract_date="2026-12-01", version="rdcdm-subset-SYNTHETIC-0", header="element,category,n"):
    lines = ["# registry_name: SYNTHETIC REGISTRY X", f"# extract_date: {extract_date}", f"# schema_version: {version}", header]
    return "\n".join(lines + rows) + "\n"


def test_a_good_extract_gives_one_row_per_count_labelled_reported_by_source_with_registry_date_and_file_pin():
    block = example().blocks["s15n"]
    assert block["status"] == "SUCCEEDED" and len(block["rows"]) == 6 and block["refusal"] is None and block["pins"] == [131]
    row = block["rows"][0]
    assert (
        row["n"]["label"] == "reported_by_source"
        and row["n"]["prov"] == ["pin:131"]
        and row["source"] == "SYNTHETIC REGISTRY X"
        and row["extract_date"] == "2026-12-01"
    )
    assert block["registry_name"]["text"] == "SYNTHETIC REGISTRY X" and block["registry_name"]["source"] == "user_file"
    assert block["fixed"] == ["extract_note"] and "UNVERIFIED:small_cell_threshold:5 is a pick, no published rule read" in block["unverified"]


def test_the_two_defect_extract_is_refused_whole_with_codes_and_positions_and_no_row_survives():
    block = run(BAD)
    assert block["status"] == "ABSTAINED" and block["rows"] == [] and block["refusal"]["reasons"] == ["ROW_LEVEL", "SMALL_CELL"]
    assert block["refusal"]["detail"] == [{"reason": "SMALL_CELL", "locator": "row 3"}, {"reason": "ROW_LEVEL", "locator": "row 5"}]
    message = block["abstentions"][0]["message"]
    assert message.startswith("This extract was not accepted: row-level data found (count 1); cells below the minimum count of 5 (count 1).")
    assert "No row from the file was kept" in message and block["abstentions"][0]["resolves_with"] == ["correct_extract_file"]
    assert block["abstentions"][0]["code"] == "S15N-REFUSED"


def test_a_refusal_never_holds_a_cell_value_not_even_the_planted_identifier():
    block = run(BAD)
    text = dumps(block)
    for value in ("SYNTH-PERSON-0007", "male", "band_0_5", "band_6_12", "element_a,", " 41", "29"):
        assert value not in text, value
    assert all(len(d["locator"]) <= 60 for d in block["refusal"]["detail"])


def test_the_threshold_is_below_five_refused_zero_included_and_exactly_five_accepted():
    for count, accepted in ((0, False), (4, False), (5, True), (6, True)):
        block = run(table([f"element_a,male,{count}", "element_a,female,50"]))
        assert (block["status"] == "SUCCEEDED") == accepted, count
        if not accepted:
            assert block["refusal"]["reasons"] == ["SMALL_CELL"] and block["rows"] == []


def test_row_level_detectors_catch_identifier_like_date_like_and_over_long_categories_and_denied_columns():
    cases = {
        "identifier": "element_a,PX-100234,9",
        "date": "element_a,2011-04-05,9",
        "long": "element_a," + "x" * 41 + ",9",
    }
    for name, row in cases.items():
        block = run(table([row]))
        assert block["refusal"]["reasons"] == ["ROW_LEVEL"], name
    denied = run(table(["element_a,male,9"], header="element,category,Patient ID"))
    assert "ROW_LEVEL" in denied["refusal"]["reasons"] and {"reason": "ROW_LEVEL", "locator": "column patientid"} in denied["refusal"]["detail"]


def test_schema_mismatches_wrong_version_missing_metadata_wrong_columns_unknown_element_non_numeric_and_short_rows():
    for text in (table(["element_a,male,9"], version="other-version"), table(["element_a,male,9"], header="element,category,count"),
        table(["element_zz,male,9"]),
                 table(["element_a,male,many"]), table(["element_a,male"]), "element,category,n\nelement_a,male,9\n"):  # fmt: skip
        block = run(text)
        assert block["status"] == "ABSTAINED" and "SCHEMA_MISMATCH" in block["refusal"]["reasons"], text[:60]


def test_an_extract_dated_after_the_as_of_date_is_not_used():
    block = run(table(["element_a,male,9"], extract_date="2027-01-15"))
    assert block["status"] == "ABSTAINED" and block["refusal"]["detail"][0] == {"reason": "SCHEMA_MISMATCH", "locator": "extract_date_after_asof"}
    assert block["extract_date"] == "2027-01-15"


def test_the_file_digest_is_the_hash_of_the_text_and_the_function_is_deterministic():
    text = example().extract_text
    a, b = run(text), run(text)
    assert a == b and a["file_sha256"] == T.shared.sha_text(text)
    assert run(text + "\n\n")["file_sha256"] != a["file_sha256"]


def test_the_threshold_is_a_property_of_the_agreed_schema_not_of_the_code():
    lenient = run(table(["element_a,male,2"]), min_count=2)
    assert lenient["status"] == "SUCCEEDED" and E.MIN_COUNT_DEFAULT == 5
    strict = run(table(["element_a,male,7"]), min_count=10)
    assert strict["refusal"]["reasons"] == ["SMALL_CELL"] and "minimum count of 10" in strict["abstentions"][0]["message"]


def test_the_accepted_rows_pass_the_output_lint_and_the_note_says_the_tool_does_not_check_the_counts():
    block = example().blocks["s15n"]
    assert T.lint_block(block) == [] and "This tool does not check them" in T.FIXED["extract_note"]


def test_the_extract_module_reads_no_file_no_clock_and_no_network():
    source = (EXAMPLES.parent / "genoarch_translation_ext" / "extract.py").read_text(encoding="utf-8")
    for needle in ("open(", "read_text", "datetime.now", "time.time", "import socket", "import os", "import httpx", "environ"):
        assert needle not in source, needle


@pytest.mark.parametrize("bad_text", ["", "\n\n", "# registry_name: x\n"])
def test_degenerate_files_are_refused_not_crashed(bad_text):
    assert run(bad_text)["status"] == "ABSTAINED"


# VER14 review fixes: malformed extracts are refused with codes and positions, never an uncaught exception that could carry a cell value.
@pytest.mark.parametrize("cell", ["\u00b2", "\u2460"])
def test_a_count_cell_that_isdigit_accepts_but_int_rejects_is_refused_without_echoing_the_cell(cell):
    block = run(table([f"element_a,male,{cell}"]))
    assert block["status"] == "ABSTAINED" and block["rows"] == [] and block["refusal"]["reasons"] == ["SCHEMA_MISMATCH"]
    assert cell not in dumps(block)


def test_a_date_shaped_but_impossible_extract_date_is_refused_as_a_schema_mismatch():
    block = run(table(["element_a,male,41"], extract_date="2026-13-45"))
    assert block["status"] == "ABSTAINED" and block["rows"] == [] and block["refusal"]["reasons"] == ["SCHEMA_MISMATCH"]
    assert "2026-13-45" not in dumps(block)


def test_a_header_with_no_count_rows_abstains_instead_of_raising():
    block = run(table([]))
    assert block["status"] == "ABSTAINED" and block["rows"] == [] and block["refusal"]["detail"] == [{"reason": "SCHEMA_MISMATCH", "locator": "no_rows"}]
