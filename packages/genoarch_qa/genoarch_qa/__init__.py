"""genoarch_qa: the release-1 slice of SL10's quality gate (criterion registry, verdict engine, golden comparison, leakage record, wording checks).

Research use only. The decision rules are in `rules`; typed contracts in `models`; the registry data in `data/criteria.json`.
"""
from ._version import __version__
from .abstain import AbstentionMap, AbstentionMapError, load_map, normalise_abstention
from .attribution import Attribution, attribute_change
from .engine import Measurement, MeasurementError, assemble_rows, build_verdict, evaluate, gate_refusals
from .golden import apply_update, compare_case, compare_manifest, golden_diff, golden_measurement
from .leakage import leakage_gate, leakage_measurement
from .models import GateRow, GateVerdict, GateVerdictFile, GoldenCase, GoldenManifest, LeakageRecord, LeakageRecordFile
from .notes import NumbersRegister, render_numbers_moved
from .registry import RegistryFile, criteria_for, load_registry, registry_sync
from .rules import decide
from .wording import check_headline_pair, lint_release_notes

__all__ = [
    "AbstentionMap", "AbstentionMapError", "Attribution", "GateRow", "GateVerdict", "GateVerdictFile", "GoldenCase", "GoldenManifest", "LeakageRecord",
    "LeakageRecordFile", "Measurement", "MeasurementError", "NumbersRegister", "RegistryFile", "__version__", "apply_update", "assemble_rows",
    "attribute_change", "build_verdict", "check_headline_pair", "compare_case", "compare_manifest", "criteria_for", "decide", "evaluate", "gate_refusals",
    "golden_diff", "golden_measurement", "leakage_gate", "leakage_measurement", "lint_release_notes", "load_map", "load_registry", "normalise_abstention",
    "registry_sync", "render_numbers_moved",
]
