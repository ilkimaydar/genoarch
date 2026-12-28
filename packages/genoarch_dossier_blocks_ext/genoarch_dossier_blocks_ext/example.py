"""The worked example: every part of this package run once on synthetic inputs, written as byte-stable files (``examples/golden``).

The files are drafts for a person to read. Nothing is sent anywhere, no live service is called (replay transports only) and no step of the example
needs a person's record that does not exist: the human halves of the tasks (a second author's corpus, a methodologist's comparison, a partner's reading,
a reviewer's comparison with official pages, terms readings, an ethics review) are named in the output as not done.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

from genoarch_translation.builders import build_s15c, build_s15d
from genoarch_translation.inputs import CtgovSnapshot, PatentResponse, ProgrammeCriteria, RegistrySources, RegulatoryTable
from genoarch_translation.keys import group_key

from . import at15b, cards, classify, directory, programmes_ext
from .acceptance import ExampleData, render_checks, run_all
from .base import SYNTHETIC_NOTICE, Ext, fixed_clock
from .defaults import DECISIONS, DEFAULT_SETTINGS, DefaultSettings, label
from .grants_client import fetch_grants
from .grants_client import replay_transport_for as grants_transport
from .lint_gate import measure_corpus
from .outcomes_client import outcome_block
from .outcomes_client import replay_transport_for as outcomes_transport
from .patents_ext import SourceNotEnabled, build_patents
from .resources_ext import read_resource_records
from .terms import TermsLedger

GOLDEN_FILES = (
    "acceptance_checks.txt",
    "ext_report.synthetic.json",
    "worksheet_15b_methodologist.synthetic.tsv",
    "worksheet_15c_partner.synthetic.tsv",
    "worksheet_15d_reader_study.synthetic.tsv",
    "worksheet_15d_reviewer.synthetic.tsv",
)


class ExampleInput(Ext):
    """The part of the example that is not one of the sibling package's input documents."""

    lexicon: classify.Lexicon
    person_labels: List[Dict[str, str]]
    gold: List[classify.GoldItem]
    aggregate_counts: Dict[str, int]
    aggregate_explanations: Dict[str, str]
    linkout_bad: Dict[str, Any]
    terms_records: List[Dict[str, Any]]
    resource_records: List[Dict[str, Any]]


def _dump(model: Any) -> Any:
    return model.model_dump(mode="json")


