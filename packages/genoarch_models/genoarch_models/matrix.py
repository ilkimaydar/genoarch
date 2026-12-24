"""The model matrix generator: the owner's five-model matrix, corrected, plus every other registry entry, written as Markdown and JSON.

`build_matrix` reads only the registry (`data/models.json`) and the corrections file (`data/matrix_corrections.json`); `render_markdown` and `render_json`
turn the result into text. The output is byte-stable: no clock, no random value, sorted JSON keys, two-space indent, one trailing newline, `\\n` line ends.

The owner's original matrix is not among the files read. Its wording survives only as the short fragments A2 quotes in "Errors in the owner's matrix",
so a correction shows that fragment beside the changed cell; a cell A2 marks as corrected without quoting the owner is flagged as such and never given
invented wording.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Tuple

from genoarch_schema.canonical import sha256_hex
from pydantic import Field, ValidationError, field_validator, model_validator

from ._base import IsoDate, ShortText, StrictModel, Text, Token, word_count
from .errors import RegistryError
from .hygiene import scan_text
from .registry import EvidenceRef, ModelEntry, Registry, get_registry
from .vocab import Cost, QuotaState

CORRECTIONS_FILE = Path(__file__).resolve().parent / "data" / "matrix_corrections.json"
MATRIX_MD = "model_matrix.md"
MATRIX_JSON = "model_matrix.json"

COLUMNS: Tuple[Tuple[str, str], ...] = (
    ("primary_task", "Primary bio task"),
    ("access_route", "Access route"),
    ("auth", "Auth"),
    ("quota", "Rate limit / quota"),
    ("licence", "Licence"),
    ("free", "Free?"),
    ("may_call", "Hosted platform may call for end users?"),
)
COLUMN_KEYS = tuple(key for key, _ in COLUMNS)
# The five models of the owner's matrix, in A2's order. Antigravity is two rows (the runtime and the skills pack);
# related entries are other tracks of the same product.
CORE_ROWS: Tuple[Tuple[str, Tuple[str, ...]], ...] = (
    ("cellgemma_e4b", ()),
    ("alphagenome2_api", ("alphagenome2_weights", "alphagenome2_maas")),
    ("alphafold_server", ("alphafold3_weights",)),
    ("medgemma2", ()),
    ("antigravity_runtime", ()),
    ("antigravity_science_skills", ()),
)
CorrectionStatus = Literal["wrong", "understated", "conflated", "right_in_spirit_wrong_on_licence", "partly_corrected", "confirmed"]

_COST_WORDS = {
    Cost.FREE: "Free",
    Cost.FREE_REGISTRATION: "Free with registration",
    Cost.FREE_ACADEMIC: "Free for academic use",
    Cost.PAID: "Paid",
    Cost.UNKNOWN: "Unknown",
}
_QUOTA_TAGS = {
    QuotaState.STATED: "stated",
    QuotaState.NOT_PUBLISHED: "no numbers published",
    QuotaState.NOT_APPLICABLE: "not metered",
    QuotaState.UNVERIFIED: "UNVERIFIED",
}


class Correction(StrictModel):
    entry: Token
    column: str
    owner_wording: ShortText
    status: CorrectionStatus
    correction: Text
    source: EvidenceRef
    placement_note: Optional[Text] = None

    @field_validator("column")
    @classmethod
    def _known_column(cls, value: str) -> str:
        if value not in COLUMN_KEYS:
            raise ValueError("unknown matrix column")
        return value

    @field_validator("owner_wording")
    @classmethod
    def _short_quote(cls, value: str) -> str:
        if word_count(value) >= 15:
            raise ValueError("a quoted fragment of the owner's wording stays under 15 words")
        return value


class MarkedCell(StrictModel):
    entry: Token
    column: str
    status: Literal["marked_corrected"]
    note: Text
    source: EvidenceRef

    @field_validator("column")
    @classmethod
    def _known_column(cls, value: str) -> str:
        if value not in COLUMN_KEYS:
            raise ValueError("unknown matrix column")
        return value


class Position(StrictModel):
    source: EvidenceRef
    claim: Text


class Conflict(StrictModel):
    id: str = Field(pattern=r"^C[0-9]{2}$")
    topic: ShortText
    positions: Tuple[Position, ...] = Field(min_length=1)
    handling: Text


class Corrections(StrictModel):
    schema_version: Literal[1]
    as_of: IsoDate
    description: Text
    cells: Tuple[Correction, ...]
    marked_without_wording: Tuple[MarkedCell, ...]
    conflicts: Tuple[Conflict, ...]

    @model_validator(mode="after")
    def _one_per_cell(self) -> "Corrections":
        seen = set()
        for item in (*self.cells, *self.marked_without_wording):
            key = (item.entry, item.column)
            if key in seen:
                raise ValueError("a matrix cell carries at most one correction record")
            seen.add(key)
        ids = [item.id for item in self.conflicts]
        if len(set(ids)) != len(ids):
            raise ValueError("conflict ids must be unique")
        return self

    @property
    def digest(self) -> str:
        return "sha256:" + sha256_hex(self.model_dump(mode="json"))


def parse_corrections(raw: Any, registry: Optional[Registry] = None) -> Corrections:
    """Validate a corrections document against the registry (every named entry must exist). Messages name field paths, never values."""
    reg = registry if registry is not None else get_registry()

    def walk(item: Any, path: str) -> None:
        if isinstance(item, str) and scan_text(item):
            raise RegistryError(f"corrections text trips a hygiene screen at {path or '<root>'}")
        if isinstance(item, dict):
            for key, part in item.items():
                walk(part, f"{path}.{key}" if path else str(key))
        elif isinstance(item, list):
            for index, part in enumerate(item):
                walk(part, f"{path}[{index}]")

    walk(raw, "")
    try:
        data = Corrections.model_validate(raw)
    except ValidationError as error:
        lines = sorted({f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in error.errors(include_input=False, include_url=False)})[:12]
        raise RegistryError("corrections validation failed: " + "; ".join(lines)) from None
    for item in (*data.cells, *data.marked_without_wording):
        if reg.find(item.entry) is None:
            raise RegistryError("a correction names an entry that is not in the registry")
    return data


def load_corrections(path: Optional[Path] = None, registry: Optional[Registry] = None) -> Corrections:
    target = Path(path) if path is not None else CORRECTIONS_FILE
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except OSError:
        raise RegistryError("the corrections file could not be read") from None
    except json.JSONDecodeError:
        raise RegistryError("the corrections file is not valid JSON") from None
    return parse_corrections(raw, registry)


@lru_cache(maxsize=1)
def get_corrections() -> Corrections:
    return load_corrections()


# ---- cells -----------------------------------------------------------------------------------------------------------------------
def cell_text(entry: ModelEntry, column: str) -> str:
    """The registry's value for one matrix column, as one line of text."""
    if column == "primary_task":
        return entry.primary_task
    if column == "access_route":
        return entry.access_route
    if column == "auth":
        return f"{entry.authentication.kind.value}: {entry.authentication.note}"
    if column == "quota":
        quota = entry.quota
        body = quota.text or quota.note or "No quota text in the files read."
        return f"{body} [{_QUOTA_TAGS[quota.state]}]"
    if column == "licence":
        lic = entry.licence
        return f"{lic.name} [class {lic.klass.value}, platform class {entry.platform_class}; commercial use: {lic.commercial_use.value}]"
    if column == "free":
        return _COST_WORDS[entry.licence.cost] + (f". {entry.licence.note}" if entry.licence.note else "")
    if column == "may_call":
        return f"{entry.may_call.value}: {entry.may_call.reason}"
    raise ValueError("unknown matrix column")


