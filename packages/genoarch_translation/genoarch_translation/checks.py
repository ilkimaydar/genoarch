"""The twelve assembly checks of S15 section 4.10 and the source-and-date check of the six SB12 blocks.

``run_checks`` reads the assembled dossier as a JSON-like document and the input it came from, and returns every refusal in the fixed order of the
check list (RUO, INPUT, LEDGER, UNVERIFIED, PROVENANCE, LABEL, FORBIDDEN, LICENCE, DIRECTION, ASOF, CONSENT, HYPOTHESES). Nothing is repaired: one
refusal and the dossier is not exported (S15 section 4.10). Each refusal message is the exact text of ``texts.S15_REFUSALS``.

``check_sources_and_dates`` is the SB12 section 6 requirement that every block names its source and date: a block's pins resolve in the dossier
snapshot, every row's pin is one of its block's pins, and every regulatory or programme row carries the read-on date, the recorded-at date, its
URLs and the table version.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any, Iterator, List, Mapping, NamedTuple, Sequence, Tuple

from . import ledger as ledger_mod
from . import lint, texts
from .dossier import Dossier, DossierInput
from .egress import VARIANT_RE
from .keys import digest
from .vocab import BLOCK_STAGES, S15_REFUSAL_CODES, S15_STAGES

CALIBRATED = {"marginal": "calibrated_marginal", "stratum": "calibrated_stratum", "class_conditional": "calibrated_stratum", "gate": "calibrated_stratum"}
REQUIRED_FIXED = ("no_rec", "no_dx", "no_e2e")
PROV_RE = re.compile(r"^(?:prov_event:\d+|pin:\d+|ledger:S\d{2}|reg:[A-Z0-9-]+)$")
STRUCTURAL_KEYS = frozenset({"rank", "pin_id", "seq"})
STRUCTURAL_LISTS = frozenset({"pin_ids", "target_ranks", "carry_forward", "pins"})
CHECK_ORDER = ("RUO", "INPUT", "LEDGER", "UNVERIFIED", "PROVENANCE", "LABEL", "FORBIDDEN", "LICENCE", "DIRECTION", "ASOF", "CONSENT", "HYPOTHESES")
assert set(CHECK_ORDER) == set(S15_REFUSAL_CODES)


class Refusal(NamedTuple):
    code: str  # S15-REFUSE-<NAME>
    message: str
    pointer: str
    rule: str


def _refusal(name: str, pointer: str, rule_id: str = "", **slots: object) -> Refusal:
    return Refusal(f"S15-REFUSE-{name}", texts.s15_refusal_text(name, pointer=pointer, **slots), pointer, rule_id or name.lower())


def _walk(node: Any, pointer: str = "") -> Iterator[Tuple[str, Any]]:
    yield pointer, node
    if isinstance(node, dict):
        for key, value in node.items():
            yield from _walk(value, f"{pointer}/{key}")
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from _walk(value, f"{pointer}/{index}")


def _is_measured(node: Any) -> bool:
    return isinstance(node, dict) and {"value", "unit", "prov", "label"} <= set(node)


def live_level2(attestation: Any, asof: date) -> bool:
    """A level-2 (phenotype and variant) share attestation that is live. The S08 attestation type is an integration shim reduced to level and liveness."""
    return bool(attestation) and attestation.level >= 2 and attestation.live


def check_inputs(inp: DossierInput) -> List[Refusal]:
    """Refusal ``INPUT``: every stage S01 to S14 sent exactly one result record (a stage that did not run still sends one that says so)."""
    seen = [e.stage for e in inp.envelopes]
    problems: List[str] = []
    for stage in S15_STAGES:
        if stage not in seen:
            problems.append(f"stage {stage} sent no result record")
    for stage in sorted({s for s in seen if seen.count(s) > 1}):
        problems.append(f"stage {stage} sent more than one result record")
    for env in inp.envelopes:
        if env.knowledge_asof is not None and env.knowledge_asof > inp.knowledge_asof:
            problems.append(f"stage {env.stage} is dated after the as-of date")
    return [_refusal("INPUT", "/envelopes", "stage_record", detail="; ".join(problems))] if problems else []


def _strings(doc: Any) -> Iterator[Tuple[str, str]]:
    for pointer, node in _walk(doc):
        if isinstance(node, str):
            yield pointer, node


def run_checks(doc: Mapping[str, Any], inp: DossierInput, dossier: Dossier) -> List[Refusal]:
    """All refusals for the assembled document ``doc`` (``dossier.model_dump(mode="json")``), in check order."""
    refusals: List[Refusal] = []
    asof = inp.knowledge_asof
    header = doc["header"]
    fixed_ids = {f["id"] for f in header["fixed"]}

    # 1 research-use-only notice and the fixed statements
    if header["ruo_notice"] != texts.RUO_NOTICE or header["ruo_notice_sha256"] != digest(texts.RUO_NOTICE):
        refusals.append(_refusal("RUO", "/header/ruo_notice"))
    for i, fixed in enumerate(header["fixed"]):
        if texts.S15_FIXED.get(fixed["id"]) != fixed["text"]:
            refusals.append(_refusal("RUO", f"/header/fixed/{i}"))
    for need in REQUIRED_FIXED:
        if need not in fixed_ids:
            refusals.append(_refusal("RUO", f"/header/fixed/{need}"))
    exempt = {f"/header/fixed/{i}/text" for i in range(len(header["fixed"]))} | {"/header/ruo_notice"}

    # 2 ledger completeness, both ways (stage-blind scan against the adapter)
    seen = set(ledger_mod.scan_pointers(inp.envelopes))
    listed = {e["source_pointer"] for e in doc["abstention_ledger"]}
    missing, invented = sorted(seen - listed), sorted(listed - seen)
    if missing or invented:
        refusals.append(_refusal("LEDGER", (missing or invented)[0], "ledger_two_pass", n=len(missing), m=len(invented)))

    # 3 unverified register completeness
    expected = ledger_mod.build_unverified_register(inp.pins, inp.envelopes, inp.sub_blocks, dossier.regulatory_map.rows)
    have = {u["pointer"] for u in doc["unverified_register"]}
    absent = sorted({u.pointer for u in expected} - have)
    if absent:
        refusals.append(_refusal("UNVERIFIED", absent[0], "unverified_register", n=len(absent)))

    # 4 every number resolves to a dated source; 5 a calibrated label needs the stage's own guarantee
    events = {e["id"] for e in doc["provenance"]["events"]} | {e.id for e in inp.prov_events}
    pin_ids = {p["pin_id"] for p in doc["snapshot"]["pins"]}
    guarantees = {row["stage"]: row["guarantee"] for row in doc["cascade"]["stage_ledger"]}
    reg_ids = {row["id"] for row in doc["regulatory_map"]["rows"]}
    for pointer, node in _walk(doc):
        if _is_measured(node):
            ok = bool(node["prov"])
            for prov in node["prov"]:
                space, _, ident = prov.partition(":")
                if not PROV_RE.match(prov):
                    ok = False
                elif space == "prov_event" and prov not in events:
                    ok = False
                elif space == "pin" and int(ident) not in pin_ids:
                    ok = False
                elif space == "ledger" and ident not in guarantees and not (ident == "S15" and node["label"] == "derived"):
                    ok = False  # ledger:S15 is the assembler's own derivation, allowed for derived counts only
                elif space == "reg" and ident not in reg_ids:
                    ok = False
            if not ok:
                refusals.append(_refusal("PROVENANCE", pointer, "unresolvable_prov"))
            if node["label"].startswith("calibrated"):
                ref = node.get("ledger_ref")
                guarantee = guarantees.get(ref) if ref else None
                if CALIBRATED.get(guarantee or "") != node["label"]:
                    refusals.append(_refusal("LABEL", pointer, "calibrated_without_guarantee", stage=ref, g=guarantee))
        elif isinstance(node, (int, float)) and not isinstance(node, bool):
            parts = pointer.split("/")
            key, parent_key = parts[-1], (parts[-2] if len(parts) > 1 else "")
            if key in STRUCTURAL_KEYS or parent_key in STRUCTURAL_LISTS or (key == "value" and _is_measured(_at(doc, parts[:-1]))):
                continue
            if key.isdigit() and parent_key in STRUCTURAL_LISTS:
                continue
            refusals.append(_refusal("PROVENANCE", pointer, "bare_number"))
    for i, question in enumerate(doc["partner_questions"]):
        if re.search(r"\d", re.sub(r"\b[A-Za-z][A-Za-z0-9_:\-]*\d[A-Za-z0-9_:\-]*\b", "", question["text"])):
            refusals.append(_refusal("PROVENANCE", f"/partner_questions/{i}/text", "number_in_question"))

    # 6 forbidden content: keys and phrases (the exempt pieces are reviewed platform wording and quoted source text)
    scoped = {k: v for k, v in doc.items() if k != "lint"}
    for finding in lint.lint_tree(scoped, blocks=False):
        if finding.pointer in exempt:
            continue
        if finding.code == "FORBIDDEN":
            refusals.append(_refusal("FORBIDDEN", finding.pointer, finding.rule, rule=finding.rule))
        else:
            refusals.append(_refusal("FORBIDDEN", finding.pointer, finding.rule, rule=f"quoted:{finding.rule}"))
    for key in BLOCK_KEYS:
        if doc.get(key) is not None:
            scope = "15g" if key == "validation_plan" else None
            for finding in lint.lint_tree(doc[key], scope=scope, blocks=True):
                if finding.code == "FORBIDDEN" and not any(r.pointer == f"/{key}{finding.pointer}" for r in refusals):
                    refusals.append(_refusal("FORBIDDEN", f"/{key}{finding.pointer}", finding.rule, rule=finding.rule))

    # 7 licence classes; 9 direction
    for i, row in enumerate(doc["evidence"]):
        if row["licence_class"] == "D" and row.get("value") is not None:
            refusals.append(_refusal("LICENCE", f"/evidence/{i}", "class_d_value", rule="class D value persisted"))
        if row["licence_class"] == "C" and not row.get("taint"):
            refusals.append(_refusal("LICENCE", f"/evidence/{i}", "class_c_without_taint", rule="class C without taint"))
    for i, row in enumerate(doc["retrieval"]):
        if row["licence_class"] == "C" and not row.get("taint"):
            refusals.append(_refusal("LICENCE", f"/retrieval/{i}", "class_c_without_taint", rule="class C without taint"))
        if row["licence_class"] == "D":
            refusals.append(_refusal("LICENCE", f"/retrieval/{i}", "class_d_row", rule="class D retrieval row"))
        s09 = row.get("s09_direction")
        if row.get("direction_match") == "opposed" or (row.get("direction_match") == "compatible" and s09 in ("undetermined", "none")):
            refusals.append(_refusal("DIRECTION", f"/retrieval/{i}", "direction", x=row["direction_match"], y=s09))

    # 8 as-of rule
    retro = asof < inp.assembled_at.date()
    for pin in doc["snapshot"]["pins"]:
        published = date.fromisoformat(pin["published_at"]) if pin.get("published_at") else None
        if (published and published > asof) or (retro and pin["date_quality"] != "release"):
            refusals.append(_refusal("ASOF", f"/snapshot/pins/{pin['pin_id']}", "asof", resource=pin["resource"], D=asof.isoformat()))
    for i, study in enumerate(doc["trial_landscape"]["studies"]):
        if date.fromisoformat(study["first_posted"]) > asof:
            refusals.append(_refusal("ASOF", f"/trial_landscape/studies/{i}", "asof", resource=study["id"], D=asof.isoformat()))

    # 10 consent for variant-level content in the partner-share profile
    if header["profile"] == "partner_share" and not live_level2(inp.share_attestation, asof):
        for pointer, text in _strings(doc):
            if VARIANT_RE.search(text):
                refusals.append(_refusal("CONSENT", pointer, "variant_without_attestation"))
                break

    # 11 hypothesis count
    if len(doc["hypotheses"]) < 3 and "fewer3" not in fixed_ids:
        refusals.append(_refusal("HYPOTHESES", "/hypotheses", "fewer_than_three"))

    order = {name: i for i, name in enumerate(CHECK_ORDER)}
    refusals.sort(key=lambda r: order.get(r.code.rsplit("-", 1)[1], 99))
    return refusals


BLOCK_KEYS = ("endpoints", "registries", "programmes", "patents", "funding", "validation_plan")
BLOCK_KEY_OF = dict(zip(BLOCK_STAGES, BLOCK_KEYS))


def _at(doc: Any, parts: Sequence[str]) -> Any:
    node = doc
    for part in parts[1:] if parts and parts[0] == "" else parts:
        if isinstance(node, dict):
            node = node.get(part)
        elif isinstance(node, list) and part.isdigit() and int(part) < len(node):
            node = node[int(part)]
        else:
            return None
    return node


def check_sources_and_dates(doc: Mapping[str, Any]) -> List[str]:
    """Findings (strings ``pointer: reason``) for the SB12 requirement that every block names its source and date.

    * the block's as-of date and profile equal the dossier's, and every pin it names is in the dossier snapshot;
    * a SUCCEEDED block that holds rows names at least one pin, and each row's ``pin_id`` is one of the block's pins;
    * a regulatory or programme row carries ``read_on``, ``recorded_at``, a non-empty URL list and the table version;
    * an outbound query names its destination and carries a payload digest.
    """
    findings: List[str] = []
    asof = doc["header"]["knowledge_asof"]
    snapshot_pins = {p["pin_id"] for p in doc["snapshot"]["pins"]}
    for key in BLOCK_KEYS:
        block = doc.get(key)
        if block is None:
            continue
        if block["knowledge_asof"] != asof:
            findings.append(f"/{key}/knowledge_asof: differs from the dossier as-of date")
        if block["profile"] != doc["header"]["profile"]:
            findings.append(f"/{key}/profile: differs from the dossier profile")
        for pin in block["pins"]:
            if pin not in snapshot_pins:
                findings.append(f"/{key}/pins: pin {pin} is not in the dossier snapshot")
        rows = _rows_of(block)
        if block["status"] == "SUCCEEDED" and rows and not block["pins"]:
            findings.append(f"/{key}/pins: the block holds rows but names no pin")
        for pointer, row in rows:
            pin_id = row.get("pin_id")
            if pin_id is not None and pin_id not in block["pins"]:
                findings.append(f"/{key}{pointer}/pin_id: not one of the block's pins")
        for i, out in enumerate(block["outbound_queries"]):
            if not out.get("dest") or not out.get("query_sha256"):
                findings.append(f"/{key}/outbound_queries/{i}: no destination or digest")
    for i, row in enumerate(doc["regulatory_map"]["rows"]):
        for name in ("read_on", "recorded_at"):
            if not row.get(name):
                findings.append(f"/regulatory_map/rows/{i}/{name}: missing")
        if not row.get("source_urls") and row.get("status") != "not_mapped":
            findings.append(f"/regulatory_map/rows/{i}/source_urls: missing")
    if not doc["regulatory_map"]["table_version"]:
        findings.append("/regulatory_map/table_version: missing")
    programmes = doc.get("programmes")
    if programmes is not None:
        for i, row in enumerate(programmes.get("programmes", [])):
            for name in ("read_on", "recorded_at", "table_version"):
                if not row.get(name):
                    findings.append(f"/programmes/programmes/{i}/{name}: missing")
            if not row.get("source_urls"):
                findings.append(f"/programmes/programmes/{i}/source_urls: missing")
    return findings


def _rows_of(block: Mapping[str, Any]) -> List[Tuple[str, Mapping[str, Any]]]:
    """Every list of row-like objects of a block (the lists named ``rows``, ``groups``, ``families``, ``models``, ``assays``) with its pointer."""
    out: List[Tuple[str, Mapping[str, Any]]] = []
    for name in ("rows", "groups", "families", "models", "assays", "programmes"):
        for i, row in enumerate(block.get(name) or []):
            if isinstance(row, dict):
                out.append((f"/{name}/{i}", row))
    return out


__all__ = ["Refusal", "CHECK_ORDER", "run_checks", "check_inputs", "check_sources_and_dates", "live_level2", "BLOCK_KEYS", "BLOCK_KEY_OF"]
