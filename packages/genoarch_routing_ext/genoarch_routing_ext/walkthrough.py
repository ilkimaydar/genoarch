"""A worked example that runs every extension once on invented inputs and prints a short, byte-stable text.

    python -m genoarch_routing_ext.walkthrough examples/walkthrough_ext.synthetic.json

The first output line is the SYNTHETIC notice. Every date and time comes from the input file (no clock is read), every data table comes from `tests/fixtures`
(each starts with the same notice) and nothing is sent, fetched or saved. Run it from the package directory; the golden text is
`examples/walkthrough_ext.golden.txt`.
"""

from __future__ import annotations

import copy
import json
import sys
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List

from genoarch_report.model import Reviewer, SignOff, Subject
from genoarch_routing import LookBudget, S08Input, build_dossier
from genoarch_routing.common import RoutingError
from genoarch_schema import sha256_hex

from . import alerts, archive_checklists, cohort_intake, curator, tool_importers, withdrawal
from .attestation_store import AttestationStore, HumanSession
from .clinvar_table import write_clinvar_table
from .deposit_gates import from_s17_signoff
from .match_worksheet import NULL_SIZE, make_synthetic_null, worksheet
from .reclass_monitor import monitor
from .settings import DEFAULT_ASSUMED, UNVERIFIED

NOTICE = "SYNTHETIC, not a real person"
PACKAGE_DIR = Path(__file__).resolve().parents[1]
FIXTURES = PACKAGE_DIR / "tests" / "fixtures"


def _gov_examples() -> Path:
    import genoarch_gov

    return Path(genoarch_gov.__file__).resolve().parents[1] / "examples" / "sf1_cgr"


def level2_governance_record() -> Dict[str, Any]:
    """The public example record of the governance package, with the case sharing level raised to 2 and one live level-2 attestation added, re-sealed.

    The audit hash is recomputed the way the governance package does it (the hash of the record without its own entry hash).
    """
    record = json.loads((_gov_examples() / "cgr_c0_public_case.synthetic.json").read_text(encoding="utf-8"))
    record = copy.deepcopy(record)
    record["platform_uses"]["sharing_level"] = 2
    record["attestations"].append(
        {
            "attestation_id": "att_synth00003",
            "attested_at": "2026-12-01T09:00:00Z",
            "attested_by": "usr_synth00001",
            "consent_basis": "other_documented",
            "ethics_ref": None,
            "expires_at": None,
            "jurisdiction": "US",
            "revoked_at": None,
            "scope": "level2_phenotype_variant",
            "session_kind": "interactive_human",
            "statement_sha256": "2ce81b1080378ce352bb5fffacae2fd7532e1faf46377c8cb773073627151f04",
            "wording_version": 1,
        }
    )
    body = copy.deepcopy(record)
    body["audit"].pop("entry_hash", None)
    record["audit"]["entry_hash"] = sha256_hex(body)
    return record


def _load(name: str) -> Dict[str, Any]:
    data = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    data.pop("_label", None)
    data.pop("synthetic_notice", None)
    return data


def _s17_signoff(signoff_id: str, variant: str) -> SignOff:
    return SignOff(
        signoff_id=signoff_id,
        case_id="case_synth00001",
        subject=Subject(kind="variant", id=variant),
        decision="candidate",
        acmg_class="likely_pathogenic",
        reason_code="evidence_reviewed",
        reviewer=Reviewer(account_id="usr_synth00001", kind="person"),
        actor_type="human_session",
        decided_at="2026-12-01T10:00:00Z",
        evidence_sha256="sha256:" + "a" * 64,
        wording_sha256="sha256:" + "b" * 64,
        status="active",
    )


def _short(value: str) -> str:
    return value.replace("sha256:", "")[:12]


