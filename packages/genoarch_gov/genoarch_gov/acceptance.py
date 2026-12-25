"""Acceptance harness: a port of SF1's `gate_checks.py` onto `genoarch_gov`. SYNTHETIC EXAMPLES ONLY.

Run: `python -m genoarch_gov.acceptance` (from a checkout; it reads the synthetic records in `examples/sf1_cgr/`).

The original runs 126 checks against SF1's JSON Schema and its reference gate. This port keeps every row id, the order, the scenario and the
expected decision, and runs them against `genoarch_schema` (the record model) and `genoarch_gov.check` (this package). What changed, row by row:

* A01 needs the optional `jsonschema` package; without it the row is reported as skipped, not passed. A11 and A12 read IMP01's exported schema.
* A02 to A07, N01 to N30, A10: the record model replaces the JSON Schema as the validator; "rejected as INV-xx" means the model reports that rule.
* A08, A09: the original compares the files with a regeneration by `make_examples.py`, which is not shipped here. The port checks that each file is in the
  canonical form that script writes and that every record hash recomputes; the test suite compares the files with the plan copies byte for byte
  when `GENOARCH_SPEC_DIR` points at them.
* Action names: `persist` is `persistence` and `model_invoke` is `model_call` (the reference names are refused as unknown, row X04).
* F05: the original asks the gate about a record that the schema forbids and expects GOV_CONSENT. `check` refuses such a record at load (GOV_NO_RECORD, rule
  INV-12a in the details, row X03), so row F05 asks the export rule itself, which still holds the consent check as a second line.
* G01: the amended record there also breaks INV-07; the amendment check reports the missing attestation first, as the original does.

Rows after the original 126 (X01 and following) are this package's own and are printed apart, so the original count stays comparable.
A passing run says the written rules behave as written on synthetic records. It says nothing about legal sufficiency, real data or a deployed build.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
import sys
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional, Union

from genoarch_schema.canonical import sha256_hex
from genoarch_schema.export import json_schema
from genoarch_schema.governance import INVARIANTS, GovernanceRecord
from pydantic import ValidationError

from . import duo
from .amendment import check_amendment, widened
from .contracts import INSTITUTION_PROFILE, PUBLIC_PROFILE, Context, Decision, DeploymentProfile
from .gate import _export, check
from .loader import RecordRejected, load_record
from .projection import project

GATE_CLOCK = datetime(2026, 12, 23, 12, 0, 0, tzinfo=timezone.utc)
EXAMPLES_DIR = Path(__file__).resolve().parent.parent / "examples" / "sf1_cgr"
VALID_NAMES: tuple[str, ...] = (
    "cgr_c0_public_case", "cgr_c1_deidentified", "cgr_c2_limited_dataset", "cgr_c3_identifiable_local", "cgr_controlled_access",
    "cgr_c1_institution_hosted",
)
INVALID_FILE = "cgr_invalid_cases"
ORIGINAL_CHECK_COUNT = 126  # the count printed by SF1's gate_checks.py
T0 = "2026-12-01T09:00:00Z"
DUO_RELEASE = "2021-02-23"
_STAGE_CONTEXTS: dict[str, dict[str, Any]] = {
    "egress": {"level": "E0"}, "persistence": {"where": "local"}, "model_call": {"kind": "local_only"}, "purpose": {"purpose": "research"},
    "licence_use": {"licence_class": "A"}, "export": {"sharing_level": 1},
}


# ---- record helpers (ports of make_examples.py's duo, att, mutate and finalize) --------------------------------------------------

def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _duo(perm: str, *mods: str) -> dict[str, Any]:
    return {"id": perm, "version": DUO_RELEASE, "modifiers": [{"id": m} for m in mods]}


def _att(n: int, scope: str = "intake", at: str = T0) -> dict[str, Any]:
    return {
        "attestation_id": "att_synth%05d" % n, "attested_by": "usr_synth00001", "attested_at": at, "scope": scope,
        "consent_basis": "ethics_committee_decision", "jurisdiction": "US", "ethics_ref": "SYNTH-IRB-0001", "expires_at": None, "revoked_at": None,
        "statement_sha256": _sha("synthetic wording v1 " + scope), "wording_version": 1, "session_kind": "interactive_human",
    }


def _hash_of(rec: dict[str, Any]) -> str:
    body = copy.deepcopy(rec)
    body["audit"].pop("entry_hash", None)
    return sha256_hex(body)


def _finalize(rec: dict[str, Any]) -> dict[str, Any]:
    rec["audit"]["entry_hash"] = _hash_of(rec)
    return rec


def _mutate(rec: dict[str, Any], fn: Callable[[dict[str, Any]], Any]) -> dict[str, Any]:
    out = copy.deepcopy(rec)
    fn(out)
    return _finalize(out)


def _failed_rules(rec: Any) -> set[str]:
    """What the record model reports for a record: invariant ids, plus `additionalProperties` and `pattern` for those two kinds of field error."""
    try:
        GovernanceRecord.model_validate(rec)
    except ValidationError as exc:
        found: set[str] = set()
        for item in exc.errors(include_input=False, include_url=False):
            kind = item.get("type")
            if kind == "cgr_invariant":
                found.update(rule for rule in str((item.get("ctx") or {}).get("rules", "")).split(",") if rule)
            elif kind == "extra_forbidden":
                found.add("additionalProperties")
            elif kind == "string_pattern_mismatch":
                found.add("pattern")
            else:
                found.add(str(kind))
        return found
    return set()


def _string_nodes(node: Any, path: str = "#") -> Iterable[tuple[str, dict[str, Any]]]:
    if isinstance(node, dict):
        kind = node.get("type")
        if "string" in (kind if isinstance(kind, list) else [kind]):
            yield path, node
        for key, value in node.items():
            yield from _string_nodes(value, path + "/" + key)
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from _string_nodes(value, "%s/%d" % (path, index))


def _object_nodes(node: Any, path: str = "#") -> Iterable[tuple[str, dict[str, Any]]]:
    if isinstance(node, dict):
        if "properties" in node and node.get("type") == "object":
            yield path, node
        for key, value in node.items():
            yield from _object_nodes(value, path + "/" + key)
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from _object_nodes(value, "%s/%d" % (path, index))


def _is_canonical_file(path: Path) -> bool:
    """True when the file is what `json.dump(sort_keys=True, indent=2)` plus a newline writes for its own content (the form make_examples.py writes)."""
    text = path.read_text(encoding="utf-8")
    return text == json.dumps(json.loads(text), indent=2, sort_keys=True) + "\n"


# ---- report -----------------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Row:
    id: str
    description: str
    ok: bool
    detail: str = ""


@dataclass(frozen=True)
class Report:
    rows: tuple[Row, ...]  # the port of the original rows, in the original order
    extra: tuple[Row, ...]  # this package's own rows
    skipped: tuple[str, ...] = ()  # ids of original rows that could not run (optional package missing)

    @property
    def passed(self) -> int:
        return sum(1 for row in self.rows if row.ok)

    @property
    def failed(self) -> int:
        return len(self.rows) - self.passed

    @property
    def extra_failed(self) -> int:
        return sum(1 for row in self.extra if not row.ok)

    @property
    def ok(self) -> bool:
        return self.failed == 0 and self.extra_failed == 0

    def counts(self) -> dict[str, int]:
        return {"checks": len(self.rows), "passed": self.passed, "failed": self.failed, "skipped": len(self.skipped), "extra_checks": len(self.extra),
                "extra_failed": self.extra_failed}

    def render(self) -> str:
        """The report text, in the original's row format. Deterministic: no date, no interpreter version."""
        lines = ["SF1 gate_checks, port in genoarch_gov  SYNTHETIC EXAMPLES ONLY"]
        schema_note = "A01 skipped (jsonschema not installed)" if "A01" in self.skipped else "A01 run with jsonschema"
        lines.append("gate clock %s, DUO pinned release %s, %s" % (GATE_CLOCK.isoformat(), duo.PINNED_RELEASE, schema_note))
        lines.extend(_format_row(row) for row in self.rows)
        lines.append("-" * 60)
        tail = ", %d skipped" % len(self.skipped) if self.skipped else ""
        lines.append("%d checks, %d passed, %d failed%s" % (len(self.rows), self.passed, self.failed, tail))
        lines.append("")
        lines.append("IMP14 additions (not part of the original rows)")
        lines.extend(_format_row(row) for row in self.extra)
        lines.append("-" * 60)
        lines.append("%d checks, %d passed, %d failed" % (len(self.extra), len(self.extra) - self.extra_failed, self.extra_failed))
        return "\n".join(lines) + "\n"


