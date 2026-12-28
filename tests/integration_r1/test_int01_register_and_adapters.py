"""The resource register (IMP03) against the connectors (IMP04) and the workflow engine (IMP02) (INT01, cross-module check).

The register keys its rows by id (``L02A-50``); the connectors key their adapters by a registry name (``europepmc.search``); the engine keys
the resources of a stage by a free name. No code joins the three. This file holds the join as an explicit table, proves that every row it
names exists, pins the class disagreements that it finds, and proves that the engine's names fail closed against the register.
"""
from __future__ import annotations

from pathlib import Path

import pytest
from int01_support import PACKAGES, add_package_paths

add_package_paths()
pytest.importorskip("pydantic")

from genoarch_connectors import ADAPTERS, all_policies  # noqa: E402
from genoarch_dag import worked_example  # noqa: E402
from genoarch_resources import Register, UnknownResourceError  # noqa: E402

# SHIM: adapter registry name -> the register rows of the service it calls (read by hand from L02A and L02B, row names checked below).
ADAPTER_TO_ROWS = {
    "europepmc.search": ("L02A-50",),
    "ncbi.esearch": ("L02A-51",),
    "ncbi.efetch": ("L02A-51",),
    "ncbi.esummary": ("L02A-51", "L02A-02"),
    "ensembl.lookup_symbol": ("L02A-53", "L02B-046"),
    "ensembl.vep_region": ("L02A-54", "L02B-045", "L02B-046"),
    "uniprot.entry": ("L02A-26",),
    "uniprot.search": ("L02A-26",),
    "opentargets.associations": ("L02A-32",),
    "chembl.mechanism": ("L02A-38",),
    "chembl.target_by_uniprot": ("L02A-38",),
    "monarch.association": ("L02A-09",),
    "monarch.semsim_compare": ("L02A-09",),
    "alphafold_server.prepare": ("L02B-017",),  # the server itself has no row; the row is the AlphaFold 3 output terms
}
ROW_NAME_CONTAINS = {
    "L02A-50": "Europe PMC", "L02A-51": "PubMed", "L02A-02": "ClinVar", "L02A-53": "Ensembl", "L02B-046": "Ensembl", "L02A-54": "Ensembl",
    "L02B-045": "Ensembl", "L02A-26": "UniProt", "L02A-32": "Open Targets", "L02A-38": "ChEMBL", "L02A-09": "Monarch", "L02B-017": "AlphaFold",
}


@pytest.fixture(scope="module")
def register() -> Register:
    return Register.from_files(sorted((PACKAGES / "genoarch_resources" / "seed").glob("*.tsv")))


def test_the_table_covers_every_adapter_and_names_only_adapters_that_exist():
    assert set(ADAPTER_TO_ROWS) == set(all_policies())  # the 13 adapters and the AlphaFold Server preparer
    assert set(ADAPTERS) < set(ADAPTER_TO_ROWS)


def test_every_row_in_the_table_exists_and_is_the_service_it_is_said_to_be(register):
    for rows in ADAPTER_TO_ROWS.values():
        for rid in rows:
            assert rid in register.by_id, rid
            assert ROW_NAME_CONTAINS[rid].lower() in register.by_id[rid].name.lower(), (rid, register.by_id[rid].name)


def test_connector_licence_letters_equal_the_register_letters_except_where_the_register_is_unresolved(register):
    """Known gap 4 (pinned): for Europe PMC, the Ensembl REST terms and Monarch the register says U (unresolved) while the connector declares B.
    The platform rule is that an unresolved class fails closed, so the connector policy should say U or the owner should resolve the row."""
    policies = all_policies()
    mismatches = set()
    for adapter, rows in ADAPTER_TO_ROWS.items():
        for rid in rows:
            letter = register.by_id[rid].licence_class.platform_class
            if letter != policies[adapter].licence_class:
                mismatches.add((adapter, rid, policies[adapter].licence_class, letter))
    assert mismatches == {
        ("europepmc.search", "L02A-50", "B", "U"),
        ("ensembl.lookup_symbol", "L02B-046", "B", "U"),
        ("ensembl.vep_region", "L02B-046", "B", "U"),
        ("monarch.association", "L02A-09", "B", "U"),
        ("monarch.semsim_compare", "L02A-09", "B", "U"),
    }


def test_the_engine_resource_names_of_the_worked_example_are_synthetic_and_unknown_to_the_register(register):
    """Known gap 5: the engine's ``resources=[...]`` names and the register's row ids are two naming schemes with no join. The engine example uses
    invented names, so the register refuses each of them (fail closed); a real stage would need ``@resource`` ids or a name-to-row table."""
    registry = worked_example.build_registry()
    names = sorted({name for stage in worked_example.EXPECTED_ORDER for name in registry.get(stage).resources})
    assert names and all(name.startswith("synthetic_") for name in names)
    for name in names:
        assert name not in register.by_id
        with pytest.raises(UnknownResourceError):
            register.require(name)


def test_the_register_seed_is_the_two_l02_files_and_nothing_else():
    seeds = sorted(p.name for p in (PACKAGES / "genoarch_resources" / "seed").glob("*.tsv"))
    assert seeds == ["L02A_data_resources.tsv", "L02B_models_services.tsv"]
    assert Path(PACKAGES / "genoarch_resources" / "seed").is_dir()
