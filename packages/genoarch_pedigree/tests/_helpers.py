"""Shared helpers: the spec fixtures (byte copies), small family builders and a seeded generator of synthetic pedigrees."""
from __future__ import annotations

import copy
import csv
import json
import random
from pathlib import Path
from typing import Any

from genoarch_pedigree import Pedigree, Person, parse_ped

TESTS_DIR = Path(__file__).resolve().parent
PACKAGE_DIR = TESTS_DIR.parent
FIXTURES = TESTS_DIR / "fixtures"
EXAMPLES = PACKAGE_DIR / "examples"
GOLDEN = TESTS_DIR / "golden"
SYNTHETIC_HEADER = "SYNTHETIC, not a real person"


def load_json(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def load_csv(name: str) -> list[dict[str, str]]:
    with (FIXTURES / name).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def syn_request(**changes: Any) -> dict[str, Any]:
    """A fresh copy of the spec's SYN-F1 request with top-level keys replaced."""
    request = copy.deepcopy(load_json("example_input.json"))
    request.update(changes)
    return request


def syn_pedigree() -> Pedigree:
    return parse_ped((FIXTURES / "example.ped").read_text(encoding="utf-8")).pedigree


def person(pid: str, father: str | None = None, mother: str | None = None, sex: str = "U", status: str = "?", **more: Any) -> Person:
    return Person(pid, father, mother, sex, status, **more)


def ped(*persons: Person, proband: str | None = None, family_id: str = "SYN-T", declared: bool | None = None) -> Pedigree:
    return Pedigree(family_id, tuple(persons), proband, declared)


def nuclear(n_children: int = 3, affected: tuple[str, ...] = ("F", "C1", "C2"), proband: str = "C1") -> Pedigree:
    """A synthetic nuclear family: father F (a carrier), mother M, children C1..Cn."""
    people = [person("F", sex="M", status="A" if "F" in affected else "N"), person("M", sex="F", status="A" if "M" in affected else "N")]
    for index in range(1, n_children + 1):
        cid = f"C{index}"
        people.append(person(cid, "F", "M", "F" if index % 2 else "M", "A" if cid in affected else "N"))
    return ped(*people, proband=proband)


def family_request(pedigree: Pedigree, genotypes: dict[str, str], inheritance: str = "AD", **more: Any) -> dict[str, Any]:
    """A request that carries the pedigree as PED text."""
    from genoarch_pedigree import to_ped

    request: dict[str, Any] = {
        "schema": "udp.s16.in/1",
        "synthetic": True,
        "family": {"format": "ped", "body": to_ped(pedigree)},
        "proband_id": pedigree.proband,
        "candidate": {"variant_id": "1-100-A-G", "gene": "GENE1", "inheritance": inheritance},
        "genotypes": genotypes,
    }
    request.update(more)
    return request


def random_pedigree(rng: random.Random) -> Pedigree:
    """A clean three-generation synthetic pedigree of 8 to 12 people (founder couple, two to three children, one in-marrying spouse, grandchildren)."""
    sexes = ["M", "F"]
    people = [person("G1", sex="M", status=rng.choice("AN")), person("G2", sex="F", status=rng.choice("AN"))]
    kids = []
    for index in range(rng.randint(2, 3)):
        kid = f"K{index + 1}"
        kids.append(kid)
        people.append(person(kid, "G1", "G2", sexes[index % 2], rng.choice("AN")))
    people.append(person("SP", sex="M" if people[2].sex == "F" else "F", status=rng.choice("AN")))
    parents = ("SP", "K1") if people[2].sex == "F" else ("K1", "SP")
    for index in range(rng.randint(1, 3)):
        people.append(person(f"H{index + 1}", parents[0], parents[1], rng.choice(sexes), rng.choice("AN")))
    return ped(*people, proband=people[-1].id, family_id="SYN-R")


def assert_close(actual: Any, expected: Any, rel: float = 1e-9, path: str = "") -> None:
    """Deep comparison where floats must agree within a relative tolerance and everything else must be equal."""
    import pytest

    if isinstance(expected, dict):
        assert isinstance(actual, dict) and set(actual) == set(expected), f"{path}: keys {sorted(set(actual) ^ set(expected))}"
        for key in expected:
            assert_close(actual[key], expected[key], rel, f"{path}.{key}")
    elif isinstance(expected, list):
        assert isinstance(actual, list) and len(actual) == len(expected), f"{path}: length"
        for index, (a, b) in enumerate(zip(actual, expected)):
            assert_close(a, b, rel, f"{path}[{index}]")
    elif isinstance(expected, float) and not isinstance(expected, bool):
        assert actual == pytest.approx(expected, rel=rel, abs=1e-15), f"{path}: {actual} != {expected}"
    else:
        assert actual == expected, f"{path}: {actual!r} != {expected!r}"