def _format_row(row: Row) -> str:
    return "%s  %-5s %s%s" % ("PASS" if row.ok else "FAIL", row.id, row.description, ("   <- " + row.detail) if (row.detail and not row.ok) else "")


class _Rows:
    """Collects rows; a repeated id gets a `.2`, `.3` suffix, as in the original."""

    def __init__(self) -> None:
        self.rows: list[Row] = []
        self._seen: dict[str, int] = {}

    def t(self, tid: str, desc: str, ok: Any, detail: str = "") -> None:
        self._seen[tid] = self._seen.get(tid, 0) + 1
        if self._seen[tid] > 1:
            tid = "%s.%d" % (tid, self._seen[tid])
        self.rows.append(Row(tid, desc, bool(ok), detail))


def _view(decision: Decision) -> dict[str, Any]:
    return {"decision": decision.verdict.value, "code": decision.code.value if decision.code else "OK", "conditions": list(decision.conditions)}


def _dec(
    rec: Any, action: str, ctx: Optional[dict[str, Any]] = None, now: Optional[datetime] = None, profile: Optional[DeploymentProfile] = None
) -> dict[str, Any]:
    return _view(check(rec, action, ctx, profile, now=now if now is not None else GATE_CLOCK))


def _load_json(path: Path) -> Any:
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


