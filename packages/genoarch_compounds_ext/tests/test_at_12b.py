"""SB10-12: the acceptance tests AT-12b-1 to 5 of SB10 section 8.1, run on a SYNTHETIC set of 30 invented compounds.

SYNTHETIC, not a real person. Every target, document, compound and value here is invented by a small generator in this file; no ChEMBL row is read.

What this proves and what it does not. AT-12b-1 asks for 30 public compounds chosen by a second person and an independent recomputation from the pinned
dump. Here the compounds are generated, the recomputation is a second implementation written by the same author from the text of SB10 section 4 (it shares
no aggregation code with `profile.py`), so a disagreement shows a defect in one of the two, and agreement shows nothing about real ChEMBL data. The real
AT-12b-1 stays NOT_RUN. AT-12b-5 (at most 5 s per compound from the mirror) needs the local ChEMBL mirror, which does not exist: its test is skipped, with
the reason, and is never counted as a pass.
"""

import json
import math
from statistics import median
from typing import Any, Dict, List, Optional

import pytest
from genoarch_compounds_ext import licence, profile, vocab

from .helpers import ON, PINS

TYPES = ("Ki", "Kd", "IC50", "EC50")
INDEX = {"uniprot": "SYN-UP-0001", "symbol": "GENE_X"}
TARGETS = {
    "T-IDX-A": {"uniprot": "SYN-UP-0001", "symbol": "GENE_X", "organism": "Homo sapiens", "type": "SINGLE PROTEIN"},
    # a second ChEMBL target of the same protein
    "T-IDX-B": {"uniprot": "SYN-UP-0001", "symbol": "GENE_X", "organism": "Homo sapiens", "type": "SINGLE PROTEIN"},
    "T-B": {"uniprot": "SYN-UP-0002", "symbol": "TGT_B", "organism": "Homo sapiens", "type": "SINGLE PROTEIN"},
    # a second ChEMBL target of TGT_B
    "T-B2": {"uniprot": "SYN-UP-0002", "symbol": "TGT_B", "organism": "Homo sapiens", "type": "SINGLE PROTEIN"},
    "T-C": {"uniprot": "SYN-UP-0003", "symbol": "TGT_C", "organism": "Homo sapiens", "type": "SINGLE PROTEIN"},
    "T-D": {"uniprot": "SYN-UP-0004", "symbol": "TGT_D", "organism": "Homo sapiens", "type": "SINGLE PROTEIN"},
    "T-MOUSE": {"uniprot": "SYN-UP-0009", "symbol": "TGT_M", "organism": "Mus musculus", "type": "SINGLE PROTEIN"},
    "T-CELL": {"uniprot": None, "symbol": "CELLS", "organism": "Homo sapiens", "type": "CELL-LINE"},
    "T-COMPLEX": {"uniprot": "SYN-UP-0010", "symbol": "CPLX", "organism": "Homo sapiens", "type": "PROTEIN COMPLEX"},
}
DOCUMENTS = {f"D{n:02d}": {"year": 2006 + n} for n in range(1, 13)}  # D01 is 2007 and D12 is 2018
HUMAN_SINGLE = ["T-IDX-A", "T-IDX-B", "T-B", "T-B2", "T-C", "T-D"]
POOL = HUMAN_SINGLE * 3 + ["T-MOUSE", "T-CELL", "T-COMPLEX"]
VALUES_NM = [1, 3, 10, 30, 100, 300, 1000, 3000, 10000]
FORMATS = ("binding", "functional")
AS_OF = "2013-06-30"  # D07 is a 2013 document: a row of the cut year is kept, a row of a later year is counted out


class Lcg:
    """A fixed generator, so the set is the same on every run and every Python version (no `random` module)."""

    def __init__(self, seed: int) -> None:
        self.state = seed

    def next(self, n: int) -> int:
        self.state = (self.state * 6364136223846793005 + 1442695040888963407) % 2**64
        return (self.state >> 33) % n


