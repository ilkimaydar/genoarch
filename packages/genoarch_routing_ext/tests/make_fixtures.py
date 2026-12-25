"""Generator of the fixtures that this package writes itself (not the copies of the specification examples). Run: python tests/make_fixtures.py [output folder].

Every file is SYNTHETIC: text files start with `SYNTHETIC, not a real person`, JSON files carry the top-level field `synthetic_notice` with that text. The
layouts of the tool tables are placeholders: no tool's real output format was read (UNVERIFIED). Gene symbols and HPO ids are invented (HP:999xxxx
does not exist).
Re-running the generator changes nothing.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

NOTICE = "SYNTHETIC, not a real person"
HERE = Path(__file__).resolve().parent
GENES = [("SYNTHG1", 1e-9, 7), ("SYNTHG2", 0.004, 3), ("SYNTHG3", 0.2, 2), ("SYNTHG4", 0.5, 1), ("SYNTHG5", 0.03, 5), ("SYNTHG6", 1.0, 0)]
TABLES = {
    "ramedies": ("gene", "p_value", "n_families"),
    "trapd": ("gene", "p_value", "n_cases"),
    "saigegene": ("gene", "p_value", "n_cases"),
    "regenie": ("gene", "log10p", "n_cases"),
}
ONTOLOGY_IC = {
    "HP:9990000": 0.0,
    "HP:9990001": 1.0,
    "HP:9990002": 1.0,
    "HP:9990011": 2.0,
    "HP:9990012": 2.0,
    "HP:9990021": 2.0,
    "HP:9990022": 2.0,
    "HP:9990111": 3.0,
    "HP:9990112": 3.0,
    "HP:9990211": 3.0,
}
ONTOLOGY_PARENT = {
    "HP:9990001": "HP:9990000",
    "HP:9990002": "HP:9990000",
    "HP:9990011": "HP:9990001",
    "HP:9990012": "HP:9990001",
    "HP:9990021": "HP:9990002",
    "HP:9990022": "HP:9990002",
    "HP:9990111": "HP:9990011",
    "HP:9990112": "HP:9990011",
    "HP:9990211": "HP:9990021",
}


def ancestors(term: str) -> list:
    out = [term]
    while term in ONTOLOGY_PARENT:
        term = ONTOLOGY_PARENT[term]
        out.append(term)
    return sorted(out)


def table_text(tool: str) -> str:
    gene, pcol, ncol = TABLES[tool]
    lines = [NOTICE, "# Placeholder layout for " + tool + ": the real output format of the tool was not read (UNVERIFIED).", "\t".join((gene, pcol, ncol))]
    for symbol, p, n in GENES:
        value = format(-math.log10(p) + 0.0, ".6g") if pcol == "log10p" else format(p, ".6g")
        lines.append("\t".join((symbol, value, str(n))))
    lines.append("\t".join(("BAD GENE", "0.1", "1")))  # symbol with a space
    lines.append("\t".join(("SYNTHG7", "-3" if pcol == "log10p" else "1.5", "2")))  # p outside the unit interval
    lines.append("\t".join(("SYNTHG1", "0.01", "9")))  # second row of SYNTHG1
    return "\n".join(lines) + "\n"


def template_json() -> dict:
    columns = [
        {"name": "row", "source": "row_number"},
        {"name": "gene_symbol", "source": "item.gene_symbol"},
        {"name": "variant_hgvsg", "source": "item.variant"},
        {"name": "condition_mondo", "source": "item.condition.mondo"},
        {"name": "allele_origin", "source": "item.allele_origin"},
        {"name": "classification_as_signed", "source": "signoff.acmg_class"},
    ]
    sys.path[:0] = [
        str(HERE.parent / name) for name in ("", "../genoarch_schema", "../genoarch_routing", "../genoarch_interop", "../genoarch_gov", "../genoarch_prov")
    ]
    from genoarch_routing_ext.clinvar_table import template_hash

    spec = {
        "synthetic_notice": NOTICE,
        "name": "ext_clinvar_draft.synthetic.tsv",
        "header_comment": "# SYNTHETIC. Column names are placeholders, NOT any archive's template (template UNVERIFIED).",
        "columns": columns,
        "pin": {
            "pin_id": 91,
            "resource": "archive_template_placeholder",
            "version_label": "UNVERIFIED",
            "published_at": "2026-12-25",
            "date_quality": "observed",
        },
        "retrieved_on": "2026-12-25",
        "terms_recorded_by_person": False,
    }
    spec["hash"] = template_hash(spec)
    return spec


def ontology_json() -> dict:
    return {
        "synthetic_notice": NOTICE,
        "note": "Invented tree; HP:999xxxx ids do not exist. Not the HPO.",
        "ic": ONTOLOGY_IC,
        "ancestors": {t: ancestors(t) for t in ONTOLOGY_IC},
    }


def clinvar_json() -> dict:
    pins = [
        {"pin_id": 71, "resource": "clinvar", "version_label": "2026-10-01", "published_at": "2026-10-02", "date_quality": "release"},
        {"pin_id": 72, "resource": "clinvar", "version_label": "2026-11-01", "published_at": "2026-11-05", "date_quality": "release"},
        {"pin_id": 73, "resource": "clinvar", "version_label": "2026-12-01", "published_at": "2026-12-03", "date_quality": "release"},
    ]
    tables = [
        {"7:g.1000200G>A": "Uncertain significance", "12:g.2000300C>T": "Likely benign", "3:g.3000400G>A": "Uncertain significance"},
        {"7:g.1000200G>A": "Likely pathogenic", "12:g.2000300C>T": "Likely benign", "3:g.3000400G>A": "Uncertain significance"},
        {"7:g.1000200G>A": "Uncertain significance", "12:g.2000300C>T": "Likely benign", "3:g.3000400G>A": "Likely benign"},
    ]
    return {
        "synthetic_notice": NOTICE,
        "note": "Invented labels for invented variants; not read from ClinVar.",
        "releases": [{"pin": p, "table": t} for p, t in zip(pins, tables)],
    }


def write_all(out: Path) -> list:
    written = []
    (out / "tools").mkdir(parents=True, exist_ok=True)
    for tool in TABLES:
        path = out / "tools" / (tool + ".synthetic.tsv")
        path.write_text(table_text(tool), encoding="utf-8")
        written.append(path)
    for name, data in (
        ("template.synthetic.json", template_json()),
        ("ontology.synthetic.json", ontology_json()),
        ("clinvar_pins.synthetic.json", clinvar_json()),
    ):
        path = out / name
        path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        written.append(path)
    return written


if __name__ == "__main__":
    target = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / "fixtures"
    for item in write_all(target):
        print("wrote", item.name)
