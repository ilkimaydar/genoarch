"""Direct tests of the shared base model, the coded types and the list helpers."""
import pytest
from genoarch_schema._types import (
    HmacPrefixed,
    HpoId,
    IsoDate,
    IsoDateTimeZ,
    Quantity,
    Sha256Hex,
    Sha256Prefixed,
    SpecHash,
    StrictModel,
    Token,
    safe_error_paths,
    sorted_unique_list,
    unique_list,
)
from pydantic import TypeAdapter, ValidationError

HEX = "0123456789abcdef" * 4

ACCEPTED = {
    HpoId: ["HP:0000001", "HP:9999999"],
    Sha256Hex: [HEX],
    Sha256Prefixed: ["sha256:" + HEX],
    HmacPrefixed: ["hmac-sha256:" + HEX],
    SpecHash: ["sha256:" + HEX, "hmac-sha256:" + HEX],
    Token: ["phenotype_rank", "ab", "a" + "b" * 47],
    IsoDate: ["2026-12-23", "0001-01-01"],
    IsoDateTimeZ: ["2026-12-23T10:20:30Z"],
}
REJECTED = {
    HpoId: ["HP:000001", "hp:0000001", "HP:0000001\n", "HP:００００００１", " HP:0000001"],
    Sha256Hex: [HEX.upper(), HEX[:-1], HEX + "0", "sha256:" + HEX],
    Sha256Prefixed: [HEX, "sha256:" + HEX.upper(), "hmac-sha256:" + HEX],
    HmacPrefixed: [HEX, "sha256:" + HEX],
    SpecHash: [HEX, "md5:" + HEX],
    Token: ["a", "Phenotype", "1abc", "a-b", "a" + "b" * 48],
    IsoDate: ["2026-1-1", "20261223", "2026-12-23T00:00:00Z", "2026-12-23\n"],
    IsoDateTimeZ: ["2026-12-23T10:20:30", "2026-12-23 10:20:30Z", "2026-12-23T10:20:30+00:00"],
}


@pytest.mark.parametrize(("alias", "value"), [(a, v) for a, values in ACCEPTED.items() for v in values], ids=lambda x: str(x)[:24])
def test_a_coded_type_accepts_its_forms(alias, value):
    assert TypeAdapter(alias).validate_python(value) == value


@pytest.mark.parametrize(("alias", "value"), [(a, v) for a, values in REJECTED.items() for v in values], ids=lambda x: str(x)[:24])
def test_a_coded_type_rejects_near_misses(alias, value):
    with pytest.raises(ValidationError):
        TypeAdapter(alias).validate_python(value)


@pytest.mark.parametrize("value", [0, 1, 2**70, 0.0, 2.5, 1e300])
def test_a_quantity_is_a_non_negative_json_number(value):
    assert TypeAdapter(Quantity).validate_python(value) == value


@pytest.mark.parametrize("value", [-1, -0.5, "1", "1.5", True, False, None, float("nan"), float("inf"), [1], {"a": 1}])
def test_a_quantity_refuses_negatives_strings_bools_and_non_finite_numbers(value):
    with pytest.raises(ValidationError):
        TypeAdapter(Quantity).validate_python(value)


class Sample(StrictModel):
    name: Token
    count: int = 1


def test_the_base_model_is_frozen_forbids_extra_fields_and_never_echoes_input():
    sample = Sample(name="abc")
    with pytest.raises(ValidationError):
        sample.name = "other"
    with pytest.raises(ValidationError) as extra:
        Sample(name="abc", unexpected="LEAKED-VALUE-1")
    with pytest.raises(ValidationError) as bad:
        Sample(name="LEAKED-VALUE-2")
    assert "LEAKED-VALUE-1" not in str(extra.value) and "LEAKED-VALUE-2" not in str(bad.value)
    assert all("input" not in e for e in bad.value.errors(include_input=False))


def validation_error(model, data) -> ValidationError:
    with pytest.raises(ValidationError) as caught:
        model.model_validate(data)
    return caught.value


def test_safe_error_paths_lists_paths_without_values_and_sorted():
    class Inner(StrictModel):
        code: Token

    class Outer(StrictModel):
        items: list[Inner]
        table: dict[str, Token]

    error = validation_error(Outer, {"items": [{"code": "BAD VALUE"}, {"code": "ok_value"}, {"code": "ALSO BAD"}], "table": {"fine": "NOT FINE"}, "extra": 1})
    assert safe_error_paths(error) == ["extra", "items.0.code", "items.2.code", "table.fine"]


def test_safe_error_paths_hides_a_dictionary_key_that_could_carry_a_value():
    class Table(StrictModel):
        table: dict[str, Token]

    error = validation_error(Table, {"table": {"person.name@example key with spaces": "BAD"}})
    paths = safe_error_paths(error)
    assert paths and all("person" not in p and " " not in p for p in paths) and "<invalid_key>" in paths[0]


def test_safe_error_paths_reports_a_model_level_error_as_model_and_honours_the_limit():
    class Whole(StrictModel):
        pass

    assert safe_error_paths(validation_error(Whole, "not a mapping")) == ["<model>"]

    class Wide(StrictModel):
        a: Token
        b: Token
        c: Token

    assert len(safe_error_paths(validation_error(Wide, {"a": "!", "b": "!", "c": "!"}), limit=2)) == 2


def test_unique_list_rejects_duplicates_caps_the_length_and_can_sort():
    class Holder(StrictModel):
        plain: unique_list(Token, 3)  # type: ignore[valid-type]
        ordered: unique_list(Token, 3, sort=True)  # type: ignore[valid-type]

    held = Holder(plain=["b_x", "a_x"], ordered=["b_x", "a_x"])
    assert held.plain == ["b_x", "a_x"] and held.ordered == ["a_x", "b_x"]
    for bad in ({"plain": ["a_x", "a_x"], "ordered": []}, {"plain": ["a_x", "b_x", "c_x", "d_x"], "ordered": []}, {"plain": [], "ordered": ["a_x", "a_x"]}):
        with pytest.raises(ValidationError):
            Holder.model_validate(bad)
    assert Holder.model_json_schema()["properties"]["plain"]["uniqueItems"] is True


def test_unique_list_compares_model_items_by_content():
    class Item(StrictModel):
        code: Token

    class Holder(StrictModel):
        items: unique_list(Item, 5)  # type: ignore[valid-type]

    assert len(Holder(items=[{"code": "a_x"}, {"code": "b_x"}]).items) == 2
    with pytest.raises(ValidationError):
        Holder.model_validate({"items": [{"code": "a_x"}, {"code": "a_x"}]})


def test_sorted_unique_list_merges_duplicates_sorts_and_counts_the_length_bounds_on_the_list_as_given():
    class Holder(StrictModel):
        items: sorted_unique_list(Token, min_length=1, max_length=3)  # type: ignore[valid-type]

    assert Holder(items=["c_x", "a_x", "c_x"]).items == ["a_x", "c_x"]
    for bad in ([], ["a_x", "b_x", "c_x", "d_x"], ["c_x", "a_x", "c_x", "b_x"]):
        with pytest.raises(ValidationError):
            Holder.model_validate({"items": bad})
    bounds = Holder.model_json_schema()["properties"]["items"]
    assert (bounds["minItems"], bounds["maxItems"]) == (1, 3)
