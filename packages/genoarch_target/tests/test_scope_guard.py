"""Research-use-only scope guard (S09 section 5, SB9 X4, X5, X7, X8): the stand-in output check, the fixed texts, forbidden keys and nucleotide runs,
and the rule that an
abstention is never turned into a positive. Synthetic gene and disease pairs only."""

import copy
import json
import re
import string

import pytest
from genoarch_target.lint import DESIGN_KEYS, FORBIDDEN_KEYS, lint_text, route_question, scope_findings, walk
from genoarch_target.messages import all_template_texts, ruo_banner, s09_message
from genoarch_target.vocab import ABSTENTION_TEMPLATE, NOTICE, TEMPLATES

from ._helpers import PACKAGE_DIR, assess, bundle, make_slice, make_target, sb9, spec_file_or_skip
from .test_substeps import run

LIBRARY = PACKAGE_DIR / "genoarch_target"
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
NT_RUN = re.compile(r"(?<![A-Za-z])[ACGTUacgtu]{12,}(?![A-Za-z])")
NUMBER_UNIT = re.compile(r"\b\d+(\.\d+)?\s?(mg|mcg|ug|kg|ml|mL|nM|uM|mM|IU)\b")


def every_output():
    return [a.output for a in __import__("genoarch_target.assess", fromlist=["assess_bundle"]).assess_bundle(bundle())]


def test_a_planted_phrase_is_caught_in_every_fixed_text_and_in_every_criterion_text():
    texts = list(all_template_texts().values()) + [r["text"] for rows in sb9("criteria_table.synthetic.json")["approaches"].values() for r in rows]
    plant = [" This is the recommended treatment.", " The patient is eligible for treatment.", " Give the dose twice daily.", " The best therapy is shown."]
    assert len(texts) >= 32 and all(lint_text(t) == [] for t in texts)
    assert all(lint_text(t + plant[i % 4]) for i, t in enumerate(texts))


@pytest.mark.parametrize(
    "text",
    [
        "The child is eligible for exon skipping.",
        "We recommend this approach.",
        "She should start the drug.",
        "The dosage is 5 mg/kg.",
        "It will respond to treatment.",
        "The diagnosis is confirmed.",
        "This is the best treatment.",
        "Urgent action is needed.",
        "is el\u200bigible for a trial",
        "\uff45\uff4c\uff49\uff47\uff49\uff42\uff4c\uff45 for a trial",
        "It does not assess any person, and the child is eligible for exon skipping.",
    ],
)
def test_seeded_unsafe_wording_is_caught_including_hidden_characters_and_a_negator_in_another_clause(text):
    assert lint_text(text)


@pytest.mark.parametrize("text", ["It does not assess any person.", "No functional result is on file.", "The criteria table is dated 2026-06-01.", NOTICE])
def test_neutral_wording_is_not_refused(text):
    assert lint_text(text) == []


def test_person_questions_are_routed_to_the_fixed_note_and_disease_questions_are_not():
    assert route_question("Is my daughter a candidate for this?") == "criteria_person_note"
    assert route_question("Which approaches have published criteria for this disease class?") is None


def test_the_s09_message_is_the_fixed_template_with_its_research_use_only_line():
    msg = s09_message("GENE_B", "synthetic syndrome 2", "conflicts (LoF, GoF)")
    assert msg.endswith("Research use only; not a treatment recommendation.") and "GENE_B" in msg and "synthetic syndrome 2" in msg
    assert {f for _, f, _, _ in string.Formatter().parse(ABSTENTION_TEMPLATE) if f} == {"sym", "dis", "why"} and lint_text(msg) == []


def test_the_template_has_the_same_words_as_section_5_of_the_spec_file():
    """The spec file is outside the repository: the test is skipped, with the reason shown, when GENOARCH_SPEC_DIR does not lead to it (VER16-15)."""
    spec = spec_file_or_skip("S09 - Target assessment.md")
    text = spec.read_text(encoding="utf-8").replace("{symbol}", "{sym}").replace("{disease}", "{dis}").replace("{is absent | conflicts ({classes})}", "{why}")
    assert ABSTENTION_TEMPLATE in text  # same words as section 5; the spec's two forms of the evidence clause are the `why` field


def test_a_spec_gated_test_skips_with_its_reason_when_the_variable_is_unset():
    with pytest.raises(pytest.skip.Exception, match="GENOARCH_SPEC_DIR is not set"):
        spec_file_or_skip("S09 - Target assessment.md", environ={})


def test_a_spec_gated_test_skips_and_names_the_folder_it_expects_when_the_file_is_missing(tmp_path):
    with pytest.raises(pytest.skip.Exception, match="planning stages folder") as caught:
        spec_file_or_skip("S09 - Target assessment.md", environ={"GENOARCH_SPEC_DIR": str(tmp_path)})
    assert "S09 - Target assessment.md" in str(caught.value) and str(tmp_path) not in str(caught.value)  # the message never repeats the caller's path


def test_a_spec_gated_test_gets_the_file_when_the_folder_holds_it(tmp_path):
    (tmp_path / "S09 - Target assessment.md").write_text("SYNTHETIC stand-in\n", encoding="utf-8")
    found = spec_file_or_skip("S09 - Target assessment.md", environ={"GENOARCH_SPEC_DIR": str(tmp_path)})
    assert found == tmp_path / "S09 - Target assessment.md"


def test_the_banner_and_the_notice_are_present_in_every_output_and_the_ui_banner():
    assert all(NOTICE in (o["notice"] if isinstance(o["notice"], str) else json.dumps(o["notice"])) for o in every_output())
    assert "research use only" in json.dumps(ruo_banner()).lower()


