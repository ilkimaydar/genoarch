"""15m (tabular export adapters), SB13 section 4.7 (tasks SB13-16 to SB13-19).

Writes the finished blocks of a dossier as TSV, JSON, Parquet (only where pyarrow is installed) or an annotated VCF, each with a data dictionary, the
as-of date, the dossier hash and the research-use notice. Six tables, each with a dictionary entry. A block that is ABSTAINED, SKIPPED or FAILED is
exported as absent, with its codes in the sidecar and the loss manifest. No column is named like a score, rank, diagnosis, genotype or variant (OD-099).
Level 1 carries no variant string; level 2 needs an attestation. The output is deterministic: no clock, no random value, no network. The annotated VCF is a
join on text the person chose, sites only, and is never uploaded. Research use only.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from typing import Any, Optional

from genoarch_interop import normalise_variant, parse_key

from . import vocab as V
from .contract import ExportRequest, S15mOutput, finish
from .messages import FIXED, RUO_NOTICE, abstention, refusal
from .shared import ID_TOKEN, Refused, base, is_quoted, mentions_variant, sha_bytes, sha_json, walk
from .shims import CaseView

DICT_VERSION = "sb13-dict-1"
WITHHELD_TEXT = "Text withheld at level 1 because it contains a variant string"
FORMULA_START = ("=", "+", "-", "@")
_LEADING_BLANKS = re.compile(r"^[\s\x00-\x1f\x7f\u200b-\u200f\u2060\ufeff]+")  # white space, control and invisible characters before a formula character


class ParquetUnavailable(RuntimeError):
    """Parquet is not offered where pyarrow is not installed (SB13 section 7). The round trip is UNVERIFIED wherever pyarrow is present."""


def parquet_available() -> bool:
    """True when pyarrow can be imported (checked, never installed, by this package)."""
    try:
        import pyarrow  # noqa: F401
    except ImportError:
        return False
    return True


def _col(
    name: str, dtype: str, description: str, origin: str, *, nullable: bool = False, unit: Optional[str] = None, allowed: Optional[list[str]] = None
) -> dict:
    return {"name": name, "dtype": dtype, "unit": unit, "description": description, "allowed_values": allowed, "nullable": nullable, "origin": origin}


TABLES: dict[str, tuple[str, list[dict]]] = {
    "evidence_rows": ("all", [
        _col("block", "string", "Stage block the number came from, such as S15j.", "key"),
        _col("pointer", "string", "Path of the number inside that block.", "key"),
        _col("value", "number", "The number as the block states it.", "measured"),
        _col("unit", "string", "Unit of the number.", "measured"),
        _col("label", "string", "How the number was obtained, from the block's label list.", "measured",
             allowed=["calibrated_stratum", "calibrated_marginal", "uncalibrated", "reported_by_source", "derived"]),
        _col("prov", "string", "Provenance pointers joined with a semicolon.", "measured"),
    ]),
    "quoted_rows": ("all", [
        _col("block", "string", "Stage block the text came from.", "key"),
        _col("pointer", "string", "Path of the text inside that block.", "key"),
        _col("text", "string", "Source text exactly as retrieved. It is the source's wording, not this tool's.", "quoted"),
        _col("source", "string", "Where the text was read.", "quoted"),
        _col("retrieved_at", "string", "When the text was read.", "quoted"),
        _col("truncated", "boolean", "True when the text was cut at the length cap.", "quoted"),
    ]),
    "trial_rows": ("S15j", [
        _col("nct_id", "string", "Registry record id.", "key"),
        _col("status", "string", "Registry status mapped to a closed list.", "derived"),
        _col("phases", "string", "Registered phases joined with a semicolon.", "derived", nullable=True),
        _col("match_confidence", "string", "How the record was matched to the gene; a rule class, not a probability.", "derived", allowed=list(V.MATCH_CONF)),
        _col("match_basis", "string", "Reasons for the match joined with a semicolon.", "derived"),
        _col("generic_condition", "boolean", "True when every listed condition is a generic term.", "derived"),
        _col("n_of_1", "string", "Individualized-trial flag from enrollment and title terms.", "derived", allowed=list(V.N_OF_1)),
        _col("variant_mention", "string", "Whether the record text names the case variant; withheld at level 1.", "derived",
            allowed=["stated", "not_stated", "withheld"]),
        _col("stop_classes", "string",
            "Stop-reason classes from the prior-attempt table, joined with a semicolon; empty when the trial is not stopped.", "derived", nullable=True),
        _col("enrollment", "number", "Registered enrollment as reported by the registry.", "measured", nullable=True, unit="participants"),
    ]),
    "element_rows": ("S15i", [
        _col("element", "string", "One of the five elements.", "key", allowed=list(V.ELEMENTS)),
        _col("status", "string", "Whether the dossier cites a source for the element.", "derived", allowed=list(V.ELEMENT_STATUS)),
        _col("n_sources", "integer", "Number of sources cited.", "derived"),
        _col("open_actions", "string", "Evidence still missing, joined with a semicolon.", "derived", nullable=True),
    ]),
    "pathway_rows": ("S15h", [
        _col("pathway", "string", "Pathway in the fixed display order.", "key", allowed=list(V.PATHWAYS)),
        _col("doc_id", "string", "Document id in the reviewer-owned register.", "key"),
        _col("ask_id", "string", "Reviewer-chosen id of one ask; empty when none is entered.", "key", nullable=True),
        _col("case_state", "string", "Whether the dossier cites a source for this ask.", "derived", nullable=True, allowed=list(V.CASE_STATE)),
    ]),
    "cohort_rows": ("S15h", [
        _col("case_ref", "string", "Pseudonym derived from the case id by a one-way hash.", "key"),
        _col("gene", "string", "Gene symbol of the candidate.", "key"),
        _col("s09_decision", "string", "Target-assessment decision for the gene.", "derived"),
        _col("carrier_band", "string", "Population label from the landscape step.", "derived", allowed=list(V.BAND)),
        _col("n_elements_cited", "integer", "Elements with a cited source.", "derived"),
        _col("n_elements_open", "integer", "Elements without a cited source.", "derived"),
    ]),
}  # fmt: skip
DICTIONARY = [{"table": name, "source_block": source, "columns": cols} for name, (source, cols) in TABLES.items()]
FORBIDDEN_COLUMN_WORDS = (
    "score",
    "rank",
    "diagnosis",
    "genotype",
    "variant",
)  # OD-099: no column is named like these (variant_mention is the one flag, see tests)


def _is_measured(node: Any) -> bool:
    return isinstance(node, dict) and {"value", "unit", "prov", "label"} <= set(node)


def _present(block: Optional[dict]) -> bool:
    return block is not None and block["status"] == "SUCCEEDED"


def flatten(case: CaseView, blocks: dict[str, dict], level: int, s09_decision: str) -> dict[str, list[dict]]:
    """The six tables as lists of row dictionaries. A block that did not succeed contributes nothing (it exports as absent)."""
    tables: dict[str, list[dict]] = {name: [] for name in TABLES}
    for block in blocks.values():
        if block["status"] != "SUCCEEDED":
            continue
        for pointer, node in walk(block):
            if _is_measured(node):
                tables["evidence_rows"].append({
                    "block": block["stage"], "pointer": pointer, "value": node["value"], "unit": node["unit"], "label": node["label"],
                    "prov": ";".join(node["prov"]),
                })  # fmt: skip
            elif is_quoted(node):
                text = WITHHELD_TEXT if level == 1 and mentions_variant(node["text"]) else node["text"]
                tables["quoted_rows"].append({
                    "block": block["stage"], "pointer": pointer, "text": text, "source": node["source"], "retrieved_at": node["retrieved_at"],
                    "truncated": node["truncated"],
                })  # fmt: skip
    j, k, i, h = (blocks.get(name) for name in ("s15j", "s15k", "s15i", "s15h"))
    stops = {row["nct_id"]: ";".join(row["stop_classes"]) for row in (k["rows"] if _present(k) else [])}
    for row in j["rows"] if _present(j) else []:
        tables["trial_rows"].append({
            "nct_id": row["nct_id"], "status": row["status"], "phases": ";".join(row["phases"]) or None, "match_confidence": row["match"]["confidence"],
            "match_basis": ";".join(row["match"]["basis"]), "generic_condition": row["generic_condition"], "n_of_1": row["n_of_1"],
            "variant_mention": "withheld" if level == 1 else row["variant_mention"], "stop_classes": stops.get(row["nct_id"]),
            "enrollment": row["enrollment"]["value"] if row["enrollment"] else None,
        })  # fmt: skip
    cited = opened = 0
    for row in i["elements"] if _present(i) else []:
        tables["element_rows"].append({
            "element": row["element"], "status": row["status"], "n_sources": len(row["sources"]),
            "open_actions": ";".join(a["action"] for a in row["resolves_with"]) or None,
        })  # fmt: skip
        cited += row["status"] == "source_cited"
        opened += row["status"] != "source_cited"
    for pathway in h["pathways"] if _present(h) else []:
        for doc in pathway["documents"]:
            for ask in doc["asks"] or [None]:
                tables["pathway_rows"].append({
                    "pathway": pathway["pathway"], "doc_id": doc["doc_id"], "ask_id": ask["ask_id"] if ask else None,
                    "case_state": ask["case_state"] if ask else None,
                })  # fmt: skip
    reference = "case_" + hashlib.sha256((case.case_id or case.question_id or "").encode("utf-8")).hexdigest()[:12]
    for gene in case.genes:
        tables["cohort_rows"].append({
            "case_ref": reference, "gene": gene.hgnc, "s09_decision": s09_decision, "carrier_band": h["carrier_band"] if h else "not_assessable",
            "n_elements_cited": cited, "n_elements_open": opened,
        })  # fmt: skip
    return tables


def _leading_formula(text: str) -> bool:
    """True when the text, after any leading apostrophes and then any white space, control or invisible characters, starts with a formula character."""
    return _LEADING_BLANKS.sub("", text.lstrip("'"))[:1] in FORMULA_START


def guard_cell(cell: Any) -> tuple[Any, int]:
    """Spreadsheet formula guard: a text cell that starts with = + - or @ (after any white space or control characters, VER14-F30) gets a leading apostrophe.
    A cell that already starts with apostrophes and then a formula character gets one more, so that `unguard_cell` can undo the guard without ambiguity.
    Returns the cell and 1 when it was changed."""
    if isinstance(cell, str) and _leading_formula(cell):
        return "'" + cell, 1
    return cell, 0


def unguard_cell(cell: Any) -> Any:
    """Undo `guard_cell` for a cell read back from a TSV (exactly one leading apostrophe is removed, and only when a formula character follows the run)."""
    return cell[1:] if isinstance(cell, str) and cell[:1] == "'" and _leading_formula(cell) else cell


def header_lines(header: dict) -> list[str]:
    """The seven `#` lines that open every TSV: their count, notice, as-of date, dossier hash, dictionary version, level and the formula-guard rule."""
    notice = " ".join(header["ruo_notice"].split())
    body = [
        f"# udp_ruo: {notice}", f"# udp_as_of: {header['as_of']}", f"# udp_dossier_sha256: {header['dossier_sha256']}",
        f"# udp_dictionary_version: {header['dictionary_version']}", f"# udp_level: {header['level']}",
        "# udp_formula_guard: a text cell that starts with = + - or @ carries a leading apostrophe",
    ]  # fmt: skip
    return [f"# udp_header_lines: {len(body) + 1}", *body]


def _cell_text(value: Any) -> str:
    """One cell as TSV text. A cell with a tab, a quote or any line-break character (`\n` or `\r`) is quoted with doubled quotes; the standard csv writer
    leaves a bare `\r` unquoted, which breaks the reader, so the quoting rule is written out here (same bytes as csv.QUOTE_MINIMAL otherwise)."""
    text = str(value)
    if any(ch in text for ch in ("\t", '"', "\n", "\r")):
        return '"' + text.replace('"', '""') + '"'
    return text


def write_tsv(columns: list[dict], rows: list[dict], header: dict) -> tuple[bytes, int]:
    """One TSV file: the seven header lines, the column names, then the rows. Returns the bytes and the number of cells that got the formula guard."""
    out = ["\n".join(header_lines(header)) + "\n", "\t".join(_cell_text(c["name"]) for c in columns) + "\n"]
    guarded = 0
    for row in rows:
        cells = []
        for column in columns:
            value = row[column["name"]]
            if column["dtype"] == "string" and value is not None:
                value, changed = guard_cell(value)
                guarded += changed
            cells.append("" if value is None else ("true" if value is True else "false" if value is False else value))
        out.append("\t".join(_cell_text(c) for c in cells) + "\n")
    return "".join(out).encode("utf-8"), guarded


def read_tsv(data: bytes) -> tuple[list[str], list[dict]]:
    """Read one of our TSV files: skip the leading `#` block by its stated length (never `comment='#'`, which would cut a cell that holds a hash sign)."""
    lines = data.decode("utf-8").splitlines(keepends=True)
    match = re.match(r"# udp_header_lines: (\d+)", lines[0])
    if match is None:
        raise ValueError("not a udp export: the first line is not the header count")
    reader = csv.reader(io.StringIO("".join(lines[int(match.group(1)) :])), delimiter="\t")
    names = next(reader)
    return names, [dict(zip(names, [unguard_cell(c) for c in row])) for row in reader]


_VCF_KEEP = ("##fileformat", "##contig", "##reference", "##INFO", "##FILTER")


def annotate_vcf(vcf_text: str, candidates: list[Any], summary: dict, header: dict) -> tuple[bytes, int]:
    """A sites-only annotated VCF from text the person chose. The header allow-list is fileformat, contig, reference, INFO and FILTER; sample columns,
    FORMAT and every other header line are dropped. Three INFO tags are added (gene, target-assessment decision, open element count) to a site whose
    variant key equals a candidate's key; a multi-allelic site is left unannotated. Keys come from `genoarch_interop.normalise_variant`."""
    kept, sites = [], []
    for line in vcf_text.splitlines():
        if line.startswith("##"):
            if line.startswith(_VCF_KEEP):
                kept.append(line)
        elif line.startswith("#CHROM") or not line.strip():
            continue
        else:
            sites.append(line.split("\t"))
    definitions = [
        '##INFO=<ID=UDP_GENE,Number=1,Type=String,Description="Gene symbol of the candidate in the dossier">',
        '##INFO=<ID=UDP_S09,Number=1,Type=String,Description="Target-assessment decision for the gene, as the dossier states it">',
        '##INFO=<ID=UDP_ELEM_OPEN,Number=1,Type=Integer,Description="Plausible-mechanism elements without a cited source">',
        "##UDP_ruo=" + " ".join(header["ruo_notice"].split()), f"##UDP_as_of={header['as_of']}", f"##UDP_dossier_sha256={header['dossier_sha256']}",
        f"##UDP_level={header['level']}",
    ]  # fmt: skip
    by_key = {}
    for candidate in candidates:
        parsed = parse_key(candidate.variant_key)
        if parsed.ok:
            by_key[parsed.key] = candidate
    out = [*kept, *definitions, "#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO"]
    annotated = 0
    for fields in sites:
        info = fields[7] if len(fields) > 7 else "."
        if len(fields) >= 5 and "," not in fields[4] and fields[1].isdigit():
            result = normalise_variant(fields[0], int(fields[1]), fields[3], fields[4])
            if result.ok and result.key in by_key:
                add = f"UDP_GENE={by_key[result.key].gene};UDP_S09={summary['s09_decision']};UDP_ELEM_OPEN={summary['n_elements_open']}"
                info = add if info in (".", "") else info + ";" + add
                annotated += 1
        out.append("\t".join([*fields[:7], info]))
    return ("\n".join(out) + "\n").encode("utf-8"), annotated


