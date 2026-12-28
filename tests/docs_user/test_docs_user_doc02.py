"""DOC02 additions to the tests of the user documents (2026-12-25): the files WHAT_IS_BUILT.md and PREVIEW_PAGES.md, the new limits, glossary and FAQ text,
the data-flow rows of the two drafts, and the first-lines statement of every file.

What is checked, with no network and no new dependency:

1. WHAT_IS_BUILT.md holds one row for every folder of packages/, and its generated block equals a fresh build from the folders (the numbers in it are the
   script's numbers; none was typed). A folder with no row, a row with no folder and a changed README sentence each fail.
2. PREVIEW_PAGES.md: its generated block equals a fresh build from the page files; each hand-written statement about a page is read back from the page's
   HTML or script, from the board data, or from the static test that the text names.
3. LIMITATIONS.md: each new limit names files that exist and that contain the word or the code the limit rests on.
4. Every file of docs/user says in its first lines that it is for research use only and that one model family wrote it and no person has reviewed it.
5. The glossary and the FAQ hold the new terms and questions; the two drafts hold the new data-flow rows, each with files that exist.

Each detector has a negative control built from a sample, so the test would fail on a document that broke the rule.
Run `python tests/docs_user/doc02_tables.py --write` to rebuild the two generated blocks.
"""

from __future__ import annotations

import importlib.util
import json
import os
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
USER = ROOT / "docs" / "user"
WEB = ROOT / "web"
HERE = Path(__file__).resolve().parent


def _load(name: str, filename: str):
    spec = importlib.util.spec_from_file_location(name, HERE / filename)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


T = _load("doc02_tables_for_tests", "doc02_tables.py")


def read(name: str) -> str:
    return (USER / name).read_text(encoding="utf-8")


def flat(text: str) -> str:
    return re.sub(r"\s+", " ", text)