def _cell(entry: ModelEntry, column: str, corrections: Corrections) -> Dict[str, Any]:
    fix = next((item for item in corrections.cells if item.entry == entry.id and item.column == column), None)
    marked = next((item for item in corrections.marked_without_wording if item.entry == entry.id and item.column == column), None)
    cell: Dict[str, Any] = {"text": cell_text(entry, column), "correction": None, "marked_corrected": None}
    if fix is not None:
        cell["correction"] = fix.model_dump(mode="json", exclude={"entry", "column"})
    if marked is not None:
        cell["marked_corrected"] = marked.model_dump(mode="json", exclude={"entry", "column"})
    return cell


def build_matrix(registry: Optional[Registry] = None, corrections: Optional[Corrections] = None) -> Dict[str, Any]:
    """The matrix as a JSON-able dictionary."""
    reg = registry if registry is not None else get_registry()
    fixes = corrections if corrections is not None else load_corrections(registry=reg)
    core_ids = {entry_id for entry_id, _ in CORE_ROWS}
    related_ids = {rid for _, related in CORE_ROWS for rid in related}
    core: List[Dict[str, Any]] = []
    for entry_id, related in CORE_ROWS:
        entry = reg.get(entry_id)
        core.append(
            {
                "entry_id": entry.id,
                "name": entry.name,
                "cells": {key: _cell(entry, key, fixes) for key in COLUMN_KEYS},
                "related_entries": [{"entry_id": rid, "name": reg.get(rid).name, "may_call": reg.get(rid).may_call.value} for rid in related],
                "evidence": [item.model_dump(mode="json", exclude_none=True) for item in entry.evidence],
            }
        )
    others: List[Dict[str, Any]] = []
    for entry in reg.entries:
        if entry.id in core_ids:
            continue
        others.append(
            {
                "entry_id": entry.id,
                "name": entry.name,
                "kind": entry.kind.value,
                "licence_class": entry.licence.klass.value,
                "platform_class": entry.platform_class,
                "commercial_use": entry.licence.commercial_use.value,
                "may_call": entry.may_call.value,
                "rules": [spec.rule.value for spec in entry.rules],
                "quota_state": entry.quota.state.value,
                "part_of_core_row": entry.id in related_ids,
                "evidence": [item.model_dump(mode="json", exclude_none=True) for item in entry.evidence],
            }
        )
    return {
        "schema_version": 1,
        "title": "Model matrix (research use only)",
        "generated_from": {
            "registry_digest": reg.digest,
            "registry_as_of": reg.as_of,
            "corrections_digest": fixes.digest,
            "corrections_as_of": fixes.as_of,
        },
        "columns": [{"key": key, "label": label} for key, label in COLUMNS],
        "core_rows": core,
        "other_rows": others,
        "cell_corrections": [item.model_dump(mode="json") for item in fixes.cells],
        "cells_marked_without_wording": [item.model_dump(mode="json") for item in fixes.marked_without_wording],
        "conflicts": [item.model_dump(mode="json") for item in fixes.conflicts],
    }