def run(example: Dict[str, Any]) -> str:
    """Run the extensions on the example and return the text."""
    if example.get("synthetic_notice") != NOTICE:
        raise RoutingError("the example file does not carry the SYNTHETIC notice")
    day = date.fromisoformat(example["day"])
    now = datetime.fromisoformat(example["now"])
    at = example["at"]
    out: List[str] = [NOTICE, "Research use only. Drafts and counts for a person to review; nothing is submitted, sent or fetched.", ""]

    # 1. attestation (S08 task 2)
    att = example["attestation"]
    store = AttestationStore()
    investigator = HumanSession("interactive_human", att["account"], att["role"])
    written = store.write(
        investigator,
        scope=att["scope"],
        consent_basis=att["consent_basis"],
        jurisdiction=att["jurisdiction"],
        ethics_ref=att["ethics_ref"],
        attested_at=datetime.fromisoformat(att["attested_at"]),
        expires_at=date.fromisoformat(att["expires_at"]),
        wording_text=att["wording_text"],
    )
    refused = store.write(
        HumanSession("api_key", att["account"], att["role"]),
        scope=att["scope"],
        consent_basis=att["consent_basis"],
        jurisdiction=att["jurisdiction"],
        ethics_ref=att["ethics_ref"],
        attested_at=datetime.fromisoformat(att["attested_at"]),
        expires_at=date.fromisoformat(att["expires_at"]),
        wording_text=att["wording_text"],
    )
    attestation_id = written["attestation_id"]
    out += [
        "[1] S08 task 2, attestation store (" + written["default_assumed"][0]["label"] + " " + ", ".join(written["default_assumed"][0]["decision_ids"]) + ")"
    ]
    out += [
        "  signed-in investigator: accepted="
        + str(written["accepted"]).lower()
        + ", live today="
        + str(store.is_live(attestation_id, scope=att["scope"], on=day)).lower()
    ]
    out += ["  api-key session: accepted=" + str(refused["accepted"]).lower() + ", refusal=" + str(refused["refusal"]), ""]

    # 2. deposit draft (SB7-03 and SB7-04)
    deposit_input = _load(example["deposit"]["input"])
    deposit_input.pop("consent", None)
    deposit_input.pop("signoffs", None)
    signoffs = [from_s17_signoff(_s17_signoff(i["signoff_id"], i["variant"]), i["gene_symbol"]) for i in deposit_input["items"] if i.get("signoff_id")]
    template = _load(example["deposit"]["template"])
    common: Dict[str, Any] = dict(
        on=day, at=at, attestation=store.get(attestation_id), signoffs=signoffs, now=now, gov_projection=example["governance_projection"]
    )
    built = write_clinvar_table(deposit_input, template, gov_record=level2_governance_record(), **common)
    denied = write_clinvar_table(
        deposit_input, template, gov_record=json.loads((_gov_examples() / "cgr_c0_public_case.synthetic.json").read_text(encoding="utf-8")), **common
    )
    result = built["output"]
    out += [
        "[2] SB7-03 and SB7-04, ClinVar table draft behind the gates ("
        + ", ".join(n["decision_ids"][0] for n in result["default_assumed"])
        + " "
        + DEFAULT_ASSUMED
        + ")"
    ]
    out += ["  gates: " + ", ".join(g["gate"] + "=" + ("pass" if g["passed"] else "stop") for g in result["gates"])]
    (file_name,) = built["files"]
    out += [
        "  draft file "
        + file_name
        + " ("
        + str(len(built["files"][file_name].splitlines()))
        + " lines), held back: "
        + ", ".join(h["item"] + " (" + h["reason"] + ")" for h in result["package"]["held_back"])
    ]
    out += ["  connection attempts during the build: " + str(result["egress_attempts"]) + ", submitted: false, template terms: " + result["template"]["terms"]]
    out += [
        "  same input, record without a level-2 attestation: "
        + denied["output"]["status"]
        + " ("
        + denied["output"]["abstention"]["reason"]
        + "), refusal event: "
        + str(denied["refusal_event"] is not None).lower(),
        "",
    ]

    # 3. checklists (SB7-06)
    held = archive_checklists.build_checklists({})
    out += ["[3] SB7-06, archive checklists (no archive terms recorded as read)"]
    out += ["  status=" + held["status"] + ", held=" + ", ".join(h["target"] for h in held["held"]) + ", reason=" + held["held"][0]["reason"], ""]

    # 4. cohort intake (SB7-07)
    spec = _load(example["cohort"]["input"])
    cases = [
        {
            "case_ref": "cr_" + format(i, "06d"),
            "family": c["family"],
            "data_linkage": c["data_linkage"],
            "hits": [{"gene_symbol": q["gene_symbol"], "kind": q["kind"], "de_novo": True, "filters_passed": True} for q in c["qualifying"]],
        }
        for i, c in enumerate(spec["cases"])
    ]
    cohort = cohort_intake.run_intake_and_test(
        spec["cohort_id"], cases, example["cohort"]["kinship_pairs"], expected_per_family=spec["expected_per_family"], params=spec["params"]
    )
    out += [
        "[4] SB7-07, cohort intake for 8e ("
        + cohort["default_assumed"][0]["decision_ids"][0]
        + " "
        + DEFAULT_ASSUMED
        + ": "
        + cohort["default_assumed"][0]["choice"]
        + ")"
    ]
    out += [
        "  families in: "
        + str(cohort["intake"]["families_in"])
        + " of "
        + str(cohort["intake"]["cases_in"])
        + ", related pairs flagged: "
        + ", ".join(p["a"] + "/" + p["b"] + " " + p["class"] for p in cohort["intake"]["related_pairs"])
    ]
    out += ["  genes passing the declared multiplicity step: " + ", ".join(cohort["handoff_8a"]), ""]

    # 5. tool table (SB7-09)
    table = example["tool_table"]
    text = (FIXTURES / table["file"]).read_text(encoding="utf-8")
    imported = tool_importers.import_table(table["tool"], text)
    summary = tool_importers.summarise(imported, table["params"])
    out += ["[5] SB7-09, table from an external tool (columns " + UNVERIFIED + ")"]
    out += ["  rows read: " + str(len(imported["rows"])) + ", rows rejected: " + ", ".join(r["reason"] for r in imported["rejected"])]
    out += [
        "  passing: "
        + ", ".join(summary["handoff_8a"])
        + " ("
        + summary["multiplicity"]["correction"]
        + " over "
        + str(summary["multiplicity"]["tested_genes"])
        + " tested genes)",
        "",
    ]

    # 6. match worksheet (SB7-13)
    spec_g = json.loads(json.dumps(_load(example["match_worksheet"]["input"])))
    raw = json.dumps(spec_g)
    for old, new in example["match_worksheet"]["term_map"].items():
        raw = raw.replace(old, new)
    spec_g = json.loads(raw)
    for match in spec_g["matches"]:
        match.pop("percentile", None)
    onto = _load(example["match_worksheet"]["ontology"])
    null = make_synthetic_null(sorted(onto["ic"]), size=NULL_SIZE)
    sheet = worksheet(
        spec_g["export"], spec_g["matches"], query_hpo=spec_g["export"]["payload"]["hpo_terms"], ic=onto["ic"], ancestors=onto["ancestors"], null_profiles=null
    )
    out += [
        "[6] SB7-13, match worksheet ("
        + sheet["default_assumed"][0]["decision_ids"][0]
        + " "
        + DEFAULT_ASSUMED
        + ": "
        + sheet["default_assumed"][0]["choice"]
        + "; null of "
        + str(sheet["null"]["size"])
        + " synthetic profiles)"
    ]
    for row in sheet["records"]:
        score = row["features"]["hpo_similarity"]["score"]
        out += [
            "  "
            + row["match_id"]
            + " tier "
            + str(row["tier"])
            + ", percentile "
            + str(row["percentile"])
            + ", similarity "
            + str(score)
            + ", missing: "
            + (", ".join(row["missing"]) or "none")
            + (", duplicate of " + row["duplicate_of"] if row["duplicate_of"] else "")
        ]
    out += [""]

    # 7. reclassification monitor (SB7-17)
    spec_m = example["monitor"]
    watched = monitor(
        spec_m["signed"], _load(spec_m["releases"])["releases"], case_id=spec_m["case_id"], observed_on=spec_m["observed_on"], release_watcher_in_slice=True
    )
    findings = watched["output"]["monitor"]["findings"]
    out += [
        "[7] SB7-17, reclassification monitor ("
        + watched["output"]["default_assumed"][0]["decision_ids"][0]
        + " "
        + DEFAULT_ASSUMED
        + ": "
        + watched["output"]["default_assumed"][0]["choice"]
        + ")"
    ]
    out += ["  pins compared: " + ", ".join(str(p) for p in watched["output"]["monitor"]["pins"]) + ", events logged locally: " + str(len(watched["events"]))]
    out += [
        "  "
        + f["variant_ref"]
        + " changes="
        + str(f["changes"])
        + " flip_flop="
        + str(f["flip_flop"]).lower()
        + " differs_from_signoff="
        + str(f["differs_from_signoff"]).lower()
        for f in findings
    ]
    out += [""]

    # 8. look and notice (S08 task 10)
    look = example["look"]
    result_look = alerts.run_look(
        LookBudget(look["alpha_case"], look["horizon_looks"]), case_ref=look["case_ref"], prev=look["prev"], new=look["new"], rule_passed=True
    )
    paused = alerts.run_look(
        LookBudget(look["alpha_case"], look["horizon_looks"]),
        case_ref=look["case_ref"],
        prev=look["prev"],
        new=look["new"],
        rule_passed=True,
        integrity="mismatch",
    )
    notice = result_look["notices"][0]
    out += [
        "[8] S08 task 10, notices and look budget ("
        + result_look["default_assumed"][0]["decision_ids"][0]
        + " "
        + DEFAULT_ASSUMED
        + ": "
        + result_look["default_assumed"][0]["choice"]
        + ")"
    ]
    out += [
        "  alert "
        + str(result_look["alert"]["event"])
        + ": fire="
        + str(result_look["alert"]["fire"]).lower()
        + ", looks left "
        + str(result_look["budget"]["remaining"])
        + ", notice sent="
        + str(notice["sent"]).lower()
        + ", label: "
        + notice["label"]
    ]
    out += ["  replay mismatch: status=" + paused["status"] + ", notice kind " + paused["notices"][0]["kind"], ""]

    # 9. curator worksheet (S08 task 11)
    spec_d = _load(example["dossier"]["input"])
    candidates = S08Input.model_validate(spec_d).model_dump()["candidates"]
    items = [
        {
            "category": "case_level",
            "evidence_edge_id": "prov_event:2001",
            "pin_id": None,
            "note": "Rare variant in the proband that passes the S03 filters (placeholder).",
        },
        {
            "category": "context",
            "evidence_edge_id": "prov_event:2002",
            "pin_id": None,
            "note": "S06 verdict plausible: expressed in an affected tissue (placeholder).",
        },
    ]
    sources = [
        {"resource": "hpo_genes_to_disease", "pin_id": 41, "genes_with_disease": ["OTHERG"]},
        {"resource": "clinvar", "pin_id": 52, "genes_with_disease": []},
        {"resource": "gencc", "pin_id": 60, "genes_with_disease": []},
    ]
    dossier = build_dossier(candidates, {"SYNTHG1": items}, sources, novel_at=date.fromisoformat(example["dossier"]["novel_at"]))
    sheet_c = curator.build_worksheet(dossier)
    rows = sheet_c["worksheet"]["rows"]
    out += ["[9] S08 task 11, curator worksheet (" + sheet_c["default_assumed"][0]["decision_ids"][0] + " " + DEFAULT_ASSUMED + ", " + UNVERIFIED + " SOP)"]
    out += ["  rows: " + str(len(rows)) + " (" + ", ".join(r["group"] for r in rows) + "), all not_started, no points or tier computed", ""]

    # 10. withdrawal (S08 task 14)
    wd = example["withdrawal"]
    done = withdrawal.apply_withdrawal(store, investigator, attestation_id, case_id=wd["case_id"], revoked_at=now, exports=wd["exports"])
    out += ["[10] S08 task 14, withdrawal (" + ", ".join(done["default_assumed"][0]["decision_ids"]) + " " + DEFAULT_ASSUMED + ")", "  guide: " + done["guide"]]
    out += [
        "  attestation live after withdrawal: "
        + str(store.is_live(attestation_id, scope=att["scope"], on=day)).lower()
        + ", consent event: "
        + done["consent_event"]["kind"]
        + " on "
        + done["consent_event"]["on"]
    ]
    out += [
        "  " + e["export_id"] + ": " + e["state"] + " -> withdrawn " + e["withdrawn"] + (", warning: " + e["warning"] if "warning" in e else "")
        for e in done["exports"]
    ]
    return "\n".join(out) + "\n"


def main(argv: List[str]) -> int:
    if len(argv) != 2:
        sys.stderr.write("usage: python -m genoarch_routing_ext.walkthrough <example.json>\n")
        return 2
    example = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    sys.stdout.write(run(example))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
