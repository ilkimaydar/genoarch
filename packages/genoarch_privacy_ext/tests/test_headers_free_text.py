"""VER19-017: a header line on the allow-list is copied whole into the plan, and the README says so.

The README used to say that header values are never copied into the plan. They are not copied from a dropped line and never reach a report row, but
`HeaderPlan.kept` holds every allow-listed line whole, and the pattern rules of `genoarch_privacy` find identifier shapes, not a name or other free text.
The residual risk is documented and pinned here; the default allow-list stays empty. Refusing an allow-list entry for a key that can carry free text would need
a list of such keys, which is the owner's pick of the allow-list (register row OWN05-031), so it is not built.
"""

import json
from pathlib import Path

from genoarch_privacy_ext import headers
from genoarch_privacy_ext.headers import S02_FREE_TEXT_HEADERS, plan_vcf_headers

README = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
NAME_SHAPED = "Sentinel Person Name"
ADVICE_SHAPED = "sentinel free text about care"
LINES = [
    "##fileformat=VCFv4.2",
    f"##note=<{NAME_SHAPED} and {ADVICE_SHAPED}>",
    f'##INFO=<ID=DP,Number=1,Type=Integer,Description="{NAME_SHAPED}">',
    f"##source={NAME_SHAPED}",
    "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\tFORMAT\tSYNTHSAMPLEONE",
]


def test_an_allow_listed_note_or_info_description_is_copied_whole_into_the_plan():
    plan = plan_vcf_headers(LINES, {"fileformat", "note", "INFO"})
    kept = "\n".join(plan.kept)
    assert NAME_SHAPED in kept and ADVICE_SHAPED in kept
    assert repr(plan).count(NAME_SHAPED) >= 2  # the plan, and so anything built from it, holds the text


def test_a_report_row_never_holds_a_value_even_for_a_kept_line():
    plan = plan_vcf_headers(LINES, {"fileformat", "note", "INFO", "source"})
    text = json.dumps([row.__dict__ for row in plan.rows])
    assert NAME_SHAPED not in text and ADVICE_SHAPED not in text
    assert {row.key for row in plan.rows if row.action == "keep"} == {"fileformat", "note", "INFO"}


def test_the_default_allow_list_and_the_five_named_keys_never_copy_a_value():
    for allow in (headers.DEFAULT_HEADER_ALLOW, set(S02_FREE_TEXT_HEADERS)):
        plan = plan_vcf_headers(LINES, allow)
        kept = "\n".join(plan.kept)
        assert NAME_SHAPED not in kept and ADVICE_SHAPED not in kept
        assert plan.kept[-1].endswith("sample_1")
    assert headers.DEFAULT_HEADER_ALLOW == frozenset()


def test_the_readme_says_what_is_copied_and_what_is_not():
    assert "values are never copied into the plan" not in README
    row = next(line for line in README.splitlines() if line.startswith("| `plan_vcf_headers"))
    assert "dropped" in row and "copied whole" in row and "free text" in row


def test_the_module_text_names_the_residual_risk():
    doc = headers.__doc__ or ""
    assert "copied whole" in doc and "free text" in doc and "default allow-list is empty" in doc