def run(examples_dir: Union[str, Path, None] = None, *, schema_checks: Optional[bool] = None) -> Report:
    """Run the port. `schema_checks` is None to run A01 when `jsonschema` is installed, True to require it, False to skip it."""
    directory = Path(examples_dir) if examples_dir is not None else EXAMPLES_DIR
    ex = {name: _load_json(directory / (name + ".synthetic.json")) for name in VALID_NAMES}
    c0, c1, c2, c3, ca, ci = ex.values()
    R = _Rows()
    t = R.t
    skipped: list[str] = []

    # A. Schema and examples
    schema = json_schema("GovernanceRecord")
    validator_module: Any = None
    if schema_checks is not False:
        try:
            import jsonschema as validator_module  # noqa: PLC0415 - optional, test-time dependency
        except ImportError:
            if schema_checks:
                raise
    if validator_module is not None:
        try:
            validator_module.Draft202012Validator.check_schema(schema)
            t("A01", "schema is a valid draft 2020-12 schema", True)
        except Exception as exc:  # noqa: BLE001
            t("A01", "schema is a valid draft 2020-12 schema", False, str(exc)[:120])
    else:
        skipped.append("A01")
    for i, (name, rec) in enumerate(ex.items(), start=2):
        loaded, rejection = load_record(rec)
        t("A%02d" % i, "valid example validates: " + name, loaded is not None, rejection.reason if rejection else "")
    files = [directory / (name + ".synthetic.json") for name in VALID_NAMES]
    disk_ok = all(_is_canonical_file(path) and _hash_of(rec) == rec["audit"]["entry_hash"] for path, rec in zip(files, ex.values()))
    t("A08", "example files on disk are canonical and their record hashes recompute (port of: equal the regenerated examples)", disk_ok)

    cases = _load_json(directory / (INVALID_FILE + ".synthetic.json"))
    cases_ok = _is_canonical_file(directory / (INVALID_FILE + ".synthetic.json"))
    cases_ok = cases_ok and all(_hash_of(c["record"]) == c["record"]["audit"]["entry_hash"] for c in cases)
    t("A09", "invalid-case file on disk is canonical and its record hashes recompute (port of: equal the regenerated cases)", cases_ok)
    covered: set[str] = set()
    for i, case in enumerate(cases, start=1):
        failed = _failed_rules(case["record"])
        hit = case["expect"] in failed
        if case["expect"].startswith("INV-"):
            covered.add(case["expect"])
        t("N%02d" % i, "rejected as %s: %s" % (case["expect"], case["name"]), hit, "failed=%s" % sorted(failed) if not hit else "")
    all_inv = set(INVARIANTS)
    t("A10", "every invariant clause in the schema has a negative case (%d of %d)" % (len(covered & all_inv), len(all_inv)), covered >= all_inv,
      "missing=%s" % sorted(all_inv - covered))
    bad = [p for p, n in _string_nodes(schema)
           if not p.startswith("#/allOf") and not ("enum" in n or "const" in n or ("pattern" in n and not re.search(r"[+*]|\{\d+,\}", n["pattern"])))]
    t("A11", "no free text: every string field outside the narrowing invariants is an enum, a const or a bounded pattern", not bad, ",".join(bad[:3]))
    open_objs = [p for p, n in _object_nodes(schema) if n.get("additionalProperties") is not False]
    t("A12", "every object in the schema is closed (additionalProperties false)", not open_objs, ",".join(open_objs[:3]))

    # B. Fail closed
    tampered = copy.deepcopy(c1)
    tampered["egress_ceiling"] = "E3"
    r = _dec(tampered, "egress", {"level": "E1"})
    t("B01", "altered record is denied (hash mismatch)", r["code"] == "GOV_HASH_MISMATCH", r["code"])
    for st in ("draft", "suspended", "revoked", "expired", "closed"):
        r = _dec(_mutate(c1, lambda x, s=st: x.update(status=s)), "egress", {"level": "E1"})
        t("B02", "status %s denies everything" % st, r["code"] == "GOV_NOT_ACTIVE", r["code"])
    r = _dec(None, "egress", {"level": "E0"})
    t("B03", "missing record denies", r["code"] == "GOV_NO_RECORD", r["code"])
    r = _dec(c1, "teleport", {})
    t("B04", "unknown action denies", r["code"] == "GOV_UNKNOWN_ACTION", r["code"])
    late = datetime(2027, 7, 1, tzinfo=timezone.utc)
    r = _dec(c2, "purpose", {"purpose": "research", "disease_ids": ["SYNTH:0001"]}, late)
    t("B05", "ethics window past valid_to denies", r["code"] == "GOV_EXPIRED", r["code"])
    r = _dec(c1, "purpose", {"purpose": "research"}, datetime(2025, 1, 1, tzinfo=timezone.utc))
    t("B06", "ethics window not yet started denies", r["code"] == "GOV_NOT_YET_VALID", r["code"])
    r = _dec(_mutate(ca, lambda x: x["access_register"][0].update(status="revoked")), "egress", {"level": "E0"})
    t("B07", "revoked controlled-access approval denies even local use", r["code"] == "GOV_ACCESS_EXPIRED", r["code"])

    # C. Egress, persistence, models
    r = _dec(c1, "egress", {"level": "E3", "processor": "gnomad"})
    t("C01", "egress above the ceiling denies", r["code"] == "GOV_EGRESS_CEILING", r["code"])
    r = _dec(c1, "egress", {"level": "E2", "processor": "gnomad"})
    t("C02", "E2 to a listed processor allows with obligations",
      r["decision"] == "allow_with_conditions" and "obligation:publication_required" in r["conditions"], str(r["conditions"]))
    r = _dec(c1, "egress", {"level": "E2", "processor": "unlisted_api"})
    t("C03", "E2 to an unlisted processor denies", r["code"] == "GOV_PROCESSOR_NOT_LISTED", r["code"])
    r = _dec(c3, "egress", {"level": "E2", "processor": "gnomad", "user_id": "usr_synth00001"})
    t("C04", "C3 case cannot reach E2", r["code"] == "GOV_EGRESS_CEILING", r["code"])
    r = _dec(c3, "egress", {"level": "E1", "user_id": "usr_synth00001"})
    t("C05", "C3 case may do E1 region or gene fetches", r["decision"] in ("allow", "allow_with_conditions"), r["decision"])
    r = _dec(c1, "persistence", {"where": "server", "ttl_days": 20})
    t("C06", "R1 server persistence within 30 days allows with a purge condition",
      r["decision"] == "allow_with_conditions" and "purge_after_days=30" in r["conditions"], str(r["conditions"]))
    r = _dec(c1, "persistence", {"where": "server", "ttl_days": 45})
    t("C07", "persistence beyond the class limit denies", r["code"] == "GOV_RETENTION", r["code"])
    r = _dec(c1, "persistence", {"where": "server", "ttl_days": 20, "tier_cap_days": 14})
    t("C08", "a tier cap below the record limit wins", r["code"] == "GOV_RETENTION", r["code"])
    r = _dec(c3, "persistence", {"where": "server", "ttl_days": 1})
    t("C09", "R0 forbids any server persistence", r["code"] == "GOV_RETENTION", r["code"])
    r = _dec(c3, "persistence", {"where": "local", "user_id": "usr_synth00001"})
    t("C10", "local sealed bundle is not server persistence", r["decision"] == "allow", r["decision"])
    inst = INSTITUTION_PROFILE
    r = _dec(ci, "model_call", {"kind": "platform_hosted"}, profile=inst)
    t("C11", "institution-hosted case may use the platform worker model when the deployment enables E3",
      r["decision"] == "allow", r["decision"] + " " + r["code"])
    r = _dec(ci, "model_call", {"kind": "platform_hosted"})
    t("C11", "the same call is denied on a deployment with E3 off", r["code"] == "GOV_DEPLOYMENT_OFF", r["code"])
    r = _dec(ci, "model_call", {"kind": "third_party_hosted"}, profile=inst)
    t("C11", "a third-party hosted model is still blocked when only platform_hosted is enabled", r["code"] == "GOV_MODEL_BLOCKED", r["code"])
    r = _dec(ci, "egress", {"level": "E3", "processor": "platform_worker"}, profile=inst)
    t("C11", "E3 to a listed platform worker allows on an institution-hosted case", r["decision"] == "allow", r["decision"] + " " + r["code"])
    r = _dec(c0, "egress", {"level": "E3", "processor": "inference_provider_a"})
    t("C11", "a C0 case permits E3 but the public prototype has it off: intersection wins", r["code"] == "GOV_DEPLOYMENT_OFF", r["code"])
    r = _dec(c0, "model_call", {"kind": "third_party_hosted"}, profile=inst)
    t("C11", "C0 case may use a third-party hosted model where the deployment enables E3", r["decision"] == "allow", r["decision"] + " " + r["code"])
    r = _dec(c1, "model_call", {"kind": "platform_hosted"})
    t("C12", "C1 case cannot send content to a hosted model", r["code"] == "GOV_MODEL_BLOCKED", r["code"])
    r = _dec(c1, "model_call", {"kind": "local_only"})
    t("C13", "model use none blocks even local generative models", r["code"] == "GOV_MODEL_BLOCKED", r["code"])
    ca_local = _mutate(ca, lambda x: x.update(generative_model_use="local_only"))
    r = _dec(ca_local, "model_call", {"kind": "local_only", "processing_region": "US"})
    t("C14", "controlled data with AI use prohibited needs a human even locally", r["code"] == "GOV_AI_USE", r["code"])
    r = _dec(ca_local, "model_call", {"kind": "third_party_hosted"})
    t("C15", "controlled data never reaches hosted generative models", r["code"] == "GOV_MODEL_BLOCKED", r["code"])
    r = _dec(ca, "export", {"sharing_level": 1})
    t("C16", "controlled data are never exported", r["code"] == "GOV_CONTROLLED_ACCESS", r["code"])

    # D. DUO rules
    def duo_case(base_rec: dict[str, Any], perm: str, *mods: str, **fn: Any) -> dict[str, Any]:
        def apply(x: dict[str, Any]) -> None:
            x["use_limits"]["duo"] = [_duo(perm, *mods)]
            for k, v in fn.get("params", {}).items():
                x["use_limits"]["params"][k] = v
            for k, v in fn.get("fields", {}).items():
                x[k] = v
        return _mutate(base_rec, apply)

    purpose = {"purpose": "research"}
    r = _dec(duo_case(c1, "DUO:0000011"), "purpose", purpose)
    t("D01", "POA alone is not a research permission", r["code"] == "GOV_DUO_NO_PERMISSION", r["code"])
    r = _dec(duo_case(c1, "DUO:0000043"), "purpose", purpose)
    t("D02", "CC alone is not a research permission", r["code"] == "GOV_DUO_NO_PERMISSION", r["code"])
    r = _dec(c2, "purpose", purpose)
    t("D03", "DS with no disease id supplied needs a human", r["code"] == "GOV_DUO_DISEASE", r["code"])
    r = _dec(c2, "purpose", dict(purpose, disease_ids=["SYNTH:0001"]))
    t("D04", "DS with a matching disease id allows", r["decision"] == "allow", r["decision"] + " " + r["code"])
    r = _dec(c2, "purpose", dict(purpose, disease_ids=["SYNTH:0002"]))
    t("D05", "DS with a different disease id needs a human", r["code"] == "GOV_DUO_DISEASE", r["code"])
    c2m = _mutate(c2, lambda x: x["platform_uses"].update(method_development=True, operator_protocol_ref="SYNTH-OPPROTO-0001"))
    r = _dec(c2m, "purpose", {"purpose": "method_development", "disease_ids": ["SYNTH:0001"]})
    t("D06", "NMDS blocks method development", r["code"] == "GOV_DUO_NO_METHODS", r["code"])
    r = _dec(c1, "purpose", {"purpose": "method_development"})
    t("D07", "a purpose not enabled on the case denies", r["code"] == "GOV_USE_NOT_PERMITTED", r["code"])
    c1a = _mutate(c1, lambda x: x["platform_uses"].update(ancestry_stratification=True))
    r = _dec(c1a, "purpose", {"purpose": "ancestry_stratification"})
    t("D08", "HMB alone leaves ancestry stratification to a human", r["code"] == "GOV_DUO_AMBIGUOUS", r["code"])
    c1b = duo_case(c1a, "DUO:0000042", "DUO:00000044")
    r = _dec(c1b, "purpose", {"purpose": "ancestry_stratification"})
    t("D09", "NPOA denies ancestry stratification", r["code"] == "GOV_DUO_NO_ANCESTRY", r["code"])
    c1c = duo_case(c1a, "DUO:0000042")
    r = _dec(c1c, "purpose", {"purpose": "ancestry_stratification"})
    t("D10", "GRU permits ancestry stratification", r["decision"] == "allow", r["decision"] + " " + r["code"])
    r = _dec(c0, "purpose", {"purpose": "ancestry_stratification"})
    t("D11", "C0 case with no stated limits permits an enabled purpose", r["decision"] == "allow", r["decision"] + " " + r["code"])
    comm = _mutate(c1, lambda x: (x["operator"].update(operator_profile="commercial", charged=True), x["licence"].update(licence_mode="open_only")))
    r = _dec(comm, "purpose", purpose)
    t("D12", "NPUNCU denies a commercial or charging operator", r["code"] == "GOV_DUO_NONCOMMERCIAL", r["code"])
    unk = _mutate(c1, lambda x: x["licence"].update(use_sector="unknown"))
    r = _dec(unk, "purpose", purpose)
    t("D13", "NPUNCU with unknown use sector needs a human", r["code"] == "GOV_DUO_SECTOR", r["code"])
    r = _dec(duo_case(c1, "DUO:0000006", "DUO:0000021"), "purpose", purpose)
    t("D14", "IRB modifier with an exemption basis needs a human", r["code"] == "GOV_DUO_IRB", r["code"])
    r = _dec(c3, "purpose", dict(purpose, user_id="usr_synth00001"))
    t("D15", "IRB and user restriction satisfied allows", r["decision"] == "allow", r["decision"] + " " + r["code"])
    r = _dec(c3, "purpose", dict(purpose, user_id="usr_other0002"))
    t("D16", "user not on the approved list denies", r["code"] == "GOV_DUO_PARTY", r["code"])
    r = _dec(c3, "purpose", purpose)
    t("D17", "user restriction with no user supplied needs a human", r["code"] == "GOV_DUO_PARTY", r["code"])
    ts_old = duo_case(c1, "DUO:0000006", "DUO:0000025", params={"valid_to": "2026-12-01"})
    r = _dec(ts_old, "purpose", purpose)
    t("D18", "time limit on use that has passed denies", r["code"] == "GOV_EXPIRED", r["code"])
    ts_none = duo_case(c1, "DUO:0000006", "DUO:0000025")
    r = _dec(ts_none, "purpose", purpose)
    t("D19", "time limit with no end date recorded needs a human", r["code"] == "GOV_DUO_TIME_LIMIT", r["code"])
    r = _dec(ca, "purpose", dict(purpose, processing_region="US"))
    t("D20", "geographic restriction satisfied allows", r["decision"] == "allow", r["decision"] + " " + r["code"])
    r = _dec(ca, "purpose", dict(purpose, processing_region="DE"))
    t("D21", "processing outside the approved region denies", r["code"] == "GOV_DUO_REGION", r["code"])
    r = _dec(ca, "purpose", purpose)
    t("D22", "region restriction with no region supplied needs a human", r["code"] == "GOV_DUO_REGION", r["code"])
    r = _dec(duo_case(c1, "DUO:0000006", "DUO:0000099"), "purpose", purpose)
    t("D23", "unknown DUO term needs a human, never allow", r["code"] == "GOV_DUO_UNMAPPED", r["code"])
    r = _dec(duo_case(c1, "DUO:0000006", "DUO:0000016", fields={"contains": dict(c1["contains"], genotype_data=False)}), "purpose", purpose)
    t("D24", "genetic studies only with no genotype data denies", r["code"] == "GOV_DUO_GENETIC_ONLY", r["code"])
    r = _dec(duo_case(c1, "DUO:0000006", "DUO:0000012"), "purpose", purpose)
    t("D25", "research-type restriction needs a human", r["code"] == "GOV_DUO_RESEARCH_TYPE", r["code"])
    r = _dec(duo_case(c1, "DUO:0000006", "DUO:0000024", params={"moratorium_until": "2027-03-01"}), "purpose", purpose)
    t("D26", "publication moratorium comes back as a condition", "obligation:publication_moratorium_until=2027-03-01" in r["conditions"], str(r["conditions"]))

    # E. Licence and operator profile (V01 F03)
    open_rec = _mutate(c1, lambda x: x["licence"].update(licence_mode="open_only"))
    for cls, want in (("A", "allow"), ("B", "allow_with_conditions"), ("C", "deny"), ("D", "deny")):
        r = _dec(open_rec, "licence_use", {"licence_class": cls})
        t("E01", "class %s under open_only gives %s" % (cls, want), r["decision"] == want, r["decision"] + " " + r["code"])
    r = _dec(_mutate(c1, lambda x: x["licence"].update(class_c_evidence="included_by_researcher")), "licence_use", {"licence_class": "C"})
    t("E02", "class C opted in carries a share-alike taint", r["conditions"] == ["licence_taint:share_alike"], str(r["conditions"]))
    r = _dec(c1, "licence_use", {"licence_class": "D", "human_accepted_terms": False})
    t("E03", "class D under academic_nc without recorded acceptance needs a human", r["code"] == "GOV_LICENCE_ACCEPTANCE", r["code"])
    r = _dec(c1, "licence_use", {"licence_class": "D", "human_accepted_terms": True})
    t("E04", "class D with recorded acceptance is request-scoped and never persisted",
      r["conditions"] == ["request_scoped_only", "never_persist"], str(r["conditions"]))
    r = _dec(comm, "licence_use", {"licence_class": "A", "noncommercial_only": True})
    t("E05", "non-commercial-only resource denied for a charging operator", r["code"] == "GOV_LICENCE_NONCOMMERCIAL", r["code"])
    r = _dec(c1, "licence_use", {"licence_class": "A", "noncommercial_only": True})
    t("E06", "non-commercial-only resource allowed for a non-commercial uncharged operator", r["decision"] == "allow", r["decision"] + " " + r["code"])

    # F. Export, class changes, amendments
    r = _dec(c0, "export", {"sharing_level": 1})
    t("F01", "level 1 export with a live attestation allows", r["decision"] == "allow", r["decision"] + " " + r["code"])
    r = _dec(c0, "export", {"sharing_level": 2})
    t("F02", "export above the case sharing level denies", r["code"] == "GOV_SHARING_LEVEL", r["code"])
    rev = _mutate(c0, lambda x: x["attestations"][1].update(revoked_at="2026-12-10T00:00:00Z"))
    r = _dec(rev, "export", {"sharing_level": 1})
    t("F03", "revoked attestation blocks export", r["code"] == "GOV_ATTESTATION_REQUIRED", r["code"])
    exp = _mutate(c0, lambda x: x["attestations"][1].update(expires_at="2026-12-15T00:00:00Z"))
    r = _dec(exp, "export", {"sharing_level": 1})
    t("F04", "expired attestation blocks export", r["code"] == "GOV_ATTESTATION_REQUIRED", r["code"])
    shared = _mutate(c1, lambda x: (x["platform_uses"].update(sharing_level=1), x["attestations"].append(_att(2, scope="level1_terms"))))
    t("F05", "the export rule re-checks the consent element even where the schema forbids the record (rule level; check() refuses the record at load, X03)",
      _consent_rule_answer(shared) == "GOV_CONSENT", _consent_rule_answer(shared))
    r = _dec(c1, "class_change", {"to_class": "C3"})
    t("F06", "a stage may raise the data class", r["decision"] == "allow_with_conditions" and "new_record_version" in r["conditions"], str(r["conditions"]))
    r = _dec(c3, "class_change", {"to_class": "C1", "user_id": "usr_synth00001"})
    t("F07", "lowering the data class without attestation denies", r["code"] == "GOV_CLASS_DOWNGRADE", r["code"])
    r = _dec(c3, "class_change", {"to_class": "C1", "fresh_attestation": True})
    t("F08", "lowering the data class with a fresh attestation needs a new version", "new_record_version" in r["conditions"], str(r["conditions"]))

    def amend(fn: Callable[[dict[str, Any]], Any], fresh: bool = False, when: str = "2026-12-20T09:00:00Z") -> dict[str, Any]:
        new = _mutate(c1, fn)
        new["record_version"] = 2
        new["audit"]["prev_hash"] = c1["audit"]["entry_hash"]
        if fresh:
            new["attestations"].append(_att(9, scope="amendment_widen", at=when))
        return _finalize(new)

    def amendment(old: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
        return _view(check_amendment(old, new, now=GATE_CLOCK))

    wide = amend(lambda x: x.update(egress_ceiling="E3"))
    r = amendment(c1, wide)
    t("G01", "widening egress without a fresh attestation denies", r["code"] == "GOV_ATTESTATION_REQUIRED", r["code"])
    ret = {"class": "R2", "purge_after_days": 200, "determination_ref": "SYNTH-RETDET-0001"}
    wide2 = amend(lambda x: x.update(retention=ret), fresh=True)
    r = amendment(c1, wide2)
    t("G02", "widening retention with a fresh human attestation allows",
      r["decision"] == "allow_with_conditions" and "widened:retention" in r["conditions"], r["decision"] + " " + r["code"])
    wide3 = amend(lambda x: x.update(retention=ret), fresh=True, when="2026-11-01T09:00:00Z")
    r = amendment(c1, wide3)
    t("G03", "an attestation older than the record it amends does not count", r["code"] == "GOV_ATTESTATION_REQUIRED", r["code"])
    narrow = amend(lambda x: x.update(egress_ceiling="E1", processors_allowed=[]))
    r = amendment(c1, narrow)
    t("G04", "narrowing takes effect without attestation",
      r["decision"] == "allow_with_conditions" and "narrowing_takes_effect_immediately" in r["conditions"], r["decision"])
    longer = amend(lambda x: x["retention"].update(purge_after_days=40))
    t("G05", "longer retention is a widening", "retention" in widened(c1, longer), str(widened(c1, longer)))
    ok_sch = not _failed_rules(wide2)
    t("G06", "the amended version is itself schema-valid and chained to its predecessor", ok_sch and wide2["audit"]["prev_hash"] == c1["audit"]["entry_hash"])
    t("G07", "every record version hash recomputes", all(_hash_of(x) == x["audit"]["entry_hash"] for x in (c0, c1, c2, c3, ca, wide2)))

    # H. What stages see
    p, p_error = _projection_of(c3)
    t("H01", "stage projection omits legal basis, attestations and register detail",
      not p_error and not ({"legal_basis", "attestations", "access_register", "use_limits"} & set(p)), p_error or str(sorted(p)))
    t("H02", "stage projection carries the governance hash", not p_error and p["governance_hash"] == c3["audit"]["entry_hash"], p_error)

    extra = _extra_rows(ex, cases, shared)
    return Report(tuple(R.rows), tuple(extra), tuple(skipped))


def _projection_of(rec: dict[str, Any]) -> tuple[dict[str, Any], str]:
    """The stage view of a record as a dict and an empty string, or an empty dict and the reason the record was refused."""
    try:
        return project(rec).as_dict(), ""
    except RecordRejected as exc:
        return {}, str(exc.code.value)


def _consent_rule_answer(shared_record: dict[str, Any]) -> str:
    """Ask the export rule itself about the record that the schema forbids (sharing level 1 where the consent element says no).

    The record model refuses that record, so the object is built from a consent-yes twin and given back the original legal basis with `model_copy`,
    which does not validate. This is the only place in the package that builds a record the model would refuse, and it only reads the rule's answer.
    """
    try:
        twin = copy.deepcopy(shared_record)
        twin["legal_basis"]["consent_elements"]["data_sharing"] = "yes"
        base = GovernanceRecord.model_validate(_finalize(twin))
        basis = type(base.legal_basis).model_validate(shared_record["legal_basis"])
        forbidden = base.model_copy(update={"legal_basis": basis})
        decision = _export(forbidden, Context.from_any({"sharing_level": 1}), GATE_CLOCK, PUBLIC_PROFILE, False)
        return decision.code.value if decision.code else "OK"
    except Exception as exc:  # noqa: BLE001
        return "error:" + type(exc).__name__


def _extra_rows(ex: dict[str, dict[str, Any]], cases: list[dict[str, Any]], shared: dict[str, Any]) -> list[Row]:
    R = _Rows()
    t = R.t
    c1 = ex["cgr_c1_deidentified"]
    loaded = [(name, load_record(rec)) for name, rec in ex.items()]
    t("X01", "all six valid records load and their stored hash matches",
      all(rec is not None for _, (rec, _r) in loaded), ",".join(n for n, (rec, _r) in loaded if rec is None))
    refused: list[str] = []
    for index, case in enumerate(cases, start=1):
        for action, ctx in _STAGE_CONTEXTS.items():
            decision = check(case["record"], action, ctx, None, now=GATE_CLOCK)
            if not (decision.denied and decision.code is not None and decision.code.value == "GOV_NO_RECORD"):
                refused.append("N%02d/%s" % (index, action))
    t("X02", "each of the %d invalid cases is refused at load and denied for each of the six stage actions (%d calls)" % (len(cases), len(cases) * 6),
      not refused, ",".join(refused[:4]))
    decision = check(shared, "export", {"sharing_level": 1}, None, now=GATE_CLOCK)
    t("X03", "check() refuses the record that breaks the consent rule at load, with INV-12a in the details",
      decision.denied and decision.code is not None and decision.code.value == "GOV_NO_RECORD" and "INV-12a" in decision.details, str(decision.as_dict()))
    names = [check(c1, name, {}, None, now=GATE_CLOCK).code for name in ("persist", "model_invoke")]
    t("X04", "the reference action names persist and model_invoke are refused as unknown",
      all(c is not None and c.value == "GOV_UNKNOWN_ACTION" for c in names), str(names))
    view_data, view_error = _projection_of(c1)
    t("X05", "the stage projection exposes only its twelve declared fields", not view_error and len(view_data) == 12, view_error or str(sorted(view_data)))
    t("X06", "the DUO table is the pinned one: release %s, %d terms" % (duo.PINNED_RELEASE, len(duo.TERMS)),
      duo.PINNED_RELEASE == "2021-02-23" and len(duo.TERMS) == 23)
    return R.rows


def main(argv: Optional[list[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    directory: Optional[str] = None
    if args[:1] == ["--examples"] and len(args) == 2:
        directory = args[1]
    elif args:
        print("usage: python -m genoarch_gov.acceptance [--examples DIR]", file=sys.stderr)
        return 2
    report = run(directory)
    sys.stdout.write(report.render())
    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())
