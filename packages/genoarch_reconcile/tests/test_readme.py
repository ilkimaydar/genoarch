"""The README's worked example, its numbers and its API table are checked against the code and the golden files."""
import importlib
import json
import re
import shlex
from pathlib import Path

from genoarch_reconcile.__main__ import main

PACKAGE = Path(__file__).resolve().parent.parent
README = (PACKAGE / "README.md").read_text(encoding="utf-8")
MODULES = ["reconcile", "models_s05", "models_sb5", "reverse", "ontology", "nextbest", "assay", "calibration", "adapters", "stages"]


def test_the_readme_command_reproduces_the_golden_file(monkeypatch, capsys):
    block = re.search(r"```\nPYTHONPATH=\S+ python -m genoarch_reconcile (reconcile [^\n]+)\n```", README)
    assert block, "the worked-example command is missing"
    monkeypatch.chdir(PACKAGE)
    assert main(shlex.split(block.group(1))) == 0
    printed = capsys.readouterr().out
    golden = (PACKAGE / "examples" / "golden" / "worked_case.json").read_text(encoding="utf-8")
    assert printed == golden


def test_the_numbers_the_readme_quotes_are_the_numbers_in_the_golden_output():
    gold = json.loads((PACKAGE / "examples" / "golden" / "worked_case.json").read_text(encoding="utf-8"))
    out = gold["output"]
    hyps = out["hypotheses"]
    assert [h["posterior"] for h in hyps] == [0.732, 0.1308, 0.0282] and out["nota_mass"] == 0.1091 and out["temperature"] == 2.0
    assert out["gate"]["confidence"] == 0.732 and out["gate"]["threshold"] == 0.9 and out["gate"]["target_risk"] == 0.1
    assert out["gate"]["withheld_because"] == "below_threshold" and out["carry_forward"] == [1, 2] and out["mode"] == "phenotype_and_genotype"
    assert gold["flags"] == ["NEXT_EVIDENCE_KIND_NOT_IN_S05:second_allele_search"]
    for quoted in ("0.732", "0.1308", "0.0282", "0.1091", "0.9", "0.10", "`[1, 2]`", "0.18"):
        assert quoted in README, quoted


def test_every_name_in_the_api_table_exists():
    section = README.split("## Public API", 1)[1].split("##", 1)[0]
    names = set()
    for line in section.splitlines():
        if line.startswith("| `"):
            names.update(re.findall(r"`([A-Za-z_][A-Za-z0-9_]*)`", line.split("|")[1]))
    assert len(names) >= 25
    loaded = [importlib.import_module(f"genoarch_reconcile.{m}") for m in MODULES]
    missing = [n for n in sorted(names) if not any(hasattr(mod, n) for mod in loaded)]
    assert not missing, missing


def test_every_example_file_the_readme_names_exists():
    named = re.findall(r"`((?:examples|tests)/[A-Za-z0-9_./-]+\.json)`", README) + [f"examples/{n}" for n in re.findall(r"`([A-Za-z0-9_.-]+\.json)`", README)]
    for name in named:
        candidates = [PACKAGE / name, PACKAGE / "examples" / name, PACKAGE / "examples" / "golden" / name]
        assert any(c.exists() for c in candidates), name
