"""Repository hygiene of the package: no clock, randomness or network in the source, examples parse, output does not depend on the hash seed,
nothing that looks like an address or credential, and the licence letters agree with the resources package."""

import ast
import json
import subprocess
import sys
from pathlib import Path

import pytest
from genoarch_prov import looks_sensitive
from genoarch_translation import vocab
from genoarch_translation.inputs import (
    AllianceModels,
    AssayTable,
    BlockCase,
    CtgovSnapshot,
    GrantsResponse,
    PatentResponse,
    ProgrammeCriteria,
    RegistrySources,
    RegulatoryTable,
)

PACKAGE = Path(__file__).resolve().parents[1]
SOURCE = sorted((PACKAGE / "genoarch_translation").glob("*.py"))
BANNED_IMPORTS = {"socket", "http", "urllib", "requests", "httpx", "ssl", "smtplib", "ftplib", "subprocess", "asyncio", "random", "secrets", "uuid"}
BANNED_CALLS = {("datetime", "now"), ("datetime", "utcnow"), ("date", "today"), ("time", "time"), ("time", "monotonic"), ("time", "perf_counter")}


def _tree(path: Path) -> ast.AST:
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


@pytest.mark.parametrize("path", SOURCE, ids=lambda p: p.name)
def test_source_reads_no_clock_no_randomness_and_opens_no_connection(path):
    tree = _tree(path)
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            imported.add(node.module.split(".")[0])
        elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and (node.value.id, node.attr) in BANNED_CALLS:
            raise AssertionError(f"{path.name}: {node.value.id}.{node.attr}")
    assert not imported & BANNED_IMPORTS, f"{path.name}: {imported & BANNED_IMPORTS}"


def test_the_environment_is_read_in_one_place_only():
    users = [p.name for p in SOURCE if "os.environ" in p.read_text(encoding="utf-8")]
    assert users == ["egress.py"]


def test_example_files_parse_into_the_input_models():
    ex = PACKAGE / "examples"
    load = lambda n: json.loads((ex / n).read_text(encoding="utf-8"))  # noqa: E731
    BlockCase.model_validate(dict(load("sb12_case.synthetic.json"), jurisdictions=["US", "EU"]))
    CtgovSnapshot.model_validate(load("ctgov_snapshot.synthetic.json"))
    RegistrySources.model_validate(load("registry_sources.synthetic.json"))
    RegulatoryTable.model_validate(load("regulatory_pathways.dated.json"))
    ProgrammeCriteria.model_validate(load("programme_criteria.draft.json"))
    PatentResponse.model_validate(load("patent_response.synthetic.json"))
    GrantsResponse.model_validate(load("grants_response.synthetic.json"))
    AllianceModels.model_validate(load("alliance_models.synthetic.json"))
    AssayTable.model_validate(load("assay_table.synthetic.json"))
    assert len(load("partner_questions.templates.json")["templates"]) == 14


def test_every_example_file_carries_a_label_and_the_worked_example_says_it_is_synthetic():
    for path in sorted((PACKAGE / "examples").glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        assert isinstance(data, dict) and data.get("_label"), path.name
    first = json.loads((PACKAGE / "examples" / "dossier_input.synthetic.json").read_text(encoding="utf-8"))["_label"]
    assert first.startswith("SYNTHETIC, not a real person")


def test_output_does_not_depend_on_the_hash_seed(tmp_path):
    outputs = []
    for seed in ("1", "12345"):
        target = tmp_path / f"out_{seed}.json"
        code = ("import sys\nsys.path[:0] = %r\nfrom genoarch_translation.__main__ import main\nraise SystemExit(main([%r, '--json', %r]))\n") % (
            [str(PACKAGE), *(str(PACKAGE.parent / s) for s in ("genoarch_schema", "genoarch_prov", "genoarch_resources"))],
            str(PACKAGE / "examples" / "dossier_input.synthetic.json"),
            str(target),
        )
        subprocess.run([sys.executable, "-I", "-c", code], check=True, capture_output=True, text=True, timeout=120, env={"PYTHONHASHSEED": seed})
        outputs.append(target.read_bytes())
    assert outputs[0] == outputs[1] == (PACKAGE / "examples" / "golden" / "dossier.golden.json").read_bytes()


def test_no_file_of_the_package_holds_an_address_or_credential():
    offenders = []
    for path in PACKAGE.rglob("*"):
        if path.is_file() and path.suffix in {".py", ".json", ".md", ".toml", ".txt"} and "__pycache__" not in path.parts:
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if looks_sensitive(line):
                    offenders.append(f"{path.relative_to(PACKAGE)}:{number}")
    assert offenders == []


def test_licence_letters_agree_with_the_resources_package():
    LicenceClass = pytest.importorskip("genoarch_resources").LicenceClass
    letters = {lc.platform_class for lc in LicenceClass}
    assert {"A", "B", "C", "D"} <= letters
    assert LicenceClass.OPEN_SHAREALIKE.platform_class == "C"  # the class the licence_c statement and the taint rule are about
    assert vocab.S15_REFUSAL_CODES and "LICENCE" in vocab.S15_REFUSAL_CODES