def make_row(name: str, i: int, rng: Lcg) -> Dict[str, Any]:
    value = VALUES_NM[rng.next(len(VALUES_NM))]
    relation = ">" if rng.next(5) == 0 else "="
    return {
        "row": f"{name}-R{i}",
        "target": POOL[rng.next(len(POOL))],
        "doc": f"D{1 + 2 * rng.next(6):02d}",  # D01, D03, D05, D07, D09, D11
        "type": ("Ki", "Ki", "Ki", "IC50", "Kd", "EC50")[rng.next(6)],
        "relation": relation,
        "value_nM": value,
        "pchembl": round(9 - math.log10(value), 2) if relation == "=" else None,
        "format": FORMATS[rng.next(2)],
        "variant": "G12D" if rng.next(12) == 0 else None,
        "validity": "Potential author error" if rng.next(20) == 0 else None,
        "dup": rng.next(20) == 0,
    }


def synthetic_set() -> Dict[str, Any]:
    rng = Lcg(20261225)
    activities = {}
    for k in range(1, 31):
        name = f"SYN-CPD-{1000 + k}"
        activities[name] = [make_row(name, i, rng) for i in range(8 + rng.next(15))]
    # the last compound is tested on the index protein and on excluded kinds only, so the abstention path is inside the 30 as well
    last = activities["SYN-CPD-1030"]
    activities["SYN-CPD-1030"] = [dict(r, target="T-IDX-A") if r["target"] in ("T-B", "T-B2", "T-C", "T-D") else r for r in last]
    return {
        "release_pin": "SYN-CHEMBL-RELEASE-1",
        "retrieved": PINS["retrieved"],
        "index_target": INDEX,
        "targets": TARGETS,
        "documents": DOCUMENTS,
        "activities": activities,
    }


def inputs(extra: Optional[Dict[str, List[Dict[str, Any]]]] = None) -> profile.ProfileInput:
    data = synthetic_set()
    data["activities"].update(extra or {})
    return profile.ProfileInput.model_validate(data)


# ---------------------------------------------------------------------------------------------------------------- a second implementation, from SB10 section 4
def excluded_kind(row: Dict[str, Any], as_of_year: Optional[int]) -> Optional[str]:
    target, year = TARGETS[row["target"]], DOCUMENTS[row["doc"]]["year"]
    checks = (  # the order of the reference outputs of the spec (a row with two reasons is counted under the first)
        ("after_cutoff", as_of_year is not None and year > as_of_year),
        ("duplicate_rows", row["dup"]),
        ("validity_flagged", bool(row["validity"])),
        ("non_human", target["organism"] != "Homo sapiens"),
        ("cell_or_unchecked", target["type"] in ("CELL-LINE", "UNCHECKED")),
        ("non_single_protein", target["type"] != "SINGLE PROTEIN" or not target["uniprot"]),
    )
    return next((kind for kind, hit in checks if hit), None)


