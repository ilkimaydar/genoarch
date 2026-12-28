"""The worked example: one SYNTHETIC input document run through every part of this package, offline. Research use only; research triage output.

`run_worked_example(doc)` is a pure function of the document and the settings. The retrieval step reads SYNTHETIC replay fixtures built from the document's
accession, so the run sends nothing. The output ends with a scope-guard scan of the whole output and the list of DEFAULT_ASSUMED decisions it used.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from datetime import date, datetime, timezone
from typing import Any

from genoarch_connectors.transports import ReplayTransport
from genoarch_structure.evidence import LigandContact
from genoarch_target import CaseBundle, assess_bundle

from . import labels, retrieval, synthetic
from .admission import admit_user_structure
from .asof_mode import knowledge_asof
from .defaults import DEFAULT_SETTINGS, Settings
from .licence_wiring import apply_panel_gate, conflicts, load_register, tag_sources, taint_scan
from .ligand_sites import ExclusionList, site_preview
from .scopeguard import scan_tree
from .table_review import differential_check, review_report, shipped_table
from .ui_json import assert_ui_clean, build_ui

NOTICE = "SYNTHETIC, not a real person"


class ExampleInputError(ValueError):
    """The input document is not a SYNTHETIC worked-example document."""


def _labels_section(doc: Mapping[str, Any]) -> dict[str, Any]:
    records = labels.parse_records(doc["labels"])
    folds = labels.family_disjoint_folds(records, int(doc.get("n_folds", 3)))
    split = labels.family_time_split(records, str(doc["label_cutoff"]))
    train, test = split["train"], split["test"]
    return {
        "records": len(records),
        "licence_readings": labels.licence_readings(records),
        "fold_sizes": [len(f) for f in folds["folds"]],
        "fold_of_family": folds["fold_of_family"],
        "folds_digest": labels.folds_digest(folds),
        "time_split": {
            "cutoff": split["cutoff"],
            "train": len(split["train"]),
            "test": len(split["test"]),
            "dropped_for_family_overlap": len(split["dropped_for_family_overlap"]),
            "quarantined_no_family": len(split["quarantined_no_family"]),
        },
        "at2_eligible": labels.at2_eligible_classes(test),
        "majority_baseline": labels.majority_baseline(train, test),
        "label_conflicts": labels.label_conflicts(records),
    }


def _s09_section(doc: Mapping[str, Any], settings: Settings) -> list[dict[str, Any]]:
    bundle = CaseBundle.model_validate(doc["s09_bundle"])
    out = []
    for assessment in assess_bundle(bundle):
        gated = apply_panel_gate(assessment.output, settings)
        ui = build_ui(gated, settings)
        assert_ui_clean(ui)
        out.append({"case_id": gated["case_id"], "decision": gated["decision"], "taint_findings": taint_scan(gated), "ui": ui})
    return out


def _retrieval_section(doc: Mapping[str, Any], settings: Settings) -> dict[str, Any]:
    spec = doc["retrieval"]
    clock_value = datetime.fromisoformat(spec["clock"].replace("Z", "+00:00")).astimezone(timezone.utc)
    transport = ReplayTransport(synthetic.fixture_set(spec["accession"]))
    client = retrieval.RetrievalClient(transport, lambda: clock_value, settings=settings)
    result = client.get_evidence(spec["accession"], date.fromisoformat(spec["asof"]), pdb_snapshot=date.fromisoformat(spec["pdb_snapshot"]))
    if result.evidence is None:
        raise ExampleInputError("the retrieval step stopped")
    contacts = [LigandContact(**c) for c in spec["ligand_contacts"]]
    evidence = result.evidence.model_copy(update={"ligand_contacts": contacts})
    listing = ExclusionList(**spec["exclusion_list"])
    asof = date.fromisoformat(spec["asof"])
    return {
        "status": result.status,
        "flags": list(result.flags),
        "asof_exact": result.asof_exact,
        "dropped_after_asof": result.dropped_after_asof,
        "entries": [
            {"entry_id": c.entry_id, "released": c.initial_release_date.isoformat(), "revised": c.revision_date.isoformat() if c.revision_date else None}
            for c in evidence.pdb_candidates
        ],
        "model_records": list(result.afdb_models),
        "structure_counts": retrieval.structure_counts(evidence, result.afdb_models),
        "requests_served": len(transport.served),
        "uniprot_context": list(result.uniprot_context),
        "sites_default": site_preview(evidence, asof, settings),
        "sites_reviewed_list": site_preview(
            evidence,
            asof,
            settings,
            listing=listing.model_copy(
                update={"review_state": "reviewed", "reviewer_role": "owner_or_delegate_exclusion_list_review", "reviewed_on": date(2026, 12, 25)}
            ),
        ),
        "sites_provisional": site_preview(evidence, asof, settings.changed(ligand_exclusion="provisional_flagged"), listing=listing),
    }


def run_worked_example(doc: Mapping[str, Any], settings: Settings = DEFAULT_SETTINGS) -> dict[str, Any]:
    if doc.get("synthetic_notice") != NOTICE:
        raise ExampleInputError("the document must carry the exact synthetic_notice")
    register = load_register()
    tags = tag_sources(register, settings)
    review = review_report(shipped_table(), settings)
    cases, mismatches = differential_check()
    output: dict[str, Any] = {
        "synthetic_notice": NOTICE,
        "purpose": "research triage output: no diagnosis, no treatment advice, no dose",
        "b2_table_review": {"report": review, "oracle_cases": cases, "oracle_mismatches": len(mismatches)},
        "b7_licence_wiring": {"sources": len(tags), "conflicts": conflicts(tags), "panel": settings.share_alike_panel},
        "b8_labels": _labels_section(doc),
        "b11_asof": knowledge_asof(
            doc["asof"]["as_of"], doc["asof"]["sources"], evidence_date_filter_only=bool(doc["asof"].get("evidence_date_filter_only", False)), settings=settings
        ),
        "b13_ui_json": _s09_section(doc, settings),
        "s10_retrieval": _retrieval_section(doc, settings),
        "s10_admission": {
            "default": admit_user_structure(doc["admission"]["origin"], settings).as_json(),
            "alternative": admit_user_structure(doc["admission"]["origin"], settings.changed(user_prediction_upload="accept_class_d_tainted")).as_json(),
        },
        "assumptions": settings.assumptions(
            [
                d
                for d in (
                    "table_state",
                    "share_alike_panel",
                    "pharos",
                    "licence_authority",
                    "wording_review",
                    "third_party_echo",
                    "afdb_terms",
                    "user_prediction_upload",
                    "ligand_exclusion",
                )
            ]
        ),
    }
    output["scope_scan"] = scan_tree(output)
    return output


def dumps(obj: Any) -> str:
    """Byte-stable text: sorted keys, two-space indent, trailing newline."""
    return json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
