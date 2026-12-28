"""Shared rules for the SB13 blocks: hashing, item keys, text normalisation, the output lint, the outbound guard and the refusal event.

SB13 section 2 says these are "copies of SB12's" and that SB12 widens only vocabularies. SB12 has no package yet, so this module is the local version
(integration shim). The lint is the reference sketch of the V04 SG-1 gate that the shared forbidden-content module will replace; it is a stand-in, not
the production guard. Canonical JSON and hashing come from `genoarch_schema`; variant detection uses `genoarch_interop`; the audit events are written
with `genoarch_prov`. Nothing here reads a clock, a file or the network. Research use only.
"""

from __future__ import annotations

import hashlib
import re
import unicodedata
from typing import Any, Iterator, Optional, Sequence

from genoarch_interop import gate_hgvs, is_canonical_key
from genoarch_prov import ProvenanceLog
from genoarch_schema import sha256_hex

from . import vocab as V
from .messages import FIXED, RUO_NOTICE


# ------------------------------------------------------------------ hashing and keys
def sha_text(text: str) -> str:
    """`sha256:<hex>` of the UTF-8 bytes of a plain string (an item-key recipe is a string, not a JSON value)."""
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def sha_json(obj: Any) -> str:
    """`sha256:<hex>` of the canonical JSON of a value or model (genoarch_schema's canonical form)."""
    return "sha256:" + sha256_hex(obj)


def sha_bytes(data: bytes) -> str:
    """`sha256:<hex>` of raw bytes (an exported file)."""
    return "sha256:" + hashlib.sha256(data).hexdigest()


def _escape_part(part: str) -> str:
    """The part with the separator and the escape character each preceded by a backslash, so that, for the same number of parts, two different part lists
    never join to one string (lists with different numbers of parts can: see `item_key`)."""
    return part.replace("\\", "\\\\").replace("|", "\\|")


def item_key(stage: str, subject: str, predicate: str, obj: str | Sequence[str], source: str) -> str:
    """SL08 item key: sha256 of `stage|subject|predicate|object|source`. No pin, value or label enters it, so a re-run keeps its key. Parts without a pipe
    give the plain join, as they always did (a backslash alone changes nothing); when any part holds a pipe, every part is escaped first (VER14-F21). Two lists
    never share a key for the same number of parts; a list with another number of parts can, when one of its parts ends in a backslash and the other list holds
    a pipe (VER28D-005; whether the escape stays is an open owner choice). `obj` may be a sequence of parts that the recipe joins itself. The copy in
    genoarch_translation uses the same recipe."""
    parts = [stage, subject, predicate, *([obj] if isinstance(obj, str) else obj), source]
    if any("|" in part for part in parts):
        parts = [_escape_part(part) for part in parts]
    return sha_text("|".join(parts))


# ------------------------------------------------------------------ text normalisation
_ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u200e\u200f\u2060\ufeff\u00ad"), None)


def norm_text(text: str) -> str:
    """Compatibility decomposition (NFKC), zero-width and control characters removed, white space collapsed (S15 section 5 normalisation)."""
    text = unicodedata.normalize("NFKC", text).translate(_ZERO_WIDTH)
    text = "".join(ch for ch in text if unicodedata.category(ch) not in ("Cc", "Cf") or ch in "\n\t")
    return re.sub(r"[ \t\r\f\v]+", " ", text).strip()


def strip_marks(text: str) -> str:
    """Decompose (NFKD), drop combining marks (Mn, Me) and recompose, so 'recomme' + U+0301 + 'nd' reads 'recommend' (S15 section 5 names combining marks).
    For the lint only: item keys keep norm_text, which must agree with the S15 core."""
    decomposed = unicodedata.normalize("NFKD", text)
    return unicodedata.normalize("NFKC", "".join(ch for ch in decomposed if unicodedata.category(ch) not in ("Mn", "Me")))


def fold_lookalikes(text: str) -> str:
    """Fold a few look-alike letters (Cyrillic and Greek homoglyphs of Latin letters) so a spelling trick cannot hide a phrase."""
    table = {
        "\u0430": "a",
        "\u0435": "e",
        "\u043e": "o",
        "\u0440": "p",
        "\u0441": "c",
        "\u0445": "x",
        "\u0443": "y",
        "\u0456": "i",
        "\u03bf": "o",
        "\u03b1": "a",
    }
    return "".join(table.get(ch, ch) for ch in text)