def by_type(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out = []
    for typ in TYPES:
        mine = [r for r in rows if r["type"] == typ]
        if not mine:
            continue
        values: Dict[str, List[float]] = {}
        for r in mine:
            if r["relation"] == "=" and r["pchembl"] is not None:
                values.setdefault(r["doc"], []).append(r["pchembl"])
        per_doc = [median(v) for v in values.values()]
        centre = median(per_doc) if per_doc else None
        mad = median(abs(x - centre) for x in per_doc) if len(per_doc) >= vocab.MAD_MIN_DOCUMENTS else None
        censored = sorted(
            ({"relation": r["relation"], "value_nM": r["value_nM"], "doc_key": r["doc"]} for r in mine if r["relation"] != "="),
            key=lambda c: (c["doc_key"], c["value_nM"]),
        )
        out.append(
            {
                "type": typ,
                "n_independent_documents": len(per_doc),
                "median_pchembl": None if centre is None else round(centre, 2),
                "mad": None if mad is None else round(mad, 2),
                "formats": sorted({r["format"] for r in mine}),
                "earliest_year": min(DOCUMENTS[r["doc"]]["year"] for r in mine),
                "censored": censored,
            }
        )
    return out


def cell_medians(rows: List[Dict[str, Any]], typ: str) -> Dict[Any, float]:
    cells: Dict[Any, List[float]] = {}
    for r in rows:
        if r["type"] == typ and r["relation"] == "=" and r["pchembl"] is not None:
            cells.setdefault((r["doc"], r["format"]), []).append(r["pchembl"])
    return {cell: median(v) for cell, v in cells.items()}


def reference(rows: List[Dict[str, Any]], as_of_year: Optional[int]) -> Dict[str, Any]:
    counts = {kind: 0 for kind in vocab.EXCLUDED_KINDS}
    kept = []
    for r in rows:
        kind = excluded_kind(r, as_of_year)
        if kind:
            counts[kind] += 1
        else:
            kept.append(r)
    groups: Dict[str, List[Dict[str, Any]]] = {}
    for r in kept:
        groups.setdefault(TARGETS[r["target"]]["uniprot"], []).append(r)
    index_plain = [r for r in groups.get(INDEX["uniprot"], []) if not r["variant"]]
    targets = []
    for uniprot in sorted((u for u in groups if u != INDEX["uniprot"]), key=lambda u: (TARGETS[groups[u][0]["target"]]["symbol"], u)):
        group = groups[uniprot]
        plain = [r for r in group if not r["variant"]]
        blocks = by_type(plain)
        flags = []
        if not plain:
            status, flags = "VARIANT_ONLY", ["variant_assay_only"]
        else:
            status = "MEASURED" if any(b["n_independent_documents"] >= 1 for b in blocks) else "TESTED_WEAKER_THAN"
            if len(plain) != len(group):
                flags = ["variant_rows_not_counted"]
        gaps = []
        for typ in TYPES:
            a, b = cell_medians(index_plain, typ), cell_medians(plain, typ)
            for cell in sorted(set(a) & set(b)):
                gaps.append(
                    {
                        "type": typ,
                        "doc_key": cell[0],
                        "format": cell[1],
                        "index_pchembl": round(a[cell], 2),
                        "this_pchembl": round(b[cell], 2),
                        "diff": round(a[cell] - b[cell], 2),
                    }
                )
        targets.append(
            {
                "uniprot": uniprot,
                "symbol": TARGETS[group[0]["target"]]["symbol"],
                "chembl_targets": sorted({r["target"] for r in group}),
                "status": status,
                "by_type": blocks,
                "paired_gaps": gaps,
                "flags": flags,
            }
        )
    return {"excluded": counts, "index_by_type": by_type(index_plain), "targets": targets, "no_profile": not targets}


def engine_view(entry: Dict[str, Any]) -> Dict[str, Any]:
    keep = ("uniprot", "symbol", "chembl_targets", "status", "by_type", "paired_gaps", "flags")
    return {
        "excluded": entry["excluded"],
        "index_by_type": entry["index_target"]["by_type"],
        "targets": [{k: t[k] for k in keep} for t in entry["targets"]],
        "no_profile": [a["code"] for a in entry["abstentions"]] == ["NO_MEASURED_PROFILE"],
    }


def run(as_of: Optional[str]) -> Dict[str, Any]:
    inp = inputs()
    out = profile.build_profile(inp, sorted(inp.activities), settings=ON, as_of=as_of, retrieved=PINS["retrieved"])
    return {e["compound"]["parent_chembl"]: e for e in out["compounds"]}


# ---------------------------------------------------------------------------------------------------------------- AT-12b-1
@pytest.mark.parametrize("as_of", [None, AS_OF])
def test_at_12b_1_the_profile_of_each_of_30_synthetic_compounds_equals_a_second_implementation(as_of):
    entries = run(as_of)
    year = int(as_of[:4]) if as_of else None
    activities = synthetic_set()["activities"]
    assert len(activities) == 30 and set(entries) <= set(activities)
    for name, rows in activities.items():
        mine = engine_view(entries[name]) if name in entries else None
        assert mine == reference(rows, year), name
    totals = [sum(e["excluded"].values()) for e in entries.values()]
    assert sum(totals) > 20 and any(e["targets"] for e in entries.values())  # the set exercises the exclusion kinds, not only clean rows


def test_at_12b_1_the_set_reaches_every_status_and_every_exclusion_kind_so_the_comparison_is_not_empty():
    entries = run(None)
    targets = [t for e in entries.values() for t in e["targets"]]
    assert {t["status"] for t in targets} == {"MEASURED", "TESTED_WEAKER_THAN", "VARIANT_ONLY"}
    for kind in set(vocab.EXCLUDED_KINDS) - {"after_cutoff"}:
        assert sum(e["excluded"][kind] for e in entries.values()) >= 5, kind  # a thin set would let a defect in one kind pass unseen
    assert sum(e["excluded"]["after_cutoff"] for e in entries.values()) == 0  # no cut was asked for
    assert sum(e["excluded"]["after_cutoff"] for e in run(AS_OF).values()) >= 20
    assert sum(len(t["chembl_targets"]) > 1 for t in targets) >= 5  # two ChEMBL targets of one protein are collapsed into one profile
    assert sum(len(t["paired_gaps"]) for t in targets) >= 5
    assert any(b["mad"] is not None for t in targets for b in t["by_type"])
    assert any(b["mad"] is not None for e in entries.values() for b in e["index_target"]["by_type"])
    assert any(b["mad"] is None and b["n_independent_documents"] for t in targets for b in t["by_type"])  # fewer than the MAD minimum: no spread is shown
    assert {f for t in targets for f in t["flags"]} == {"variant_rows_not_counted", "variant_assay_only"}
    assert [n for n, e in entries.items() if e["abstentions"]] == ["SYN-CPD-1030"]


def test_at_12b_1_no_inactive_wording_and_every_censored_row_is_kept_with_its_relation():
    text = json.dumps(run(None)).lower()
    assert "inactive" not in text and "not active" not in text
    activities = synthetic_set()["activities"]
    entries = run(None)
    for name, rows in activities.items():
        kept_censored = [r for r in rows if r["relation"] == ">" and not excluded_kind(r, None) and not r["variant"]]
        shown = [c for t in entries[name]["targets"] for b in t["by_type"] for c in b["censored"]] + [
            c for b in entries[name]["index_target"]["by_type"] for c in b["censored"]
        ]
        assert len(shown) == len(kept_censored), name
        assert all(c["relation"] == ">" for c in shown)


# ---------------------------------------------------------------------------------------------------------------- AT-12b-2
def row(name: str, target: str, doc: str = "D01", fmt: str = "binding", **more: Any) -> Dict[str, Any]:
    base = {
        "row": name,
        "target": target,
        "doc": doc,
        "type": "Ki",
        "relation": "=",
        "value_nM": 10,
        "pchembl": 8.0,
        "format": fmt,
        "variant": None,
        "validity": None,
        "dup": False,
    }
    base.update(more)
    return base


def entry_for(rows: List[Dict[str, Any]], name: str = "SYN-CPD-2001") -> Dict[str, Any]:
    inp = inputs({name: rows})
    return profile.profile_compound(name, inp.activities[name], inp, as_of_year=None, as_of_date=None, retrieved=PINS["retrieved"])


def test_at_12b_2_only_index_target_rows_give_no_measured_profile():
    only_index = [
        row("a", "T-IDX-A"),
        row("b", "T-IDX-B", doc="D02"),
        row("c", "T-MOUSE"),
        row("d", "T-CELL"),
        row("e", "T-COMPLEX"),
        row("f", "T-B", dup=True),
    ]
    entry = entry_for(only_index)
    assert entry["targets"] == [] and [a["code"] for a in entry["abstentions"]] == ["NO_MEASURED_PROFILE"]
    assert entry["excluded"]["non_human"] == 1 and entry["excluded"]["cell_or_unchecked"] == 1 and entry["excluded"]["non_single_protein"] == 1


def test_at_12b_2_any_other_kept_row_removes_the_abstention_even_a_censored_or_a_variant_row():
    for other in (row("x", "T-B"), row("x", "T-B", relation=">", pchembl=None, value_nM=10000), row("x", "T-B", variant="G12D")):
        entry = entry_for([row("a", "T-IDX-A"), other])
        assert entry["abstentions"] == [] and [t["symbol"] for t in entry["targets"]] == ["TGT_B"]
    censored = entry_for([row("a", "T-IDX-A"), row("x", "T-B", relation=">", pchembl=None, value_nM=10000)])["targets"][0]
    assert censored["status"] == "TESTED_WEAKER_THAN" and censored["by_type"][0]["censored"][0]["relation"] == ">"
    assert entry_for([row("a", "T-IDX-A"), row("x", "T-B", variant="G12D")])["targets"][0]["status"] == "VARIANT_ONLY"


# ---------------------------------------------------------------------------------------------------------------- AT-12b-3
def test_at_12b_3_a_gap_needs_one_document_one_format_and_one_type_for_both_targets():
    index = row("a", "T-IDX-A", doc="D01", fmt="binding", pchembl=8.0)
    cases = {
        "other document": row("x", "T-B", doc="D02", fmt="binding", pchembl=6.5),
        "other format": row("x", "T-B", doc="D01", fmt="functional", pchembl=6.5),
        "other type": row("x", "T-B", doc="D01", fmt="binding", pchembl=6.5, type="IC50"),
        "censored only": row("x", "T-B", doc="D01", fmt="binding", relation=">", pchembl=None, value_nM=10000),
    }
    for label, other in cases.items():
        assert entry_for([index, other])["targets"][0]["paired_gaps"] == [], label
    same = entry_for([index, row("x", "T-B", doc="D01", fmt="binding", pchembl=6.5)])["targets"][0]["paired_gaps"]
    assert same == [{"type": "Ki", "doc_key": "D01", "format": "binding", "index_pchembl": 8.0, "this_pchembl": 6.5, "diff": 1.5}]


def test_at_12b_3_across_the_30_compounds_every_gap_sits_in_a_cell_that_both_targets_have():
    activities = synthetic_set()["activities"]
    seen = 0
    for name, entry in run(None).items():
        rows = activities[name]
        for target in entry["targets"]:
            for gap in target["paired_gaps"]:
                seen += 1
                cell = (gap["type"], gap["doc_key"], gap["format"])
                members = [r for r in rows if (r["type"], r["doc"], r["format"]) == cell and not excluded_kind(r, None)]
                assert {TARGETS[r["target"]]["uniprot"] for r in members} >= {"SYN-UP-0001", target["uniprot"]}, (name, gap)
    assert seen > 0


# ---------------------------------------------------------------------------------------------------------------- AT-12b-4
def tree_values(node: Any, key: str) -> List[Any]:
    found: List[Any] = []
    if isinstance(node, dict):
        for k, v in node.items():
            if k == key:
                found.append(v)
            found += tree_values(v, key)
    elif isinstance(node, list):
        for v in node:
            found += tree_values(v, key)
    return found


def test_at_12b_4_with_the_panel_off_no_chembl_derived_field_is_present():
    inp = inputs()
    off = profile.build_profile(inp, sorted(inp.activities), retrieved=PINS["retrieved"])
    assert off["verdict"] == "abstained" and off["lane"] == "OFF_LICENCE" and off["compounds"] == []
    assert [a["code"] for a in off["abstentions"]] == ["NOT_ASSESSED_LICENCE"]
    rest = {k: v for k, v in off.items() if k != "resources"}  # the resource list names the release pin; it holds no row of data
    for key in ("evidence", "by_type", "targets", "paired_gaps", "index_target", "licence_class"):
        assert tree_values(rest, key) == [], key


def test_at_12b_4_with_the_panel_on_every_evidence_row_is_class_c_and_the_watermark_applies():
    on = profile.build_profile(inputs(), sorted(inputs().activities), settings=ON, retrieved=PINS["retrieved"])
    classes = [row_["licence_class"] for entry in on["compounds"] for target in entry["targets"] for row_ in target["evidence"]]
    assert classes and set(classes) == {"C"}
    assert on["lane"] == "share_alike_panel" and licence.watermark(classes)


@pytest.mark.skip(reason="AT-12b-5 (at most 5 s per compound) needs the local ChEMBL mirror, which is NOT BUILT (S11 B12); NOT_RUN is not a pass")
def test_at_12b_5_time_per_compound_from_the_mirror():
    raise AssertionError("not reachable offline")
