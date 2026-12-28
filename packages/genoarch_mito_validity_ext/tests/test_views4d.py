"""SB3-14: reader views of the 4d output and the no-model rule. SYNTHETIC data only."""

import ast
from pathlib import Path

import genoarch_mito_validity_ext as ext
from genoarch_mito_validity import FunctionSource, LiteratureRecord, S4dInput, UpdateNotice, run_4d

from ._helpers import MODULE_DIR


def _output():
    records = [
        LiteratureRecord(
            id="PMID:1",
            first_index="2020-01-01",
            first_pub="2020-01-01",
            design="case_report",
            match_basis="abstract",
            oa=True,
            group="G1",
            text="Five probands carried m.3243A>G.",
        ),
        LiteratureRecord(
            id="PMID:2",
            first_index="2021-01-01",
            first_pub="2021-01-01",
            design="cohort",
            match_basis="abstract",
            group="G1",
            text="Five patients carried m.3243A>G in the later version.",
        ),
        LiteratureRecord(
            id="PMID:3",
            first_index="2019-01-01",
            first_pub="2019-01-01",
            match_basis="gene_only",
            updated_by=(UpdateNotice(type="retraction", date="2021-01-01"),),
            text="",
        ),
    ]
    inp = S4dInput(case_id="syn", targets=[{"gene": "SYN_G", "variant": {"id": "MT-3243-A-G"}}], params={"egress": "E1"}, cgr_ceiling="E1")
    return run_4d(inp, FunctionSource("synthetic", lambda q: records))


def test_s05_gets_the_reading_list_and_no_counts_by_default():
    view = ext.for_s05(_output())
    assert [e.id for e in view.reading_list] == [i.id for i in _output().reading_list] and view.counts == () and not view.counts_included
    assert {e.status for e in view.reading_list} <= {"clear", "corrected", "retracted", "unchecked"}
    assert view.reading_list[-1].status == "retracted"
    assert view.assumptions[0].decision_id == "SB3-D5" and view.assumptions[0].label == "DEFAULT_ASSUMED"


def test_counts_reach_s05_only_under_the_other_setting_and_stay_unconfirmed():
    view = ext.for_s05(_output(), ext.Settings(s05_receives="reading_list_and_counts"))
    assert view.counts and {c.status for c in view.counts} == {"unconfirmed"}


def test_4g_gets_candidates_and_group_counts_unconfirmed():
    view = ext.for_4g(_output())
    assert all(c.status == "candidate" and c.counts_status == "unconfirmed" for c in view.candidates)
    assert all(g.status == "unconfirmed" for g in view.group_counts)
    assert ext.to_d4_dicts(view) == tuple({"group": g.group, "count": g.count, "status": "unconfirmed"} for g in view.group_counts)


def test_4g_group_without_a_count_is_listed_apart():
    out = _output()
    row = dict(out.groups[0], count=None)
    patched = out.model_copy(update={"groups": (row,)})
    view = ext.for_4g(patched)
    assert view.group_counts == () and view.groups_without_count == (row["group"],)


def test_s08_gets_accepted_items_only_and_none_by_default():
    view = ext.for_s08(_output())
    assert view.accepted == () and "accepts" in view.note


def test_group_counts_feed_the_curation_shim():
    import pytest

    shims = pytest.importorskip("genoarch_curation.shims", reason="the curation package is a sibling that may be absent from a bare checkout")
    for row in ext.to_d4_dicts(ext.for_4g(_output())):
        assert shims.D4Count.from_dict(row).status == "unconfirmed"


def test_as_of_note():
    assert "date of this run" in ext.as_of_note(None) and "2021-03-01" in ext.as_of_note("2021-03-01")


BANNED_IMPORTS = {
    "torch",
    "tensorflow",
    "transformers",
    "openai",
    "anthropic",
    "sklearn",
    "numpy",
    "sentence_transformers",
    "langchain",
    "llama_cpp",
    "onnxruntime",
    "jax",
}


def test_no_model_library_is_imported_anywhere_in_the_package():
    # SB3-D8: no language model; also no numerical or learning library at all
    found = set()
    for path in Path(MODULE_DIR).glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                found |= {a.name.split(".")[0] for a in node.names}
            elif isinstance(node, ast.ImportFrom) and node.module:
                found.add(node.module.split(".")[0])
    assert not (found & BANNED_IMPORTS), found & BANNED_IMPORTS
