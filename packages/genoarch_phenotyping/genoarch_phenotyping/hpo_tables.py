"""Build the two small tables this package ships from an HPO release file (`hp.json`, OBO Graphs JSON).

* aspects: the inheritance, onset and clinical-modifier branches (S01 section 4 passes these terms through as metadata);
* replaced_by: for each obsolete term, the term that replaces it (one hop; chains are followed at run time by `chains`).

The command line wrapper is `tools/build_hpo_tables.py`. Output is deterministic: sorted keys, no clock.
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable, Optional

ASPECT_ROOTS = {"inheritance": "HP:0000005", "onset": "HP:0003674", "modifier": "HP:0012823"}
ASPECTS_FORMAT = "genoarch-phenotyping-aspects"
REPLACED_BY_FORMAT = "genoarch-phenotyping-replaced-by"
TABLE_VERSION = 1
_REPLACED_BY_PREDICATE = "IAO_0100001"
_RELEASE = re.compile(r"/releases/([0-9]{4}-[0-9]{2}-[0-9]{2})/")


def curie(iri: str) -> str:
    """`http://purl.obolibrary.org/obo/HP_0001250` becomes `HP:0001250`; a value that is already `HP:...` is returned unchanged."""
    if iri.startswith("http") and "/HP_" in iri:
        return "HP:" + iri.rsplit("_", 1)[-1]
    return iri


def load_graph(path: Path | str) -> dict[str, Any]:
    """The first graph of an OBO Graphs JSON file."""
    return json.loads(Path(path).read_text(encoding="utf-8"))["graphs"][0]


def release_of(graph: dict[str, Any]) -> Optional[str]:
    """The release date inside the file's own version IRI, or None."""
    found = _RELEASE.search(str(graph.get("meta", {}).get("version", "")))
    return found.group(1) if found else None


def _hp_nodes(graph: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {curie(n["id"]): n for n in graph["nodes"] if "/HP_" in n["id"]}


def descendants(graph: dict[str, Any], root: str) -> set[str]:
    """`root` and every term below it through `is_a` edges."""
    children: dict[str, set[str]] = defaultdict(set)
    for edge in graph["edges"]:
        if edge["pred"] == "is_a" and "/HP_" in edge["sub"] and "/HP_" in edge["obj"]:
            children[curie(edge["obj"])].add(curie(edge["sub"]))
    seen = {root}
    stack = [root]
    while stack:
        for child in children[stack.pop()]:
            if child not in seen:
                seen.add(child)
                stack.append(child)
    return seen


def build_aspects(graph: dict[str, Any], roots: Optional[dict[str, str]] = None) -> dict[str, Any]:
    """The aspects table. Onset is taken first, so every onset term is in `onset` only; `modifier` is the clinical-modifier branch (clinical
    course included) minus onset. Raises KeyError when a root is not in the graph."""
    roots = dict(ASPECT_ROOTS if roots is None else roots)
    nodes = _hp_nodes(graph)
    taken: set[str] = set()
    table: dict[str, Any] = {}
    for aspect in ("inheritance", "onset", "modifier"):
        if aspect not in roots:
            continue
        members = descendants(graph, roots[aspect]) - taken
        if roots[aspect] not in nodes:
            raise KeyError(roots[aspect])
        taken |= members
        table[aspect] = {i: nodes[i]["lbl"] for i in sorted(members)}
    return {"format": ASPECTS_FORMAT, "version": TABLE_VERSION, "release": release_of(graph), "roots": roots, **table}


def build_replaced_by(graph: dict[str, Any]) -> dict[str, Any]:
    """The replaced-by table: obsolete id to its replacement (one hop), and the obsolete ids that name no replacement."""
    replaced: dict[str, str] = {}
    without: list[str] = []
    for hp_id, node in _hp_nodes(graph).items():
        meta = node.get("meta", {})
        if not meta.get("deprecated"):
            continue
        targets = [bp["val"] for bp in meta.get("basicPropertyValues", []) if bp.get("pred", "").endswith(_REPLACED_BY_PREDICATE)]
        if targets:
            replaced[hp_id] = curie(sorted(targets)[0])
        else:
            without.append(hp_id)
    return {
        "format": REPLACED_BY_FORMAT, "version": TABLE_VERSION, "release": release_of(graph),
        "replaced_by": dict(sorted(replaced.items())), "obsolete_without_replacement": sorted(without),
    }


def dump(table: dict[str, Any]) -> str:
    """The text written to disk: sorted keys, two-space indent, trailing newline."""
    return json.dumps(table, indent=1, sort_keys=True, ensure_ascii=True) + "\n"


def write_tables(graph_path: Path | str, out_dir: Path | str, *, only: Optional[Iterable[str]] = None) -> list[Path]:
    """Write `aspects.json` and `replaced_by.json` into `out_dir` and return their paths."""
    graph = load_graph(graph_path)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    wanted = set(only) if only is not None else {"aspects", "replaced_by"}
    written = []
    for name, build in (("aspects", build_aspects), ("replaced_by", build_replaced_by)):
        if name in wanted:
            path = out / f"{name}.json"
            path.write_text(dump(build(graph)), encoding="utf-8")
            written.append(path)
    return written
