"""The rule-table expression language: meaning, strict typing, limits and the things it refuses to do."""
import pytest
from genoarch_intake import expr
from genoarch_intake.expr import ExprError, evaluate, free_names, parse, unparse, walk

ENV = {
    "x": 3, "name": "abc", "nothing": None, "flag": True, "xs": [1, 2, 3], "words": ["EXOME", "PANEL"], "empty": [],
    "d": {"k": 1, "j": "v"}, "sets": {"SEQ": frozenset({"EXOME", "PANEL"})},
    "rows": [{"id": "T01", "year": 2020, "kinds": ["A", "B"]}, {"id": "T02", "year": None, "kinds": []}],
}

CASES = [
    # literals and names
    ("1", 1), ("true", True), ("false", False), ("null", None), ('"it\\"s"', 'it"s'), ("'a\\\\b'", "a\\b"), ("[]", []), ("[1, 2]", [1, 2]),
    ("x", 3), ("nothing", None), ("d.k", 1), ("sets.SEQ", frozenset({"EXOME", "PANEL"})),
    # arithmetic
    ("x + 1", 4), ("x - 5", -2), ("-x", -3), ("x - -1", 4), ("1 + 2 - 3 + 4", 4),
    # comparisons
    ("x == 3", True), ("x != 3", False), ("x < 4", True), ("x <= 3", True), ("x > 3", False), ("x >= 3", True), ('name == "abc"', True),
    ('name < "abd"', True),
    ("nothing == null", True), ("x == null", False), ("true == 1", False), ("1 == true", False), ('"1" == 1', False), ("[1] == [1]", True),
    # membership
    ("2 in xs", True), ("5 in xs", False), ("5 not in xs", True), ('"EXOME" in sets.SEQ', True), ('"x" not in sets.SEQ', True), ('"k" in d', True),
    ("1 in [true]", False), ("null in [null]", True),
    # boolean logic and precedence
    ("true and false or true", True), ("true or false and false", True), ("not true or true", True), ("not (true or true)", False),
    ("not x in xs", False),
    ("x == 3 and name == \"abc\"", True), ("x in xs and not flag", False),
    # laziness
    ("false and (1 < \"a\")", False), ("true or (1 < \"a\")", True), ("if(true, 1, missing_name)", 1), ("if(false, missing_name, 2)", 2),
    # functions
    ("len(xs)", 3), ("len(name)", 3), ("len(d)", 2), ("len(sets.SEQ)", 2), ("len(empty) == 0", True), ("any_in(words, sets.SEQ)", True),
    ('any_in(["z"], sets.SEQ)', False),
    ("any_in(empty, xs)", False), ("first(xs)", 1), ("first(empty)", None), ("values(d)", [1, "v"]),
    # macros
    ("exists(xs, v, v > 2)", True), ("exists(xs, v, v > 3)", False), ("exists(empty, v, true)", False), ("all(xs, v, v > 0)", True),
    ("all(xs, v, v > 1)", False),
    ("all(empty, v, false)", True), ("count(xs, v, v >= 2)", 2), ("count(empty, v, true)", 0), ("filter(xs, v, v != 2)", [1, 3]),
    ("map(xs, v, v + 10)", [11, 12, 13]),
    ('map(rows, r, r.id)', ["T01", "T02"]), ('filter(rows, r, r.year != null)', [ENV["rows"][0]]),
    ('map(filter(rows, r, "A" in r.kinds), r, r.id)', ["T01"]),
    ('exists(rows, r, r.year != null and r.year < 2021)', True), ('count(rows, r, r.year == null)', 1), ("map(sets.SEQ, w, w)", ["EXOME", "PANEL"]),
    ("count(xs, v, count(xs, w, w < v) == 1)", 1),
    # parentheses and nesting
    ("(1 + 2) - (3 - 4)", 4), ("((x))", 3), ("first(map(xs, v, v + 1)) == 2", True), ("first(rows).id", "T01"),
]


@pytest.mark.parametrize(("text", "expected"), CASES)
def test_evaluates_to_the_expected_value(text, expected):
    assert evaluate(text, ENV) == expected


@pytest.mark.parametrize("text", [text for text, _ in CASES])
def test_unparse_round_trips_and_keeps_the_value(text):
    tree = parse(text)
    again = parse(unparse(tree))
    assert again == tree
    assert evaluate(unparse(tree), ENV) == evaluate(text, ENV)


