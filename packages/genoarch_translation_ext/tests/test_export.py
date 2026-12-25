"""15m (tabular export adapters): SB13 tests M01 to M12 in spirit."""

import csv
import importlib
import io
import json

import genoarch_translation_ext as T
import pytest

from .helpers import dumps, example

X = importlib.import_module("genoarch_translation_ext.export")  # the package name `export` is the function, so go through importlib for the module


def run(target="tsv", level=1, blocks=None, **kw):
    ex = example()
    request = T.ExportRequest(run_id=ex.case.run_id, target=target, level=level, attestation_id=kw.pop("attestation_id", None))
    return T.export(ex.case, blocks if blocks is not None else ex.blocks, request, s09_decision="proceed_with_flags", **kw)


def test_six_tables_each_with_a_dictionary_entry_and_a_file():
    files, block = run()
    assert sorted(files) == sorted(f"{name}.tsv" for name in T.TABLES) and len(T.TABLES) == 6
    assert [t["table"] for t in block["result"]["sidecar"]["tables"]] == list(T.TABLES) == [d["table"] for d in T.DICTIONARY]
    assert block["fixed"] == ["export_note"] and block["status"] == "SUCCEEDED" and block["result"]["ruo_notice"] == T.RUO_NOTICE


def test_every_tsv_opens_with_seven_hash_lines_in_the_stated_order_and_the_header_count_is_right():
    files, _ = run()
    for name, data in files.items():
        lines = data.decode("utf-8").splitlines()
        assert lines[0] == "# udp_header_lines: 7" and all(line.startswith("# ") for line in lines[:7]) and not lines[7].startswith("#"), name
        labels = [line.split(":")[0] for line in lines[:7]]
        assert labels == [
            "# udp_header_lines",
            "# udp_ruo",
            "# udp_as_of",
            "# udp_dossier_sha256",
            "# udp_dictionary_version",
            "# udp_level",
            "# udp_formula_guard",
        ]
        assert lines[2] == "# udp_as_of: 2026-12-23" and lines[5] == "# udp_level: 1" and lines[4] == f"# udp_dictionary_version: {T.DICT_VERSION}"


def test_the_columns_of_each_file_are_the_dictionary_columns_in_order():
    files, _ = run()
    for name, columns in ((t["table"], [c["name"] for c in t["columns"]]) for t in T.DICTIONARY):
        header, _rows = T.read_tsv(files[f"{name}.tsv"])
        assert header == columns


def test_no_column_is_named_like_a_score_a_rank_a_diagnosis_a_genotype_or_a_forbidden_key():
    names = {c["name"] for t in T.DICTIONARY for c in t["columns"]}
    assert not names & {k.lower() for k in T.shared.FORBIDDEN_KEYS} and not names & {
        "score",
        "rank",
        "probability",
        "diagnosis",
        "genotype",
        "variant",
        "sample",
    }
    assert not any(any(token in {"score", "rank", "diagnosis", "genotype"} for token in name.split("_")) for name in names)


def test_every_dictionary_description_passes_the_output_lint_and_every_entry_has_a_description():
    for table in T.DICTIONARY:
        assert T.lint_block(table) == [], table["table"]
        assert all(c["description"] for c in table["columns"])


def test_a_text_cell_that_starts_with_a_formula_character_gets_an_apostrophe_and_the_loss_manifest_counts_it():
    ex = example()
    blocks = ex.blocks
    blocks["s15j"]["rows"][0]["title"]["text"] = "=SUM(A1:A9)"
    blocks["s15j"]["rows"][1]["title"]["text"] = "-2 doses"
    blocks["s15j"]["rows"][2]["title"]["text"] = "@home"
    blocks["s15j"]["rows"][3]["title"]["text"] = "+1 study"
    files, block = run(blocks=blocks)
    names, rows = T.read_tsv(files["quoted_rows.tsv"])
    raw = files["quoted_rows.tsv"].decode("utf-8")
    assert "\t'=SUM(A1:A9)\t" in raw and "\t'-2 doses\t" in raw and "\t'@home\t" in raw and "\t'+1 study\t" in raw
    assert {r["text"] for r in rows} >= {"=SUM(A1:A9)", "-2 doses", "@home", "+1 study"}  # reading back removes the guard
    assert {"what": "quoted_text_prefixed_for_spreadsheets", "detail": "4 cells"} in block["result"]["loss_manifest"]


