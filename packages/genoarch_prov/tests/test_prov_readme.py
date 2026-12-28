"""The README is part of the contract: its tables match the code, its example runs, and it carries no address, credential or stray URL."""
import ast
import contextlib
import io
import re

import genoarch_prov
import pytest
from genoarch_prov import EVENT_FIELDS, EVENT_KINDS, looks_sensitive
from prov_helpers import PACKAGE_DIR, issue_codes_in_source

TEXT = (PACKAGE_DIR / "README.md").read_text(encoding="utf-8")
HEADINGS = [
    "Run it", "Event format", "What the hash chain does and does not detect", "The run crate", "The validator", "Public API", "Canonical JSON",
    "Mapping to `genoarch_schema` (IMP01)", "Decisions and open points (UNVERIFIED unless a plan file is cited)", "What this does not do",
]


def section(title):
    """The text under ``## title`` up to the next ``## `` heading."""
    match = re.search(r"^## " + re.escape(title) + r"\n(.*?)(?=^## |\Z)", TEXT, flags=re.S | re.M)
    assert match, f"README has no section {title!r}"
    return match.group(1)


def first_column_names(text):
    """Names in backticks in the first column of a markdown table."""
    names = []
    for line in text.splitlines():
        if line.startswith("|") and not line.startswith("|---"):
            names += re.findall(r"`([^`]+)`", line.split("|")[1])
    return names


def chain_codes_in_source():
    """Every upper-case code string in chain.py (the codes are written as plain string constants there)."""
    tree = ast.parse((PACKAGE_DIR / "genoarch_prov" / "chain.py").read_text(encoding="utf-8"))
    return {n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and re.fullmatch(r"[A-Z]+(?:_[A-Z]+)+", n.value)}


@pytest.mark.parametrize("title", HEADINGS)
def test_every_section_is_present_and_not_empty(title):
    assert len(section(title).strip()) > 100


def test_the_sections_come_in_the_documented_order():
    positions = [TEXT.index(f"\n## {t}\n") for t in HEADINGS]
    assert positions == sorted(positions) and TEXT.startswith("# genoarch_prov\n")


def test_the_status_line_and_the_research_use_label_are_there():
    assert "Status: draft" in TEXT and "version 0.1.0" in TEXT and "Research use only" in TEXT and "SYNTHETIC" in TEXT


def test_the_commands_are_the_ones_that_work():
    assert "python -m pytest packages/genoarch_prov -q -p no:cacheprovider" in TEXT
    assert "PYTHONPATH=packages/genoarch_dag:packages/genoarch_prov python3 -m genoarch_dag.worked_example --out /tmp/udp_worked_example" in TEXT


def test_the_example_in_the_readme_runs_and_prints_what_it_says():
    code = re.search(r"```python\n(.*?)```", TEXT, flags=re.S).group(1)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        exec(compile(code, "README.md", "exec"), {"__name__": "__readme__"})
    assert out.getvalue() == "True 2\n"


def test_the_event_kinds_in_the_readme_are_the_ones_in_the_code():
    text = section("Event format")
    start = text.index("Event kinds.")
    named = re.findall(r"`([a-z_]+)`", text[start:text.index("Differences from A10")])
    assert named == list(EVENT_KINDS) and len(EVENT_KINDS) == 21 and "21 kinds" in text


def test_every_event_field_is_in_the_field_table():
    names = " ".join(first_column_names(section("Event format")))
    assert all(f"{field}" in names for field in EVENT_FIELDS)


def test_the_chain_table_names_real_codes_and_the_readme_names_every_chain_code():
    text = section("What the hash chain does and does not detect")
    named = set(re.findall(r"`([A-Z_]{4,})`", text)) - {"GENESIS_HASH"}
    assert named == chain_codes_in_source() and len(named) == 12


def test_the_validator_table_lists_exactly_the_codes_in_the_source():
    listed = first_column_names(section("The validator"))
    assert len(listed) == len(set(listed)) and set(listed) == issue_codes_in_source() and len(listed) == 36


def test_the_api_table_lists_exactly_the_public_names():
    names = [n for row in first_column_names(section("Public API")) for n in [row]]
    assert set(names) == set(genoarch_prov.__all__) and len(names) == len(set(names))


def test_the_named_files_and_functions_exist():
    for name in ("build_run_crate", "write_run_crate", "validate_crate_dir", "load_verified"):
        assert name in TEXT and callable(getattr(genoarch_prov, name))
    for folder in ("tests/golden",):
        assert (PACKAGE_DIR / folder).is_dir()
    assert {"ro-crate-metadata.json", "udp-run-sidecar.json", "example_run_record.json", "example_events.jsonl", "example_provenance.jsonl"} <= {
        p.name for p in (PACKAGE_DIR / "tests" / "golden").iterdir()}


def test_the_readme_holds_no_address_credential_or_unexpected_url():
    assert not looks_sensitive(TEXT)
    for url in re.findall(r"https?://[^\s)`,;]+", TEXT):
        assert url.startswith(("https://w3id.org/", "https://example.invalid/")), url
    assert "proxy" not in TEXT.lower()


def test_what_this_does_not_do_names_the_main_limits():
    text = section("What this does not do")
    for word in ("Postgres", "fsync", "second writer", "de-identify", "official RO-Crate validator", "PROV-O", "network"):
        assert word in text, word