# ---- rendering -------------------------------------------------------------------------------------------------------------------
def _esc(text: str) -> str:
    return " ".join(text.replace("|", "\\|").split())


def _cell_markdown(cell: Dict[str, Any]) -> str:
    parts = [_esc(cell["text"])]
    fix = cell["correction"]
    if fix is not None:
        parts.append(f"*Owner's matrix said \"{_esc(fix['owner_wording'])}\" ({fix['status'].replace('_', ' ')}): {_esc(fix['correction'])}*")
    if cell["marked_corrected"] is not None:
        parts.append(f"*{_esc(cell['marked_corrected']['note'])}*")
    return "<br>".join(parts)


def render_markdown(matrix: Dict[str, Any]) -> str:
    """Markdown text of a matrix built by `build_matrix`."""
    gen = matrix["generated_from"]
    columns = matrix["columns"]
    header = ["Platform / Model"] + [item["label"] for item in columns]
    lines: List[str] = [
        f"# {matrix['title']}",
        "",
        f"Generated by `python -m genoarch_models matrix` from the capability registry (digest `{gen['registry_digest']}`, as of {gen['registry_as_of']}) "
        f"and the corrections file (digest `{gen['corrections_digest']}`, as of {gen['corrections_as_of']}). Do not edit by hand: regenerate.",
        "",
        "Research use only. This matrix says what each model's terms and access route allow a hosted, multi-user platform to do; it is not legal advice "
        "and nothing in it has been accepted, purchased or run. Every statement carries its evidence in `model_matrix.json`; a statement no file could "
        "confirm is marked UNVERIFIED.",
        "",
        "## 1. The five-model matrix, corrected",
        "",
        "Each cell shows the registry's value. Where A2 recorded a correction to the owner's original wording, the owner's fragment and the correction "
        "follow the cell in italics. Antigravity is two rows (the runtime and the skills pack).",
        "",
        "| " + " | ".join(header) + " |",
        "|" + "---|" * len(header),
    ]
    for row in matrix["core_rows"]:
        name = _esc(row["name"])
        if row["related_entries"]:
            name += "<br>*Related tracks:* " + "; ".join(f"{_esc(item['name'])} ({item['may_call']})" for item in row["related_entries"])
        cells = [_cell_markdown(row["cells"][item["key"]]) for item in columns]
        lines.append("| " + " | ".join([name] + cells) + " |")
    lines += ["", "### Corrections to the owner's matrix", ""]
    for item in matrix["cell_corrections"]:
        src = item["source"]
        line = (
            f"- `{item['entry']}`, {item['column']}: owner's wording \"{_esc(item['owner_wording'])}\" - {item['status'].replace('_', ' ')}. "
            f"{_esc(item['correction'])} ({src['file']}, {_esc(src['row'])})"
        )
        if item.get("placement_note"):
            line += f" Note: {_esc(item['placement_note'])}"
        lines.append(line)
    lines += ["", "### Cells A2 marks as corrected without recording the owner's wording", ""]
    for item in matrix["cells_marked_without_wording"]:
        lines.append(f"- `{item['entry']}`, {item['column']}.")
    if matrix["cells_marked_without_wording"]:
        lines += ["", "For each of these cells: " + _esc(matrix["cells_marked_without_wording"][0]["note"])]
    lines += [
        "",
        "## 2. Every other registry entry",
        "",
        "| Entry | Name | Kind | Licence class | Platform class | Commercial use | May a hosted platform call it? | Gate rules | Quota |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for row in matrix["other_rows"]:
        fields = [
            f"`{row['entry_id']}`", _esc(row["name"]), row["kind"], row["licence_class"], row["platform_class"], row["commercial_use"], row["may_call"],
            ", ".join(row["rules"]) if row["rules"] else "none", row["quota_state"].replace("_", " "),
        ]
        lines.append("| " + " | ".join(fields) + " |")
    lines += ["", "## 3. Source conflicts met while building the registry", ""]
    for item in matrix["conflicts"]:
        lines.append(f"### {item['id']}. {_esc(item['topic'])}")
        lines.append("")
        for pos in item["positions"]:
            lines.append(f"- {_esc(pos['claim'])} ({pos['source']['file']}, {_esc(pos['source']['row'])})")
        lines.append(f"- Handling: {_esc(item['handling'])}")
        lines.append("")
    lines += [
        "## 4. Reading the may-call column",
        "",
        "- `yes`: no rule of the registry stands in the way, beyond the research-use-only scope guard that applies to every model.",
        "- `conditional`: the call is allowed once the listed conditions hold (the user's own key, an attested non-commercial organisation, "
        "passed-on terms, an owner decision).",
        "- `no`: a hosted platform may not call it for end users; what is left is a hand-off to the user or the owner's own use outside the platform.",
        "- `UNVERIFIED`: the terms could not be read in full; the gate answers needs_human and never allow.",
    ]
    return "\n".join(lines) + "\n"


def render_json(matrix: Dict[str, Any]) -> str:
    return json.dumps(matrix, sort_keys=True, indent=2, ensure_ascii=True) + "\n"


def render_all(registry: Optional[Registry] = None, corrections: Optional[Corrections] = None) -> Dict[str, str]:
    """The two output files as text, keyed by file name."""
    matrix = build_matrix(registry, corrections)
    return {MATRIX_MD: render_markdown(matrix), MATRIX_JSON: render_json(matrix)}


def write_matrix(out_dir: Path, registry: Optional[Registry] = None, corrections: Optional[Corrections] = None) -> List[Path]:
    """Write `model_matrix.md` and `model_matrix.json` into `out_dir` (created when missing). Newlines are written as `\\n` whatever the platform."""
    directory = Path(out_dir)
    directory.mkdir(parents=True, exist_ok=True)
    written: List[Path] = []
    for name, text in render_all(registry, corrections).items():
        target = directory / name
        with open(target, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        written.append(target)
    return written


def check_matrix(out_dir: Path, registry: Optional[Registry] = None, corrections: Optional[Corrections] = None) -> List[str]:
    """Names of the files in `out_dir` that are missing or differ from what the generator would write now."""
    stale: List[str] = []
    for name, text in render_all(registry, corrections).items():
        target = Path(out_dir) / name
        if not target.is_file() or target.read_bytes() != text.encode("utf-8"):
            stale.append(name)
    return stale
