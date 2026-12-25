"""Strict input contract: unknown fields refuse the whole bundle, refusals report places and never values, headers only with the opt-in."""

import copy

import pytest
from genoarch_omics import BundleInvalid, Candidate, S07Input, parse_model
from helpers import example_input_raw, single_lane_input


def parse(raw, **kw):
    return parse_model(S07Input, copy.deepcopy(raw), allow_synthetic_header=True, **kw)


def test_example_parses_and_counts_k():
    bundle = parse(example_input_raw())
    assert bundle.k_tests == 3 and [c.id for c in bundle.candidates] == ["c1", "c2", "c3"] and bundle.alpha == 0.05 and bundle.lr_cap == 18.7


@pytest.mark.parametrize("path", ["root", "candidate", "lane", "row", "reference"])
def test_extra_field_refuses_the_bundle_and_never_echoes_the_value(path):
    raw = example_input_raw()
    leak_marker = "SYNTHETIC-extra-value-123"
    target = {
        "root": raw,
        "candidate": raw["candidates"][0],
        "lane": raw["lanes"][0],
        "row": raw["lanes"][0]["rows"][0],
        "reference": raw["lanes"][0]["reference"],
    }[path]
    target["extra_name_field"] = leak_marker
    with pytest.raises(BundleInvalid) as caught:
        parse(raw)
    text = str(caught.value) + repr(caught.value.paths)
    assert caught.value.code == "S07-BUNDLE-INVALID" and leak_marker not in text and "extra_name_field" not in text
    assert caught.value.paths and all(isinstance(p, str) for p in caught.value.paths)


def test_header_is_refused_without_the_opt_in_and_needs_a_synthetic_label():
    with pytest.raises(BundleInvalid):
        parse_model(S07Input, example_input_raw())
    raw = example_input_raw()
    raw["_label"] = "A real person"
    with pytest.raises(BundleInvalid):
        parse(raw)
    raw = example_input_raw()
    raw["_synthetic"] = False
    with pytest.raises(BundleInvalid):
        parse(raw)
    raw = single_lane_input()
    raw.pop("_synthetic"), raw.pop("_label")
    assert parse_model(S07Input, raw).case_id == "SYN-TEST"  # a headerless bundle is a normal one


def test_references_must_resolve():
    for mutate in (
        lambda r: r["lanes"][0]["rows"][0].update(candidate_id="zz"),
        lambda r: r["candidates"].append(dict(r["candidates"][0])),
        lambda r: r["lanes"].append(dict(r["lanes"][0])),
        lambda r: r["lanes"][0]["rows"].append(dict(r["lanes"][0]["rows"][0])),
        lambda r: r["lanes"][1]["rows"][0].update(alt=99),
        lambda r: r.update(gate_power=0.9, contradict_power=0.8),
        lambda r: r["lanes"][0]["pipeline"].update(extra="x"),
        lambda r: r["lanes"][0]["pipeline"].pop("tool"),
        lambda r: r["lanes"][0]["rows"][0].update(p=1.5),
        lambda r: r["lanes"][0]["rows"][0].update(p=float("nan")),
        lambda r: r["candidates"][0].update(mechanism="made_up"),
        lambda r: r["candidates"][0].update(prior=-0.1),
        lambda r: r["lanes"][0].update(lane="methylation"),  # the S07 lane enum has no methylation (SB6 conflict row 2)
        lambda r: r["lanes"][0]["reference"].update(licence_class="E"),
    ):
        raw = example_input_raw()
        mutate(raw)
        with pytest.raises(BundleInvalid):
            parse(raw)


def test_bad_root_is_refused():
    for bad in (None, [], "text", 3):
        with pytest.raises(BundleInvalid):
            parse_model(S07Input, bad)  # type: ignore[arg-type]


def test_variant_accepts_both_documented_forms_and_nothing_free_text():
    for variant in ("chr3:g.50000200G>A", "3-50000200-G-A", None):
        assert Candidate.model_validate({"id": "c1", "gene_symbol": "GENEA", "variant": variant, "prior": 0.5, "mechanism": "LoF_NMD"}).variant == variant
    for variant in ("a name", "Jane Doe", "x" * 200, "chr3:g.5; DROP"):
        with pytest.raises(ValueError):
            Candidate.model_validate({"id": "c1", "gene_symbol": "GENEA", "variant": variant, "prior": 0.5, "mechanism": "LoF_NMD"})


def test_free_text_fields_are_short_plain_labels():
    for bad in ("<script>", "a" * 100, "line\nbreak"):
        raw = example_input_raw()
        raw["tissue"] = bad
        with pytest.raises(BundleInvalid):
            parse(raw)
