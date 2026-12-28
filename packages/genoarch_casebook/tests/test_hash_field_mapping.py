"""The names that differ from the SX3 spec are written in the README and hold in the output (VER15-30)."""

import json

from genoarch_casebook import summarize, verify_output_hash
from genoarch_casebook.worked_example import KNOWLEDGE_ASOF, build_8i, ledger_pin

from .helpers import PACKAGE_DIR

README = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")


def test_ledger_entries_and_summary_serialise_hypothesis_hash_and_never_hypothesis_key():
    ledger = build_8i()
    summary = summarize(ledger.entries, ledger_pin=ledger_pin(), knowledge_asof=KNOWLEDGE_ASOF, csv_name="8i_counts.synthetic.csv")
    text = json.dumps([ledger.entries, summary])
    assert '"hypothesis_hash"' in text and '"hypothesis_key"' not in text


def test_the_readme_shim_table_names_the_field_mapping_and_the_hash_scheme():
    shims = README.split("## Integration shims", 1)[1].split("## What this does not do", 1)[0]
    assert "`hypothesis_key`" in shims and "`hypothesis_hash`" in shims and "`output_hash`" in shims and "canonical JSON" in shims


def test_the_output_hash_of_a_built_summary_verifies_under_the_canonical_scheme():
    summary = summarize(build_8i().entries, ledger_pin=ledger_pin(), knowledge_asof=KNOWLEDGE_ASOF, csv_name="8i_counts.synthetic.csv")
    assert summary["output_hash"].startswith("sha256:") and verify_output_hash(summary)
