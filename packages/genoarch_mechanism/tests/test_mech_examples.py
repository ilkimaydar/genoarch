"""Examples and hygiene: SYNTHETIC headers, scope-guard lint on every shipped output, and a scan of every file of the package for addresses, credentials
and personal identifiers."""

from __future__ import annotations

import importlib.util
import json
import os
import re
from pathlib import Path

import pytest
from genoarch_mechanism.lint import forbidden_hits
from mech_helpers import EXAMPLES, FIXTURE_DIR, PACKAGE, load_case, run
from mech_spec_extract import EXTRACT

TEXT_SUFFIXES = {".py", ".json", ".md", ".toml", ".txt", ".tsv"}
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
CREDENTIAL = re.compile(
    r"(?i)(bearer\s+[A-Za-z0-9._-]{12,}"
    r"|api[_-]?key\s*[:=]\s*[\"']?[A-Za-z0-9]{12,}"
    r"|passw(or)?d\s*[:=]\s*[\"']?\S{6,}"
    r"|sk-[A-Za-z0-9]{16,}"
    r"|ghp_[A-Za-z0-9]{20,}"
    r"|BEGIN [A-Z ]*PRIVATE KEY)"
)
PROXY_OR_SESSION = re.compile(r"(?i)(session[_-]?id\s*[:=]|proxy\.[a-z0-9.-]+|\.ccr/|HTTPS?_PROXY\s*=)")


def package_files():
    """Every text file of the package except this one (its patterns would match themselves)."""
    for path in sorted(PACKAGE.rglob("*")):
        if (
            path.is_file()
            and "__pycache__" not in path.parts
            and ".hypothesis" not in path.parts
            and path.suffix in TEXT_SUFFIXES
            and path.name != Path(__file__).name
        ):
            yield path


def test_every_example_file_is_marked_synthetic():
    for name in ("case_scenario1.synthetic.json", "reference/reference.synthetic.json", "reference/calibration.synthetic.json"):
        data = json.loads((EXAMPLES / name).read_text(encoding="utf-8"))
        assert data["_label"].startswith("SYNTHETIC, not a real person"), name
    assert (EXAMPLES / "golden_scenario1.synthetic.json").is_file()
    for path in (EXAMPLES / "fixtures").rglob("*.json"):
        assert path.name.startswith("SYNTHETIC_") and path.parent.name == "synthetic"
    assert json.loads((FIXTURE_DIR / "family_calibration_demo.out.json").read_text(encoding="utf-8"))["synthetic"] is True
    assert EXTRACT["label_prefix"] == "SYNTHETIC."


def test_the_copies_and_the_extract_match_the_specification_files():
    """With GENOARCH_S06_EXAMPLES_DIR set to the specification's S06_examples folder: the demonstration output is byte-identical and the extract agrees."""
    folder = os.environ.get("GENOARCH_S06_EXAMPLES_DIR")
    if not folder:
        pytest.skip("set GENOARCH_S06_EXAMPLES_DIR to the specification's S06_examples folder to compare the copies and the extract with the source")
    assert (Path(folder) / "family_calibration_demo.out.json").read_bytes() == (FIXTURE_DIR / "family_calibration_demo.out.json").read_bytes()
    spec = json.loads((Path(folder) / "S06_worked_example.synthetic.json").read_text(encoding="utf-8"))
    s1, s2 = spec["scenario_1_plausible_inconclusive_withheld"], spec["scenario_2_tissue_not_covered"]
    assert spec["_label"].startswith(EXTRACT["label_prefix"])
    assert s1["input"] == EXTRACT["scenario_1_input"]
    assert s1["output"]["risk_ledger"] == EXTRACT["scenario_1_risk_ledger"] and s1["output"]["run_flags"] == EXTRACT["scenario_1_run_flags"]
    assert s1["output"]["graph_edges"] == EXTRACT["scenario_1_graph_edges"]
    for mine, theirs in zip(EXTRACT["scenario_1_verdicts"], s1["output"]["verdicts"]):
        assert mine["gene"] == theirs["gene"] and mine["verdict"] == theirs["verdict"] and mine["llr"] == theirs.get("llr")
        assert mine["abstention_codes"] == [a["code"] for a in theirs.get("abstentions", [])]
        assert mine["families"] == {f["name"]: f.get("llr") for f in theirs.get("families", [])}
    assert EXTRACT["scenario_2_gene_a"]["abstention"] == s2["output"]["verdicts"][0]["abstentions"][0]


def test_gene_symbols_and_ids_in_cases_are_placeholders():
    case = load_case()
    for cand in case["candidates"]:
        assert cand["gene"]["symbol"].startswith("GENE_") and cand["gene"]["hgnc"].startswith("SYNTH:") and cand["gene"]["ensg"].startswith("ENSG_SYNTH_")


def test_scope_guard_lint_on_the_golden_and_on_fresh_runs():
    golden = json.loads((EXAMPLES / "golden_scenario1.synthetic.json").read_text(encoding="utf-8"))
    assert forbidden_hits(golden) == []
    from genoarch_mechanism.models import to_jsonable

    for case in (load_case(), {**load_case(), "operator_profile": "non_commercial_org"}, {**load_case(), "tissue_override": {"uberon": ["SYNTH:TISSUE_X"]}}):
        assert forbidden_hits(to_jsonable(run(case))) == []


def test_the_lint_finds_clinical_wording():
    for phrase in ("this confirms the diagnosis", "recommended treatment", "start a dose of", "a pathogenic call"):
        assert forbidden_hits({"text": phrase}), phrase


def test_the_output_says_it_is_research_use_only():
    from genoarch_mechanism.models import to_jsonable

    out = to_jsonable(run(load_case()))
    assert "Research use only" in out["notice"] and "not medical advice" in out["notice"]


def test_no_file_holds_an_address_a_credential_a_session_id_or_a_proxy_host():
    for path in package_files():
        text = path.read_text(encoding="utf-8")
        assert not EMAIL.search(text) or "noreply@invalid" in EMAIL.search(text).group(0), f"address in {path.relative_to(PACKAGE)}"
        assert not CREDENTIAL.search(text), f"credential-like text in {path.relative_to(PACKAGE)}"
        assert not PROXY_OR_SESSION.search(text), f"proxy or session text in {path.relative_to(PACKAGE)}"


def test_secret_named_fields_are_not_used():
    """Hash fields are named *_digest, *_hash, sha256 or *_fingerprint, never *_key, *_secret or *_token (repository rule)."""
    pattern = re.compile(r"\b[a-z][a-z0-9_]*_(secret|token|key|passw|password|credential)\s*[:=]")
    for path in package_files():
        if path.suffix != ".py":
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            assert not pattern.search(line), f"{path.name}:{number}"


def test_no_file_names_a_local_home_directory():
    for path in package_files():
        text = path.read_text(encoding="utf-8")
        assert "/home/" not in text and "/root/" not in text and "C:\\Users" not in text, path.name


def test_pyproject_has_name_version_and_dependencies_only():
    text = (PACKAGE / "pyproject.toml").read_text(encoding="utf-8")
    assert 'name = "genoarch-mechanism"' in text and 'version = "0.1.0"' in text and "pydantic" in text
    assert "[tool.ruff" not in text and "[tool.pytest" not in text


def test_selftest_output_is_the_kept_output(capsys):
    spec = importlib.util.spec_from_file_location("mech_selftest", EXAMPLES / "selftest.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.main() == 0
    assert capsys.readouterr().out == (EXAMPLES / "selftest.out.txt").read_text(encoding="utf-8")
