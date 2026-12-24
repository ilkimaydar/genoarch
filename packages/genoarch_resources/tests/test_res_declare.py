"""Tests for the @resource decorator: declaration only, the function is returned unchanged."""

import pytest
from genoarch_resources import Register, ResourceDeclarations, resource, resources_of
from genoarch_resources.declare import ATTRIBUTE, DEFAULT_DECLARATIONS


@pytest.fixture
def decl():
    return ResourceDeclarations()


def test_decorator_returns_the_same_function_object_and_does_not_wrap_it(decl):
    def stage():
        return 7

    decorated = resource("A-1", declarations=decl)(stage)
    assert decorated is stage
    assert stage() == 7


def test_resources_of_returns_sorted_unique_ids(decl):
    @resource("B-2", "A-1", "B-2", declarations=decl)
    def stage():
        return None

    assert resources_of(stage) == ("A-1", "B-2")
    assert getattr(stage, ATTRIBUTE) == ("A-1", "B-2")


def test_resources_of_an_undecorated_function_is_empty():
    assert resources_of(lambda: None) == ()


def test_stacked_decorators_merge(decl):
    @resource("A-1", declarations=decl)
    @resource("B-2", declarations=decl)
    def stage():
        return None

    assert resources_of(stage) == ("A-1", "B-2")
    assert list(decl.by_function().values()) == [("A-1", "B-2")]


def test_bare_use_without_parentheses_is_a_type_error():
    with pytest.raises(TypeError, match="in parentheses"):
        resource(lambda: None)


def test_no_ids_is_a_value_error():
    with pytest.raises(ValueError, match="at least one"):
        resource()


@pytest.mark.parametrize("bad", ["", "has space", "-lead", "x" * 200])
def test_malformed_ids_are_value_errors(bad):
    with pytest.raises(ValueError):
        resource(bad)


def test_non_string_id_is_a_type_error():
    with pytest.raises(TypeError):
        resource("A-1", 7)


def test_non_callable_target_is_a_type_error(decl):
    with pytest.raises(TypeError):
        resource("A-1", declarations=decl)(42)


def test_declarations_list_functions_ids_and_users(decl):
    @resource("A-1", declarations=decl)
    def first():
        return None

    @resource("A-1", "C-3", declarations=decl)
    def second():
        return None

    assert decl.resource_ids() == ("A-1", "C-3")
    assert decl.functions_using("A-1") == sorted(decl.by_function())
    assert len(decl.functions_using("C-3")) == 1
    assert decl.functions_using("Z-9") == []
    first(), second()


def test_unknown_ids_are_those_without_a_register_row(decl, make_resource):
    @resource("A-1", "NOPE-1", declarations=decl)
    def stage():
        return None

    register = Register.from_resources([make_resource(id="A-1")])
    assert decl.unknown_ids(register) == ["NOPE-1"]
    stage()


def test_clear_forgets_declarations(decl):
    resource("A-1", declarations=decl)(lambda: None)
    decl.clear()
    assert decl.resource_ids() == ()


def test_default_registry_is_used_when_none_is_given():
    DEFAULT_DECLARATIONS.clear()

    @resource("A-1")
    def stage():
        return None

    try:
        assert DEFAULT_DECLARATIONS.resource_ids() == ("A-1",)
    finally:
        DEFAULT_DECLARATIONS.clear()
    stage()


def test_decorated_function_keeps_its_name_and_docstring(decl):
    @resource("A-1", declarations=decl)
    def stage():
        """Docstring."""

    assert stage.__name__ == "stage" and stage.__doc__ == "Docstring."