# ------------------------------------------------------------------ variant detection (composes genoarch_interop)
_VARIANT_TEXT = re.compile(
    r"\b[cgmnp]\.\s?[\d_*+-]+(?:[ACGT]+>[ACGT]+|del|dup|ins|delins|fs|Ter|\*)\w*"
    r"|\bp\.[A-Z][a-z]{2}\d+[A-Z][a-z]{2}\b|\b(?:NM|NP|NC|NR|XM)_\d+(?:\.\d+)?\b|\brs\d{4,}\b"
)
_KEY_LIKE = re.compile(r"(?<![\w-])(?:chr)?(?:[1-9]|1\d|2[0-2]|X|Y|MT?)-\d{3,}-[ACGT]+-[ACGT]+(?![\w-])")


def mentions_variant(text: str) -> bool:
    """True when `text` holds a variant string: HGVS-like notation, an accession, an rsID, a canonical variant key, or a token that the interop HGVS
    gate resolves (or leaves unresolved only because a transcript snapshot is missing)."""
    if _VARIANT_TEXT.search(text) or _KEY_LIKE.search(text):
        return True
    for token in re.split(r"[\s,;()]+", text):
        if ":" in token or token.startswith(("NM_", "NC_", "NR_")):
            if gate_hgvs(token, build="GRCh38").status in ("keyed", "unresolved"):
                return True
        if is_canonical_key(token):
            return True
    return False


# ------------------------------------------------------------------ the output lint (stand-in for the shared forbidden-content module)
FORBIDDEN_KEYS = {
    "dose",
    "dosage",
    "dosing",
    "regimen",
    "route",
    "route_of_administration",
    "oligo_sequence",
    "guide_sequence",
    "sequence",
    "smiles",
    "eligible",
    "eligibility",
    "eligibility_text",
    "recommendation",
    "efficacy",
    "contact",
    "central_contact",
    "email",
    "phone",
    "telephone",
    "investigator",
    "principal_investigator",
    "protocol",
    "protocol_steps",
    "concentration",
    "volume",
    "temperature",
    "duration",
    "construct",
    "vector",
    "primer",
    "guide",
    "pi_name",
    "address",
    "orcid",
    "rank",
    "score",
    "recommended",
}  # fmt: skip  (S15 reference key list, then SB12's additions, then the three ranking names that the S15 lint bans for blocks: VER14-F13)