def test_a_hash_sign_inside_a_cell_survives_because_the_reader_skips_only_the_counted_header():
    ex = example()
    ex.blocks["s15j"]["rows"][0]["title"]["text"] = "# not a comment"
    files, _ = run(blocks=ex.blocks)
    _names, rows = T.read_tsv(files["quoted_rows.tsv"])
    assert "# not a comment" in {r["text"] for r in rows}


def test_level_one_withholds_the_variant_mention_and_replaces_text_that_holds_a_variant_string():
    ex = example()
    ex.blocks["s15j"]["rows"][0]["title"]["text"] = "GENE_A c.1234C>T single patient study"
    files, block = run(blocks=ex.blocks)
    _n, trial = T.read_tsv(files["trial_rows.tsv"])
    assert {r["variant_mention"] for r in trial} == {"withheld"}
    _n, quoted = T.read_tsv(files["quoted_rows.tsv"])
    assert X.WITHHELD_TEXT in {r["text"] for r in quoted} and "c.1234C>T" not in files["quoted_rows.tsv"].decode("utf-8")
    assert any(e["what"] == "variants_withheld" for e in block["result"]["loss_manifest"])


def test_level_two_needs_an_attestation_and_with_one_it_keeps_the_variant_mention():
    with pytest.raises(T.Refused) as caught:
        run(level=2)
    assert str(caught.value) == T.refusal("S15M-REFUSE-ATTESTATION") and caught.value.event["code"] == "S15M-REFUSE-ATTESTATION"
    files, block = run(level=2, attestation_id="att_synthetic_001")
    _n, trial = T.read_tsv(files["trial_rows.tsv"])
    assert {r["variant_mention"] for r in trial} == {"stated", "not_stated"} and block["request"]["attestation_id"] == "att_synthetic_001"
    assert not any(e["what"] == "variants_withheld" for e in block["result"]["loss_manifest"])


def test_an_abstained_block_exports_as_absent_with_its_codes_and_the_loss_manifest_says_so():
    ex = example()
    blocks = ex.blocks
    off = T.build_15j(ex.case, ex.up, None, lookup_mode="off")
    blocks["s15j"] = off
    files, block = run(blocks=blocks)
    _n, trial = T.read_tsv(files["trial_rows.tsv"])
    assert trial == []
    _n, evidence = T.read_tsv(files["evidence_rows.tsv"])
    assert not any(r["block"] == "S15j" for r in evidence)
    absent = {a["block"]: a["codes"] for a in block["result"]["sidecar"]["absent_blocks"]}
    assert absent == {"S15j": ["SB13-LOOKUP_OFF"]}
    assert {"what": "abstained_blocks_absent", "detail": "S15j"} in block["result"]["loss_manifest"]
    _n, elements = T.read_tsv(files["element_rows.tsv"])
    assert {r["element"]: r["status"] for r in elements} == {e["element"]: e["status"] for e in ex.blocks["s15i"]["elements"]}


def test_the_json_export_carries_the_meta_the_dictionary_and_the_tables():
    files, block = run("json")
    doc = json.loads(files["dossier_tables.json"])
    assert set(doc) == {"_meta", "dictionary", "tables"} and set(doc["tables"]) == set(T.TABLES)
    assert doc["_meta"]["as_of"] == "2026-12-23" and doc["_meta"]["ruo_notice"].startswith("RESEARCH USE ONLY") and "\n" not in doc["_meta"]["ruo_notice"]
    assert doc["_meta"]["dossier_sha256"] == block["result"]["sidecar"]["header"]["dossier_sha256"]


