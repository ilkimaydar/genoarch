"""Replay the shared SYNTHETIC vectors (`vectors/variant_key.vectors.json`): a browser implementation must reproduce every `expect`."""
import json

import pytest
from genoarch_interop import variant_key as vk
from genoarch_interop.contigs import build_status, normalise_contig

from .helpers import UPDATE, VECTORS

DOC = json.loads(VECTORS.read_text(encoding="utf-8"))
REFS = {r["id"]: r for r in DOC["references"]}


def fetch_for(ref_id):
    ref = REFS[ref_id]

    def fetch(contig, start, end):
        if contig != ref["contig"] or start < ref["start"] or end > ref["start"] + len(ref["sequence"]) - 1:
            raise IndexError("outside the synthetic window")
        return ref["sequence"][start - ref["start"]:end - ref["start"] + 1]
    return fetch


def result_of(r):
    if r.ok:
        return {
            "ok": True, "key": r.key, "contig": r.contig, "pos": r.pos, "ref": r.ref, "alt": r.alt, "build": r.build, "variant_class": r.variant_class,
            "alignment": r.alignment, "notes": list(r.notes),
        }
    return {"ok": False, "code": r.code, "build": r.build, "notes": list(r.notes)}


def run(case):
    inp, opts = case["input"], dict(case["options"])
    if "reference" in opts:
        opts["reference"] = fetch_for(opts["reference"])
    call = case["call"]
    if call == "normalise_variant":
        return result_of(vk.normalise_variant(inp["contig"], inp["pos"], inp["ref"], inp["alt"], **opts))
    if call == "split_multiallelic":
        results = vk.split_multiallelic(inp["contig"], inp["pos"], inp["ref"], inp["alts"], **opts)
        return {"results": [result_of(r) for r in results], "unique_keys": vk.unique_keys(results)}
    if call == "normalise_key_text":
        return result_of(vk.normalise_key_text(inp["text"], **opts))
    if call == "parse_key":
        return result_of(vk.parse_key(inp["text"]))
    if call in ("to_zero_based", "to_one_based"):
        try:
            return {"value": getattr(vk, call)(*inp.values())}
        except ValueError:
            return {"error": "ValueError"}
    if call == "mme_coordinates":
        r = vk.mme_coordinates(inp["key"], inp["build"])
        return {"ok": True, "value": r.to_dict()} if hasattr(r, "reference_name") else {"ok": False, "code": r.code}
    if call == "normalise_contig":
        return {"value": normalise_contig(inp["text"])}
    if call == "build_status":
        build, problem = build_status(inp["text"])
        return {"build": build, "problem": problem}
    raise AssertionError(call)


@pytest.mark.parametrize("case", DOC["cases"], ids=[c["id"] for c in DOC["cases"]])
def test_vector(case):
    assert run(case) == case["expect"]


def test_the_vector_file_is_marked_synthetic_and_versioned():
    assert DOC["format"] == "genoarch-interop-variant-vectors/1" and DOC["synthetic"] is True


def test_case_ids_are_unique_and_every_call_is_known():
    ids = [c["id"] for c in DOC["cases"]]
    assert len(ids) == len(set(ids))
    assert {c["call"] for c in DOC["cases"]} == {
        "normalise_variant", "split_multiallelic", "normalise_key_text", "parse_key", "to_zero_based", "to_one_based", "mme_coordinates", "normalise_contig",
        "build_status",
    }


def test_references_used_by_cases_exist_and_are_plain_bases():
    for case in DOC["cases"]:
        if "reference" in case["options"]:
            assert case["options"]["reference"] in REFS
    for ref in DOC["references"]:
        assert set(ref["sequence"].upper()) <= set("ACGT") and ref["start"] >= 1


def test_the_file_is_canonical_json_with_a_final_newline():
    text = VECTORS.read_text(encoding="utf-8")
    assert text.endswith("}\n") and json.dumps(DOC, indent=1, sort_keys=True) + "\n" == text


def test_the_vectors_cover_every_key_code():
    seen = set()
    for case in DOC["cases"]:
        expect = case["expect"]
        for item in expect.get("results", [expect]):
            if item.get("code"):
                seen.add(item["code"])
    assert set(vk.KEY_CODES) <= seen


def test_update_switch_is_off_in_a_normal_run():
    assert not UPDATE
