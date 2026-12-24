#!/usr/bin/env python3
"""Generate the SYNTHETIC structure fixtures for the structure viewer (IMP20), deterministically, with the standard library only.

Run:  python3 -I tests/js/make_structure_fixtures.py [--out DIR]       (default DIR: web/data/structure_fixtures)

Everything written here is invented geometry. No coordinate, sequence or number comes from a real protein or a real person: the helix is an ideal
helix with made-up parameters, the strands are straight zigzags, the toy complex and the two P0SYN traces are smooth curves of fixed spacing.
Residue names follow made-up patterns. Backbone atoms other than C-alpha sit at fixed offsets and are not physical. Every file says SYNTHETIC in
its header (PDB REMARK and TITLE, mmCIF title and method, JSON "synthetic": true).

Files: helix, sheet, complex (PDB and mmCIF), p0syn1 (an experimental-style C-alpha trace with two unobserved ranges), p0syn2 (a predicted-style
model with a pLDDT-like confidence column), four S10-shaped JSON results (answered, abstained, no structure, class D), and fixtures.js, which
embeds the same texts so the page can offer them as examples with no network request. Rerunning the script changes nothing.
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

HEADER = "SYNTHETIC FIXTURE for the Genoarch structure viewer. Invented geometry, not a protein, not real data."
AA3 = ["ALA", "ARG", "ASN", "ASP", "CYS", "GLN", "GLU", "GLY", "HIS", "ILE", "LEU", "LYS", "MET", "PHE", "PRO", "SER", "THR", "TRP", "TYR", "VAL"]
ONE = {
    "ALA": "A",
    "ARG": "R",
    "ASN": "N",
    "ASP": "D",
    "CYS": "C",
    "GLN": "Q",
    "GLU": "E",
    "GLY": "G",
    "HIS": "H",
    "ILE": "I",
    "LEU": "L",
    "LYS": "K",
    "MET": "M",
    "PHE": "F",
    "PRO": "P",
    "SER": "S",
    "THR": "T",
    "TRP": "W",
    "TYR": "Y",
    "VAL": "V",
}


def lcg(seed: int):
    """A tiny deterministic generator of numbers in [0, 1)."""
    state = seed & 0x7FFFFFFF
    while True:
        state = (1103515245 * state + 12345) & 0x7FFFFFFF
        yield state / 0x80000000


def atom_line(record, serial, name, alt, res, chain, seq, ins, x, y, z, occ, b, element):
    """One PDB ATOM or HETATM line in the fixed-column layout (columns 1-80)."""
    return "%-6s%5d %-4s%1s%3s %1s%4d%1s   %8.3f%8.3f%8.3f%6.2f%6.2f          %2s" % (record, serial, name, alt, res, chain, seq, ins, x, y, z, occ, b, element)


def pad_name(name):
    """Atom name field, four characters wide: one-letter elements start in column 14."""
    return (" " + name).ljust(4) if len(name) < 4 else name


def helix_ca(n, radius=2.3, rise=1.5, turn_deg=100.0, x0=0.0):
    out = []
    for i in range(n):
        a = math.radians(turn_deg) * i
        out.append((x0 + radius * math.cos(a), radius * math.sin(a), rise * i))
    return out


def backbone(ca):
    """N, C and O at fixed offsets from a C-alpha: not physical, only there so that residues have more than one atom."""
    x, y, z = ca
    return {"N": (x - 1.2, y + 0.4, z - 0.6), "CA": ca, "C": (x + 1.3, y + 0.5, z + 0.5), "O": (x + 1.5, y + 1.6, z + 0.8)}


def seq_pattern(i, offset=0):
    return ["ALA", "GLU", "LEU", "LYS", "ALA", "SER", "LEU"][(i + offset) % 7]


def helix_pdb():
    lines = ["REMARK   0 " + HEADER, "TITLE     SYNTHETIC IDEAL HELIX OF 40 RESIDUES, CHAIN A, FOR VIEWER TESTS", "EXPDTA    SYNTHETIC TOY (NOT AN EXPERIMENT)"]
    serial = 1
    for i, ca in enumerate(helix_ca(40)):
        bb = backbone(ca)
        b = 20.0 + 10.0 * math.sin(i / 6.0)
        for nm in ("N", "CA", "C", "O"):
            x, y, z = bb[nm]
            lines.append(atom_line("ATOM", serial, pad_name(nm), "", seq_pattern(i), "A", i + 1, "", x, y, z, 1.0, b, nm[0]))
            serial += 1
    lines += ["TER   %5d      %3s %1s%4d" % (serial, seq_pattern(39), "A", 40), "END"]
    return "\n".join(lines) + "\n"


def sheet_pdb():
    lines = ["REMARK   0 " + HEADER, "TITLE     SYNTHETIC TWO-STRAND SHEET, CHAINS A AND B, WITH WATERS AND ONE HETERO GROUP, FOR VIEWER TESTS"]
    serial = 1
    n = 12
    for chain, y0, direction in (("A", 0.0, 1), ("B", 4.8, -1)):
        for i in range(n):
            k = i if direction == 1 else n - 1 - i
            x = 3.3 * k
            z = 0.8 if (k % 2 == 0) else -0.8
            b = 18.0 + 0.5 * i
            lines.append(atom_line("ATOM", serial, pad_name("CA"), "", seq_pattern(i, 3 if chain == "B" else 0), chain, i + 1, "", x, y0, z, 1.0, b, "C"))
            serial += 1
        lines.append("TER   %5d      %3s %1s%4d" % (serial, seq_pattern(n - 1), chain, n))
        serial += 1
    for k, (x, y, z) in enumerate([(5.0, 2.4, 3.0), (9.0, 2.4, -3.0), (14.0, 2.4, 3.2)]):
        lines.append(atom_line("HETATM", serial, pad_name("O"), "", "HOH", "A", 101 + k, "", x, y, z, 1.0, 30.0, "O"))
        serial += 1
    for k, (nm, el, x, y, z) in enumerate(
        [("C1", "C", 12.0, 2.4, 1.0), ("C2", "C", 13.3, 2.4, 1.6), ("O1", "O", 14.4, 2.9, 0.9), ("N1", "N", 12.2, 1.2, 0.2), ("C3", "C", 11.0, 3.2, 1.8)]
    ):
        lines.append(atom_line("HETATM", serial, pad_name(nm), "", "SYL", "A", 201, "", x, y, z, 1.0, 25.0, el))
        serial += 1
    lines.append("END")
    return "\n".join(lines) + "\n"


def complex_rows():
    """Rows of the toy complex as dicts, shared by the PDB and the mmCIF writer."""
    rows = []
    # chain A: 30 residues numbered 1-30 along a helix; residues 14 to 16 are absent (a numbering gap); residue 20 has a second entry, 20A (insertion code)
    ca_a = helix_ca(31, radius=2.3, rise=1.5, turn_deg=100.0)
    bands = [95.12] * 8 + [82.5] * 8 + [61.3] * 8 + [41.7] * 6
    positions = []
    for num in range(1, 31):
        if num in (14, 15, 16):
            continue
        positions.append((num, "", ca_a[num - 1]))
    positions.append((20, "A", (ca_a[19][0] + 0.2, ca_a[19][1] + 0.2, ca_a[19][2] + 1.0)))
    positions.sort(key=lambda t: (t[0], t[1]))
    for num, ins, ca in positions:
        b = bands[min(num, 30) - 1]
        res = seq_pattern(num)
        bb = backbone(ca)
        if num == 5:  # two alternate locations for the C-alpha: B has the higher occupancy
            for alt, occ, dx in (("A", 0.40, 0.0), ("B", 0.60, 0.35)):
                rows.append(dict(rec="ATOM", name="CA", alt=alt, res=res, chain="A", seq=num, ins=ins, xyz=(ca[0] + dx, ca[1], ca[2]), occ=occ, b=b, el="C"))
            for nm in ("N", "C", "O"):
                rows.append(dict(rec="ATOM", name=nm, alt="", res=res, chain="A", seq=num, ins=ins, xyz=bb[nm], occ=1.0, b=b, el=nm[0]))
            continue
        if num == 12:  # equal occupancies: the first listed wins
            for alt, dy in (("A", 0.0), ("B", 0.5)):
                rows.append(dict(rec="ATOM", name="CA", alt=alt, res=res, chain="A", seq=num, ins=ins, xyz=(ca[0], ca[1] + dy, ca[2]), occ=0.50, b=b, el="C"))
            continue
        for nm in ("N", "CA", "C", "O"):
            rows.append(dict(rec="ATOM", name=nm, alt="", res=res, chain="A", seq=num, ins=ins, xyz=bb[nm], occ=1.0, b=b, el=nm[0]))
    # chain B: 24 residues numbered 101-124 as a strand beside the helix, confidence in blocks of six
    bb_vals = [93.4] * 6 + [72.8] * 6 + [55.2] * 6 + [38.9] * 6
    for k in range(24):
        num = 101 + k
        ca = (7.5 + 0.5 * (k % 2), 6.0 + 0.7 * (k % 2 == 0), 3.3 * k * 0.5 + 2.0)
        res = seq_pattern(k, 2)
        bbn = backbone(ca)
        for nm in ("N", "CA", "C", "O"):
            rows.append(dict(rec="ATOM", name=nm, alt="", res=res, chain="B", seq=num, ins="", xyz=bbn[nm], occ=1.0, b=bb_vals[k], el=nm[0]))
    # a hetero group near the interface, labelled as a placeholder name
    for nm, el, xyz in (("C1", "C", (4.5, 3.5, 12.0)), ("C2", "C", (5.8, 3.9, 12.6)), ("O1", "O", (6.9, 3.6, 12.0)), ("N1", "N", (4.7, 2.3, 11.2))):
        rows.append(dict(rec="HETATM", name=nm, alt="", res="SYL", chain="A", seq=201, ins="", xyz=xyz, occ=1.0, b=40.0, el=el))
    return rows


def complex_pdb():
    lines = [
        "REMARK   0 " + HEADER,
        "TITLE     SYNTHETIC TOY COMPLEX OF TWO CHAINS WITH A CONFIDENCE COLUMN, FOR VIEWER TESTS",
        "REMARK   0 THE TEMPERATURE-FACTOR COLUMN HOLDS INVENTED CONFIDENCE-LIKE VALUES",
    ]
    for serial, r in enumerate(complex_rows(), start=1):
        x, y, z = r["xyz"]
        lines.append(atom_line(r["rec"], serial, pad_name(r["name"]), r["alt"], r["res"], r["chain"], r["seq"], r["ins"], x, y, z, r["occ"], r["b"], r["el"]))
    lines.append("END")
    return "\n".join(lines) + "\n"


def complex_cif():
    tags = [
        "group_PDB",
        "id",
        "type_symbol",
        "label_atom_id",
        "label_alt_id",
        "label_comp_id",
        "label_asym_id",
        "label_entity_id",
        "label_seq_id",
        "pdbx_PDB_ins_code",
        "Cartn_x",
        "Cartn_y",
        "Cartn_z",
        "occupancy",
        "B_iso_or_equiv",
        "x_synthetic_unused_item",
        "auth_seq_id",
        "auth_comp_id",
        "auth_asym_id",
        "auth_atom_id",
        "pdbx_PDB_model_num",
    ]
    out = [
        "data_SYNTHETIC_TOY",
        "# " + HEADER,
        "_entry.id SYNTHETIC_TOY",
        "_struct.title 'SYNTHETIC TOY COMPLEX OF TWO CHAINS, FOR VIEWER TESTS'",
        "_exptl.method 'SYNTHETIC TOY (NOT AN EXPERIMENT)'",
        "_struct.pdbx_descriptor",
        ";",
        "A free-text block that a reader must skip: it holds the words _atom_site.fake and loop_",
        ";",
        "loop_",
        "_entity.id",
        "_entity.type",
        "_entity.pdbx_description",
        "1 polymer 'SYNTHETIC CHAIN A'",
        '2 polymer "SYNTHETIC CHAIN B"',
        "3 non-polymer 'SYNTHETIC PLACEHOLDER GROUP'",
        "#",
        "loop_",
    ]
    out += ["_atom_site." + t for t in tags]
    for serial, r in enumerate(complex_rows(), start=1):
        x, y, z = r["xyz"]
        poly = r["rec"] == "ATOM"
        ent = {"A": 1, "B": 2}.get(r["chain"], 1) if poly else 3
        label_seq = str(r["seq"]) if poly else "."
        ins = r["ins"] or "?"
        alt = r["alt"] or "."
        out.append(
            " ".join(
                [
                    r["rec"],
                    str(serial),
                    r["el"],
                    r["name"],
                    alt,
                    r["res"],
                    r["chain"],
                    str(ent),
                    label_seq,
                    ins,
                    "%.3f" % x,
                    "%.3f" % y,
                    "%.3f" % z,
                    "%.2f" % r["occ"],
                    "%.2f" % r["b"],
                    "?",
                    str(r["seq"]),
                    r["res"],
                    r["chain"],
                    r["name"],
                    "1",
                ]
            )
        )
    out.append("#")
    return "\n".join(out) + "\n"


def curve(n, step=3.8, seed=7):
    """Positions of n points on a smooth curve with a fixed spacing."""
    pts = [(0.0, 0.0, 0.0)]
    x = y = z = 0.0
    for i in range(1, n):
        phi = 0.21 * i + 0.8 * math.sin(i / 23.0)
        theta = 0.45 * math.sin(i / 17.0) + 0.2 * math.sin(i / 5.0 + seed)
        x += step * math.cos(phi) * math.cos(theta)
        y += step * math.sin(phi) * math.cos(theta)
        z += step * math.sin(theta)
        pts.append((x, y, z))
    return pts


def toy_sequence(first, last, overrides):
    rnd = lcg(11)
    seq = {}
    for num in range(first, last + 1):
        seq[num] = AA3[int(next(rnd) * 20)]
    seq.update(overrides)
    return seq


def p0syn1_pdb():
    first, last = 20, 340
    pts = curve(last - first + 1)
    seq = toy_sequence(first, last, {212: "ARG"})
    missing = set(range(98, 110)) | set(range(281, 291))
    rnd = lcg(5)
    lines = [
        "REMARK   0 " + HEADER,
        "TITLE     SYNTHETIC C-ALPHA TRACE FOR SYNTHETIC ACCESSION P0SYN1 (EXPERIMENTAL-STYLE), TWO UNOBSERVED RANGES",
        "EXPDTA    SYNTHETIC TOY (NOT AN EXPERIMENT)",
    ]
    serial = 1
    for num in range(first, last + 1):
        if num in missing:
            continue
        x, y, z = pts[num - first]
        b = 15.0 + 45.0 * next(rnd)
        lines.append(atom_line("ATOM", serial, pad_name("CA"), "", seq[num], "A", num, "", x, y, z, 1.0, b, "C"))
        serial += 1
    lines.append("END")
    return "\n".join(lines) + "\n"


def p0syn2_band_value(num, rnd):
    segs = [
        (1, 45, 36, 48),
        (46, 60, 56, 68),
        (61, 110, 30, 47),
        (111, 125, 62, 72),
        (126, 300, 88, 97),
        (301, 330, 74, 86),
        (331, 345, 52, 65),
        (346, 410, 78, 92),
    ]
    for lo, hi, a, b in segs:
        if lo <= num <= hi:
            return round(a + (b - a) * next(rnd), 1)
    raise ValueError(num)


def p0syn2_pdb():
    pts = curve(410, seed=3)
    seq = toy_sequence(1, 410, {88: "GLY"})
    rnd = lcg(9)
    lines = [
        "REMARK   0 " + HEADER,
        "TITLE     SYNTHETIC C-ALPHA MODEL FOR SYNTHETIC ACCESSION P0SYN2 (PREDICTED-STYLE), CONFIDENCE-LIKE VALUES IN THE TEMPERATURE-FACTOR COLUMN",
    ]
    for num in range(1, 411):
        x, y, z = pts[num - 1]
        b = 38.5 if num == 88 else p0syn2_band_value(num, rnd)
        lines.append(atom_line("ATOM", num, pad_name("CA"), "", seq[num], "A", num, "", x, y, z, 1.0, b, "C"))
    lines.append("END")
    return "\n".join(lines) + "\n"


def s10_provenance(**kw):
    base = {
        "knowledge_asof": "2026-06-30",
        "asof_exact": True,
        "pdb_snapshot": "2026-06-24",
        "sifts_snapshot": "2026-06-24",
        "afdb_version": None,
        "afdb_model_created": None,
        "uniprot_seq_sha256": "0" * 64,
        "predictor": None,
        "predictor_rev": None,
        "predictor_training_cutoff": None,
        "use_restrictions": [],
        "licence_class": "A",
        "contamination_flags": [],
    }
    base.update(kw)
    return base


def s10_answered():
    return {
        "synthetic": True,
        "note": "SYNTHETIC fixture shaped like an S10 result (answered). Accession P0SYN1 and every number are invented. Not real data.",
        "input": {
            "case_id": "SYN-S10-0001",
            "knowledge_asof": "2026-06-30",
            "alpha": 0.10,
            "target": {"uniprot": "P0SYN1", "taxid": 9606},
            "residues": [{"position": 212, "ref_aa": "R", "alt_aa": "W"}],
        },
        "output": {
            "structure": {
                "source": "pdb",
                "entry_id": "0SYN:A",
                "tier": "E1",
                "method": "X-ray diffraction",
                "resolution_A": 1.9,
                "released": "2024-03-13",
                "uniprot_range": [20, 340],
                "observed_fraction": 0.93,
                "confidence": {"estimand": "experimental_observed", "flags": []},
                "residues": [{"position": 212, "ref_aa": "R", "model_aa": "R", "ref_matches": True, "observed": True, "plddt": None, "in_site_ranks": [1]}],
                "rejected": [],
            },
            "sites": [
                {
                    "rank": 1,
                    "basis": "observed_ligand",
                    "residues": [208, 210, 212, 245, 247, 301],
                    "p_site": None,
                    "p_site_lower": None,
                    "contains_query": [212],
                },
                {"rank": 2, "basis": "detector_consensus", "residues": [96, 99, 100, 133, 135], "p_site": 0.41, "p_site_lower": 0.30, "contains_query": []},
            ],
            "gate": {"answered": True, "stopped_at": None, "reason": None, "detail_code": None, "message": None, "next_evidence": []},
            "provenance": s10_provenance(),
        },
    }


def s10_abstained():
    msg = (
        "Structure-based analysis stopped for SYNG2 p.Gly88Asp. The best available model (AlphaFold DB AF-P0SYN2-F1, version 6) is not "
        "reliable enough at residue 88 to support a pocket or contact call: the calibrated chance that the local backbone is correct is "
        "0.12 (conservative bound 0.04), and your error budget needs at least 0.90. No binding-site ranking, docking or screening step was "
        "run. This does not mean the region has no binding site. What would resolve it: an experimental structure that covers residues 60 "
        "to 120; an ensemble or molecular-dynamics study of this region; functional evidence on the site itself. Research use only; not "
        "clinical advice."
    )
    return {
        "synthetic": True,
        "note": "SYNTHETIC fixture shaped like an S10 result (stopped at the structure gate). Accession P0SYN2 and every number are invented. Not real data.",
        "input": {
            "case_id": "SYN-S10-0002",
            "knowledge_asof": "2026-06-30",
            "alpha": 0.10,
            "target": {"uniprot": "P0SYN2", "taxid": 9606},
            "residues": [{"position": 88, "ref_aa": "G", "alt_aa": "D"}],
        },
        "output": {
            "structure": {
                "source": "afdb",
                "entry_id": "AF-P0SYN2-F1@v6",
                "tier": "M",
                "method": "AlphaFold Monomer v2.0 pipeline",
                "resolution_A": None,
                "released": "2025-08-01",
                "uniprot_range": [1, 410],
                "observed_fraction": None,
                "confidence": {
                    "estimand": "p_local_lddt_ge_tau",
                    "tau": 0.7,
                    "p": 0.12,
                    "p_lower": 0.04,
                    "calibration_id": "SYN-CAL-PLDDT-0",
                    "flags": ["low_plddt_band", "disordered_region"],
                },
                "residues": [{"position": 88, "ref_aa": "G", "model_aa": "G", "ref_matches": True, "observed": None, "plddt": 38.5, "in_site_ranks": []}],
                "rejected": [],
            },
            "sites": [],
            "gate": {
                "answered": False,
                "stopped_at": "structure",
                "reason": "below_threshold",
                "detail_code": "low_structural_confidence",
                "message": msg,
                "next_evidence": [
                    {"kind": "experimental_structure", "detail": "structure covering residues 60-120 of P0SYN2 (any method)"},
                    {"kind": "functional_site_evidence", "detail": "mutagenesis or binding data placing residue 88 in a functional site"},
                ],
            },
            "provenance": s10_provenance(afdb_version=6, afdb_model_created="2025-08-01", predictor_training_cutoff="2018-04-30", licence_class="B"),
        },
    }


def s10_no_structure():
    return {
        "synthetic": True,
        "note": "SYNTHETIC fixture shaped like an S10 result (no_structure). The gate message is null on purpose: S10 has not yet defined its text.",
        "input": {
            "case_id": "SYN-S10-0003",
            "knowledge_asof": "2026-06-30",
            "alpha": 0.10,
            "target": {"uniprot": "P0SYN3", "taxid": 9606},
            "residues": [{"position": 150, "ref_aa": "Q", "alt_aa": "R"}],
        },
        "output": {
            "structure": None,
            "sites": [],
            "gate": {
                "answered": False,
                "stopped_at": "structure",
                "reason": "no_evidence_found",
                "detail_code": "no_structure",
                "message": None,
                "next_evidence": [{"kind": "experimental_structure", "detail": "any structure covering residue 150 of P0SYN3"}],
            },
            "provenance": s10_provenance(licence_class="not_applicable"),
        },
    }


def s10_class_d():
    return {
        "synthetic": True,
        "note": "SYNTHETIC fixture shaped like an S10 result for a user-supplied prediction (class D, shown only). Invented values.",
        "input": {
            "case_id": "SYN-S10-0004",
            "knowledge_asof": "2026-06-30",
            "alpha": 0.10,
            "target": {"uniprot": "P0SYN1", "taxid": 9606},
            "residues": [{"position": 5, "ref_aa": "A", "alt_aa": "V"}],
        },
        "output": {
            "structure": {
                "source": "user_upload",
                "entry_id": "user-supplied file",
                "tier": "U",
                "method": "declared by the user",
                "resolution_A": None,
                "released": None,
                "uniprot_range": [1, 30],
                "observed_fraction": None,
                "confidence": {"estimand": "user_supplied_unchecked", "flags": ["no_ligands_modelled", "use_restricted_input"]},
                "residues": [],
                "rejected": [],
            },
            "sites": [],
            "gate": {
                "answered": False,
                "stopped_at": "site",
                "reason": "licence_forbids",
                "detail_code": "use_restricted_input",
                "message": None,
                "next_evidence": [],
            },
            "provenance": s10_provenance(licence_class="D", use_restrictions=["no_docking_screening"]),
        },
    }


def dump_json(obj):
    return json.dumps(obj, indent=1, ensure_ascii=True) + "\n"


def build():
    files = {
        "helix.synthetic.pdb": helix_pdb(),
        "sheet.synthetic.pdb": sheet_pdb(),
        "complex.synthetic.pdb": complex_pdb(),
        "complex.synthetic.cif": complex_cif(),
        "p0syn1_trace.synthetic.pdb": p0syn1_pdb(),
        "p0syn2_model.synthetic.pdb": p0syn2_pdb(),
        "s10_answered.synthetic.json": dump_json(s10_answered()),
        "s10_abstained.synthetic.json": dump_json(s10_abstained()),
        "s10_no_structure.synthetic.json": dump_json(s10_no_structure()),
        "s10_class_d.synthetic.json": dump_json(s10_class_d()),
    }
    examples = [
        {"id": "helix", "title": "Ideal helix, 40 residues (no metadata)", "coordinates": "helix.synthetic.pdb", "s10": None},
        {"id": "sheet", "title": "Two strands, waters and one hetero group (no metadata)", "coordinates": "sheet.synthetic.pdb", "s10": None},
        {
            "id": "complex_pdb",
            "title": "Two-chain toy complex with a confidence column, PDB text (no metadata)",
            "coordinates": "complex.synthetic.pdb",
            "s10": None,
        },
        {"id": "complex_cif", "title": "The same toy complex as mmCIF text (no metadata)", "coordinates": "complex.synthetic.cif", "s10": None},
        {
            "id": "p0syn1",
            "title": "Experimental-style trace, answered S10 result, variant and two sites",
            "coordinates": "p0syn1_trace.synthetic.pdb",
            "s10": "s10_answered.synthetic.json",
        },
        {
            "id": "p0syn2",
            "title": "Predicted-style model, S10 stop at the structure gate",
            "coordinates": "p0syn2_model.synthetic.pdb",
            "s10": "s10_abstained.synthetic.json",
        },
        {"id": "no_structure", "title": "No structure: S10 stop with no model (no picture)", "coordinates": None, "s10": "s10_no_structure.synthetic.json"},
        {
            "id": "class_d",
            "title": "User-supplied prediction, class D, shown only",
            "coordinates": "complex.synthetic.pdb",
            "s10": "s10_class_d.synthetic.json",
        },
    ]
    embedded = [
        {
            "id": e["id"],
            "title": e["title"],
            "coordinates_name": e["coordinates"],
            "coordinates": files[e["coordinates"]] if e["coordinates"] else None,
            "s10_name": e["s10"],
            "s10": files[e["s10"]] if e["s10"] else None,
        }
        for e in examples
    ]
    js = (
        "/* SYNTHETIC examples for the structure viewer, generated by tests/js/make_structure_fixtures.py. Do not edit by hand: rerun the script.\n"
        " * Invented geometry and invented numbers; nothing here is a real protein, structure or person. The same texts exist as files beside this one. */\n"
        '(function (root) {\n  "use strict";\n  root.StructViewExamples = Object.freeze('
        + json.dumps(embedded, indent=1, ensure_ascii=True)
        + ');\n})(typeof globalThis !== "undefined" ? globalThis : this);\n'
    )
    files["fixtures.js"] = js
    return files


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(Path(__file__).resolve().parents[2] / "web" / "data" / "structure_fixtures"))
    args = ap.parse_args()
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for name, text in build().items():
        (out / name).write_text(text, newline="\n")
    print(f"wrote {len(build())} files to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