def test_the_export_is_deterministic_byte_for_byte_and_the_content_hash_hashes_the_file_hashes():
    first_files, first = run()
    second_files, second = run()
    assert first_files == second_files and first == second
    entries = {e["name"]: e["sha256"] for e in first["result"]["artefact"]}
    assert entries == {name: T.shared.sha_bytes(data) for name, data in first_files.items()}
    assert first["result"]["content_sha256"] == T.shared.sha_json(entries)


def test_the_loss_manifest_always_says_prov_pointers_were_joined_in_one_cell():
    _f, block = run()
    assert {"what": "prov_joined_in_one_cell", "detail": "prov pointers joined with a semicolon"} in block["result"]["loss_manifest"]


def test_the_export_blocks_it_writes_pass_the_output_lint():
    _f, block = run()
    assert T.lint_block(block) == []


def test_cohort_rows_have_one_row_per_gene_and_a_one_way_case_reference():
    files, _ = run()
    _n, rows = T.read_tsv(files["cohort_rows.tsv"])
    assert (
        len(rows) == 1
        and rows[0]["gene"] == "GENE_A"
        and rows[0]["case_ref"].startswith("case_")
        and "SYNTH-S15-001" not in files["cohort_rows.tsv"].decode("utf-8")
    )
    assert (rows[0]["n_elements_cited"], rows[0]["n_elements_open"]) == ("2", "3")
    ex = example()
    two = ex.case.model_copy(update={"genes": [*ex.case.genes, T.shims.GeneView(hgnc="GENE_B")]})
    files2, _ = T.export(two, ex.blocks, T.ExportRequest(run_id="r", target="tsv", level=1), s09_decision="proceed")
    assert len(T.read_tsv(files2["cohort_rows.tsv"])[1]) == 2


def test_the_tsv_parses_with_the_standard_csv_module_after_the_header_block():
    files, _ = run()
    text = files["trial_rows.tsv"].decode("utf-8")
    body = "\n".join(text.splitlines()[7:])
    rows = list(csv.DictReader(io.StringIO(body), delimiter="\t"))
    assert len(rows) == 8 and rows[0]["nct_id"] == "SYNTH-NCT00000011"


# ------------------------------------------------------------------ annotated VCF and Parquet
def test_the_vcf_is_sites_only_with_a_header_allow_list_three_info_tags_and_unannotated_multi_allelic_sites():
    ex = example()
    files, block = run("vcf_annotated", vcf_text=ex.vcf_text)
    text = files["annotated.sites_only.vcf"].decode("utf-8")
    assert "PLANTED" not in text and "FORMAT" not in text and "##bcftools" not in text and "##SAMPLE" not in text
    lines = text.splitlines()
    sites = [line.split("\t") for line in lines if not line.startswith("#")]
    assert [len(s) for s in sites] == [8, 8, 8] and lines[[i for i, line in enumerate(lines) if line.startswith("#CHROM")][0]].count("\t") == 7
    assert "UDP_GENE=GENE_A;UDP_S09=proceed_with_flags;UDP_ELEM_OPEN=3" in sites[0][7] and sites[0][7].startswith("DP=30;")
    assert sites[1][7] == "DP=28" and sites[2][7] == "DP=31"  # one keyed biallelic site is annotated; the multi-allelic one is not
    assert text.count("##INFO=<ID=UDP_") == 3 and "##UDP_ruo=RESEARCH USE ONLY" in text and "##UDP_as_of=2026-12-23" in text
    assert {"what": "sample_columns_dropped", "detail": "sites only; 1 sites annotated"} in block["result"]["loss_manifest"]
    assert block["result"]["artefact"][0]["format"] == "vcf_annotated"


