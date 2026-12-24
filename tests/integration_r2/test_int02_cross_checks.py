"""Cross-module checks of the second integration branch (INT02): versions, names, vocabularies, network, identifiers, wording.

Each check reads the modules and never edits them. Where two modules disagree, the disagreement is pinned in the test (so that a change on either
side shows up) and listed in docs/impl/INT02/INTEGRATION_REPORT.md. All data is SYNTHETIC; nothing here touches the network.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest
from int02_support import FIXTURES, GOV_EXAMPLES, PACKAGES, REGISTER_SEED, ROOT

pytest.importorskip("pydantic")

import genoarch_interop.phenopacket_in as interop_in  # noqa: E402
import genoarch_intake.bridge as bridge  # noqa: E402
import genoarch_models.envelope as model_envelope  # noqa: E402
import genoarch_models.registry as model_registry  # noqa: E402
import genoarch_resources as resources  # noqa: E402
import genoarch_schema as gs  # noqa: E402
import genoarch_schema.case as schema_case  # noqa: E402
import genoarch_schema.governance as schema_gov  # noqa: E402
from genoarch_intake import convert  # noqa: E402
from genoarch_models import LicenceClass as ModelLicenceClass  # noqa: E402
from genoarch_resources import Register  # noqa: E402

MODELS_JSON = PACKAGES / "genoarch_models" / "genoarch_models" / "data" / "models.json"


def test_file_and_record_versions_agree_across_the_packages():
    page = json.loads((FIXTURES / "golden_complete.synthetic.json").read_text(encoding="utf-8"))
    assert page["file_version"] == bridge.FILE_VERSION == "1.0"  # the page's file (IMP06) and the bridge (IMP17)
    converted = convert(page, case_id="case_synth00006")
    assert converted.ok and converted.case.schema_version == schema_case.CASE_SPEC_SCHEMA_VERSION == "2.0"  # the bridge writes the schema package's record
    assert converted.intake.schema_version == gs.intake.INTAKE_SCHEMA_VERSION == "1.0"
    versions = {json.loads(p.read_text(encoding="utf-8")).get("schema_version") for p in GOV_EXAMPLES.glob("cgr_c*.synthetic.json")}
    assert versions == {schema_gov.SCHEMA_VERSION} == {"cgr/1.0"}  # IMP14's examples carry the version that IMP01 holds
    assert interop_in.SCHEMA_VERSION_WRITTEN == "2.0"  # the Phenopacket version IMP16 writes ...
    assert '"phenopacketSchemaVersion": "2.0"' in (PACKAGES / "genoarch_schema" / "genoarch_schema" / "phenopacket.py").read_text(encoding="utf-8").replace("'", '"') or \
        'phenopacketSchemaVersion": "2.0"' in (PACKAGES / "genoarch_schema" / "genoarch_schema" / "phenopacket.py").read_text(encoding="utf-8")
    assert model_registry.SCHEMA_VERSION == 1 and model_envelope.ENVELOPE_VERSION == 1  # MODEL01 holds its own two integers, nothing else shares them
    assert json.loads(MODELS_JSON.read_text(encoding="utf-8"))["schema_version"] == model_registry.SCHEMA_VERSION


def test_every_register_row_that_the_model_registry_cites_exists_in_the_register():
    rows = sorted(set(re.findall(r"L02[AB]-\d+", MODELS_JSON.read_text(encoding="utf-8"))))
    reg = Register.from_files(sorted(REGISTER_SEED.glob("*.tsv")))
    assert len(rows) >= 30
    assert [row for row in rows if row not in reg.by_id] == []


def test_the_licence_vocabulary_of_the_model_registry_is_the_one_of_the_resource_register():
    """MODEL01 repeats IMP03's member names (its own test pins a fixed list); here the two enums are compared live."""
    assert {m.name for m in ModelLicenceClass} == {m.name for m in resources.LicenceClass}
    used = {entry["licence"]["class"] for entry in json.loads(MODELS_JSON.read_text(encoding="utf-8"))["entries"]}
    assert used <= {m.name for m in resources.LicenceClass}


def test_processor_names_of_the_governance_examples_against_the_register_are_a_pinned_gap():
    """IMP14's examples name processors by short words; the register keys rows by id. Two of the five resolve by name, three have no row."""
    reg = Register.from_files(sorted(REGISTER_SEED.glob("*.tsv")))
    names: set[str] = set()
    for path in GOV_EXAMPLES.glob("cgr_c*.synthetic.json"):
        names.update(json.loads(path.read_text(encoding="utf-8")).get("processors_allowed", []))
    found = {n: sorted(r.id for r in reg.by_id.values() if n.replace("_", " ") in r.name.lower() or n in r.name.lower()) for n in sorted(names)}
    assert sorted(names) == ["clinvar", "ensembl_rest", "gnomad", "inference_provider_a", "platform_worker"]
    assert found["gnomad"] and found["clinvar"]
    assert [n for n in names if not found[n]] == ["ensembl_rest", "inference_provider_a", "platform_worker"]


def test_no_integration_test_imports_a_network_library_or_sets_the_network_switch():
    banned = re.compile(r"^\s*(import|from)\s+(requests|urllib\.request|http\.client|httpx|aiohttp|ftplib|smtplib)\b", re.M)
    for path in sorted((ROOT / "tests" / "integration_r2").glob("*.py")):
        text = path.read_text(encoding="utf-8")
        assert not banned.search(text), path.name
        assert not re.search(r"setenv\(\s*[\"']GENOARCH_ALLOW_NETWORK", text), path.name
    assert os.environ.get("GENOARCH_ALLOW_NETWORK") != "1"


def test_every_package_has_a_test_that_names_the_no_network_rule():
    for package in sorted(p for p in PACKAGES.iterdir() if (p / "pyproject.toml").exists()):
        hit = any(("no_network" in t.name or "network" in t.read_text(encoding="utf-8", errors="ignore").lower()) for t in (package / "tests").rglob("*.py"))
        conftest = (package / "conftest.py")
        hit = hit or (conftest.exists() and "socket" in conftest.read_text(encoding="utf-8"))
        assert hit, package.name


def test_the_unregistered_domain_is_in_no_user_facing_file_under_web():
    needle = "genoarch" + ".ai"  # built from two pieces so that this file does not hold it
    hits = [str(p.relative_to(ROOT)) for p in sorted((ROOT / "web").rglob("*")) if p.is_file() and p.suffix in (".html", ".js", ".css", ".json", ".xml", ".txt", ".webmanifest")
            and needle in p.read_text(encoding="utf-8", errors="ignore")]
    assert hits == []


def test_the_tree_scan_for_identifiers_and_secrets_finds_nothing():
    run = subprocess.run([sys.executable, str(ROOT / "tests" / "guards" / "secret_scan.py"), "--tree"], cwd=ROOT, capture_output=True, text=True, timeout=300)
    assert run.returncode == 0, run.stdout[-800:]
    assert re.search(r"\b0 finding\(s\) in the tree", run.stdout), run.stdout[-400:]
