"""VER22-021: the placeholder and render rules of the 12a, 12b and 14a registry come from the base registry by import, not from a copy.

A copy of a strict-render rule can drift: a fix in one registry would leave the other one lax. The two functions of `registry` must call the base functions
and hand them the registry's own template table.
"""

from genoarch_compounds import templates as base_templates
from genoarch_compounds_ext import registry


def test_registry_placeholders_call_the_base_function_with_the_registry_table(monkeypatch):
    seen = []
    real = base_templates.placeholders_in

    def spy(table, key, /):
        seen.append((table, key))
        return real(table, key)

    monkeypatch.setattr(base_templates, "placeholders_in", spy)
    assert registry.placeholders("gap_row") == ["source", "reason"]
    assert seen and seen[0][0] is registry.TEMPLATES and seen[0][1] == "gap_row"


def test_registry_render_calls_the_base_function_with_the_registry_table(monkeypatch):
    seen = []
    real = base_templates.render_from

    def spy(table, key, /, **values):
        seen.append((table, key, sorted(values)))
        return real(table, key, **values)

    monkeypatch.setattr(base_templates, "render_from", spy)
    text = registry.render("gap_row", source="SRC", reason="WHY")
    assert "SRC" in text and "WHY" in text
    assert seen == [(registry.TEMPLATES, "gap_row", ["reason", "source"])]


def test_the_registry_keeps_its_own_table_apart_from_the_base_table():
    """Delegation must not leak one table into the other: a key of the 12a, 12b and 14a registry is unknown to the base render, and the reverse."""
    only_ext = sorted(set(registry.TEMPLATES) - set(base_templates.TEMPLATES))
    only_base = sorted(set(base_templates.TEMPLATES) - set(registry.TEMPLATES))
    assert only_ext and only_base
    for key in only_ext[:3]:
        try:
            base_templates.render(key)
        except KeyError:
            pass
        else:
            raise AssertionError(f"the base render accepted {key}")
    try:
        registry.render(only_base[0])
    except KeyError:
        pass
    else:
        raise AssertionError(f"the registry render accepted {only_base[0]}")