def build_files(data: ExampleData, example: ExampleInput, corpus: Dict[str, Any]) -> Dict[str, str]:
    """All golden files as ``{file name: text}``. The same inputs always give the same bytes."""
    case = data.block_case()
    clock, sleep = fixed_clock(data.case["run_at"]), (lambda seconds: None)
    snapshot = CtgovSnapshot.model_validate(data.snapshot)
    sources, table = RegistrySources.model_validate(data.sources), RegulatoryTable.model_validate(data.table)
    criteria = ProgrammeCriteria.model_validate(data.criteria)
    head = [SYNTHETIC_NOTICE]

    # 15b: the replay client, the classification modes and the AT-15B reconciliation and sample
    run, block = outcome_block(case, [s.id for s in snapshot.studies], outcomes_transport(data.snapshot["studies"]), clock=clock, sleep=sleep)
    person = classify.PersonLabelFile(
        labels=[classify.PersonLabel(group_key=group_key(item["measure_text"]), best=item["best"]) for item in example.person_labels]
    )  # type: ignore[arg-type]
    owner_rule = DefaultSettings(d8_classification="rule_after_gold", d8_min_agreement=0.75)
    modes = {}
    for name, settings, kwargs in (
        ("default", DEFAULT_SETTINGS, {}),
        ("person_labels", DefaultSettings(d8_classification="person_labels"), {"labels": person}),
        (
            "rule_gold_not_second_author",
            owner_rule,
            {"lexicon": example.lexicon, "gold": classify.evaluate_gold(example.lexicon, example.gold, second_author=False, settings=owner_rule)},
        ),
        (
            "rule_gold_second_author",
            owner_rule,
            {"lexicon": example.lexicon, "gold": classify.evaluate_gold(example.lexicon, example.gold, second_author=True, settings=owner_rule)},
        ),
    ):
        modes[name] = _dump(classify.apply_classification(block, settings, **kwargs)[1])  # type: ignore[arg-type]
    reconciliation = at15b.reconcile(block, example.aggregate_counts, example.aggregate_explanations)
    sample = at15b.transcription_sample(block)

    # 15c and the directory decisions
    directory_block = build_s15c(case, snapshot, sources)
    default_dir = directory.directory_report(directory_block)
    ctgov_dir = directory.directory_report(directory_block, DefaultSettings(d3_registry_partner="ctgov_observational_only"))
    # 15d and the criteria work
    gaps = programmes_ext.criteria_gaps(table, criteria)
    block_d = build_s15d(case, table, criteria)
    d7 = {profile: _dump(programmes_ext.apply_d7(block_d, profile)[1]) for profile in ("internal", "partner_share")}
    # 15e, 15f, 15g
    patent = PatentResponse.model_validate(data.patent)
    ledger = TermsLedger.model_validate({"records": example.terms_records})
    no_terms = build_patents(case, None, TermsLedger(records=[]))[1]
    with_terms = build_patents(case, patent, ledger)
    try:
        build_patents(case, patent, TermsLedger(records=[]))
        refused = False
    except SourceNotEnabled:
        refused = True
    records = data.grants["records"]
    grants_run, grants_block = fetch_grants(case, grants_transport({case.disease.label: records, "rare disease": records[:2]}), clock=clock, sleep=sleep)  # type: ignore[union-attr]
    readout = read_resource_records({"records": example.resource_records})
    shared = read_resource_records({"records": example.resource_records}, DefaultSettings(d9_probes="included_share_alike"))
    all_cards = cards.all_cards()
    long_cards = [c for c in all_cards if c.reading_grade is not None]
    checks = run_all(data)

    report: Dict[str, Any] = {
        "synthetic_notice": SYNTHETIC_NOTICE,
        "scope": "Research use only. Every output is a draft for a person to read; nothing is sent.",
        "case": {"case_id": case.case_id, "knowledge_asof": case.knowledge_asof.isoformat(), "run_at": data.case["run_at"]},
        "defaults": [_dump(label(decision)) for decision in sorted(DECISIONS)],
        "lint_gate": _dump(measure_corpus(corpus)),
        "cards": {
            "n_cards": len(all_cards),
            "findings": cards.card_findings(all_cards),
            "n_with_reading_grade": len(long_cards),
            "above_reference_bound": sorted(c.code for c in long_cards if c.within_reference_bound is False),
            "reference_bound": cards.REFERENCE_GRADE_BOUND,
        },
        "outcomes_run": run.summary(),
        "outcomes_block": {"n_rows": len(block.rows), "n_groups": len(block.groups), "n_trials_without_outcomes": block.n_trials_without_outcomes.value},
        "classification": modes,
        "at15b": {"reconciliation": _dump(reconciliation), "sample_size": len(sample)},
        "directory": {
            "default": _dump(default_dir[1]),
            "ctgov_only": _dump(ctgov_dir[1]),
            "linkout_findings_bad_file": directory.check_linkout(example.linkout_bad, case.run_date),
            "linkout_findings_example_file": directory.check_linkout(data.sources["curated"], case.run_date),
        },
        "programmes": {
            "criteria_gaps": gaps,
            "criteria_file_findings": programmes_ext.check_criteria_file(criteria, table),
            "d7": d7,
            "reader_study_items": programmes_ext.reader_study_items(),
        },
        "patents": {
            "no_terms_record": _dump(no_terms),
            "with_terms_record": _dump(with_terms[1]),
            "response_without_record_refused": refused,
            "n_families": len(with_terms[0].families) if with_terms[0] else 0,
        },
        "grants": {"run": _dump(grants_run), "n_rows": len(grants_block.rows)},
        "resources": {"default": _dump(readout), "probes_included_as_owner_setting": _dump(shared)},
        "acceptance": {"n_pass": sum(1 for c in checks if c.ok), "n_fail": sum(1 for c in checks if not c.ok)},
    }
    return {
        "acceptance_checks.txt": SYNTHETIC_NOTICE + "\n" + render_checks(checks),
        "ext_report.synthetic.json": json.dumps(report, indent=1, sort_keys=True, ensure_ascii=True) + "\n",
        "worksheet_15b_methodologist.synthetic.tsv": at15b.worksheet_tsv(sample, head),
        "worksheet_15c_partner.synthetic.tsv": directory.partner_worksheet_tsv(directory_block, head),
        "worksheet_15d_reader_study.synthetic.tsv": programmes_ext.reader_study_tsv(head),
        "worksheet_15d_reviewer.synthetic.tsv": programmes_ext.reviewer_worksheet_tsv(table, gaps, head),
    }


def default_paths() -> Dict[str, Path]:
    """Where the example inputs sit inside a source checkout (``examples`` next to the package folder)."""
    root = Path(__file__).resolve().parent.parent / "examples"
    return {"data": root / "data", "input": root / "ext_example_input.synthetic.json", "golden": root / "golden"}


def load_inputs(data_dir: Path, input_file: Path) -> "tuple[ExampleData, ExampleInput, Dict[str, Any]]":
    """Read the example documents from disk."""
    data = ExampleData.from_directory(data_dir)
    document = json.loads(input_file.read_text(encoding="utf-8"))
    if document.get("synthetic_notice") != SYNTHETIC_NOTICE:
        raise ValueError("the example input must carry the synthetic notice")
    example = ExampleInput.model_validate({k: v for k, v in document.items() if k not in ("synthetic_notice", "_label")})
    corpus = json.loads((data_dir / "lint_corpus_ext.synthetic.json").read_text(encoding="utf-8"))
    return data, example, corpus


def write_files(files: Dict[str, str], out_dir: Path) -> List[str]:
    """Write the files (UTF-8, ``\\n`` line ends) and return their names."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, text in files.items():
        with open(out_dir / name, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    return sorted(files)