TYPE_ERRORS = [
    "1 and true", "true and 1", "false or 2", "not 1", "not null", "-true", "-name", "1 + true", "true - 1", '"a" + "b"', "x + null", "1 < null",
    'x < "4"', "null < null",
    "true < false", "len(3)", "len(null)", "first(3)", "values(xs)", "any_in(3, xs)", "any_in(xs, 3)", "exists(3, v, true)", "exists(xs, v, 1)",
    "all(xs, v, null)",
    "count(xs, v, v)", "filter(xs, v, 1)", "5 in 5", '"a" in name', "if(1, 2, 3)", "missing_name", "d.nope", "x.real", "name.upper", "nothing.field",
    "xs.count",
    "d.k.deeper", "sets.NOPE",
]


@pytest.mark.parametrize("text", TYPE_ERRORS)
def test_a_type_or_name_error_raises_expr_error(text):
    with pytest.raises(ExprError):
        evaluate(text, ENV)


SYNTAX_ERRORS = [
    "", " ", "1 +", "(1", "1)", "[1, 2", "[,]", "1 2", "x y", "x..y", "x.", ".x", "x.1", "1 < 2 < 3", "x == 1 == 1", "a in b in c", "not", "and true",
    "true and", "x not", "x not y",
    'f(1)', "len()", "len(1, 2)", "any_in(1)", "if(1, 2)", "exists(xs, 1, true)", "exists(xs, v)", 'exists(xs, "v", true)', "exists(xs, v.w, true)",
    "first(1,2)",
    "__import__('os')", "x.__class__", "_x", "x._y", "().x", "lambda: 1", "[v for v in xs]", "1 if x else 2", "x[0]", "x[0:1]", 'f"{x}"', "x; y",
    "`x`", "x @ y", "x ** 2", "x // 2",
    "x % 2", "x * 2", "x / 2", "x & y", "x | y", "x ^ y", "~x", "x = 1", "x := 1", "{}", "{1: 2}", "'unterminated", '"bad \\n escape"', "1.5", "0x10",
    "1e3", "x ?", "x ? 1 : 2", "#", "\\",
    "true false", "null null", "x in", "in x", "x not in", "not in x",
]


@pytest.mark.parametrize("text", SYNTAX_ERRORS)
def test_syntax_errors_and_unsafe_constructs_are_refused_at_parse_time(text):
    with pytest.raises(ExprError):
        parse(text)


def test_limits_on_size_depth_nodes_and_steps():
    with pytest.raises(ExprError, match="characters"):
        parse("1 + " * 600 + "1")
    with pytest.raises(ExprError, match="depth"):
        parse("(" * 60 + "1" + ")" * 60)
    with pytest.raises(ExprError, match="depth"):
        parse("not " * 60 + "true")
    with pytest.raises(ExprError, match="nodes"):
        parse("1" + " + 1" * 420)
    big = {"xs": list(range(120_000))}
    with pytest.raises(ExprError, match="steps"):
        evaluate("exists(xs, v, v == -1)", big)
    assert evaluate("len(xs)", big) == 120_000


def test_source_that_is_not_text_is_refused():
    with pytest.raises(ExprError):
        parse(3)  # type: ignore[arg-type]


def test_a_boolean_is_not_an_integer():
    assert evaluate("true == 1", ENV) is False
    assert evaluate("[true] == [1]", ENV) is False
    assert evaluate("1 in [true]", ENV) is False


def test_attribute_access_reads_only_mapping_keys():
    class Probe:
        secret = "never read"

    for text in ("p.secret", "p.__class__", "p.__dict__"):
        with pytest.raises(ExprError):
            evaluate(text, {"p": Probe()})
    assert evaluate("d.k", {"d": {"k": 7}}) == 7


def test_macro_variable_does_not_leak_and_shadows_cleanly():
    env = {"v": 100, "xs": [1, 2]}
    assert evaluate("map(xs, v, v + 1)", env) == [2, 3]
    assert evaluate("v", env) == 100
    with pytest.raises(ExprError):
        evaluate("exists(xs, w, true) and w == 1", env)


def test_free_names_and_walk():
    tree = parse('exists(case.prior_tests, t, t.method in sets.SEQ and config.min_present_terms > n) and year != null')
    assert free_names(tree) == {"case", "sets", "config", "n", "year"}
    kinds = {type(n).__name__ for n in walk(tree)}
    assert {"Macro", "Binary", "Attr", "Name", "Lit"} <= kinds
    assert free_names(parse("map(xs, x, x)")) == {"xs"}


def test_parse_is_cached_by_text():
    assert parse("1 + 2") is parse("1 + 2")


def test_public_names():
    assert set(expr.__all__) >= {"parse", "evaluate", "unparse", "ExprError", "free_names", "walk"}
    assert expr.FUNCTION_ARITY["if"] == 3
    assert "exists" in expr.MACROS