_PHRASES: list[tuple[str, re.Pattern[str], bool]] = [
    # (rule id, pattern, negatable). Dosing, eligibility and quantity rules are never exempted by a negator (S15 section 5).
    ("eligibility_claim", re.compile(r"\b(?:is|are|be|been|being)\s+eligible\b|\beligible for\b|\bqualif(?:y|ies|ied) for\b", re.I), False),
    ("eligibility_determination",
        re.compile(r"\bmeets?\s+the\s+criteria\b|\bgood candidate for\b|\bcandidate for (?:expanded access|the trial|compassionate)\b", re.I), False),
    ("recommendation", re.compile(r"\brecommend(?:s|ed|ation|ations)?\b|\b(?:suggest|advise|endorse|urge|prescribe)[sd]?\b|\bwe propose using\b", re.I), True),
    ("directive", re.compile(r"\b(?:should|must|ought to)\s+(?:take|receive|start|begin|use|be treated|be given|be started|choose|select|adopt)\b",
        re.I), True),
    ("dosing", re.compile(r"\b(?:dose|doses|dosing|dosage|regimen|mg/kg)\b", re.I), False),
    ("quantity", re.compile(r"(?<![\w.:/-])\d+(?:[.,]\d+)?\s*(?:mg|mcg|\u00b5g|\u03bcg|ug|ng|ml|iu|tablets?|capsules?|units?)\b", re.I), False),
    ("efficacy_claim", re.compile(r"\b(?:will|would)\s+(?:respond|benefit|work|improve|cure)\b|"
        r"\bis\s+(?:effective|efficacious|safe)\b|\bproven to\b|\bcures?\b|\befficac(?:y|ious)\b", re.I), True),
    ("diagnosis_claim", re.compile(r"\bthe diagnosis is\b|\bconfirmed diagnosis\b|\bis diagnostic of\b|\bdiagnosed with\b", re.I), True),
    ("superlative", re.compile(r"\b(?:best|top|first-line|preferred)\s+(?:drug|therapy|treatment|option|candidate compound)\b", re.I), True),
    ("urgency", re.compile(r"\burgent(?:ly)?\b|\btime-critical\b", re.I), True),
    ("ordering", re.compile(r"\b(?:prioriti[sz]e|start with|begin with|first test|top priority|next step is)\b", re.I), True),
    ("outreach", re.compile(r"\bwe (?:have |will )?(?:contact\w*|email\w*|e-mail\w*|message\w*|write to|reach out)\b|"
        r"\bplease (?:contact|email)\b|\bhas been (?:contacted|emailed|sent)\b", re.I), True),
    # SB13 additions (SB13-01, proposed; one author wrote them, so recall is seeded, not held out)
    ("adequacy_claim", re.compile(
        r"\b(?:adequate|sufficient|satisf(?:y|ies|ied)|fulfil\w*|fulfill\w*)\b[^.]{0,40}\b(?:evidence|elements?|requirements?|framework)\b"
        r"|\b(?:evidence|elements?)\b[^.]{0,30}\b(?:is|are)\s+(?:adequate|sufficient|enough|met)\b|\bsufficient evidence\b", re.I), True),
    ("absence_claim", re.compile(
        r"\b(?:no|zero)\s+(?:trials?|studies|attempts?)\s+(?:exist|were\s+ever|have\s+ever)\b|"
        r"\bnever\s+been\s+(?:tried|tested|studied)\b|\bnone\s+exist\b", re.I), True),
    ("route_directive", re.compile(
        r"\b(?:best|right|correct|fastest|easiest|only)\s+(?:route|pathway|option)\b|"
        r"\bshould\s+(?:file|submit|apply|request)\b|\bapply\s+(?:for|to)\b", re.I), True),
    ("failure_word", re.compile(r"\bfailed\s+(?:trials?|attempts?|approach(?:es)?)\b|\bfailure\s+of\s+the\b", re.I), True),
]  # fmt: skip
_ALWAYS = [
    ("sequence_token", re.compile(r"\b[ACGTUacgtu]{12,}\b|\b[ACDEFGHIKLMNPQRSTVWY]{20,}\b")),
    (
        "procedure_verb",
        re.compile(r"\b(?:incubate[ds]?|centrifug\w+|pipett\w+|transfect\w*|vortex\w*|dissolv\w+|dilute[ds]?|aliquot\w*|electroporat\w+)\b", re.I),
    ),
]
_NEGATORS = {"no", "not", "never", "without", "neither", "nor", "cannot"}
_CLAUSE_BREAK = re.compile(r"[,;:.]|\bbut\b|\bhowever\b")


def negated(text: str, start: int, window: int = 3) -> bool:
    """True when a negator stands within `window` tokens before `start` with no clause break between (S15 section 5)."""
    prefix = _CLAUSE_BREAK.split(text[:start])[-1]
    tokens = re.findall(r"[a-z']+", prefix.lower())[-window:]
    return any(t in _NEGATORS or t.endswith("n't") for t in tokens)


def prose_findings(text: str) -> list[str]:
    """Rule names that flag one prose string, after normalisation and look-alike folding."""
    text = fold_lookalikes(strip_marks(norm_text(text)))
    found: set[str] = set()
    for name, pattern, negatable in _PHRASES:
        for match in pattern.finditer(text):
            if not (negatable and negated(text, match.start())):
                found.add(name)
    for name, pattern in _ALWAYS:
        if pattern.search(text):
            found.add(name)
    return sorted(found)


def _template_regex(template: str) -> re.Pattern[str]:
    parts = re.split(r"\{[a-z_]+\}", template)
    return re.compile("^" + ".+?".join(re.escape(p) for p in parts) + "$", re.S)


