"""The docs-side stage registry (B8), its sync with the DAG registry, and the generated Markdown pages (B8, B12, B15 script)."""

from __future__ import annotations

import copy
import json

import pytest
from genoarch_dag.worked_example import build_registry
from genoarch_training import (
    DocsRegistry,
    IncompleteCardError,
    StageEntry,
    check_complete,
    load_catalogue,
    load_gate,
    load_registry,
    render_gate_table,
    render_limitations,
    render_manual_script,
    render_method_card,
    render_method_cards,
    render_understanding_results,
    sync_with_dag,
)
from genoarch_training.docs import EMPTY_FIELD, RUO_LINE
from genoarch_training.registry import CARD_FIELDS, REGISTRY_RULES, limitation_problems, planned_only, stage_mapping

from ._helpers import EXAMPLES

# The stage names of A10 section 2.2 (table "The eleven stages of the v1 platform") plus `report_assemble`, as read for this package on 2026-12-25.
A10_STAGE_NAMES = [
    "phenotype_rank",
    "variant_consequence",
    "variant_frequency",
    "clinical_assertion",
    "expression_evidence",
    "mechanism_context",
    "target_assessment",
    "structure_resolve",
    "structure_predict",
    "pocket_and_ligand",
    "repurposing_hypotheses",
    "report_assemble",
]


def filled(name: str = "toy_stage", **changes) -> StageEntry:
    base = dict(
        name=name,
        step="1",
        tier="t1_cpu",
        resources=["res_a"],
        version="1.0.0",
        inputs=["in_a"],
        outputs=["out_a"],
        failure_classes=["abstained: invented"],
        validation_evidence=["invented evidence"],
        licences=[{"resource": "res_a", "licence": "SYNTHETIC licence"}],
        version_history=["1.0.0: invented"],
        limitations=["invented limit"],
        ai_use_disclosure="Written by an AI agent from invented data.",
        synthetic=True,
    )
    base.update(changes)
    return StageEntry.model_validate(base)


def registry_of(*entries: StageEntry) -> DocsRegistry:
    return DocsRegistry(label="SYNTHETIC, not a real person. Test registry.", source="tests", stages=list(entries))


def test_the_shipped_mirror_lists_the_twelve_stage_names_of_the_a10_table_and_is_honestly_incomplete():
    reg = load_registry()
    assert reg.label.startswith("MIRROR of the stage list in A10 section 2.2")
    assert reg.names() == A10_STAGE_NAMES and len(set(reg.names())) == 12
    problems = check_complete(reg)
    assert problems and {p.rule for p in problems} == {"RG-01"}
    assert all(not s.synthetic for s in reg.stages) and stage_mapping(reg)["report_assemble"].no_external_resources is True
    assert not any(p.path.endswith("/licences") for p in problems if "/report_assemble/" in p.path)  # no external resources: no licence rows required
    with pytest.raises(IncompleteCardError) as info:
        render_method_cards(reg)
    assert info.value.problems and "required card field" in str(info.value)


def test_the_worked_example_registry_is_complete_and_renders_every_card():
    reg = load_registry(EXAMPLES / "registry.synthetic.json")
    assert check_complete(reg) == [] and reg.label.startswith("SYNTHETIC")
    pages = render_method_cards(reg)
    assert list(pages) == sorted(pages) and "index.md" in pages and len(pages) == len(reg.stages) + 1
    assert pages == render_method_cards(reg)  # same registry, same bytes
    assert render_method_card(reg.get("toy_rank")) == (EXAMPLES / "method_card_toy_rank.golden.md").read_text(encoding="utf-8")


def test_a_card_has_every_required_section_and_the_research_use_line():
    text = render_method_card(filled())
    for heading in (
        "## Inputs",
        "## Outputs",
        "## Resources touched",
        "## Failure classes",
        "## Validation evidence",
        "## Licences",
        "## Version history",
        "## Limitations",
        "## AI-use disclosure",
    ):
        assert heading in text
    assert RUO_LINE in text and "SYNTHETIC example stage" in text and EMPTY_FIELD not in text


@pytest.mark.parametrize("name", CARD_FIELDS)
def test_each_missing_required_field_is_found_and_fails_the_strict_build(name):
    empty = "" if name == "ai_use_disclosure" else []
    entry = filled(**{name: empty})
    assert entry.missing_fields() == [name]
    reg = registry_of(entry)
    assert [(p.rule, p.path) for p in check_complete(reg)] == [("RG-01", f"/stages/toy_stage/{name}")]
    with pytest.raises(IncompleteCardError):
        render_method_cards(reg)
    drafts = render_method_cards(reg, strict=False)
    assert EMPTY_FIELD in drafts["method_card_toy_stage.md"] and "UNVERIFIED" in drafts["method_card_toy_stage.md"]


def test_a_field_that_only_says_unverified_counts_as_empty():
    assert filled(inputs=["UNVERIFIED"]).missing_fields() == ["inputs"] and filled(ai_use_disclosure="unverified: not read").missing_fields() == [
        "ai_use_disclosure"
    ]
    assert filled(inputs=["UNVERIFIED", "a real input"]).missing_fields() == []


def test_licences_are_not_required_only_for_a_stage_that_declares_no_external_resources_and_lists_none():
    assert filled(resources=[], licences=[], no_external_resources=True).missing_fields() == []
    assert filled(resources=[], licences=[], no_external_resources=False).missing_fields() == ["licences"]
    assert filled(resources=["res_a"], licences=[], no_external_resources=True).missing_fields() == ["licences"]


def test_duplicate_stage_names_are_found():
    reg = registry_of(filled("same"), filled("same"))
    assert [p.rule for p in check_complete(reg)] == ["RG-06"]


