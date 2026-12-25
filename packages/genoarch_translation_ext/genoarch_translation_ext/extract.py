"""15n (aggregate registry-extract intake), SB13 section 4.8 (tasks SB13-20 to SB13-23), Later (P3) and built here because it is offline and small.

A function of the file text and the agreed schema: no network, file or clock access, so it can run in a browser or a worker. It takes a registry partner's
aggregate counts and refuses row-level data and small cells. A refusal keeps no row and records reason codes and positions only, never a cell value.
Accepted rows are counts labelled `reported_by_source` with the registry, the extract date and the file pin. The element names of the agreed layout are
SYNTHETIC placeholders: the rare-disease common data model's real element names were not read (UNVERIFIED). Research use only.
"""

from __future__ import annotations

import csv
import io
import re
from datetime import date
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from . import vocab as V
from .contract import S15nOutput, finish
from .messages import EXTRACT_PHRASES, abstention
from .shared import base, item_key, measured, quoted, sha_text
from .shims import CaseView

MIN_COUNT_DEFAULT = 5  # a pick of the spec author (SB13-D3); no published threshold was read, and counsel has not confirmed it
ID_LIKE = re.compile(r"^[A-Za-z]{2,10}[-_ ]?(?:[A-Za-z]{2,10}[-_ ])?\d{3,}$")
DATE_LIKE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MAX_DETAIL = 20  # how many positions a refusal lists


class ExtractSchema(BaseModel):
    """The agreed layout of one partner's extract (SB13-20). Inject the partner's own file; the example is a SYNTHETIC placeholder."""

    label: Optional[str] = Field(default=None, alias="_label")
    schema_version: str
    columns: list[str]
    elements: list[str]
    min_count: int = Field(default=MIN_COUNT_DEFAULT, ge=1)
    category_max_len: int = Field(default=40, ge=1)
    denied_columns: list[str]

    model_config = ConfigDict(extra="forbid", populate_by_name=True)


def _norm_column(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.casefold())


def _parse(text: str) -> tuple[dict[str, str], list[list[str]]]:
    meta: dict[str, str] = {}
    body: list[str] = []
    for line in text.splitlines():
        found = re.match(r"^#\s*([a-z_]+):\s*(.*)$", line)
        if found:
            meta[found.group(1)] = found.group(2).strip()
        elif line.strip():
            body.append(line)
    return meta, (list(csv.reader(io.StringIO("\n".join(body)))) if body else [])


def intake_extract(text: str, schema: ExtractSchema, *, pin_id: int, run_date: date, case: CaseView) -> dict:
    """The S15n block for one extract. Refusal detail holds reason codes and positions only, never a cell value (privacy). An extract dated after the
    as-of date is not used (SB13 section 6) and is refused as a schema mismatch."""
    file_digest = sha_text(text)
    meta, rows = _parse(text)
    head = [h.strip() for h in rows[0]] if rows else []
    detail: list[tuple[str, str]] = []
    if any(k not in meta for k in ("registry_name", "extract_date", "schema_version")) or meta.get("schema_version") != schema.schema_version:
        detail.append(("SCHEMA_MISMATCH", "metadata"))
    extract_date = meta.get("extract_date")
    extract_day = None
    if extract_date:
        try:
            extract_day = date.fromisoformat(extract_date) if DATE_LIKE.match(extract_date) else None
        except ValueError:  # a date-shaped string that is not a date (month 13): a refusal, never an exception
            extract_day = None
        if extract_day is None:
            detail.append(("SCHEMA_MISMATCH", "extract_date"))
    if extract_day is not None and extract_day > case.knowledge_asof:
        detail.append(("SCHEMA_MISMATCH", "extract_date_after_asof"))
    if [h.casefold() for h in head] != schema.columns:
        detail.append(("SCHEMA_MISMATCH", "header"))
    detail.extend(("ROW_LEVEL", f"column {_norm_column(h)}") for h in head if _norm_column(h) in schema.denied_columns)
    kept: list[tuple[str, str, int]] = []
    if [h.casefold() for h in head] == schema.columns:
        for index, row in enumerate(rows[1:], start=1):
            where = f"row {index}"
            if len(row) != len(schema.columns):
                detail.append(("SCHEMA_MISMATCH", where))
                continue
            element, category, count = (cell.strip() for cell in row)
            if len(category) > schema.category_max_len or ID_LIKE.match(category) or DATE_LIKE.match(category):
                detail.append(("ROW_LEVEL", where))
            elif element not in schema.elements or not (count.isascii() and count.isdigit()):  # str.isdigit() also accepts superscripts, which int() rejects
                detail.append(("SCHEMA_MISMATCH", where))
            elif int(count) < schema.min_count:
                detail.append(("SMALL_CELL", where))
            else:
                kept.append((element, category, int(count)))
        if len(rows) < 2:  # a header and no counts: nothing to accept, so say so rather than build an empty accepted block
            detail.append(("SCHEMA_MISMATCH", "no_rows"))
    reasons = [r for r in V.EXTRACT_REASONS if any(d[0] == r for d in detail)]
    stamp = f"{run_date.isoformat()}T00:00:00Z"
    registry = quoted(meta.get("registry_name", "unknown"), "user_file", stamp)
    version = meta.get("schema_version", "unknown")
    if reasons:
        counts = {r: sum(d[0] == r for d in detail) for r in reasons}
        phrase = "; ".join(EXTRACT_PHRASES[r].format(n=counts[r], threshold=schema.min_count) for r in reasons)
        out = base(case, [], ["extract_note"], ["UNVERIFIED:rdcdm_subset:element names not read"], "ABSTAINED", [abstention("S15N-REFUSED", reasons=phrase)])
        out.update({
            "stage": "S15n", "registry_name": registry, "extract_date": extract_day.isoformat() if extract_day else None, "schema_version": version,
            "file_sha256": file_digest, "rows": [],
            "refusal": {"reasons": reasons, "detail": [{"reason": r, "locator": where} for r, where in detail[:MAX_DETAIL]]},
        })  # fmt: skip
        return finish(S15nOutput, out)
    out_rows = [
        {
            "item_key": item_key("S15n", meta["registry_name"], element, category, meta["extract_date"]),
            "category_key": f"{element}_{re.sub(r'[^a-z0-9]+', '_', category.casefold()).strip('_')}",
            "n": measured(count, "persons", [f"pin:{pin_id}"], "reported_by_source"), "source": meta["registry_name"], "extract_date": meta["extract_date"],
        }
        for element, category, count in sorted(kept)
    ]  # fmt: skip
    unverified = [
        "UNVERIFIED:rdcdm_subset:element names not read", "UNVERIFIED:registry_terms:read per partner before use",
        "UNVERIFIED:small_cell_threshold:5 is a pick, no published rule read",
    ]  # fmt: skip
    out = base(case, [pin_id], ["extract_note"], unverified, "SUCCEEDED", [])
    out.update({
        "stage": "S15n", "registry_name": registry, "extract_date": extract_day.isoformat() if extract_day else None, "schema_version": version,
        "file_sha256": file_digest, "rows": out_rows, "refusal": None,
    })  # fmt: skip
    return finish(S15nOutput, out)