def test_no_chosen_vcf_gives_the_exact_abstention_and_nothing_is_uploaded():
    files, block = run("vcf_annotated")
    assert files == {} and block["status"] == "ABSTAINED" and block["result"] is None
    assert block["abstentions"] == [T.abstention("S15M-NO_LOCAL_VCF")] and block["outbound_queries"] == []


def test_a_vcf_site_whose_key_is_not_a_candidate_is_left_alone():
    ex = example()
    text = "##fileformat=VCFv4.3\n#CHROM\tPOS\tID\tREF\tALT\tQUAL\tFILTER\tINFO\n7\t5\t.\tA\tG\t.\t.\t.\n"
    data, count = X.annotate_vcf(
        text,
        ex.case.candidates,
        {"s09_decision": "x", "n_elements_open": 0},
        {"ruo_notice": T.RUO_NOTICE, "as_of": "2026-12-23", "dossier_sha256": "sha256:" + "0" * 64, "level": 1},
    )
    assert count == 0 and data.decode().splitlines()[-1] == "7\t5\t.\tA\tG\t.\t.\t."


def test_parquet_is_offered_only_where_pyarrow_is_installed():
    if X.parquet_available():
        pytest.skip("pyarrow is installed here; the round trip is UNVERIFIED and is not tested by this suite")
    with pytest.raises(X.ParquetUnavailable):
        run("parquet")
    assert T.ParquetUnavailable is X.ParquetUnavailable and dumps({"target": "parquet"})


def test_the_row_reader_refuses_a_file_without_the_header_count():
    with pytest.raises(ValueError):
        T.read_tsv(b"a\tb\n1\t2\n")


@pytest.mark.parametrize(
    "attestation_id",
    ["", " ", "\t", " att_synthetic_001", "att_synthetic_001 ", "att synthetic 001", "Our consent attestation is on file.", "att_synthetic_001\n"]
    + ["a" * 65, "-att"],
)
def test_level_two_refuses_an_attestation_id_that_is_blank_or_not_an_identifier(attestation_id):
    # VER14-F29: a single space, a sentence and similar strings exported six files at level 2; only None and "" were refused.
    with pytest.raises(T.Refused) as caught:
        run(level=2, attestation_id=attestation_id)
    assert str(caught.value) == T.refusal("S15M-REFUSE-ATTESTATION")
    assert caught.value.event["code"] == "S15M-REFUSE-ATTESTATION" and caught.value.event["pointer"] == "/request/attestation_id"
    assert "consent attestation is on file" not in str(caught.value.event)  # a refusal never repeats the typed text


@pytest.mark.parametrize("attestation_id", ["x", "att_synthetic_001", "A1:b.c/d-e_f", "a" * 64])
def test_level_two_accepts_an_attestation_id_of_the_identifier_shape_and_leaves_the_record_check_to_the_integration(attestation_id):
    # Shape only: matching the id against the S15 attestation record is the integration's step (UNVERIFIED here).
    files, block = run(level=2, attestation_id=attestation_id)
    assert len(files) == 6 and block["request"]["attestation_id"] == attestation_id


@pytest.mark.parametrize("cell", ["\t=1+1", "\r=1+1", " =1+1", "\n@SUM(A1)", "\u00a0-2", "\x00+1", " \t = 1", "\u200b=1+1", "\t'=1"])
def test_the_formula_guard_also_covers_a_cell_that_starts_with_white_space_or_a_control_character(cell):
    # VER14-F30: only the first character was tested, so a tab, a carriage return or a space before the formula character passed unchanged.
    guarded, changed = X.guard_cell(cell)
    assert changed == 0 if cell == "\t'=1" else (changed == 1 and guarded == "'" + cell)
    assert X.unguard_cell(guarded) == cell


def test_the_formula_guard_leaves_plain_text_alone():
    for cell in ("", " ", "\t", "a =b", "x\t=1", "'a", "12", " 5 mg", "\u200bplain"):
        assert X.guard_cell(cell) == (cell, 0), repr(cell)