def test_markdown_escapes_everything_that_comes_from_data():
    script = "<script>alert(1)</script>"
    entry = filled(step="1 | 2", inputs=[script, "a_b *c* [d](e)"], limitations=["`code` & <b>bold</b>"], ai_use_disclosure="x\ny # z")
    text = render_method_card(entry)
    assert "<script>" not in text and "\\<script\\>" in text and "<b>" not in text and "[d](e)" not in text and "\\[d\\]" in text
    assert "\n" not in entry.step and "x y \\# z" in text  # a newline in a field cannot start a new Markdown block
    pages = render_method_cards(registry_of(filled(name="name_one", step="<i>step</i>")))
    assert "<i>" not in pages["index.md"]


def test_sync_with_the_dag_registry_finds_missing_cards_and_lagging_versions():
    dag = build_registry()
    specs = {s.name: s for s in dag}
    cards = [
        filled(
            n,
            version=s.version,
            inputs=list(s.requires) or ["none"],
            outputs=list(s.produces) or ["none"],
            resources=list(s.resources),
            licences=[{"resource": r, "licence": "SYNTHETIC licence"} for r in s.resources],
        )
        for n, s in specs.items()
    ]
    # a stage with no requires in code (toy_live_fetch) reads the case itself: its card says "none" and nothing is compared for that field
    assert sync_with_dag(registry_of(*cards), dag) == []
    cards_ok = cards
    wrong_inputs = [c.model_copy(update={"inputs": ["something_else"]}) if c.name == "toy_gpu_predict" else c for c in cards]
    assert [(p.rule, p.path) for p in sync_with_dag(registry_of(*wrong_inputs), dag)] == [("RG-04", "/stages/toy_gpu_predict/inputs")]
    lagging = [c.model_copy(update={"version": "0.9.0"}) if c.name == "toy_gpu_predict" else c for c in cards_ok]
    assert [(p.rule, p.path) for p in sync_with_dag(registry_of(*lagging), dag)] == [("RG-03", "/stages/toy_gpu_predict/version")]
    fewer = registry_of(*[c for c in cards_ok if c.name != "toy_gpu_predict"])
    assert [(p.rule, p.path) for p in sync_with_dag(fewer, dag)] == [("RG-02", "/stages/toy_gpu_predict")]
    renamed = [c.model_copy(update={"resources": ["other"]}) if c.name == "toy_gpu_predict" else c for c in cards_ok]
    assert [(p.rule, p.path) for p in sync_with_dag(registry_of(*renamed), dag)] == [("RG-04", "/stages/toy_gpu_predict/resources")]


def test_a_card_for_a_planned_stage_is_reported_and_fails_only_when_required():
    dag = build_registry()
    specs = {s.name: s for s in dag}
    reg = registry_of(*[filled(n, version=s.version, inputs=[], outputs=[], resources=[], licences=[]) for n, s in specs.items()], filled("planned_only_stage"))
    assert planned_only(reg, dag) == ["planned_only_stage"]
    assert sync_with_dag(reg, dag) == []
    assert [(p.rule, p.path) for p in sync_with_dag(reg, dag, require_all_cards_in_code=True)] == [("RG-05", "/stages/planned_only_stage")]


def test_every_registry_rule_is_exercised_by_these_tests():
    exercised = {"RG-01", "RG-02", "RG-03", "RG-04", "RG-05", "RG-06"}
    assert exercised == set(REGISTRY_RULES)


def test_the_limitations_page_lists_each_stage_and_says_where_nothing_is_listed():
    reg = registry_of(filled("with_limit"), filled("no_limit", limitations=[]))
    text = render_limitations(reg)
    assert "## `with_limit`" in text and "invented limit" in text and "## `no_limit`" in text and EMPTY_FIELD in text
    assert [p.path for p in limitation_problems(reg)] == ["/stages/no_limit/limitations"]


def test_the_understanding_results_page_comes_from_the_same_catalogue_as_the_product():
    cat = load_catalogue()
    text = render_understanding_results(cat)
    assert RUO_LINE in text and "Declined to answer" in text and text == render_understanding_results(cat)
    for card in cat.cards:
        assert card["plain"]["headline"].replace("_", "\\_") in text or card["plain"]["headline"] in text
    assert (
        "{term}" in text and "{N}" in text
    )  # the page documents the cards, so a placeholder is shown as written; the product fills it from the stage's fields


def test_the_mirror_names_match_the_a10_table_when_the_spec_dir_is_given(spec_root):
    a10 = spec_root.parent / "A10_platform_architecture.md"
    if not a10.is_file():
        pytest.skip("A10_platform_architecture.md is not next to the stage specs")
    text = a10.read_text(encoding="utf-8")
    assert all(name in text for name in A10_STAGE_NAMES)


def test_the_manual_script_has_the_six_tasks_of_the_gate_file_and_the_gate_table_has_fifteen_rows():
    gate = load_gate()
    script = render_manual_script(gate)
    assert len(gate["manual_tasks"]) == 6 and script.count("\n1. ") == 6 and "keyboard" in script and RUO_LINE in script
    table = render_gate_table(gate)
    assert len(table.splitlines()) == 2 + 15 and "`DG01`" in table and "`blocker`" in table and "`report_only`" in table


def test_pages_are_deterministic_and_do_not_depend_on_dictionary_order():
    reg = load_registry(EXAMPLES / "registry.synthetic.json")
    raw = json.loads((EXAMPLES / "registry.synthetic.json").read_text(encoding="utf-8"))
    shuffled = copy.deepcopy(raw)
    shuffled["stages"] = [dict(reversed(list(s.items()))) for s in shuffled["stages"]]
    assert render_method_cards(DocsRegistry.model_validate(shuffled)) == render_method_cards(reg)