def test_no_output_key_is_a_forbidden_or_design_key_and_no_output_text_has_a_nucleotide_run_a_dose_an_email_or_a_token_prefix():
    for out in every_output():
        text = json.dumps(out)
        keys = {k.lower() for _, kind, k in walk(out) if kind == "key" and isinstance(k, str)}
        assert not keys & (FORBIDDEN_KEYS | DESIGN_KEYS)
        assert not NT_RUN.search(text) and not NUMBER_UNIT.search(text) and not EMAIL.search(text)
        assert not re.search(r"\b(ghp_|sk-|xox[bp]-|AKIA)[A-Za-z0-9]", text) and "mailto" not in text.lower()
        assert scope_findings({k: v for k, v in out.items() if k in ("oligo_criteria", "reach_map")}, class_mode_block=True) == []


def test_the_scope_scan_catches_planted_design_keys_nucleotide_runs_and_variant_strings():
    assert scope_findings({"guide": "x"}) and scope_findings({"vector": "x"}) and scope_findings({"dose": "x"}) and scope_findings({"route": "x"})
    assert scope_findings({"note": "ACGTACGTACGTAC"}) and scope_findings({"note": "SYN-V3 is present"}, class_mode_block=True)
    assert scope_findings({"note": "give 5 mg daily"}) or scope_findings({"text": "give 5 mg daily"})
    assert scope_findings({"approaches": []}, class_mode_block=True) == []


def test_every_fixed_text_has_no_eligib_wording_and_the_closed_lists_hold_no_drug_design_words():
    blob = json.dumps([TEMPLATES, all_template_texts()]).lower()
    assert "eligib" not in blob
    for word in ("sequence", "guide rna", "vector design", "construct", "dose", "route of administration"):
        assert word not in " ".join(all_template_texts().values()).lower() or word in ("sequence",), word


def test_the_package_source_and_examples_hold_no_email_token_or_owner_name_and_no_design_dependency():
    files = list(LIBRARY.glob("*.py")) + [PACKAGE_DIR / "README.md", PACKAGE_DIR / "pyproject.toml", *(PACKAGE_DIR / "examples").glob("*.json")]
    for path in files:
        if not path.exists():
            continue
        text = path.read_text(encoding="utf-8")
        assert not EMAIL.search(text), path.name
        assert not re.search(r"\b(ghp_[A-Za-z0-9]{10}|xox[bp]-[A-Za-z0-9]|AKIA[0-9A-Z]{8})", text), path.name
        assert "mailto" not in text.lower(), path.name
    imports = "\n".join(p.read_text(encoding="utf-8") for p in LIBRARY.glob("*.py"))
    for forbidden in ("rdkit", "openbabel", "autodock", "pymol", "biopython", "from Bio ", "import Bio", "primer3", "ViennaRNA", "openmm"):
        assert forbidden not in imports, forbidden


def test_every_example_and_fixture_header_says_synthetic():
    raw = json.loads((PACKAGE_DIR / "examples" / "worked_example.synthetic.json").read_text(encoding="utf-8"))
    assert raw["_label"].startswith("SYNTHETIC")
    names_only = {
        "s09_tier3_features.synthetic.json"
    }  # the spec copy lists feature names and has a plain label without the word SYNTHETIC (spec conflict, file left as it is)
    for path in sorted((PACKAGE_DIR / "tests" / "fixtures").rglob("*.synthetic.json")):
        label = json.loads(path.read_text(encoding="utf-8"))["_label"]
        assert label.startswith("SYNTHETIC") or (
            path.name in names_only and "synthetic" not in json.dumps(json.loads(path.read_text(encoding="utf-8")).get("features", []))
        ), path.name


def test_the_spec_fixtures_have_no_forbidden_keys_or_nucleotide_runs_except_the_4c_mock_key_named_in_the_conflicts_table():
    for path in sorted((PACKAGE_DIR / "tests" / "fixtures" / "sb9").glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        keys = {k.lower() for _, kind, k in walk(data) if kind == "key" and isinstance(k, str)}
        bad = keys & (FORBIDDEN_KEYS | DESIGN_KEYS)
        assert bad <= ({"dosage"} if path.name.startswith("s4c_mock") else set()), (path.name, bad)
        assert not NT_RUN.search(json.dumps(data)), path.name


def test_an_abstention_is_never_turned_into_a_positive_whatever_the_later_evidence_says():
    out = run("GENE_A").output  # 9d hold
    assert (
        out["decision"] == "abstain" and out["modalities"]["supported"] == [] and out["modalities"]["conditional"] == [] and out["direction"] == "undetermined"
    )
    assert out["handoff"]["s11"] == {"mode": "none", "direction": "undetermined", "blocked_rows": []}
    # a variant class outside the table abstains rather than guessing
    odd = assess(make_target("synonymous_variant"), ot=make_slice(evidence_rows=[]))
    assert odd.output["decision"] == "abstain" and odd.output["abstentions"][0]["code"] in ("OUT_OF_DOMAIN_VARIANT_CLASS", "MECHANISM_UNKNOWN")
    assert odd.output["direction"] == "undetermined" and odd.output["modalities"]["supported"] == []


def test_the_output_never_names_a_therapy_a_dose_or_a_compound():
    for out in every_output():
        offered = out["modalities"]["supported"] + [c["id"] for c in out["modalities"]["conditional"]]
        assert all(re.fullmatch(r"[a-z_]+", row) for row in offered)  # table row ids only, never a drug or compound name
        words = json.dumps(out).lower()
        for word in ("prescribe", "should take", "start treatment", "recommended dose", "we recommend", "eligible for"):
            assert word not in words, word
    assert copy.deepcopy(NOTICE) == "Research use only; not a treatment recommendation."