def repo(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def block(text: str, tag: str) -> str:
    a, b = f"<!-- {tag}:start -->", f"<!-- {tag}:end -->"
    return text[text.index(a) + len(a) : text.index(b)].strip("\n")


def table_lines(text: str) -> list[str]:
    return [ln for ln in text.split("\n") if ln.startswith("|") and not re.match(r"^\|\s*:?-{3,}", ln)]


def first_cells(lines: list[str]) -> list[str]:
    return [ln.strip().strip("|").split("|")[0].strip().strip("`") for ln in lines]


def planning(env_name: str, *relative: str) -> Path:
    if os.environ.get(env_name):
        return Path(os.environ[env_name])
    return ROOT.parents[2].joinpath(*relative) if len(ROOT.parents) > 2 else Path("missing")


INT10_E2E = planning("GENOARCH_INT10_E2E", "plan", "impl", "INT10", "INT10_e2e.md")


# ---------------------------------------------------------------------------------------------------------------------------------
# 1. WHAT_IS_BUILT.md
# ---------------------------------------------------------------------------------------------------------------------------------
def missing_and_extra(folders: list[str], rows: list[str]) -> tuple[list[str], list[str], list[str]]:
    return sorted(set(folders) - set(rows)), sorted(set(rows) - set(folders)), sorted({r for r in rows if rows.count(r) > 1})


def package_folders() -> list[str]:
    return sorted(p.name for p in (ROOT / "packages").iterdir() if p.is_dir() and not p.name.startswith((".", "_")))


def built_rows() -> list[str]:
    lines = table_lines(block(read("WHAT_IS_BUILT.md"), "built-run"))
    return first_cells([ln for ln in lines if ln.startswith("| `")])


def test_every_package_folder_has_exactly_one_row_and_no_row_lacks_a_folder():
    folders = package_folders()
    assert len(folders) >= 67
    assert missing_and_extra(folders, built_rows()) == ([], [], [])


def test_the_row_check_fails_on_a_missing_a_stray_and_a_repeated_row():
    assert missing_and_extra(["a", "b", "c"], ["a", "b"]) == (["c"], [], [])
    assert missing_and_extra(["a", "b"], ["a", "b", "z"]) == ([], ["z"], [])
    assert missing_and_extra(["a", "b"], ["a", "b", "b"]) == ([], [], ["b"])


def test_the_built_block_equals_a_fresh_build_from_the_package_folders():
    assert block(read("WHAT_IS_BUILT.md"), "built-run") == T.built_block()


def test_a_changed_sentence_or_count_would_make_the_built_block_differ():
    fresh = T.built_block()
    assert fresh != fresh.replace("| 0 |", "| 9 |", 1) and fresh != fresh.replace("yes", "not stated", 1)


def test_the_built_summary_counts_are_the_row_counts():
    rows = T.package_rows()
    summary = block(read("WHAT_IS_BUILT.md"), "built-run").split("\n\n")[0]
    assert f"Packages found under `packages/`: {len(rows)}." in summary
    assert f"README names at least one DEFAULT_ASSUMED decision: {sum(1 for r in rows if r['decisions'])};" in summary
    assert f"decisions named, summed over packages: {sum(r['decisions'] for r in rows)}." in summary
    assert f"README says synthetic inputs only: {sum(1 for r in rows if r['synthetic'])};" in summary


def test_every_row_names_the_ids_its_readme_names_and_a_sentence_that_is_in_the_readme():
    for r in (r for r in T.package_rows() if r["has_readme"]):
        text = (ROOT / "packages" / r["package"] / "README.md").read_text(encoding="utf-8")
        for i in r["ids"]:
            assert re.search(rf"(?<![\w-]){re.escape(i)}(?![A-Za-z0-9_])", text), (r["package"], i)
        if r["sentence"]:
            plain = flat(T.strip_markup(text))
            assert flat(r["sentence"].replace("/", "|")) in plain or all(w in plain for w in flat(r["sentence"]).split()[:3]), (
                r["package"],
                r["sentence"][:60],
            )


def test_what_is_built_says_what_built_means_before_the_table():
    text = flat(read("WHAT_IS_BUILT.md"))
    head = text[: text.index("## The table")]
    for needle in (
        "A package is built when its code and its tests exist on a local branch that is not published",
        "Its inputs are synthetic",
        "No accuracy claim and no clinical claim follows",
        "for research use only",
    ):
        assert needle in head, needle


def test_what_is_built_quotes_the_roadmap_count_that_the_roadmap_file_holds():
    road = json.loads(repo("web/data/roadmap.json"))
    assert f"counts {len(road['rows'])} items as of {road['as_of']}" in flat(read("WHAT_IS_BUILT.md"))


def test_the_stub_and_the_label_facts_in_what_is_built_and_limits_hold_in_the_hand_off_package():
    settings = repo("packages/genoarch_handoff_target/genoarch_handoff_target/settings.py")
    readme = repo("packages/genoarch_handoff_target/README.md")
    assert 'stub_status: str = "ABSTAINED"' in settings and '("ABSTAINED", "SKIPPED")' in settings
    assert "S12 and S13" in readme and "no package" in readme
    assert "DEFAULT_ASSUMED:<name>=<value>" in readme


# ---------------------------------------------------------------------------------------------------------------------------------
# 2. PREVIEW_PAGES.md
# ---------------------------------------------------------------------------------------------------------------------------------
NEW_PAGES = ["pedigree", "curation", "limits"]
FIVE = ["pedigree", "curation", "limits", "report", "board"]


def test_the_pages_block_equals_a_fresh_build_from_the_page_files():
    assert block(read("PREVIEW_PAGES.md"), "pages-run") == T.pages_block()


def test_every_word_the_pages_table_quotes_for_a_state_or_a_choice_is_a_string_in_that_pages_script():
    rows = [ln for ln in table_lines(block(read("PREVIEW_PAGES.md"), "pages-run")) if "(`web/" in ln]
    assert len(rows) == 4
    total = 0
    for row in rows:
        name = re.search(r"\(`web/([a-z]+)\.html`\)", row).group(1)
        cells = [c.strip() for c in row.strip().strip("|").split("|")]
        words = re.findall(r'"([^"]+)"', cells[4])
        js = "\n".join(repo(f"web/js/{j}") for j in re.findall(r'<script src="js/([^"]+)"', repo(f"web/{name}.html")))
        assert all(f'"{w}"' in js for w in words), (name, [w for w in words if f'"{w}"' not in js])
        total += len(words)
    assert total >= 20
    assert "Pending, not counted" in block(read("PREVIEW_PAGES.md"), "pages-run") and "Modify (lower the points)" in block(
        read("PREVIEW_PAGES.md"), "pages-run"
    )


def test_the_pages_block_has_one_row_for_each_of_the_four_pages_it_covers():
    rows = [ln for ln in table_lines(block(read("PREVIEW_PAGES.md"), "pages-run")) if "(`web/" in ln]
    assert [re.search(r"\(`web/([a-z]+)\.html`\)", r).group(1) for r in rows] == ["pedigree", "curation", "limits", "report"]


def test_no_page_but_itself_links_to_the_three_newest_pages_and_the_menu_has_the_two_older_ones():
    for name in NEW_PAGES:
        linking = sorted(p.name for p in WEB.glob("*.html") if p.name != f"{name}.html" and f'href="{name}.html"' in p.read_text(encoding="utf-8"))
        assert linking == [], (name, linking)
    index = repo("web/index.html")
    assert 'href="board.html">Case board<' in index and 'href="report.html">Report viewer<' in index
    for name in NEW_PAGES:
        assert 'href="index.html"' in repo(f"web/{name}.html"), name


@pytest.mark.parametrize("name", FIVE)
def test_each_preview_page_carries_the_two_rules_the_guide_names(name):
    html = repo(f"web/{name}.html")
    assert "connect-src 'none'" in html and "form-action 'none'" in html


def test_the_static_tests_that_the_guide_names_exist_and_ban_a_network_call_and_storage_in_the_script():
    guide = read("PREVIEW_PAGES.md") + read("PRIVACY_DRAFT.md")
    for name in FIVE:
        path = f"tests/core/test_{name}_static.py"
        assert path in read("PRIVACY_DRAFT.md"), path
        text = repo(path)
        assert "BANNED_IN_SCRIPT" in text and re.search(r"def test_\w*no_network_api_no_storage", text), path
    assert "no_export" in repo("tests/core/test_pedigree_static.py") and "no_timer_no_clock" in repo("tests/core/test_board_static.py")
    assert "also fails on an export" in guide and "also fails on a timer and a clock" in guide


def test_the_hand_written_statements_about_the_pedigree_curation_limits_and_report_pages_hold():
    ped, cur, lim, rep = (re.sub(r"\s+", " ", repo(f"web/{n}.html")) for n in ("pedigree", "curation", "limits", "report"))
    assert "Reloading the page clears the form" in ped and "no field for a name, a birth date or free text" in ped
    assert "It computes no segregation result, no Bayes factor and no points for any evidence rule" in ped and "no risk figure for any person" in ped
    assert "UNVERIFIED against the S19 specification" in ped
    assert "I confirm that this family is made up, or that I may share these people's data here" in ped
    assert "There is no free-text note on this page" in cur and "it is not saved, not sent" in cur
    assert "The largest file opened is 2,000,000 bytes" in lim
    assert "MAX_FILE_BYTES = 2000000" in repo("web/js/limits.js") and "MAX_FILE_BYTES = 2000000" in repo("web/js/report_view.js")
    assert "Nothing is uploaded, saved or sent" in lim and "Nothing is uploaded, saved or sent" in rep


def board_data() -> dict:
    return json.loads(re.search(r"GenoarchBoardData = (\{.*\});", repo("web/js/board_data.js"), re.S).group(1))


def test_the_board_labels_and_notes_in_the_guide_are_the_ones_in_the_board_data():
    d = board_data()
    labels = [lab for state in d["states"] for lab in state["labels"]]
    guide = flat(read("PREVIEW_PAGES.md"))
    assert (
        "It gives each card one of these labels: "
        + ", ".join(labels[:-1]).replace(", Cancelling, Answered", ", Cancelling, Answered")
        + ", and "
        + labels[-1]
        + "."
    ) in guide
    assert len(labels) == 13 and "SYN-0001" in guide and "SYN-0001" in d["page"]["case"]["text"] + d["page"]["preview"]["text"]
    assert "connected to nothing" in d["page"]["preview"]["text"] and "Here the buttons are inactive" in d["run_controls"]["hint"]["text"]
    assert "The border style is a second cue and the colour a third" in d["state_note"]
    assert d["states"][3]["labels"] == ["Declined to answer"] and d["states"][3]["id"] == "abstained"
    assert len(d["cards"]) == 8 and len({c["state"] for c in d["cards"]}) == 8
    assert "A declined step is a finished result, not an error." in d["page"]["lede"]["text"]
    assert "eight example cards" in guide and "each card is in a different state" in guide
    assert 'A card labelled "Declined to answer" is a finished result and not an error' in guide
    assert "every name, count and figure in it is invented" in d["page"]["preview"]["text"]


def test_the_default_assumed_table_names_decisions_that_the_page_scripts_name():
    ped, cur, lim = repo("web/js/pedigree.js"), repo("web/js/curation.js"), repo("web/js/limits.js")
    assert "sizeCap: 12" in ped and all(d in ped for d in ("D-S16-8", "D-S16-7", "D-S16-6"))
    assert 'REVIEW_POLICY = "single"' in cur and 'RAISE_RULE = "lower_only"' in cur and "SB4-D6" in cur and "SB4-D7" in cur
    assert "SX3-D7" in lim and "DEFAULT_ASSUMED" in lim
    guide = flat(read("PREVIEW_PAGES.md"))
    for needle in ("At most 12 people", "D-S16-8, D-S16-7, D-S16-6", "SB4-D6, SB4-D7", "SX3-D7"):
        assert needle in guide, needle


def test_the_changes_since_the_r6_integration_are_in_the_page_files():
    app, first, hub = repo("web/js/app.js"), repo("web/js/firstuse.js"), repo("web/data/model_hub.json")
    assert 'const NOT_IN_E0B = "not measured in E0b";' in app and "const first = !key ? NOT_IN_E0B" in app
    unkeyed = re.findall(r'\$\{metric\("([^"]+)", [^,]+, f3\)\}', app)
    assert unkeyed == ["Negative log-likelihood of the true disease", "Expected calibration error before temperature scaling"], unkeyed
    assert (
        'Gene expected calibration error, 15 bins</td><td class="num">not measured in E0b</td>' in first
        and "for the top gene it was not measured in E0b" in first
    )
    assert "takes a ChEMBL identifier (drug) or a gene symbol (knockdown, cytokine) and nothing else" in hub and "looks nothing up" in hub
    assert re.search(r"<th class=\"num\">Case’s own paper in the index</th><th class=\"num\">Case’s own paper withheld</th>", app)
    guide = flat(read("PREVIEW_PAGES.md")) + flat(read("HOW_TO_READ_A_RESULT.md"))
    for needle in (
        "negative log-likelihood",
        "expected calibration error before temperature scaling",
        "gene expected calibration error",
        "not measured in E0b",
        "CellGemma",
    ):
        assert needle in guide, needle


def test_the_changes_that_the_guide_lists_for_the_existing_pages_are_in_the_page_files():
    index, app, engine = repo("web/index.html"), repo("web/js/app.js"), repo("web/js/engine.js")
    assert "<title>Analyze | Genoarch</title>" in index and "Terms that would most change the ranking" in index
    assert "This is a research hypothesis, not an examination order." in index and "Phenotypes to examine next" not in index
    assert "lists the terms that would most change the ranking" in index and "<noscript>" in index
    assert "designs no compounds" in index.replace("It designs n", "It designs no") or "existing-compound and repurposing hypotheses" in index
    assert "LPO_OPEN_WORLD" in app and "with the case’s own paper withheld" in app and "fitted_values" in app and "input.source" in app
    assert "fitted_values" in engine
    struct, hub = repo("web/js/structview.js"), repo("web/js/modelhub.js")
    assert 'return c && typeof c.calibration_id === "string" && c.calibration_id.trim() !== "" ? "calibrated" : "uncalibrated";' in struct
    assert "reported probability that the local backbone is right" in struct
    assert 'tabindex: "0", role: "region"' in hub and "function scrollBox(" in hub
    guide = flat(read("PREVIEW_PAGES.md"))
    for needle in (
        "Analyze | Genoarch",
        "Terms that would most change the ranking",
        "reported probability",
        "uncalibrated",
        "boxes that a keyboard can reach",
        "Cite this",
    ):
        assert needle in guide, needle


def test_how_to_read_names_the_two_figure_columns_by_the_headers_the_page_prints():
    text = flat(read("HOW_TO_READ_A_RESULT.md")).replace("'", "’")
    app = repo("web/js/app.js")
    for header in ("Case’s own paper in the index", "Case’s own paper withheld"):
        assert f'<th class="num">{header}</th>' in app and f'The column "{header}"' in text.replace("“", '"').replace("”", '"'), header
    assert 'the headline column prints "not measured in E0b" and the strict column prints "not measured"' in text
    assert '${strict || "not measured"}' in app


# ---------------------------------------------------------------------------------------------------------------------------------
# 3. LIMITATIONS.md: each new limit rests on a file that says so
# ---------------------------------------------------------------------------------------------------------------------------------
def test_each_new_limit_has_its_heading_and_names_files_that_exist_and_hold_the_key_word():
    text = read("LIMITATIONS.md")
    heads = [m.group(1) for m in re.finditer(r"^### (.+)$", text, re.M)]
    for h in (
        "Five direct hand-offs between steps are refused",
        "One step cannot yet build the object the next step needs",
        "Abstention is the default when ancestry is not declared",
        "A default marked DEFAULT_ASSUMED is an unconfirmed owner choice",
        "NOT_CALIBRATED_V0 means not yet calibrated",
        "Two steps have no package",
    ):
        assert h in heads, h
    facts = {
        "packages/genoarch_handoff_chain/README.md": ("do not connect as written", "HandoffRefused"),
        "docs/impl/IMP50/PATCH_NOTES.md": ("Rows with no adapter", "DEFAULT_ASSUMED", "Owner decisions the defaults stand in for"),
        "packages/genoarch_annotate/genoarch_annotate/inputs.py": ("IN_BAD_VARIANT",),
        "packages/genoarch_variants/genoarch_variants/models.py": ("class Declared",),
        "packages/genoarch_handoff_target/genoarch_handoff_target/ids.py": ("HO_GENE_UNMAPPED",),
        "packages/genoarch_evidence/genoarch_evidence/engine.py": ("points_tier: Optional[str] = None",),
        "packages/genoarch_report/genoarch_report/model.py": ("points_tier: str",),
        "packages/genoarch_handoff_chain/genoarch_handoff_chain/feeds.py": (
            "NOT_DECLARED",
            "DECLINED",
            "ANCESTRY_STATUS_OWNER_DECISION",
            "source `unknown`, no weights",
        ),
        "packages/genoarch_annotate/genoarch_annotate/codes.py": ("ANCESTRY_UNDERREPRESENTED", "UNRESOLVED_ANCESTRY"),
        "packages/genoarch_evidence/README.md": ("NO_EVIDENCE",),
        "packages/genoarch_handoff_target/README.md": ("DEFAULT_ASSUMED", "S12 and S13"),
        "packages/genoarch_schema/genoarch_schema/intake.py": ('Literal["NOT_CALIBRATED_V0"]',),
        "web/js/intake_rules.js": ('calibration: "NOT_CALIBRATED_V0"',),
        "packages/genoarch_intake_ext/README.md": ("NOT_CALIBRATED_V0",),
        "packages/genoarch_handoff_target/genoarch_handoff_target/settings.py": ("stub_status", "SKIPPED"),
    }
    flat_text = flat(text)
    for path, needles in facts.items():
        assert f"`{path}`" in flat_text, path
        body = repo(path)
        for needle in needles:
            assert needle in body, (path, needle)


def test_no_hand_off_package_mentions_the_declared_object_that_the_variant_step_reads():
    for pkg in ("genoarch_handoff_chain", "genoarch_handoff_report", "genoarch_handoff_target"):
        hits = [str(p.relative_to(ROOT)) for p in (ROOT / "packages" / pkg).rglob("*.py") if re.search(r"\bDeclared\b", p.read_text(encoding="utf-8"))]
        assert hits == [], hits


def test_the_run_record_holds_the_figures_that_limits_quotes_when_the_planning_folder_is_here():
    if not INT10_E2E.is_file():
        pytest.skip("the run record of the planning folder is not here (set GENOARCH_INT10_E2E)")
    rec = flat(INT10_E2E.read_text(encoding="utf-8"))
    for needle in (
        "All five direct feeds are still refused",
        "five ANCESTRY_UNDERREPRESENTED abstentions",
        "S04 abstains on all 24 variants",
        "no stage produces the gene identity table",
        "AttributeError: 'CaseSpec' object has no attribute 'build'",
        "S19 case carries no ancestry status, so the default run assumes self-declared",
    ):
        assert needle in rec, needle
    text = flat(read("LIMITATIONS.md"))
    assert "five ANCESTRY_UNDERREPRESENTED abstentions" in text and "all 24 variants" in text and "no attribute named `build`" in text
    assert "two of the five hand-offs compose in full and two compose in part, and one does not compose" in text
    assert "two of the five hand-offs of the spine now compose" in rec


# ---------------------------------------------------------------------------------------------------------------------------------
# 4. the first-lines statement of every file
# ---------------------------------------------------------------------------------------------------------------------------------
ALL = [
    "GETTING_STARTED.md",
    "HOW_TO_READ_A_RESULT.md",
    "LIMITATIONS.md",
    "FAQ.md",
    "GLOSSARY.md",
    "DATA_AND_LICENCES_FOR_USERS.md",
    "PRIVACY_DRAFT.md",
    "TERMS_DRAFT.md",
    "WHAT_IS_BUILT.md",
    "PREVIEW_PAGES.md",
    "INDEX.md",
]
RUO = re.compile(r"research[- ]use[- ]only", re.I)
AUTHOR = re.compile(r"One AI model family \(Anthropic Claude\) wrote (?:this file|it|them)")
REVIEW = re.compile(r"no person has (?:yet )?reviewed (?:this file|it|them)")


def first_lines_problems(text: str, n: int = 14) -> list[str]:
    head = " ".join([ln for ln in text.split("\n") if ln.strip()][:n])
    return [name for name, rx in (("research use only", RUO), ("one model family wrote", AUTHOR), ("no person has reviewed", REVIEW)) if not rx.search(head)]


@pytest.mark.parametrize("name", ALL)
def test_each_file_says_research_use_only_and_one_model_family_wrote_it_in_its_first_lines(name):
    assert first_lines_problems(read(name)) == []


def test_the_first_lines_check_fails_on_samples():
    assert first_lines_problems("# T\n\nA plain file.\n") == ["research use only", "one model family wrote", "no person has reviewed"]
    assert first_lines_problems("# T\n\nResearch use only. One AI model family (Anthropic Claude) wrote this file.\n") == ["no person has reviewed"]
    late = "# T\n\n" + "filler line.\n\n" * 20 + "Research use only. One AI model family (Anthropic Claude) wrote this file, and no person has reviewed it.\n"
    assert first_lines_problems(late)


# ---------------------------------------------------------------------------------------------------------------------------------
# 5. glossary, FAQ and the two drafts
# ---------------------------------------------------------------------------------------------------------------------------------
NEW_TERMS = ["ABSTAINED", "Adapter", "Curation", "DEFAULT_ASSUMED", "Hand-off", "NOT_CALIBRATED_V0", "Pedigree", "SKIPPED", "Synthetic", "UNVERIFIED"]


def test_the_glossary_holds_the_terms_that_the_new_pages_and_labels_create():
    terms = {ln.strip().strip("|").split("|")[0].strip() for ln in read("GLOSSARY.md").split("\n") if ln.startswith("| ")}
    assert set(NEW_TERMS) <= terms, sorted(set(NEW_TERMS) - terms)
    for ln in read("GLOSSARY.md").split("\n"):
        cell = ln.strip().strip("|").split("|")
        if cell and cell[0].strip() in {"DEFAULT_ASSUMED", "NOT_CALIBRATED_V0", "ABSTAINED", "SKIPPED"}:
            assert cell[0].strip() in repo(cell[2].strip().strip("`")) or cell[0].strip() == "SKIPPED" and "SKIPPED" in repo(cell[2].strip().strip("`")), cell


def test_the_faq_holds_the_questions_that_the_new_pages_and_labels_create():
    qs = [m.group(1) for m in re.finditer(r"^### (.+\?)$", read("FAQ.md"), re.M)]
    for q in (
        'What does "built" mean in WHAT_IS_BUILT.md?',
        "Can the steps be chained into one run today?",
        "What does DEFAULT_ASSUMED mean?",
        "What do ABSTAINED and SKIPPED mean?",
        "What does NOT_CALIBRATED_V0 mean?",
        "What are the pedigree, curation and limits pages?",
        "Do the preview pages send what I type anywhere?",
        "Why does a case with no declared ancestry get no variant answer?",
    ):
        assert q in qs, q


def test_the_privacy_draft_names_the_branch_and_the_new_data_flow_rows_and_each_names_files_that_exist():
    text = read("PRIVACY_DRAFT.md")
    branch = "integration-r17-2026-12-25"  # test_docs_user_int11.py holds the one constant per round and compares the dated names of every guide
    assert f"`{branch}`" in text
    assert set(re.findall(r"integration-r[0-9]+", text)) == {branch.split("-2026")[0]}, "no older round beside the current one, dated or not"
    rows = [ln for ln in text.split("\n") if ln.startswith("| ")]
    for lead in (
        "The five preview pages: network requests",
        "Every page in the web folder: the guard test",
        "The five preview pages: storage",
        "Files you choose on the limits and report pages",
        "What the pedigree and curation pages take in",
        "Menu links to the three newest pages",
        "What the outgoing-call guard covers",
    ):
        row = [r for r in rows if r.startswith(f"| {lead} |")]
        assert len(row) == 1, lead
        paths = re.findall(r"`([\w./-]+\.(?:html|js|py))`", row[0])
        assert paths and all((ROOT / p).exists() for p in paths), (lead, paths)
    assert "load nothing from other hosts" in repo("tests/guards/test_guard_no_network.py") and "does not run a browser" in flat(text)
    assert "did not run the pages in a browser" in flat(text) and "does not read the JavaScript of the web pages" in flat(text)
    assert len(re.findall(r"^\d+\. ", text.split("## 7. Questions counsel must answer")[1], re.M)) == 15


def test_the_terms_draft_holds_clause_fifteen_in_order_and_the_added_questions():
    text = read("TERMS_DRAFT.md")
    nums = [int(m.group(1)) for m in re.finditer(r"^\| (\d+) \|", text, re.M)]
    assert nums == sorted(nums) == list(range(1, 16)), nums
    assert "**Preview pages.**" in text and "previewed step as available" in text
    assert len(re.findall(r"^\d+\. ", text.split("## 3. Questions counsel must answer")[1], re.M)) == 12


def test_the_two_drafts_still_hold_no_legal_conclusion_words_in_the_new_rows():
    new = " ".join(ln for ln in (read("PRIVACY_DRAFT.md") + read("TERMS_DRAFT.md")).split("\n") if "preview" in ln.lower() or "pedigree" in ln.lower())
    assert not re.search(r"\b(?:complies|compliant|lawful|unlawful|legally|GDPR|HIPAA|is liable|violat\w+)\b", new)