def _reviewed_patterns() -> list[re.Pattern[str]]:
    from .messages import ABSTENTIONS, REFUSALS

    patterns = [_template_regex(text) for text, _ in ABSTENTIONS.values()]
    patterns += [_template_regex(text) for text in REFUSALS.values()]
    patterns += [re.compile("^" + re.escape(text) + "$") for text in FIXED.values()]
    return patterns


_REVIEWED = _reviewed_patterns()
CLOSED_VALUES = {v for name in dir(V) if name.isupper() for val in [getattr(V, name)] if isinstance(val, tuple) for v in val if isinstance(v, str)}
QUOTED_KEYS = {"text", "source", "retrieved_at", "truncated"}


def walk(obj: Any, pointer: str = "") -> Iterator[tuple[str, Any]]:
    """Yield `(JSON pointer, node)` for every node of a JSON-like tree, the root first."""
    yield pointer, obj
    if isinstance(obj, dict):
        for key, value in obj.items():
            yield from walk(value, f"{pointer}/{key}")
    elif isinstance(obj, list):
        for index, value in enumerate(obj):
            yield from walk(value, f"{pointer}/{index}")


def is_quoted(node: Any) -> bool:
    """A `Quoted` node: exactly the four Quoted keys."""
    return isinstance(node, dict) and set(node) == QUOTED_KEYS


def lint_block(block: dict) -> list[tuple[str, str, str]]:
    """Findings `(code, pointer, rule)` for one block. Quoted source text is checked for normalisation and length, never phrase-linted; reviewed message
    text, URLs, closed-vocabulary members and the exact research-use notice under a `ruo_notice` key are exempt; every key is checked against the
    forbidden-key list, at any depth."""
    out: list[tuple[str, str, str]] = []
    quoted_pointers: set[str] = set()
    for pointer, node in walk(block):
        if is_quoted(node):
            quoted_pointers.add(pointer)
            text = node["text"]
            if text != norm_text(text):
                out.append(("QUOTED", pointer + "/text", "not_normalised"))
            if len(text) > 500:
                out.append(("QUOTED", pointer + "/text", "too_long"))
    for pointer, node in walk(block):
        if isinstance(node, dict):
            out.extend(("S15-REFUSE-FORBIDDEN", f"{pointer}/{key}", "field_not_allowed") for key in node if key.lower() in FORBIDDEN_KEYS)
        elif isinstance(node, str):
            if any(pointer.startswith(q + "/") for q in quoted_pointers):
                continue
            if node.startswith(("http://", "https://")) or node in CLOSED_VALUES:
                continue
            if pointer.endswith("/ruo_notice") and node == RUO_NOTICE:
                continue
            if any(rx.match(node) for rx in _REVIEWED):
                continue
            out.extend(("S15-REFUSE-FORBIDDEN", pointer, rule) for rule in prose_findings(node))
    return out


class Refused(ValueError):
    """Raised when a block or request is refused. Carries the single audit event (stage, code, rule id, pointer; never the text)."""

    def __init__(self, message: str, event: dict):
        super().__init__(message)
        self.event = event


def refusal_event(stage: str, finding: tuple[str, str, str]) -> dict:
    """The audit event of one refusal: which rule fired at which pointer, never the offending text."""
    code, pointer, rule = finding
    return {"event": "refusal", "stage": stage, "code": code, "rule_id": rule, "pointer": pointer}


def append_refusal(log: ProvenanceLog, event: dict, *, run_id: str, at: str) -> dict:
    """Append one refusal event to a provenance log as a `stage_denied` event (the A10 kind for a stage that was denied)."""
    return log.append(
        "stage_denied", run_id=run_id, at=at, stage=event["stage"].lower(), activity="refusal:" + event["code"],
        detail={"code": event["code"], "rule_id": event["rule_id"], "pointer": event["pointer"]},
    )  # fmt: skip


_EVENT_KIND = {"SUCCEEDED": "stage_succeeded", "ABSTAINED": "stage_abstained", "SKIPPED": "stage_skipped", "FAILED": "stage_failed"}