def _parquet_files(tables: dict[str, list[dict]], header: dict) -> dict[str, tuple[bytes, Optional[str]]]:
    if not parquet_available():
        raise ParquetUnavailable("pyarrow is not installed; Parquet is not offered here")
    import pyarrow as pa  # pragma: no cover - only where pyarrow exists
    import pyarrow.parquet as pq  # pragma: no cover

    kinds = {"string": pa.string(), "integer": pa.int64(), "number": pa.float64(), "boolean": pa.bool_(), "date": pa.string()}  # pragma: no cover
    meta = {f"udp_{key}": str(value) for key, value in {**header, "ruo_notice": " ".join(header["ruo_notice"].split())}.items()}  # pragma: no cover
    files = {}  # pragma: no cover
    for name, (_, cols) in TABLES.items():  # pragma: no cover
        schema = pa.schema([pa.field(c["name"], kinds[c["dtype"]], nullable=True) for c in cols], metadata=meta)
        sink = io.BytesIO()
        pq.write_table(pa.Table.from_pylist(tables[name], schema=schema), sink)
        files[f"{name}.parquet"] = (sink.getvalue(), name)
    return files  # pragma: no cover


def export(
    case: CaseView,
    blocks: dict[str, dict],
    request: ExportRequest,
    *,
    s09_decision: str,
    vcf_text: Optional[str] = None,
) -> tuple[dict[str, bytes], dict]:
    """One export run: the files and the S15m block. Level 2 without an attestation is refused (`S15M-REFUSE-ATTESTATION`) and nothing is produced. An
    annotated VCF without a chosen file is an ABSTAINED block (`S15M-NO_LOCAL_VCF`)."""
    if request.level == 2 and not (request.attestation_id and ID_TOKEN.fullmatch(request.attestation_id)):
        # presence and identifier shape only; matching the id against the S15 attestation record is the integration's step (VER14-F29)
        rule = "no_attestation" if not request.attestation_id else "attestation_id_shape"
        event = {"event": "refusal", "stage": "S15m", "code": "S15M-REFUSE-ATTESTATION", "rule_id": rule, "pointer": "/request/attestation_id"}
        raise Refused(refusal("S15M-REFUSE-ATTESTATION"), event)
    header = {
        "ruo_notice": RUO_NOTICE, "as_of": case.knowledge_asof.isoformat(), "dossier_sha256": sha_json({k: v for k, v in sorted(blocks.items())}),
        "dictionary_version": DICT_VERSION, "level": request.level,
    }  # fmt: skip
    req = request.model_dump(mode="json")
    tables = flatten(case, blocks, request.level, s09_decision)
    absent = [
        {"block": b["stage"], "status": b["status"], "codes": sorted(a["code"] for a in b["abstentions"])}
        for b in blocks.values()
        if b["status"] != "SUCCEEDED"
    ]
    files: dict[str, tuple[bytes, Optional[str]]] = {}
    loss: list[dict] = []
    if absent:
        loss.append({"what": "abstained_blocks_absent", "detail": ", ".join(a["block"] for a in absent)[:160]})
    unverified = ["UNVERIFIED:parquet:round trip not run where pyarrow is absent", "UNVERIFIED:vcf_join:multi-allelic sites left unannotated"]
    if request.target == "tsv":
        guarded = 0
        for name, (_, cols) in TABLES.items():
            data, changed = write_tsv(cols, tables[name], header)
            files[f"{name}.tsv"] = (data, name)
            guarded += changed
        if guarded:
            loss.append({"what": "quoted_text_prefixed_for_spreadsheets", "detail": f"{guarded} cells"})
    elif request.target == "json":
        document = {"_meta": {**header, "ruo_notice": " ".join(header["ruo_notice"].split())}, "dictionary": DICTIONARY, "tables": tables}
        files["dossier_tables.json"] = (json.dumps(document, indent=1, sort_keys=True, ensure_ascii=False).encode("utf-8") + b"\n", None)
    elif request.target == "parquet":
        files.update(_parquet_files(tables, header))
    else:
        if vcf_text is None:
            blk = base(case, [], ["export_note"], unverified, "ABSTAINED", [abstention("S15M-NO_LOCAL_VCF")])
            blk.update({"stage": "S15m", "request": req, "result": None})
            return {}, finish(S15mOutput, blk)
        summary = tables["cohort_rows"][0] if tables["cohort_rows"] else {"s09_decision": "not_run", "n_elements_open": 0}
        data, count = annotate_vcf(vcf_text, case.candidates, summary, header)
        files["annotated.sites_only.vcf"] = (data, None)
        loss.append({"what": "sample_columns_dropped", "detail": f"sites only; {count} sites annotated"})
    if request.level == 1 and request.target != "vcf_annotated":
        loss.append({"what": "variants_withheld", "detail": "variant mention shown as withheld; text with a variant string replaced"})
    loss.append({"what": "prov_joined_in_one_cell", "detail": "prov pointers joined with a semicolon"})
    entries = [
        {"name": n, "format": "tsv" if n.endswith(".tsv") else "json" if n.endswith(".json") else "parquet" if n.endswith(".parquet") else "vcf_annotated",
         "table": t, "sha256": sha_bytes(d)}
        for n, (d, t) in sorted(files.items())
    ]  # fmt: skip
    used = [t for t in DICTIONARY if request.target != "vcf_annotated"]
    result = {
        "artefact": entries, "sidecar": {"header": header, "tables": used, "absent_blocks": absent}, "loss_manifest": loss, "ruo_notice": RUO_NOTICE,
        "content_sha256": sha_json({e["name"]: e["sha256"] for e in entries}),
    }  # fmt: skip
    blk = base(case, [], ["export_note"], unverified, "SUCCEEDED", [])
    blk.update({"stage": "S15m", "request": req, "result": result})
    return {name: data for name, (data, _) in files.items()}, finish(S15mOutput, blk)


EXPORT_NOTE = FIXED["export_note"]