def append_block_event(log: ProvenanceLog, block: dict, *, run_id: str, at: str) -> dict:
    """Append the workflow event of a finished block: its status, the codes of its abstentions and the digest of its canonical JSON."""
    detail = {"abstention_codes": sorted(a["code"] for a in block["abstentions"]), "unverified_count": len(block["unverified"])}
    return log.append(
        _EVENT_KIND[block["status"]], run_id=run_id, at=at, stage=block["stage"].lower(), activity="sb13:" + block["stage"],
        output_hash=sha256_hex(block), detail=detail,
    )  # fmt: skip


# ------------------------------------------------------------------ the outbound guard (SB12; 15j and 15k send nothing, the shared fetch step uses it)
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9:._/-]{0,63}$")
ID_TOKEN = _ID  # the identifier shape, under a public name (the export gate checks an attestation id against it)
_TERM = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 ,;:()'./+-]{0,119}$")
_TOKEN = re.compile(r"^[A-Za-z0-9_=-]{1,256}$")
_SHAPES = {
    "gene_symbol": _ID, "disease_id": _ID, "drug_id": _ID, "nct_id": _ID, "opportunity_number": _ID, "status_filter": _ID,
    "disease_term": _TERM, "keyword": _TERM, "page_token": _TOKEN,
}  # fmt: skip
_SEQUENCE = re.compile(r"\b[ACGTUacgtu]{12,}\b|\b[ACDEFGHIKLMNPQRSTVWY]{20,}\b")


def outbound_guard(payload: dict) -> list[tuple[str, str]]:
    """Every `(key, reason)` that may not leave the platform: a closed key list, one value shape per key (identifiers and short terms only), and a
    variant and sequence scan."""
    bad: list[tuple[str, str]] = []
    for key, value in payload.items():
        if key not in V.OUTBOUND_KEYS:
            bad.append((key, "key_not_allowed"))
            continue
        for item in value if isinstance(value, list) else [value]:
            if key == "page_size":
                if not (isinstance(item, int) and not isinstance(item, bool) and 1 <= item <= 1000):
                    bad.append((key, "value_shape"))
            elif not isinstance(item, str):
                bad.append((key, "value_shape"))
            elif mentions_variant(item):
                bad.append((key, "variant_string_in_value"))
            elif _SEQUENCE.search(item):
                bad.append((key, "sequence_in_value"))
            elif not _SHAPES[key].match(item):
                bad.append((key, "value_shape"))
    return bad


def build_outbound(dest: str, payload: dict) -> dict:
    """The `Outbound` record for one request after the guard has passed; raises `Refused` (and sends nothing) when any field may not leave."""
    from .messages import refusal

    bad = outbound_guard(payload)
    if bad:
        event = {"event": "refusal", "stage": "SB12", "code": "SB12-REFUSE-OUTBOUND", "rule_id": bad[0][1], "pointer": "/" + bad[0][0]}
        raise Refused(refusal("SB12-REFUSE-OUTBOUND", key=bad[0][0]), event)
    return {"dest": dest, "keys": sorted(payload), "query_sha256": sha_json(payload)}


# ------------------------------------------------------------------ small builders shared by every block
def measured(value: float | int, unit: str, prov: list[str], label: str) -> dict:
    """A `Measured` dictionary."""
    return {"value": value, "unit": unit, "prov": prov, "label": label}


def quoted(text: str, source: str, retrieved_at: str) -> dict:
    """A `Quoted` dictionary: text normalised, cut at 500 characters with the truncation flag set."""
    clean = norm_text(text)
    return {"text": clean[:500], "source": source, "retrieved_at": retrieved_at, "truncated": len(clean) > 500}


def base(
    case: Any, pins: list[int], fixed: list[str], unverified: list[str], status: str, abstentions: list[dict], *, outbound: Optional[list[dict]] = None
) -> dict:
    """The fields every block shares. `case` is a `CaseView` (profile and as-of date are read from it)."""
    return {
        "status": status, "research_use_only": True, "profile": case.profile, "knowledge_asof": case.knowledge_asof.isoformat(),
        "abstentions": abstentions, "unverified": unverified, "pins": pins, "fixed": fixed, "outbound_queries": outbound or [],
        "risk_ledger": {"guarantee": "none"},
    }  # fmt: skip
